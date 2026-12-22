from datetime import datetime, timedelta, timezone
import random
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from ..db.models import Clan, ClanBattleHistory, ClanBuildingState, ClanWeeklyProgress, User, UserCooldown
from ..game_data import CLAN_BUILDINGS, ITEMS
from .life_service import record_life_event
from .notify_service import notify_user_dm, tglog
from .pass_service import advance_weekly_pass, current_week_key, week_seconds_left
from .realtime_service import broker
from .user_service import (
    add_inventory_item,
    award_xp,
    ensure_world_initialized,
    format_achievement_events,
    get_inventory_map,
    increment_achievement_progress,
    unequip_mask_if_empty,
    unlock_achievement,
)

MINIMUM_PUBLIC_CLAN_LEVEL = 5
CLAN_ADDON_COSTS = {"addon_location": 1200, "addon_gameclub": 700}
CLAN_WITHDRAW_COOLDOWN = timedelta(hours=2)
CLAN_CALL_COOLDOWN = timedelta(minutes=15)
GAMECLUB_TIMEOUT_CHOICES = (5, 10, 15, 20, 30, 45, 60, 90, 300)

CLAN_WEEKLY_GOALS: list[dict[str, Any]] = [
    {
        "key": "patrols",
        "title": "Контроль улиц",
        "desc": "Совершите 5 совместных патрулей района",
        "target": 5,
        "member_cash": 180,
        "member_xp": 6,
        "clan_cash": 250,
    },
    {
        "key": "tower_wins",
        "title": "Штурм Башни",
        "desc": "Зачистите суммарно 8 этажей Башни арены",
        "target": 8,
        "member_cash": 260,
        "member_xp": 8,
        "clan_cash": 400,
    },
    {
        "key": "city_work",
        "title": "Движ Живополиса",
        "desc": "Выполните 12 смен, рыбалок, доставок или квизов",
        "target": 12,
        "member_cash": 220,
        "member_xp": 8,
        "clan_cash": 350,
    },
]
_CLAN_GOAL_MAP = {g["key"]: g for g in CLAN_WEEKLY_GOALS}


