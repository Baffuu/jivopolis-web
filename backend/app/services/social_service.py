from datetime import datetime, timedelta, timezone
import random
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import Clan, User, UserCooldown, UserHome, UserPet
from ..game_data import ITEMS
from ..game_data.story import STORY_ENDINGS
from .life_service import advance_daily_quest, record_life_event
from .notify_service import notify_player_if_enabled
from .realtime_service import broker
from .user_service import (
    add_inventory_item,
    award_xp,
    format_achievement_events,
    get_inventory_map,
    increment_achievement_progress,
    unequip_mask_if_empty,
    unlock_achievement,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


async def get_player_card(
    db: AsyncSession, viewer: User, target_id: int
) -> dict[str, Any]:
    target = await db.get(User, target_id)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Игрок не найден")

    is_self = viewer.telegram_id == target.telegram_id
    if target.profile_type == "private" and not is_self:
        return {
            "telegram_id": target.telegram_id,
            "nickname": target.nickname,
            "race": target.race,
            "display_emoji": ITEMS[target.mask_item_key].emoji
            if target.mask_item_key in ITEMS
            else target.race,
            "profile_type": "private",
            "bio": "Профиль скрыт настройками приватности.",
            "level": target.level,
            "xp": 0,
            "health": target.health,
            "is_dead": target.health < 1,
            "is_imprisoned": False,
            "is_in_transit": False,
            "balance": None,
            "current_place": None,
            "same_place": target.current_place == viewer.current_place,
            "is_ready": False,
            "rank": target.rank,
            "home_summary": None,
            "clan_name": None,
            "created_at": target.created_at.isoformat(),
            "last_seen_at": target.last_seen_at.isoformat(),
        }

    home = await db.get(UserHome, target.telegram_id)
    clan = await db.get(Clan, target.clan_id) if target.clan_id else None
    inviter = await db.get(User, target.inviter_id) if target.inviter_id else None
    prison_until = _ensure_aware(target.prison_until)
    in_prison = prison_until is not None and prison_until > _utc_now()
    in_transit = bool(
        target.travel_destination
        and target.travel_finishes_at
        and _ensure_aware(target.travel_finishes_at) > _utc_now()
    )
    display_emoji = (
        ITEMS[target.mask_item_key].emoji
        if target.mask_item_key and target.mask_item_key in ITEMS
        else target.race
    )

    return {
        "telegram_id": target.telegram_id,
        "nickname": target.nickname,
        "race": target.race,
        "display_emoji": display_emoji,
        "photo_file_id": target.photo_file_id,
        "profile_type": target.profile_type,
        "bio": target.bio,
        "level": target.level,
        "xp": target.xp,
        "health": target.health,
        "is_dead": target.health < 1,
        "is_imprisoned": in_prison,
        "is_in_transit": in_transit,
        "balance": target.balance,
        "current_place": target.current_place,
        "same_place": target.current_place == viewer.current_place,
        "is_ready": target.is_ready,
        "rank": target.rank,
        "inviter_id": inviter.telegram_id if inviter else None,
        "inviter_nickname": inviter.nickname if inviter else None,
        "home_summary": f"{home.district}, д. {home.address} (ур. {home.level})" if home else None,
        "clan_name": clan.name if clan else None,
        "created_at": target.created_at.isoformat(),
        "last_seen_at": target.last_seen_at.isoformat(),
        "duel_wins": target.duel_wins,
        "duel_losses": target.duel_losses,
        "tower_best_floor": target.tower_best_floor,
        "story_ending_key": target.story_ending_key,
        "story_title": (
            STORY_ENDINGS[target.story_ending_key]["title"]
            if target.story_ending_key and target.story_ending_key in STORY_ENDINGS
            else None
        ),
        "story_perk_label": (
            STORY_ENDINGS[target.story_ending_key]["perk_label"]
            if target.story_ending_key and target.story_ending_key in STORY_ENDINGS
            else None
        ),
        "showcase_items": [
            {
                "item_key": k,
                "ru_name": ITEMS[k].ru_name,
                "emoji": ITEMS[k].emoji,
                "type": ITEMS[k].type,
            }
            for k in (getattr(target, "showcase_items_json", None) or [])[:4]
            if k in ITEMS
        ],
        "title_key": getattr(target, "title_key", None),
        "frame_key": getattr(target, "frame_key", None),
        "mood_status": getattr(target, "mood_status", None),
        "pass_1945_active": bool(
            getattr(target, "pass_1945_until", None)
            and _ensure_aware(target.pass_1945_until) > _utc_now()
        ),
        "pet_summary": (
            f"{(await db.get(UserPet, target.telegram_id)).name}"
            if await db.get(UserPet, target.telegram_id)
            else None
        ),
    }


async def transfer_money(
    db: AsyncSession, sender: User, target_id: int, amount: int
) -> tuple[User, list[str]]:
    if target_id == sender.telegram_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Нельзя перевести деньги самому себе")
    if amount <= 0 or amount > 1_000_000:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Некорректная сумма перевода")
    if sender.balance < amount:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Недостаточно средств")

    target = await db.get(User, target_id)
    if target is None or target.is_banned:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Получатель не найден")

    sender.balance -= amount
    target.balance += amount
    msg_sender = f"💸 Вы перевели ${amount} игроку {target.nickname}"
    msg_target = f"💸 Житель {sender.nickname} перевёл вам ${amount}!"
    record_life_event(db, sender.telegram_id, "social", msg_sender)
    record_life_event(db, target.telegram_id, "social", msg_target)
    await advance_daily_quest(db, sender.telegram_id, "citizen_pulse", 1)

    await db.commit()
    await db.refresh(sender)
    broker.publish_user(
        target.telegram_id,
        "social_update",
        {"kind": "transfer", "toast": msg_target},
    )
    await notify_player_if_enabled(target, msg_target)
    return sender, [msg_sender]


async def gift_item(
    db: AsyncSession, sender: User, target_id: int, item_key: str, quantity: int = 1
) -> tuple[User, list[str]]:
    if target_id == sender.telegram_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Нельзя подарить предмет самому себе")
    if quantity < 1 or quantity > 100:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Количество от 1 до 100")

    item_def = ITEMS.get(item_key)
    if item_def is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Предмет не найден")

    target = await db.get(User, target_id)
    if target is None or target.is_banned:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Получатель не найден")

    await add_inventory_item(db, sender.telegram_id, item_key, -quantity)
    await unequip_mask_if_empty(db, sender, item_key)
    await add_inventory_item(db, target.telegram_id, item_key, quantity)

    msg_sender = f"🎁 Подарено {item_def.emoji} {item_def.ru_name} x{quantity} для {target.nickname}"
    msg_target = f"🎁 {sender.nickname} подарил вам {item_def.emoji} {item_def.ru_name} x{quantity}!"
    record_life_event(db, sender.telegram_id, "social", msg_sender)
    record_life_event(db, target.telegram_id, "social", msg_target)
    await advance_daily_quest(db, sender.telegram_id, "citizen_pulse", 1)

    await db.commit()
    await db.refresh(sender)
    broker.publish_user(
        target.telegram_id,
        "social_update",
        {"kind": "gift", "toast": msg_target},
    )
    await notify_player_if_enabled(target, msg_target)
    return sender, [msg_sender]


async def heal_or_resurrect_player(
    db: AsyncSession, medic: User, target_id: int
) -> tuple[User, list[str]]:
    """Spend 1 pill to heal an injured player or resurrect a 0-HP player."""
    if target_id == medic.telegram_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Нельзя лечить этой таблеткой самого себя — используйте еду или клинику",
        )
    target = await db.get(User, target_id)
    if target is None or target.is_banned:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Игрок не найден")
    if target.health >= 100:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Игрок уже полностью здоров!")

    inv = await get_inventory_map(db, medic.telegram_id)
    if inv.get("pill", 0) < 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Нужна 💊 Таблетка (продаётся в больницах или клановой аптеке)",
        )

    await add_inventory_item(db, medic.telegram_id, "pill", -1)
    was_dead = target.health <= 0
    unlocked: list[str] = []

    if was_dead:
        revive_hp = random.randint(55, 100)
        target.health = revive_hp
        await award_xp(db, medic, 5)
        unlocked.extend(await unlock_achievement(db, medic, "rescue_achieve"))
        unlocked.extend(await increment_achievement_progress(db, medic, "heal_achieve", 1))
        events = [f"💊 Вы воскресили {target.nickname} (теперь {revive_hp} ❤️, +5 XP)!"]
        record_life_event(db, None, "social", f"💊 {medic.nickname} спас {target.nickname} с того света!")
        record_life_event(db, target.telegram_id, "social", f"💊 {medic.nickname} воскресил вас таблеткой ({revive_hp} ❤️)!")
    else:
        heal_amt = min(100 - target.health, random.randint(25, 65))
        target.health += heal_amt
        await award_xp(db, medic, 3)
        unlocked.extend(await increment_achievement_progress(db, medic, "heal_achieve", 1))
        events = [f"🩺 Вы вылечили {target.nickname} (+{heal_amt} ❤️, +3 XP)!"]
        record_life_event(db, medic.telegram_id, "social", events[0])
        record_life_event(db, target.telegram_id, "social", f"🩺 {medic.nickname} вылечил вас на +{heal_amt} ❤️!")

    events.extend(format_achievement_events(unlocked))
    await advance_daily_quest(db, medic.telegram_id, "citizen_pulse", 1)
    await db.commit()
    await db.refresh(medic)
    target_dm = (
        f"💊 {medic.nickname} воскресил вас таблеткой ({target.health} ❤️)!"
        if was_dead
        else f"🩺 {medic.nickname} вылечил вас (теперь {target.health} ❤️)!"
    )
    await notify_player_if_enabled(target, target_dm)
    broker.publish_user(
        target.telegram_id,
        "social_update",
        {"kind": "heal", "toast": target_dm},
    )
    return medic, events


