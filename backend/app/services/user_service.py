from datetime import datetime, timedelta, timezone
import random

from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import get_settings
from ..core.security import TelegramUser
from ..db.models import (
    CryptoRate,
    InventoryItem,
    LifeEvent,
    User,
    UserAchievement,
    UserCooldown,
    WorldState,
)
from ..game_data import ACHIEVEMENTS, ITEMS, LEVEL_DESCRIPTIONS, LEVEL_THRESHOLDS, RACES
from .city_events_service import get_active_event_key
from .notify_service import notify_player_if_enabled, notify_user_dm, tglog


def format_achievement_events(keys: list[str]) -> list[str]:
    events: list[str] = []
    for key in keys:
        ach = ACHIEVEMENTS.get(key)
        if ach:
            events.append(
                f"🏆 Новое достижение: {ach.ru_name} (+${ach.money_reward}, +{ach.xp_reward} XP)"
            )
    return events


def compute_level(xp: int) -> int:
    """Compute player level from total XP."""
    level = 0
    for idx, threshold in enumerate(LEVEL_THRESHOLDS):
        if xp >= threshold:
            level = idx
        else:
            break
    return level


async def award_xp(db: AsyncSession, player: User, delta: int) -> bool:
    """Add XP, update level, and record/DM a celebration on level-up."""
    if delta <= 0:
        return False
    old_level = player.level
    player.xp += delta
    new_level = max(old_level, compute_level(player.xp))
    player.level = new_level
    if new_level > old_level:
        perk = LEVEL_DESCRIPTIONS.get(new_level)
        perk_note = f" Открыто: {perk}!" if perk else ""
        msg = f"⭐ Поздравляем! Вы достигли {new_level} уровня в Живополисе!{perk_note}"
        db.add(LifeEvent(user_id=player.telegram_id, category="life", text=msg))
        await notify_player_if_enabled(player, msg)
        return True
    return False


async def ensure_world_initialized(db: AsyncSession) -> WorldState:
    """Ensure singleton WorldState and CryptoRates exist in DB."""
    dirty = False
    world = await db.get(WorldState, 1)
    if world is None:
        world = WorldState(
            id=1,
            treasury=10000,
            weather_code="0000000",
            limited_stock_json={
                "baguette": 10,
                "tea": 10,
                "pita": 10,
                "pelmeni": 10,
                "meat_on_bone": 10,
            },
        )
        db.add(world)
        dirty = True

    crypto_keys = [k for k, item in ITEMS.items() if item.type == "crypto"]
    existing_rates = set(
        (await db.execute(select(CryptoRate.crypto_key))).scalars().all()
    )
    for key in crypto_keys:
        if key not in existing_rates:
            db.add(CryptoRate(crypto_key=key, current_value=100, history_json=[100]))
            dirty = True

    if dirty:
        await db.commit()
        await db.refresh(world)
    return world


async def get_user(db: AsyncSession, telegram_id: int) -> User | None:
    return await db.get(User, telegram_id)


async def register_user(
    db: AsyncSession,
    tg_user: TelegramUser,
    nickname: str | None = None,
    race: str = "🐱",
    inviter_id: int | None = None,
) -> User:
    existing = await get_user(db, tg_user.id)
    if existing is not None:
        return existing

    if race not in RACES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid race selected",
        )

    settings = get_settings()
    clean_nick = (nickname or tg_user.full_name).strip()[:64] or "Житель"
    initial_rank = 3 if tg_user.id in settings.admin_ids else 0

    valid_inviter_id: int | None = None
    starting_balance = 50
    if inviter_id and inviter_id != tg_user.id:
        inviter = await get_user(db, inviter_id)
        if inviter is not None:
            valid_inviter_id = inviter.telegram_id
            starting_balance = 100
            await add_inventory_item(db, inviter.telegram_id, "lootbox", 1)

    user = User(
        telegram_id=tg_user.id,
        nickname=clean_nick,
        race=race,
        balance=starting_balance,
        rank=initial_rank,
        inviter_id=valid_inviter_id,
    )
    db.add(user)
    db.add(
        LifeEvent(
            user_id=tg_user.id,
            category="life",
            text=f"🚆 Вы сошли с поезда на Вокзальной Живополиса с ${starting_balance} в кармане.",
        )
    )
    await db.commit()
    await db.refresh(user)
    await tglog(f"🦎 Новый житель: <b>{clean_nick}</b> (<code>{tg_user.id}</code>, {race})", "#user_signup")
    if valid_inviter_id is not None:
        await notify_user_dm(
            valid_inviter_id,
            f"👼 Житель <b>{clean_nick}</b> зарегистрировался по вашей ссылке! Вам начислен 📦 Лутбокс.",
        )
    return user