async def _ensure_clan_week(
    db: AsyncSession, clan_id: int, week_key: str | None = None
) -> ClanWeeklyProgress:
    wk = week_key or current_week_key()
    row = (
        await db.execute(
            select(ClanWeeklyProgress).where(
                ClanWeeklyProgress.clan_id == clan_id,
                ClanWeeklyProgress.week_key == wk,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        row = ClanWeeklyProgress(
            clan_id=clan_id,
            week_key=wk,
            points=0,
            patrols=0,
            tower_wins=0,
            city_work=0,
            treasury_donate=0,
            claimed_by_json={},
        )
        db.add(row)
        await db.flush()
    return row


async def advance_clan_weekly_goal(
    db: AsyncSession, clan_id: int | None, metric: str, delta: int = 1, points: int = 0
) -> None:
    """Increment clan weekly progress inside caller's transaction."""
    if not clan_id or delta <= 0:
        return
    row = await _ensure_clan_week(db, clan_id)
    if metric == "patrols":
        row.patrols += delta
    elif metric == "tower_wins":
        row.tower_wins += delta
    elif metric == "city_work":
        row.city_work += delta
    elif metric == "treasury_donate":
        row.treasury_donate += delta
    if points > 0:
        row.points += points


async def get_clan_weekly_status(
    db: AsyncSession, clan_id: int, viewer_id: int
) -> dict[str, Any]:
    wk = current_week_key()
    row = await _ensure_clan_week(db, clan_id, wk)
    claimed_map = dict(row.claimed_by_json or {})
    goals = []
    for g in CLAN_WEEKLY_GOALS:
        prog = int(getattr(row, g["key"], 0))
        claimed_ids = [int(x) for x in claimed_map.get(g["key"], [])]
        goals.append(
            {
                **g,
                "progress": min(g["target"], prog),
                "completed": prog >= g["target"],
                "claimed_by_me": viewer_id in claimed_ids,
                "claimed_count": len(claimed_ids),
            }
        )
    return {
        "week_key": wk,
        "seconds_left": week_seconds_left(),
        "points": row.points,
        "goals": goals,
    }


async def claim_clan_weekly_goal(
    db: AsyncSession, player: User, goal_key: str
) -> tuple[User, dict[str, Any], list[str]]:
    gdef = _CLAN_GOAL_MAP.get(goal_key)
    if gdef is None:
        raise HTTPException(status_code=404, detail="Клановая цель не найдена")
    if player.clan_id is None:
        raise HTTPException(status_code=400, detail="Вы не состоите в клане")
    clan = await db.get(Clan, player.clan_id)
    if clan is None:
        raise HTTPException(status_code=404, detail="Клан не найден")

    row = await _ensure_clan_week(db, clan.telegram_chat_id)
    prog = int(getattr(row, goal_key, 0))
    if prog < gdef["target"]:
        raise HTTPException(
            status_code=400,
            detail=f"Цель ещё не закрыта кланом ({prog}/{gdef['target']})",
        )
    claimed_map = dict(row.claimed_by_json or {})
    claimed_ids = [int(x) for x in claimed_map.get(goal_key, [])]
    if player.telegram_id in claimed_ids:
        raise HTTPException(status_code=400, detail="Вы уже забрали награду за эту цель")

    is_first_claimer = len(claimed_ids) == 0
    claimed_ids.append(player.telegram_id)
    claimed_map[goal_key] = claimed_ids
    row.claimed_by_json = claimed_map
    flag_modified(row, "claimed_by_json")

    player.balance += int(gdef["member_cash"])
    await award_xp(db, player, int(gdef["member_xp"]))
    clan_note = ""
    if is_first_claimer:
        clan.balance += int(gdef["clan_cash"])
        row.points += 40
        clan_note = f" +${gdef['clan_cash']} в казну и +40 очков клана!"

    msg = f"🏅 Недельная цель клана «{gdef['title']}»: +${gdef['member_cash']}, +{gdef['member_xp']} XP{clan_note}"
    record_life_event(db, player.telegram_id, "social", msg)
    await db.commit()
    await db.refresh(player)
    broker.publish_global("clan_update", {"clan_id": clan.telegram_chat_id})
    detail = await get_clan_detail(db, player, clan.telegram_chat_id)
    assert detail is not None
    return player, detail, [msg]


async def get_clan_battle_leaderboard(
    db: AsyncSession, limit: int = 15
) -> dict[str, Any]:
    wk = current_week_key()
    rows = (
        await db.execute(
            select(ClanWeeklyProgress, Clan)
            .join(Clan, Clan.telegram_chat_id == ClanWeeklyProgress.clan_id)
            .where(ClanWeeklyProgress.week_key == wk, Clan.clan_type == "public")
            .order_by(desc(ClanWeeklyProgress.points), desc(Clan.balance))
            .limit(limit)
        )
    ).all()
    entries = []
    for idx, (prog, clan) in enumerate(rows, start=1):
        mcount = (
            await db.execute(
                select(func.count()).select_from(User).where(User.clan_id == clan.telegram_chat_id)
            )
        ).scalar_one()
        entries.append(
            {
                "place": idx,
                "clan_id": clan.telegram_chat_id,
                "name": clan.name,
                "hq_place": clan.hq_place,
                "member_count": mcount,
                "points": prog.points,
                "patrols": prog.patrols,
                "tower_wins": prog.tower_wins,
                "city_work": prog.city_work,
            }
        )
    history_rows = (
        await db.execute(
            select(ClanBattleHistory).order_by(desc(ClanBattleHistory.id)).limit(8)
        )
    ).scalars().all()
    return {
        "week_key": wk,
        "seconds_left": week_seconds_left(),
        "prizes_note": "Топ-3 недели: +$1500 / +$900 / +$500 в казну клана и запись в архив!",
        "standings": entries,
        "history": [
            {
                "week_key": h.week_key,
                "finished_at": _ensure_aware(h.finished_at).isoformat() if h.finished_at else "",
                "winners": list(h.winners_json or []),
            }
            for h in history_rows
        ],
    }


async def finish_clan_weekly_battle(db: AsyncSession) -> dict[str, Any]:
    """Award Top 3 clans of the current week, archive winners, and reset weekly points."""
    wk = current_week_key()
    top3 = (
        await db.execute(
            select(ClanWeeklyProgress, Clan)
            .join(Clan, Clan.telegram_chat_id == ClanWeeklyProgress.clan_id)
            .where(ClanWeeklyProgress.week_key == wk, ClanWeeklyProgress.points > 0)
            .order_by(desc(ClanWeeklyProgress.points), desc(Clan.balance))
            .limit(3)
        )
    ).all()
    prizes = [(1500, "🥇"), (900, "🥈"), (500, "🥉")]
    winners_archive: list[dict[str, Any]] = []
    summary: list[str] = []
    for idx, (prog, clan) in enumerate(top3):
        cash, medal = prizes[idx]
        clan.balance += cash
        winners_archive.append(
            {
                "place": idx + 1,
                "clan_id": clan.telegram_chat_id,
                "name": clan.name,
                "hq_place": clan.hq_place,
                "points": prog.points,
                "reward_cash": cash,
            }
        )
        summary.append(f"{medal} {clan.name} ({prog.points} очк., +${cash})")

    existing = (
        await db.execute(
            select(ClanBattleHistory).where(ClanBattleHistory.week_key == wk)
        )
    ).scalar_one_or_none()
    if existing is None:
        db.add(ClanBattleHistory(week_key=wk, winners_json=winners_archive))
    else:
        existing.winners_json = winners_archive
        flag_modified(existing, "winners_json")

    week_rows = (
        await db.execute(
            select(ClanWeeklyProgress).where(ClanWeeklyProgress.week_key == wk)
        )
    ).scalars().all()
    for r in week_rows:
        r.points = 0
        r.patrols = 0
        r.tower_wins = 0
        r.city_work = 0
        r.treasury_donate = 0
        r.claimed_by_json = {}

    chronicle = (
        f"🏴 Итоги Битвы районов ({wk}): {', '.join(summary)}!"
        if summary
        else f"🏴 Неделя Битвы районов ({wk}) перезапущена — очки кланов сброшены!"
    )
    record_life_event(db, None, "city", chronicle)
    await db.commit()
    broker.publish_global("chronicle_update", {"kind": "clan_battle", "toast": chronicle})
    return {"week_key": wk, "winners": summary}

CLAN_FILTER_LABELS: dict[str, str] = {
    "sticker": "🧩 Стикеры",
    "dice": "🎲 Кубики и автоматы",
    "photo": "🖼 Фотографии и медиа",
    "voice": "🎙 Голосовые сообщения",
    "video": "🎬 Видео",
    "video_note": "⭕ Видеокружки",
    "audio": "🎵 Аудиозаписи",
    "document": "📎 Документы и GIF",
    "location": "📍 Геопозиции",
    "contact": "👤 Контакты",
    "join": "🆕 Вход участников",
    "leave": "🚪 Выход участников",
    "links": "🔗 Ссылки и приглашения",
    "bot_links": "🤖 Боты и Telegram-ссылки",
    "forwards": "↪️ Пересланные сообщения",
    "commands": "⌨️ Слэш-команды",
}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


async def list_clans(
    db: AsyncSession,
    place: str | None = None,
    address: int | None = None,
    *,
    district_only: bool = False,
) -> list[dict[str, Any]]:
    stmt = select(Clan).where(Clan.clan_type == "public")
    if place:
        stmt = stmt.where(Clan.hq_place == place)
        if district_only:
            stmt = stmt.where(Clan.addon_location.is_(True))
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
        upgrade_cost = (
            bdef.price + lvl * bdef.upgrade_markup
            if lvl is not None and bdef.max_level > 0 and bdef.upgrade_markup > 0 and lvl < bdef.max_level
            else None
        )
        invested = (
            bdef.price
            + sum(bdef.price + x * bdef.upgrade_markup for x in range(1, lvl))
            if lvl
            else 0
        )
        buildings_out.append(
            {
                "key": key,
                "name": bdef.ru_name,
                "description": bdef.description,
                "cost": bdef.price,
                "built": lvl is not None,
                "level": lvl or 0,
                "max_level": bdef.max_level,
                "admins_only": bdef.admins_only,
                "upgrade_cost": upgrade_cost,
                "sell_refund": invested // 2,
            }
        )

    now = _utc_now()
    withdraw_ready_in = 0
    if clan.last_withdrawal_at is not None:
        w_ready = _ensure_aware(clan.last_withdrawal_at) + CLAN_WITHDRAW_COOLDOWN
        if w_ready > now:
            withdraw_ready_in = int((w_ready - now).total_seconds())

    lootbox_ready_in = 0
    if clan.last_lootbox_at is not None:
        l_ready = _ensure_aware(clan.last_lootbox_at) + timedelta(hours=24)
        if l_ready > now:
            lootbox_ready_in = int((l_ready - now).total_seconds())

    raw_filters = clan.filters_json or {}
    weekly = await get_clan_weekly_status(db, clan.telegram_chat_id, player.telegram_id)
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
        "invite_link": clan.invite_link,
        "photo_file_id": clan.photo_file_id,
        "cows": clan.cows,
        "addon_location": clan.addon_location,
        "addon_gameclub": clan.addon_gameclub,
        "game_timeout": clan.game_timeout,
        "withdraw_ready_in": withdraw_ready_in,
        "lootbox_ready_in": lootbox_ready_in,
        "weekly": weekly,
        "filters": {k: bool(raw_filters.get(k, False)) for k in CLAN_FILTER_LABELS},
        "filter_labels": CLAN_FILTER_LABELS,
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
    await advance_clan_weekly_goal(
        db, clan.telegram_chat_id, "treasury_donate", amount, points=min(20, amount // 25)
    )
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
        await db.execute(select(User).where(User.clan_id == clan.telegram_chat_id).limit(10))
    ).scalars().all()
    boxes_per_member = 1 if mail.level < 5 else 2
    for m in members:
        await add_inventory_item(db, m.telegram_id, "lootbox", boxes_per_member)
        if m.telegram_id != player.telegram_id:
            await notify_user_dm(
                m.telegram_id,
                f"📦 Почта клана «{clan.name}»: вам начислено {boxes_per_member} лутбокс(а)!",
            )
    clan.last_lootbox_at = now
    msg = f"📦 Клан «{clan.name}» разослал по {boxes_per_member} лутбокс(а) ({len(members)} чел., макс. 10)!"
    record_life_event(db, player.telegram_id, "social", msg)
    await tglog(msg, tag="#clan_mail")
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
    player_gain = 65 + b_count * 10
    clan.balance += clan_gain
    player.balance += player_gain
    await award_xp(db, player, 2)

    bonus_note = ""
    if (clan.addon_location or b_count >= 2) and random.random() < 0.30:
        await add_inventory_item(db, player.telegram_id, "lootbox", 1)
        bonus_note = " + 📦 Лутбокс!"

    msg = (
        f"🛡 Клановый патруль успешен! Казна «{clan.name}» +${clan_gain}, "
        f"вам начислено +${player_gain} и +2 XP{bonus_note}"
    )
    await advance_clan_weekly_goal(db, clan.telegram_chat_id, "patrols", 1, points=15)
    await advance_weekly_pass(db, player.telegram_id, "social", 1)
    record_life_event(db, player.telegram_id, "social", msg)
    await db.commit()
    await db.refresh(player)
    broker.publish_global("clan_update", {"clan_id": clan.telegram_chat_id})
    detail = await get_clan_detail(db, player, clan.telegram_chat_id)
    assert detail is not None
    return player, detail, [msg]


async def upgrade_clan_building(
    db: AsyncSession, player: User, building_key: str
) -> tuple[User, dict[str, Any], list[str]]:
    bdef = CLAN_BUILDINGS.get(building_key)
    if bdef is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Постройка не найдена")
    clan = await _require_clan_owner(db, player)
    built = (
        await db.execute(
            select(ClanBuildingState).where(
                ClanBuildingState.clan_id == clan.telegram_chat_id,
                ClanBuildingState.building_key == building_key,
            )
        )
    ).scalar_one_or_none()
    if built is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Сначала возведите постройку")
    if bdef.max_level <= 0 or bdef.upgrade_markup <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Эту постройку нельзя улучшать")
    if built.level >= bdef.max_level:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Постройка уже максимального {bdef.max_level} уровня",
        )

    cost = bdef.price + built.level * bdef.upgrade_markup
    if clan.balance < cost:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"В казне клана нужно ${cost} (сейчас ${clan.balance})",
        )
    clan.balance -= cost
    built.level += 1
    msg = f"⬆️ {bdef.ru_name} улучшено до уровня {built.level} (за ${cost})!"
    record_life_event(db, player.telegram_id, "social", msg)
    await db.commit()
    detail = await get_clan_detail(db, player, clan.telegram_chat_id)
    assert detail is not None
    return player, detail, [msg]


async def sell_clan_building(
    db: AsyncSession, player: User, building_key: str
) -> tuple[User, dict[str, Any], list[str]]:
    bdef = CLAN_BUILDINGS.get(building_key)
    if bdef is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Постройка не найдена")
    clan = await _require_clan_owner(db, player)
    built = (
        await db.execute(
            select(ClanBuildingState).where(
                ClanBuildingState.clan_id == clan.telegram_chat_id,
                ClanBuildingState.building_key == building_key,
            )
        )
    ).scalar_one_or_none()
    if built is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Эта постройка не возведена")

    invested = bdef.price + sum(bdef.price + lvl * bdef.upgrade_markup for lvl in range(1, built.level))
    refund = invested // 2
    await db.delete(built)
    clan.balance += refund
    msg = f"🏚 Постройка {bdef.ru_name} продана; в казну клана вернулось ${refund}."
    record_life_event(db, player.telegram_id, "social", msg)
    await db.commit()
    detail = await get_clan_detail(db, player, clan.telegram_chat_id)
    assert detail is not None
    return player, detail, [msg]


async def sell_clan_addon(
    db: AsyncSession, player: User, addon_key: str
) -> tuple[User, dict[str, Any], list[str]]:
    if addon_key not in CLAN_ADDON_COSTS:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Улучшение не найдено")
    clan = await _require_clan_owner(db, player)
    if not getattr(clan, addon_key):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Это улучшение не куплено")
    refund = CLAN_ADDON_COSTS[addon_key] // 2
    setattr(clan, addon_key, False)
    clan.balance += refund
    label = "📍 Отображение на районе" if addon_key == "addon_location" else "🎰 Игровой клуб"
    msg = f"💸 Аддон «{label}» продан за ${refund} в казну клана."
    record_life_event(db, player.telegram_id, "social", msg)
    await db.commit()
    detail = await get_clan_detail(db, player, clan.telegram_chat_id)
    assert detail is not None
    return player, detail, [msg]


async def withdraw_clan_money(
    db: AsyncSession,
    player: User,
    amount: int,
    *,
    allow_chat_admin: bool = False,
) -> tuple[User, dict[str, Any], list[str]]:
    if allow_chat_admin and player.clan_id is not None:
        clan = await db.get(Clan, player.clan_id)
        if clan is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Клан не найден")
    else:
        clan = await _require_clan_owner(db, player)
    now = _utc_now()
    if clan.last_withdrawal_at is not None:
        ready = _ensure_aware(clan.last_withdrawal_at) + CLAN_WITHDRAW_COOLDOWN
        if ready > now:
            rem = int((ready - now).total_seconds())
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Следующий вывод из казны доступен через {rem // 3600} ч. {(rem % 3600) // 60} мин.",
            )
    if clan.balance < 2:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="В казне должно быть минимум $2")
    max_allowed = clan.balance // 2
    if amount < 1 or amount > max_allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"За раз можно снять до 50% казны (от $1 до ${max_allowed})",
        )
    clan.balance -= amount
    player.balance += amount
    clan.last_withdrawal_at = now
    msg = f"💵 Вы вывели ${amount} из казны клана «{clan.name}»."
    record_life_event(db, player.telegram_id, "social", msg)
    await tglog(f"{player.nickname} ({player.telegram_id}) вывел ${amount} из казны {clan.name}", tag="#clan_withdraw")
    await db.commit()
    await db.refresh(player)
    detail = await get_clan_detail(db, player, clan.telegram_chat_id)
    assert detail is not None
    return player, detail, [msg]


