from datetime import datetime, timedelta, timezone
import random
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import Clan, ClanBuildingState, User, UserCooldown
from ..game_data import CLAN_BUILDINGS, ITEMS
from .life_service import record_life_event
from .notify_service import notify_user_dm
from .user_service import add_inventory_item, compute_level, get_inventory_map, unequip_mask_if_empty

MINIMUM_PUBLIC_CLAN_LEVEL = 5
CLAN_ADDON_COSTS = {"addon_location": 1200, "addon_gameclub": 700}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


async def list_clans(
    db: AsyncSession, place: str | None = None, address: int | None = None
) -> list[dict[str, Any]]:
    stmt = select(Clan).where(Clan.clan_type == "public")
    if place:
        stmt = stmt.where(Clan.hq_place == place)
    if address is not None:
        stmt = stmt.where(Clan.address == address)
    stmt = stmt.order_by(desc(Clan.balance)).limit(40)
    clans = (await db.execute(stmt)).scalars().all()

    out: list[dict[str, Any]] = []
    for c in clans:
        mcount = (
            await db.execute(select(func.count()).select_from(User).where(User.clan_id == c.telegram_chat_id))
        ).scalar_one()
        out.append(
            {
                "clan_id": c.telegram_chat_id,
                "name": c.name,
                "clan_type": c.clan_type,
                "balance": c.balance,
                "owner_id": c.owner_id,
                "hq_place": c.hq_place,
                "address": c.address,
                "description": c.description,
                "member_count": mcount,
                "addon_location": c.addon_location,
                "addon_gameclub": c.addon_gameclub,
            }
        )
    return out


async def get_clan_detail(
    db: AsyncSession, player: User, clan_id: int | None = None
) -> dict[str, Any] | None:
    target_id = clan_id if clan_id is not None else player.clan_id
    if target_id is None:
        return None
    clan = await db.get(Clan, target_id)
    if clan is None:
        return None

    members = (
        await db.execute(
            select(User).where(User.clan_id == clan.telegram_chat_id).order_by(desc(User.balance))
        )
    ).scalars().all()
    brows = (
        await db.execute(
            select(ClanBuildingState).where(ClanBuildingState.clan_id == clan.telegram_chat_id)
        )
    ).scalars().all()
    built_map = {b.building_key: b.level for b in brows}

    buildings_out = []
    for key, bdef in CLAN_BUILDINGS.items():
        lvl = built_map.get(key)
        buildings_out.append(
            {
                "key": key,
                "name": bdef.ru_name,
                "description": bdef.description,
                "cost": bdef.price,
                "built": lvl is not None,
                "level": lvl or 0,
            }
        )

    return {
        "clan_id": clan.telegram_chat_id,
        "name": clan.name,
        "clan_type": clan.clan_type,
        "balance": clan.balance,
        "owner_id": clan.owner_id,
        "is_owner": clan.owner_id == player.telegram_id,
        "is_member": player.clan_id == clan.telegram_chat_id,
        "hq_place": clan.hq_place,
        "address": clan.address,
        "description": clan.description,
        "cows": clan.cows,
        "addon_location": clan.addon_location,
        "addon_gameclub": clan.addon_gameclub,
        "buildings": buildings_out,
        "members": [
            {
                "telegram_id": m.telegram_id,
                "nickname": m.nickname,
                "race": m.race,
                "level": m.level,
                "balance": m.balance if m.profile_type == "public" else None,
            }
            for m in members[:30]
        ],
    }