async def get_inventory_map(db: AsyncSession, user_id: int) -> dict[str, int]:
    rows = (
        await db.execute(
            select(InventoryItem).where(
                InventoryItem.user_id == user_id,
                InventoryItem.quantity > 0,
            )
        )
    ).scalars().all()
    return {row.item_key: row.quantity for row in rows}


async def add_inventory_item(
    db: AsyncSession, user_id: int, item_key: str, delta: int
) -> int:
    """Add or subtract item quantity in user's inventory."""
    row = (
        await db.execute(
            select(InventoryItem).where(
                InventoryItem.user_id == user_id,
                InventoryItem.item_key == item_key,
            )
        )
    ).scalar_one_or_none()

    if row is None:
        if delta < 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Not enough {item_key}",
            )
        row = InventoryItem(user_id=user_id, item_key=item_key, quantity=delta)
        db.add(row)
        return delta

    new_qty = row.quantity + delta
    if new_qty < 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Not enough {item_key}",
        )
    row.quantity = new_qty
    return new_qty


async def _check_all_achievements(db: AsyncSession, user: User) -> list[str]:
    """Unlock `all_achieve` if every other implemented achievement is unlocked."""
    unlocked_keys = set(
        (
            await db.execute(
                select(UserAchievement.achievement_key).where(
                    UserAchievement.user_id == user.telegram_id,
                    UserAchievement.unlocked.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    other_keys = {
        k for k, v in ACHIEVEMENTS.items() if k != "all_achieve" and v.implemented
    }
    if other_keys.issubset(unlocked_keys) and "all_achieve" not in unlocked_keys:
        unlocked = await unlock_achievement(db, user, "all_achieve")
        if unlocked:
            return ["all_achieve"]
    return []


async def unequip_mask_if_empty(
    db: AsyncSession, user: User, item_key: str
) -> None:
    """Clear equipped mask if the player no longer has any copy in inventory."""
    if user.mask_item_key != item_key:
        return
    inv = await get_inventory_map(db, user.telegram_id)
    if inv.get(item_key, 0) < 1:
        user.mask_item_key = None


async def unlock_achievement(
    db: AsyncSession, user: User, achievement_key: str
) -> list[str]:
    """Unlock an achievement if not already unlocked and grant rewards."""
    ach_def = ACHIEVEMENTS.get(achievement_key)
    if ach_def is None:
        return []

    row = (
        await db.execute(
            select(UserAchievement).where(
                UserAchievement.user_id == user.telegram_id,
                UserAchievement.achievement_key == achievement_key,
            )
        )
    ).scalar_one_or_none()

    if row and row.unlocked:
        return []

    if row is None:
        row = UserAchievement(
            user_id=user.telegram_id,
            achievement_key=achievement_key,
            progress=ach_def.completion_progress,
            unlocked=True,
            unlocked_at=datetime.now(timezone.utc),
        )
        db.add(row)
    else:
        row.unlocked = True
        row.progress = max(row.progress, ach_def.completion_progress)
        row.unlocked_at = datetime.now(timezone.utc)

    user.balance += ach_def.money_reward
    await award_xp(db, user, ach_def.xp_reward)
    if ach_def.special_reward:
        await add_inventory_item(db, user.telegram_id, ach_def.special_reward, 1)

    await db.flush()
    unlocked_list = [achievement_key]
    if achievement_key != "all_achieve":
        unlocked_list.extend(await _check_all_achievements(db, user))
    return unlocked_list


async def increment_achievement_progress(
    db: AsyncSession, user: User, achievement_key: str, step: int = 1
) -> list[str]:
    """Increment progress on a progressive achievement and unlock at threshold."""
    ach_def = ACHIEVEMENTS.get(achievement_key)
    if ach_def is None:
        return []
    if ach_def.completion_progress <= 0:
        return await unlock_achievement(db, user, achievement_key)

    row = (
        await db.execute(
            select(UserAchievement).where(
                UserAchievement.user_id == user.telegram_id,
                UserAchievement.achievement_key == achievement_key,
            )
        )
    ).scalar_one_or_none()

    if row and row.unlocked:
        return []

    if row is None:
        row = UserAchievement(
            user_id=user.telegram_id,
            achievement_key=achievement_key,
            progress=step,
            unlocked=False,
        )
        db.add(row)
    else:
        row.progress += step

    if row.progress >= ach_def.completion_progress:
        return await unlock_achievement(db, user, achievement_key)
    return []


async def set_mask(db: AsyncSession, user: User, item_key: str | None) -> User:
    """Equip or unequip a mask from inventory."""
    if item_key is None:
        user.mask_item_key = None
        await db.commit()
        await db.refresh(user)
        return user

    item_def = ITEMS.get(item_key)
    if item_def is None or item_def.type != "mask":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Item is not a mask",
        )

    inv = await get_inventory_map(db, user.telegram_id)
    if inv.get(item_key, 0) < 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You do not own this mask",
        )

    user.mask_item_key = item_key
    await unlock_achievement(db, user, "mask_achieve")
    await db.commit()
    await db.refresh(user)
    return user


async def eat_food(db: AsyncSession, user: User, item_key: str) -> tuple[User, list[str]]:
    """Consume a food or medicine item to restore (or risk) health."""
    if user.health >= 100:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Вы уже полностью здоровы (100/100 HP)",
        )
    item_def = ITEMS.get(item_key)
    if item_def is None or item_def.type not in {"food", "medicine"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Этот предмет нельзя употребить",
        )

    await add_inventory_item(db, user.telegram_id, item_key, -1)
    raw_param = item_def.type_param if isinstance(item_def.type_param, int) else 15
    if raw_param == 900:
        heal_delta = random.randint(-10, 5)
    elif raw_param == 1000:
        heal_delta = random.randint(-100, 10)
    else:
        heal_delta = raw_param

    prev_hp = user.health
    user.health = max(0, min(100, user.health + heal_delta))
    actual = user.health - prev_hp
    if actual > 0:
        msg = f"{item_def.emoji} {item_def.ru_name}: +{actual} ❤️"
    elif actual < 0:
        msg = f"🤢 {item_def.emoji} {item_def.ru_name} несвежая! {actual} ❤️"
    else:
        msg = f"{item_def.emoji} {item_def.ru_name}: здоровье не изменилось"

    await db.commit()
    await db.refresh(user)
    return user, [msg]


async def respawn_player(db: AsyncSession, user: User) -> tuple[User, list[str]]:
    """Revive a dead player at emergency clinic (free if broke)."""
    if user.health >= 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Вы живы и не нуждаетесь в воскрешении",
        )
    fee = 25 if user.balance >= 25 else 0
    user.balance -= fee
    user.health = 50
    msg = (
        f"🏥 Вас привели в чувство в клинике (-${fee}, 50 ❤️)"
        if fee > 0
        else "🏥 Городская скорая реанимировала вас бесплатно (50 ❤️)"
    )
    db.add(LifeEvent(user_id=user.telegram_id, category="life", text=msg))
    await db.commit()
    await db.refresh(user)
    return user, [msg]