async def attack_other_player(
    db: AsyncSession, attacker: User, target_id: int, weapon_key: str
) -> tuple[User, list[str]]:
    """PvP interaction with gun or poison (legacy chat-sticker spirit, with vest & prison)."""
    if weapon_key not in {"gun", "poison"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Неизвестное оружие")
    if target_id == attacker.telegram_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Нельзя атаковать самого себя")

    target = await db.get(User, target_id)
    if target is None or target.is_banned:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Цель не найдена")
    if target.profile_type == "private":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Этот житель скрыт в тени приватности")
    if not target.is_ready and target.current_place != attacker.current_place:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Игрок отключил боевую готовность (нужно встретиться лично)",
        )
    if target.health <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Нельзя добивать игрока без сознания")

    now = _utc_now()
    if target.travel_destination and target.travel_finishes_at and _ensure_aware(target.travel_finishes_at) > now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Цель сейчас находится в пути")
    if target.prison_until and _ensure_aware(target.prison_until) > now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Игрок находится под охраной в тюрьме")

    cd = (
        await db.execute(
            select(UserCooldown).where(
                UserCooldown.user_id == attacker.telegram_id,
                UserCooldown.action_key == "pvp_attack",
            )
        )
    ).scalar_one_or_none()
    if cd and _ensure_aware(cd.ready_at) > now:
        rem = int((_ensure_aware(cd.ready_at) - now).total_seconds())
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Подождите {rem} сек. перед следующей атакой",
        )

    inv_att = await get_inventory_map(db, attacker.telegram_id)
    if inv_att.get(weapon_key, 0) < 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"У вас нет предмета {ITEMS[weapon_key].ru_name}",
        )

    next_ready = now + timedelta(seconds=60)
    if cd is None:
        db.add(UserCooldown(user_id=attacker.telegram_id, action_key="pvp_attack", ready_at=next_ready))
    else:
        cd.ready_at = next_ready

    await add_inventory_item(db, attacker.telegram_id, weapon_key, -1)
    inv_tgt = await get_inventory_map(db, target.telegram_id)
    has_vest = inv_tgt.get("vest", 0) > 0
    hit_chance = 0.60 if inv_att.get("ninja", 0) > 0 else 0.50

    events: list[str] = []
    target_dm: str | None = None
    if random.random() > hit_chance:
        msg = (
            "🔫 Промах! Пуля ушла в фонарный столб."
            if weapon_key == "gun"
            else "🧪 Неудача — яд пролился мимо стакана. Возможно, к лучшему."
        )
        events.append(msg)
        record_life_event(db, attacker.telegram_id, "crime", events[0])
    else:
        raw_dmg = random.randint(60, 100) if weapon_key == "gun" else random.randint(40, 85)
        dmg = max(12, int(raw_dmg * 0.35)) if (has_vest and weapon_key == "gun") else raw_dmg
        target.health = max(0, target.health - dmg)
        vest_note = " (бронежилет 🦺 смягчил удар!)" if (has_vest and weapon_key == "gun") else ""

        if weapon_key == "gun":
            events.append(f"🔫 Вы выстрелили в {target.nickname}{vest_note}: -{dmg} ❤️!")
            target_dm = f"🔫 В вас выстрелил {attacker.nickname}{vest_note} (-{dmg} ❤️, осталось {target.health} ❤️)!"
            record_life_event(
                db,
                target.telegram_id,
                "crime",
                f"🔫 В вас выстрелил {attacker.nickname}{vest_note} (-{dmg} ❤️)!",
            )
            if random.random() < 0.66:
                mins = 5 if inv_att.get("ninja", 0) > 0 else 10
                attacker.prison_until = now + timedelta(minutes=mins)
                events.append(f"🚓 Полиция услышала выстрелы! Арест на {mins} мин.")
                record_life_event(
                    db, None, "crime", f"🚓 {attacker.nickname} арестован за стрельбу в городе!"
                )
            else:
                unlocked = await unlock_achievement(db, attacker, "shoot_achieve")
                events.extend(format_achievement_events(unlocked))
                record_life_event(
                    db, None, "crime", f"😎 {attacker.nickname} устроил перестрелку и скрылся во дворах."
                )
        else:
            events.append(f"🧪 Вы подсыпали яд для {target.nickname}: -{dmg} ❤️!")
            target_dm = f"🧪 Вам подсыпали яд (-{dmg} ❤️, осталось {target.health} ❤️)! Следы ведут к {attacker.nickname}."
            record_life_event(
                db,
                target.telegram_id,
                "crime",
                f"🧪 Вам подсыпали яд (-{dmg} ❤️)! Следы ведут к {attacker.nickname}.",
            )

        if target.health <= 0:
            record_life_event(
                db, None, "crime", f"💀 Житель {target.nickname} потерял сознание и нуждается в спасении!"
            )

    await db.commit()
    await db.refresh(attacker)
    if target_dm:
        broker.publish_user(
            target.telegram_id,
            "social_update",
            {"kind": "attack", "toast": target_dm},
        )
        await notify_player_if_enabled(target, target_dm)
    return attacker, events