async def create_clan(
    db: AsyncSession, player: User, name: str, description: str = "", is_public: bool = True
) -> tuple[User, dict[str, Any], list[str]]:
    if player.clan_id is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Вы уже состоите в клане")
    clean_name = name.strip()[:120]
    if len(clean_name) < 2:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Название клана слишком короткое")
    if is_public and player.level < MINIMUM_PUBLIC_CLAN_LEVEL:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Публичный клан доступен с {MINIMUM_PUBLIC_CLAN_LEVEL} уровня (сейчас {player.level})",
        )

    min_id = (await db.execute(select(func.min(Clan.telegram_chat_id)))).scalar_one_or_none()
    new_chat_id = min(-1, (min_id or 0) - 1)
    max_addr = (
        await db.execute(select(func.max(Clan.address)).where(Clan.hq_place == player.current_place))
    ).scalar_one_or_none() or 0

    clan = Clan(
        telegram_chat_id=new_chat_id,
        name=clean_name,
        clan_type="public" if is_public else "private",
        balance=0,
        owner_id=player.telegram_id,
        hq_place=player.current_place,
        address=max_addr + 1,
        description=description.strip()[:480] or None,
    )
    db.add(clan)
    await db.flush()
    player.clan_id = clan.telegram_chat_id

    msg = f"🏰 Основан клан «{clan.name}» (штаб: {clan.hq_place}, д. {clan.address})!"
    record_life_event(db, None, "city", f"🏰 {player.nickname} основал клан «{clan.name}» на остановке {clan.hq_place}!")
    await db.commit()
    await db.refresh(player)
    detail = await get_clan_detail(db, player, clan.telegram_chat_id)
    assert detail is not None
    return player, detail, [msg]


async def join_clan(
    db: AsyncSession, player: User, clan_id: int
) -> tuple[User, dict[str, Any], list[str]]:
    if player.clan_id is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Сначала выйдите из текущего клана")
    clan = await db.get(Clan, clan_id)
    if clan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Клан не найден")
    if clan.clan_type != "public":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Клан закрытый")

    player.clan_id = clan.telegram_chat_id
    msg = f"🤝 Вы вступили в клан «{clan.name}»!"
    record_life_event(db, player.telegram_id, "social", msg)
    await db.commit()
    await db.refresh(player)
    detail = await get_clan_detail(db, player, clan.telegram_chat_id)
    assert detail is not None
    return player, detail, [msg]


async def leave_clan(db: AsyncSession, player: User) -> tuple[User, list[str]]:
    if player.clan_id is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Вы не состоите в клане")
    clan = await db.get(Clan, player.clan_id)
    cname = clan.name if clan else "Клан"
    if clan and clan.owner_id == player.telegram_id:
        other = (
            await db.execute(
                select(User)
                .where(User.clan_id == clan.telegram_chat_id, User.telegram_id != player.telegram_id)
                .limit(1)
            )
        ).scalar_one_or_none()
        if other:
            clan.owner_id = other.telegram_id
        else:
            await db.delete(clan)
    player.clan_id = None
    msg = f"🚪 Вы покинули клан «{cname}»."
    record_life_event(db, player.telegram_id, "social", msg)
    await db.commit()
    await db.refresh(player)
    return player, [msg]


async def donate_to_clan(
    db: AsyncSession, player: User, amount: int
) -> tuple[User, dict[str, Any], list[str]]:
    if player.clan_id is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Вы не состоите в клане")
    if amount < 1 or player.balance < amount:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Недостаточно средств")
    clan = await db.get(Clan, player.clan_id)
    if clan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Клан не найден")

    player.balance -= amount
    clan.balance += amount
    msg = f"🏛 Вы внесли ${amount} в казну клана «{clan.name}»."
    record_life_event(db, player.telegram_id, "social", msg)
    await db.commit()
    await db.refresh(player)
    detail = await get_clan_detail(db, player, clan.telegram_chat_id)
    assert detail is not None
    return player, detail, [msg]


async def _require_clan_owner(db: AsyncSession, player: User) -> Clan:
    if player.clan_id is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Вы не состоите в клане")
    clan = await db.get(Clan, player.clan_id)
    if clan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Клан не найден")
    if clan.owner_id != player.telegram_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Доступно только главе клана")
    return clan