async def do_odd_job(db: AsyncSession, user: User) -> tuple[User, list[str]]:
    """Small emergency hustle (+$25 or +$29 for Cat, 5m cooldown) when balance < $25."""
    if user.balance >= 25:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Подработка доступна, когда в кармане меньше $25",
        )
    now = datetime.now(timezone.utc)
    cd = (
        await db.execute(
            select(UserCooldown).where(
                UserCooldown.user_id == user.telegram_id,
                UserCooldown.action_key == "odd_job",
            )
        )
    ).scalar_one_or_none()
    if cd is not None:
        ready = cd.ready_at if cd.ready_at.tzinfo else cd.ready_at.replace(tzinfo=timezone.utc)
        if ready > now:
            rem = int((ready - now).total_seconds())
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Следующая подработка будет доступна через {rem} сек.",
            )
        cd.ready_at = now + timedelta(minutes=5)
    else:
        db.add(
            UserCooldown(
                user_id=user.telegram_id,
                action_key="odd_job",
                ready_at=now + timedelta(minutes=5),
            )
        )
    world = await ensure_world_initialized(db)
    base_wage = 29 if user.race == "🐱" else 25
    patrol_bonus = get_active_event_key(world) == "police_patrol"
    wage = int(round(base_wage * 1.2)) if patrol_bonus else base_wage
    user.balance += wage
    msg = (
        f"🧹 Вы помогли навести порядок на улице и получили +${wage}!"
        if user.race != "🐱"
        else f"🧹 Кошачья грация помогла с чаевыми: +${wage} за подработку!"
    )
    db.add(LifeEvent(user_id=user.telegram_id, category="life", text=msg))
    await db.commit()
    await db.refresh(user)
    return user, [msg]


async def get_leaderboard(db: AsyncSession, limit: int = 10) -> list[User]:
    rows = (
        await db.execute(
            select(User)
            .where(
                User.profile_type == "public",
                User.is_banned.is_(False),
                User.rank == 0,
            )
            .order_by(desc(User.balance))
            .limit(limit)
        )
    ).scalars().all()
    return list(rows)