async def edit_clan_profile(
    db: AsyncSession,
    player: User,
    *,
    name: str | None = None,
    description: str | None = None,
    invite_link: str | None = None,
    clan_type: str | None = None,
    game_timeout: int | None = None,
    photo_file_id: str | None = None,
    clear_photo: bool = False,
) -> tuple[User, dict[str, Any], list[str]]:
    clan = await _require_clan_owner(db, player)
    if name is not None:
        clean_name = name.strip()[:120]
        if len(clean_name) < 2:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Название клана слишком короткое")
        clan.name = clean_name
    if description is not None:
        clan.description = description.strip()[:480] or None
    if invite_link is not None:
        clean_link = invite_link.strip()[:240]
        if clean_link and not (
            clean_link.startswith("https://t.me/")
            or clean_link.startswith("http://t.me/")
            or clean_link.startswith("t.me/")
            or clean_link.startswith("@")
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Ссылка должна начинаться с https://t.me/, t.me/ или @",
            )
        if clean_link.startswith("@"):
            clean_link = f"https://t.me/{clean_link[1:]}"
        elif clean_link.startswith("t.me/"):
            clean_link = f"https://{clean_link}"
        clan.invite_link = clean_link or None
    if clan_type is not None:
        if clan_type not in ("public", "private"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Неверный тип клана")
        if clan_type == "public" and player.level < MINIMUM_PUBLIC_CLAN_LEVEL:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Публичный клан доступен с {MINIMUM_PUBLIC_CLAN_LEVEL} уровня",
            )
        clan.clan_type = clan_type
    if game_timeout is not None:
        if game_timeout < 5 or game_timeout > 300:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Таймаут клуба: от 5 до 300 секунд")
        clan.game_timeout = game_timeout
    if clear_photo:
        clan.photo_file_id = None
    elif photo_file_id is not None:
        clean_photo = photo_file_id.strip()[:240]
        clan.photo_file_id = clean_photo or None

    msg = f"📝 Настройки клана «{clan.name}» обновлены."
    await db.commit()
    detail = await get_clan_detail(db, player, clan.telegram_chat_id)
    assert detail is not None
    return player, detail, [msg]