async def get_referrals_info(db: AsyncSession, player: User) -> dict[str, Any]:
    rows = (
        await db.execute(
            select(User)
            .where(User.inviter_id == player.telegram_id)
            .order_by(desc(User.created_at))
        )
    ).scalars().all()
    return {
        "telegram_id": player.telegram_id,
        "start_param": f"ref_{player.telegram_id}",
        "invited_count": len(rows),
        "invited": [
            {
                "telegram_id": r.telegram_id,
                "nickname": r.nickname,
                "race": r.race,
                "level": r.level,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    }


async def search_players(
    db: AsyncSession, viewer: User, query_text: str, limit: int = 15
) -> list[dict[str, Any]]:
    clean = query_text.strip()
    if not clean:
        return []
    stmt = select(User).where(User.is_banned.is_(False))
    if clean.isdigit():
        stmt = stmt.where(User.telegram_id == int(clean))
    else:
        stmt = stmt.where(User.nickname.ilike(f"%{clean}%"))
    rows = (await db.execute(stmt.order_by(desc(User.level), desc(User.balance)).limit(limit))).scalars().all()
    out: list[dict[str, Any]] = []
    for u in rows:
        mask_emoji = (
            ITEMS[u.mask_item_key].emoji
            if u.mask_item_key and u.mask_item_key in ITEMS
            else None
        )
        out.append(
            {
                "telegram_id": u.telegram_id,
                "nickname": u.nickname,
                "race": u.race,
                "display_emoji": mask_emoji or u.race,
                "photo_file_id": u.photo_file_id,
                "level": u.level,
                "same_place": u.current_place == viewer.current_place if u.profile_type == "public" else False,
            }
        )
    return out