async def relocate_clan_hq(
    db: AsyncSession, player: User
) -> tuple[User, dict[str, Any], list[str]]:
    clan = await _require_clan_owner(db, player)
    max_addr = (
        await db.execute(select(func.max(Clan.address)).where(Clan.hq_place == player.current_place))
    ).scalar_one_or_none() or 0
    clan.hq_place = player.current_place
    clan.address = max_addr + 1
    msg = f"📍 Штаб-квартира перенесена: {clan.hq_place}, д. {clan.address}"
    await db.commit()
    detail = await get_clan_detail(db, player, clan.telegram_chat_id)
    assert detail is not None
    return player, detail, [msg]


async def buy_clan_addon(
    db: AsyncSession, player: User, addon_key: str
) -> tuple[User, dict[str, Any], list[str]]:
    if addon_key not in CLAN_ADDON_COSTS:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Улучшение не найдено")
    clan = await _require_clan_owner(db, player)
    if getattr(clan, addon_key):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Это улучшение уже куплено")
    cost = CLAN_ADDON_COSTS[addon_key]
    if clan.balance < cost:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"В казне клана не хватает ${cost}")
    clan.balance -= cost
    setattr(clan, addon_key, True)
    msg = (
        "🏙 Штаб клана теперь отображается на карте района!"
        if addon_key == "addon_location"
        else "🎰 В клане подключён мини-игровой клуб!"
    )
    await db.commit()
    detail = await get_clan_detail(db, player, clan.telegram_chat_id)
    assert detail is not None
    return player, detail, [msg]


async def build_clan_building(
    db: AsyncSession, player: User, building_key: str
) -> tuple[User, dict[str, Any], list[str]]:
    bdef = CLAN_BUILDINGS.get(building_key)
    if bdef is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Постройка не найдена")
    clan = await _require_clan_owner(db, player)
    existing = (
        await db.execute(
            select(ClanBuildingState).where(
                ClanBuildingState.clan_id == clan.telegram_chat_id,
                ClanBuildingState.building_key == building_key,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Постройка уже возведена")
    if clan.balance < bdef.price:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"В казне клана нужно ${bdef.price}",
        )
    clan.balance -= bdef.price
    db.add(ClanBuildingState(clan_id=clan.telegram_chat_id, building_key=building_key, level=1))
    msg = f"🏗 Построено в клане: {bdef.ru_name}!"
    record_life_event(db, player.telegram_id, "social", msg)
    await db.commit()
    detail = await get_clan_detail(db, player, clan.telegram_chat_id)
    assert detail is not None
    return player, detail, [msg]


async def buy_clan_building_item(
    db: AsyncSession, player: User, item_key: str
) -> tuple[User, list[str]]:
    if player.clan_id is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Вы не в клане")
    clan = await db.get(Clan, player.clan_id)
    if clan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Клан не найден")

    catalog = {
        "juice": ("canteen", 20),
        "fondue": ("canteen", 20),
        "pill": ("pharmacy", 400),
    }
    if item_key not in catalog:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Товар не продаётся в клане")
    req_building, cost = catalog[item_key]
    built = (
        await db.execute(
            select(ClanBuildingState).where(
                ClanBuildingState.clan_id == clan.telegram_chat_id,
                ClanBuildingState.building_key == req_building,
            )
        )
    ).scalar_one_or_none()
    if built is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"В клане ещё не построена «{CLAN_BUILDINGS[req_building].ru_name}»",
        )
    if player.balance < cost:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Нужно ${cost}")

    player.balance -= cost
    clan.balance += max(1, cost // random.randint(2, 5))
    await add_inventory_item(db, player.telegram_id, item_key, 1)
    idef = ITEMS[item_key]
    msg = f"🍲 Куплено по клановой скидке: {idef.emoji} {idef.ru_name} за ${cost}"
    await db.commit()
    await db.refresh(player)
    return player, [msg]


async def clan_farm_action(
    db: AsyncSession, player: User, action: str
) -> tuple[User, dict[str, Any], list[str]]:
    if player.clan_id is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Вы не в клане")
    clan = await db.get(Clan, player.clan_id)
    if clan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Клан не найден")

    built = (
        await db.execute(
            select(ClanBuildingState).where(
                ClanBuildingState.clan_id == clan.telegram_chat_id,
                ClanBuildingState.building_key == "farm",
            )
        )
    ).scalar_one_or_none()
    if built is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Постройте клановую ферму")

    if action == "donate_cow":
        inv = await get_inventory_map(db, player.telegram_id)
        if inv.get("cow", 0) < 1:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="У вас нет коровы 🐄")
        await add_inventory_item(db, player.telegram_id, "cow", -1)
        await unequip_mask_if_empty(db, player, "cow")
        clan.cows += 1
        msg = f"🐄 Вы подарили корову в общее стадо клана (всего коров: {clan.cows})!"
    elif action == "milk":
        if clan.cows < 1:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="В клане пока нет коров")
        now = _utc_now()
        cd = (
            await db.execute(
                select(UserCooldown).where(
                    UserCooldown.user_id == player.telegram_id,
                    UserCooldown.action_key == "clan_milk",
                )
            )
        ).scalar_one_or_none()
        if cd and _ensure_aware(cd.ready_at) > now:
            rem = int((_ensure_aware(cd.ready_at) - now).total_seconds())
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Подоить клановую корову снова можно через {rem // 3600} ч. {(rem % 3600) // 60} мин.",
            )
        ready = now + timedelta(hours=12)
        if cd is None:
            db.add(UserCooldown(user_id=player.telegram_id, action_key="clan_milk", ready_at=ready))
        else:
            cd.ready_at = ready
        await add_inventory_item(db, player.telegram_id, "milk", 1)
        msg = "🥛 Вы подоили общую корову клана и получили стакан молока!"
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Неизвестное действие фермы")

    await db.commit()
    await db.refresh(player)
    detail = await get_clan_detail(db, player, clan.telegram_chat_id)
    assert detail is not None
    return player, detail, [msg]