async def demolish_clan_hq(
    db: AsyncSession, player: User
) -> tuple[User, dict[str, Any], list[str]]:
    clan = await _require_clan_owner(db, player)
    clan.hq_place = None
    clan.address = None
    msg = f"🏚 Штаб-квартира клана «{clan.name}» снесена. Можно перенести её на новую остановку!"
    await db.commit()
    detail = await get_clan_detail(db, player, clan.telegram_chat_id)
    assert detail is not None
    return player, detail, [msg]


async def disband_clan(
    db: AsyncSession, player: User
) -> tuple[User, list[str]]:
    clan = await _require_clan_owner(db, player)
    cname = clan.name
    members = (
        await db.execute(select(User).where(User.clan_id == clan.telegram_chat_id))
    ).scalars().all()
    for m in members:
        m.clan_id = None
        if m.telegram_id != player.telegram_id:
            await notify_user_dm(m.telegram_id, f"💔 Глава распустил клан «{cname}».")
    await db.delete(clan)
    msg = f"💔 Клан «{cname}» распущен."
    record_life_event(db, player.telegram_id, "social", msg)
    await tglog(f"{player.nickname} распустил клан «{cname}»", tag="#clan_disband")
    await db.commit()
    await db.refresh(player)
    return player, [msg]


async def toggle_clan_filter(
    db: AsyncSession, player: User, filter_key: str, enabled: bool
) -> tuple[User, dict[str, Any], list[str]]:
    if filter_key not in CLAN_FILTER_LABELS:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Неизвестный фильтр")
    clan = await _require_clan_owner(db, player)
    updated_filters = dict(clan.filters_json or {})
    updated_filters[filter_key] = bool(enabled)
    clan.filters_json = updated_filters
    state_word = "включён" if enabled else "выключен"
    msg = f"🛡 Фильтр «{CLAN_FILTER_LABELS[filter_key]}» {state_word}."
    await db.commit()
    detail = await get_clan_detail(db, player, clan.telegram_chat_id)
    assert detail is not None
    return player, detail, [msg]


async def call_clan_members(
    db: AsyncSession, player: User
) -> tuple[User, dict[str, Any], list[str]]:
    clan = await _require_clan_owner(db, player)
    now = _utc_now()
    cd = (
        await db.execute(
            select(UserCooldown).where(
                UserCooldown.user_id == player.telegram_id,
                UserCooldown.action_key == "clan_call",
            )
        )
    ).scalar_one_or_none()
    if cd and _ensure_aware(cd.ready_at) > now:
        rem = int((_ensure_aware(cd.ready_at) - now).total_seconds())
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Общий сбор доступен через {rem // 60} мин. {rem % 60} сек.",
        )
    next_ready = now + CLAN_CALL_COOLDOWN
    if cd is None:
        db.add(UserCooldown(user_id=player.telegram_id, action_key="clan_call", ready_at=next_ready))
    else:
        cd.ready_at = next_ready

    members = (
        await db.execute(
            select(User).where(
                User.clan_id == clan.telegram_chat_id,
                User.telegram_id != player.telegram_id,
            )
        )
    ).scalars().all()
    link_note = f"\n🔗 Чат: {clan.invite_link}" if clan.invite_link else ""
    alert = f"📣 Общий сбор клана «{clan.name}» от {player.nickname}!{link_note}"
    for m in members:
        await notify_user_dm(m.telegram_id, alert)
    msg = f"📣 Созвано участников клана: {len(members)} чел."
    await db.commit()
    detail = await get_clan_detail(db, player, clan.telegram_chat_id)
    assert detail is not None
    return player, detail, [msg]