async def distribute_clan_lootboxes(
    db: AsyncSession, player: User
) -> tuple[User, dict[str, Any], list[str]]:
    clan = await _require_clan_owner(db, player)
    mail = (
        await db.execute(
            select(ClanBuildingState).where(
                ClanBuildingState.clan_id == clan.telegram_chat_id,
                ClanBuildingState.building_key == "mail",
            )
        )
    ).scalar_one_or_none()
    if mail is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Постройте почтовое отделение")

    now = _utc_now()
    if clan.last_lootbox_at is not None:
        ready = _ensure_aware(clan.last_lootbox_at) + timedelta(hours=24)
        if ready > now:
            rem = int((ready - now).total_seconds())
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Раздача почты клана будет доступна через {rem // 3600} ч. {(rem % 3600) // 60} мин.",
            )

    members = (
        await db.execute(select(User).where(User.clan_id == clan.telegram_chat_id))
    ).scalars().all()
    for m in members:
        await add_inventory_item(db, m.telegram_id, "lootbox", mail.level)
    clan.last_lootbox_at = now
    msg = f"📦 Клан «{clan.name}» разослал по {mail.level} лутбокс(а) каждому участнику ({len(members)} чел.)!"
    record_life_event(db, player.telegram_id, "social", msg)
    await db.commit()
    detail = await get_clan_detail(db, player, clan.telegram_chat_id)
    assert detail is not None
    return player, detail, [msg]