async def spin_clan_gameclub(
    db: AsyncSession, player: User
) -> tuple[User, dict[str, Any], dict[str, Any], list[str]]:
    if player.clan_id is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Вы не состоите в клане")
    clan = await db.get(Clan, player.clan_id)
    if clan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Клан не найден")
    if not clan.addon_gameclub:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="В клане не подключён аддон «Игровой клуб»")
    if player.balance < 10:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Нужно $10 на ставку в клубе")

    cooldown_seconds = max(5, min(300, clan.game_timeout or 10))
    now = _utc_now()
    cd = (
        await db.execute(
            select(UserCooldown).where(
                UserCooldown.user_id == player.telegram_id,
                UserCooldown.action_key == "clan_gameclub",
            )
        )
    ).scalar_one_or_none()
    if cd and _ensure_aware(cd.ready_at) > now:
        rem = int((_ensure_aware(cd.ready_at) - now).total_seconds())
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Игровой автомат перезагружается: {rem} сек.",
        )

    next_ready = now + timedelta(seconds=cooldown_seconds)
    if cd is None:
        db.add(UserCooldown(user_id=player.telegram_id, action_key="clan_gameclub", ready_at=next_ready))
    else:
        cd.ready_at = next_ready

    world = await ensure_world_initialized(db)
    player.balance -= 10
    clan.balance += 1
    world.treasury += 9

    roll = random.randint(1, 64)
    prize = 0
    jackpot = False
    if roll == 64:
        symbols = ["7️⃣", "7️⃣", "7️⃣"]
        prize = random.randint(225, 275)
        jackpot = True
    elif roll in (22, 43):
        sym = "🍇" if roll == 22 else "🍋"
        symbols = [sym, sym, sym]
        prize = random.randint(100, 125)
    elif roll == 1:
        symbols = ["BAR", "BAR", "BAR"]
        prize = random.randint(50, 75)
    else:
        pool = ["BAR", "🍇", "🍋", "7️⃣"]
        a, b = random.sample(pool, 2)
        c = random.choice([x for x in pool if x != b])
        symbols = [a, b, c]

    events: list[str] = []
    if prize > 0:
        if world.treasury < prize:
            prize = 0
            jackpot = False
            events.append("😞 В казне игрового клуба не хватило средств на выплату выигрыша!")
        else:
            world.treasury -= prize
            player.balance += prize
            await award_xp(db, player, 1)
            if jackpot:
                player.total_jackpots += 1
                events.append(f"🎊 [{' '.join(symbols)}] ДЖЕКПОТ КЛУБА! Выигрыш +${prize} (+1 XP)!")
                record_life_event(
                    db,
                    None,
                    "city",
                    f"🎰 {player.nickname} сорвал джекпот +${prize} в клубе клана «{clan.name}»!",
                )
                events.extend(format_achievement_events(await unlock_achievement(db, player, "luck_achieve")))
                events.extend(
                    format_achievement_events(await increment_achievement_progress(db, player, "jackpot_achieve", 1))
                )
            else:
                msg = f"🎰 [{' '.join(symbols)}] Выигрыш в клубе «{clan.name}»: +${prize} (+1 XP)!"
                events.append(msg)
                record_life_event(db, player.telegram_id, "social", msg)
    else:
        events.append(f"🎰 [{' '.join(symbols)}] Мимо! Ставка $10 (+$1 в казну клана, +$9 городу). КД {cooldown_seconds}с.")

    await db.commit()
    await db.refresh(player)
    detail = await get_clan_detail(db, player, clan.telegram_chat_id)
    assert detail is not None
    spin_payload = {
        "dice_value": roll,
        "symbols": symbols,
        "total_win": prize,
        "jackpot": jackpot,
        "clan_tax": 1,
        "treasury_tax": 9,
        "cooldown_seconds": cooldown_seconds,
    }
    return player, detail, spin_payload, events