async def rob_clan_treasury(
    db: AsyncSession, thief: User, target_clan_id: int
) -> tuple[User, list[str]]:
    """High-risk clan treasury hack (original 🖥 sticker spirit)."""
    if thief.clan_id == target_clan_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Нельзя грабить собственный клан!")
    clan = await db.get(Clan, target_clan_id)
    if clan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Клан не найден")
    if clan.balance <= 30:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="В казне этого клана пусто!")
    if clan.balance > 100_000:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Слишком сильная охрана у казны (> $100k)")

    now = _utc_now()
    cd = (
        await db.execute(
            select(UserCooldown).where(
                UserCooldown.user_id == thief.telegram_id,
                UserCooldown.action_key == "rob_clan",
            )
        )
    ).scalar_one_or_none()
    if cd and _ensure_aware(cd.ready_at) > now:
        rem = int((_ensure_aware(cd.ready_at) - now).total_seconds())
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Отдохните после прошлой попытки взлома: ещё {rem} сек.",
        )

    ready = now + timedelta(minutes=10)
    if cd is None:
        db.add(UserCooldown(user_id=thief.telegram_id, action_key="rob_clan", ready_at=ready))
    else:
        cd.ready_at = ready

    if random.random() < 0.20:
        steal = min(clan.balance, random.randint(25, 85))
        clan.balance -= steal
        thief.balance += steal
        msg = f"🖥 Взлом удался! Вы вынесли ${steal} из казны клана «{clan.name}»."
        record_life_event(db, None, "crime", f"🖥 Хакер {thief.nickname} обчистил казну клана «{clan.name}» (-${steal})!")
        if clan.owner_id:
            await notify_user_dm(
                clan.owner_id,
                f"🚨 Казну вашего клана «{clan.name}» взломал {thief.nickname} (-${steal})!",
            )
    else:
        thief.prison_until = now + timedelta(minutes=5)
        msg = f"🚓 Взлом казны клана «{clan.name}» провалился! Вас посадили на 5 минут."
        record_life_event(db, thief.telegram_id, "crime", msg)

    await db.commit()
    await db.refresh(thief)
    return thief, [msg]


async def run_clan_patrol(
    db: AsyncSession, player: User
) -> tuple[User, dict[str, Any], list[str]]:
    """Run a 2-hour co-op district patrol scaling with clan buildings & cows."""
    if player.clan_id is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Вы не состоите в клане")
    clan = await db.get(Clan, player.clan_id)
    if clan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Клан не найден")

    now = _utc_now()
    cd = (
        await db.execute(
            select(UserCooldown).where(
                UserCooldown.user_id == player.telegram_id,
                UserCooldown.action_key == "clan_patrol",
            )
        )
    ).scalar_one_or_none()
    if cd and _ensure_aware(cd.ready_at) > now:
        rem = int((_ensure_aware(cd.ready_at) - now).total_seconds())
        mins, secs = divmod(rem, 60)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Следующий клановый патруль доступен через {mins} мин. {secs} сек.",
        )

    next_ready = now + timedelta(hours=2)
    if cd is None:
        db.add(UserCooldown(user_id=player.telegram_id, action_key="clan_patrol", ready_at=next_ready))
    else:
        cd.ready_at = next_ready

    b_count = len(
        (
            await db.execute(
                select(ClanBuildingState).where(ClanBuildingState.clan_id == clan.telegram_chat_id)
            )
        ).scalars().all()
    )
    clan_gain = random.randint(45, 95) + b_count * 15 + min(50, clan.cows * 5)
    player_gain = 30 + b_count * 5
    clan.balance += clan_gain
    player.balance += player_gain
    player.xp += 2
    player.level = compute_level(player.xp)

    bonus_note = ""
    if (clan.addon_location or b_count >= 2) and random.random() < 0.30:
        await add_inventory_item(db, player.telegram_id, "lootbox", 1)
        bonus_note = " + 📦 Лутбокс!"

    msg = (
        f"🛡 Клановый патруль успешен! Казна «{clan.name}» +${clan_gain}, "
        f"вам начислено +${player_gain} и +2 XP{bonus_note}"
    )
    record_life_event(db, player.telegram_id, "social", msg)
    await db.commit()
    await db.refresh(player)
    detail = await get_clan_detail(db, player, clan.telegram_chat_id)
    assert detail is not None
    return player, detail, [msg]
