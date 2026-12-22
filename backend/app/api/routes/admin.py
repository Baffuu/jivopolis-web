from datetime import datetime, timedelta, timezone
import random
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from ...core.config import Settings, get_settings
from ...core.security import TelegramUser
from ...db import get_db
from ...db.models import (
    Clan,
    ClanBuildingState,
    CryptoRate,
    LifeEvent,
    MarketListing,
    StreetDuel,
    User,
    UserHome,
    WorldState,
)
from ...game_data import (
    AUTOSTATIONS,
    CITY_STATIONS,
    EXPRESS_TRAIN_STATIONS,
    ITEMS,
    LIMITED_ITEMS,
    LOCATIONS,
    REGTRAIN_STATIONS,
    TRAM_ROUTE,
    VILLAGE_BUS_STATIONS,
)
from ...services.beta_service import add_beta_user, list_beta_entries, remove_beta_user
from ...services.city_events_service import (
    apply_city_event_override,
    get_active_city_event,
    list_available_city_events,
)
from ...services.combat_service import finish_arena_tower_season
from ...services.notify_service import notify_player_if_enabled, tglog
from ...services.user_service import (
    add_inventory_item,
    compute_level,
    ensure_world_initialized,
    get_inventory_map,
    get_user,
    unequip_mask_if_empty,
)
from ...services.weather_service import WEATHER_LABELS, Weather, parse_weather
from ...services.world_updater import run_world_tick
from ..deps import get_current_tg_user

router = APIRouter(prefix="/admin", tags=["admin"])

_MAX_ID = 9_223_372_036_854_775_807
_VALID_PLACES: list[str] = sorted(
    set(CITY_STATIONS)
    | set(VILLAGE_BUS_STATIONS)
    | set(AUTOSTATIONS)
    | set(TRAM_ROUTE)
    | {s["place"] for s in REGTRAIN_STATIONS}
    | {s["place"] for s in EXPRESS_TRAIN_STATIONS}
    | {loc.place for loc in LOCATIONS}
)
_VALID_PLACE_SET: set[str] = set(_VALID_PLACES)


async def require_admin(
    tg_user: TelegramUser = Depends(get_current_tg_user),
    settings: Settings = Depends(get_settings),
) -> TelegramUser:
    """Strictly restrict admin endpoints to telegram IDs configured in ADMIN_IDS."""
    if tg_user.id not in settings.admin_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Доступ запрещён: ваш ID не указан в ADMIN_IDS",
        )
    return tg_user


def _serialize_admin_player(u: User, now: datetime) -> dict:
    prison_left = 0
    if u.prison_until is not None:
        until = (
            u.prison_until
            if u.prison_until.tzinfo is not None
            else u.prison_until.replace(tzinfo=timezone.utc)
        )
        if until > now:
            prison_left = int((until - now).total_seconds())
    return {
        "telegram_id": u.telegram_id,
        "nickname": u.nickname,
        "bio": u.bio,
        "race": u.race,
        "balance": u.balance,
        "health": u.health,
        "level": u.level,
        "xp": u.xp,
        "current_place": u.current_place,
        "rank": u.rank,
        "oscar_purchases": u.oscar_purchases,
        "is_banned": u.is_banned,
        "is_dead": u.health < 1,
        "is_imprisoned": prison_left > 0,
        "prison_seconds_left": prison_left,
        "clan_id": u.clan_id,
        "tower_floor": u.tower_floor,
        "tower_best_floor": u.tower_best_floor,
        "duel_wins": u.duel_wins,
        "duel_losses": u.duel_losses,
    }


class BetaAddRequest(BaseModel):
    telegram_id: int = Field(ge=1, le=_MAX_ID)
    note: str | None = Field(default=None, max_length=128)


class PreBanRequest(BaseModel):
    telegram_id: int = Field(ge=1, le=_MAX_ID)
    banned: bool = True


class AdminPlayerActionRequest(BaseModel):
    action: Literal[
        "add_money",
        "add_xp",
        "restore",
        "give_item",
        "move_place",
        "set_ban",
        "set_fields",
        "set_prison",
        "reset_tower",
        "delete_player",
    ]
    amount: int = Field(default=0, ge=-1_000_000_000, le=1_000_000_000)
    item_key: str | None = Field(default=None, max_length=64)
    place: str | None = Field(default=None, max_length=128)
    banned: bool | None = None
    nickname: str | None = Field(default=None, max_length=64)
    bio: str | None = Field(default=None, max_length=500)
    balance: int | None = Field(default=None, ge=0, le=1_000_000_000)
    health: int | None = Field(default=None, ge=0, le=100)
    xp: int | None = Field(default=None, ge=0, le=10_000_000)
    rank: int | None = Field(default=None, ge=0, le=3)
    oscar_purchases: int | None = Field(default=None, ge=0, le=100_000)


class AdminClanActionRequest(BaseModel):
    action: Literal["adjust_balance", "rename", "set_type", "give_lootbox", "disband"]
    amount: int = Field(default=0, ge=-1_000_000_000, le=1_000_000_000)
    name: str | None = Field(default=None, max_length=128)
    clan_type: Literal["public", "private"] | None = None


class AdminWorldActionRequest(BaseModel):
    action: Literal[
        "adjust_treasury",
        "refill_shop24",
        "tick_world",
        "set_weather",
        "set_limited_stock",
        "set_crypto",
        "broadcast",
        "set_city_event",
        "finish_tower_season",
        "finish_clan_battle",
        "draw_lottery",
    ]
    amount: int = Field(default=0, ge=-1_000_000_000, le=1_000_000_000)
    weather_code: int | None = Field(default=None, ge=0, le=5)
    item_key: str | None = Field(default=None, max_length=64)
    crypto_key: str | None = Field(default=None, max_length=32)
    event_key: str | None = Field(default=None, max_length=64)
    message: str | None = Field(default=None, max_length=400)


@router.get("/overview")
async def get_admin_overview(
    _: TelegramUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Return full server dashboard metrics, economy state, catalogs, and recent chronicle."""
    now = datetime.now(timezone.utc)
    world: WorldState = await ensure_world_initialized(db)
    total_users = (await db.execute(select(func.count()).select_from(User))).scalar_one()
    dead_users = (
        await db.execute(select(func.count()).select_from(User).where(User.health < 1))
    ).scalar_one()
    imprisoned_users = (
        await db.execute(
            select(func.count()).select_from(User).where(User.prison_until > now)
        )
    ).scalar_one()
    banned_users = (
        await db.execute(
            select(func.count()).select_from(User).where(User.is_banned.is_(True))
        )
    ).scalar_one()
    traveling_users = (
        await db.execute(
            select(func.count()).select_from(User).where(User.travel_destination.is_not(None))
        )
    ).scalar_one()
    total_clans = (await db.execute(select(func.count()).select_from(Clan))).scalar_one()
    total_listings = (
        await db.execute(select(func.count()).select_from(MarketListing))
    ).scalar_one()
    total_duels = (
        await db.execute(select(func.count()).select_from(StreetDuel))
    ).scalar_one()
    rates = (await db.execute(select(CryptoRate))).scalars().all()
    recent_events = (
        await db.execute(select(LifeEvent).order_by(desc(LifeEvent.id)).limit(15))
    ).scalars().all()

    beta = await list_beta_entries(db, settings)
    w_today = parse_weather(world.weather_code, 0)
    w_emoji, w_label = WEATHER_LABELS[w_today]

    return {
        "stats": {
            "total_users": total_users,
            "dead_users": dead_users,
            "imprisoned_users": imprisoned_users,
            "banned_users": banned_users,
            "traveling_users": traveling_users,
            "total_clans": total_clans,
            "total_market_listings": total_listings,
            "total_duels": total_duels,
            "treasury": world.treasury,
        },
        "world": {
            "weather_code": world.weather_code,
            "weather_today": {"code": int(w_today), "emoji": w_emoji, "label": w_label},
            "seasonal_mode": "winter" if now.month in (12, 1, 2) else "warm",
            "arena_season": getattr(world, "arena_season", 1) or 1,
            "limited_stock": world.limited_stock_json,
            "active_event": get_active_city_event(world, now),
            "available_events": list_available_city_events(),
            "crypto_rates": [
                {
                    "crypto_key": r.crypto_key,
                    "ru_name": ITEMS[r.crypto_key].ru_name if r.crypto_key in ITEMS else r.crypto_key,
                    "current_value": r.current_value,
                    "prev_value": r.prev_value,
                }
                for r in rates
            ],
        },
        "beta": beta,
        "items_catalog": [
            {"key": k, "ru_name": it.ru_name, "emoji": it.emoji, "cost": it.cost}
            for k, it in ITEMS.items()
        ],
        "places": _VALID_PLACES,
        "recent_events": [
            {
                "id": ev.id,
                "user_id": ev.user_id,
                "category": ev.category,
                "text": ev.text,
                "created_at": ev.created_at.isoformat(),
            }
            for ev in recent_events
        ],
    }


@router.get("/players")
async def admin_list_players(
    q: str = Query(default="", max_length=64),
    filter: Literal["all", "banned", "imprisoned", "dead", "staff"] = Query(default="all"),
    _: TelegramUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """List or filter/search players for admin moderation (Unicode case-insensitive)."""
    now = datetime.now(timezone.utc)
    stmt = select(User)
    if filter == "banned":
        stmt = stmt.where(User.is_banned.is_(True))
    elif filter == "imprisoned":
        stmt = stmt.where(User.prison_until > now)
    elif filter == "dead":
        stmt = stmt.where(User.health < 1)
    elif filter == "staff":
        stmt = stmt.where(User.rank > 0)

    clean_q = q.strip()
    if not clean_q:
        rows = (
            await db.execute(
                stmt.order_by(desc(User.last_seen_at), desc(User.balance)).limit(50)
            )
        ).scalars().all()
        return [_serialize_admin_player(u, now) for u in rows]

    q_low = clean_q.lower()
    exact_id = int(clean_q) if clean_q.lstrip("-").isdigit() else None
    all_rows = (
        await db.execute(
            stmt.order_by(desc(User.last_seen_at), desc(User.balance)).limit(500)
        )
    ).scalars().all()
    matched = [
        u
        for u in all_rows
        if (exact_id is not None and u.telegram_id == exact_id) or q_low in u.nickname.lower()
    ]
    if exact_id is not None and not any(u.telegram_id == exact_id for u in matched):
        if exact_user := await db.get(User, exact_id):
            matched.insert(0, exact_user)
    return [_serialize_admin_player(u, now) for u in matched[:50]]


@router.get("/players/{target_id}")
async def admin_get_player_detail(
    target_id: int = Path(ge=1, le=_MAX_ID),
    _: TelegramUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return full player details, inventory items, home, and clan."""
    player = await get_user(db, target_id)
    if player is None:
        raise HTTPException(status_code=404, detail="Игрок не найден")
    now = datetime.now(timezone.utc)
    inv_map = await get_inventory_map(db, target_id)
    home = await db.get(UserHome, target_id)
    clan = await db.get(Clan, player.clan_id) if player.clan_id else None
    inv_list = []
    for k, qty in inv_map.items():
        if qty <= 0:
            continue
        it = ITEMS.get(k)
        inv_list.append(
            {
                "item_key": k,
                "quantity": qty,
                "ru_name": it.ru_name if it else k,
                "emoji": it.emoji if it else "📦",
            }
        )
    return {
        "player": _serialize_admin_player(player, now),
        "inventory": inv_list,
        "home": (
            f"{home.district}, д. {home.address} (Ур.{home.level})" if home else None
        ),
        "clan_name": clan.name if clan else None,
    }


@router.post("/players/preban")
async def admin_preban_player(
    payload: PreBanRequest,
    admin: TelegramUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Ban or unban any Telegram ID even if the user has not registered yet."""
    if payload.telegram_id == admin.id and payload.banned:
        raise HTTPException(status_code=400, detail="Нельзя забанить самого себя")
    now = datetime.now(timezone.utc)
    player = await get_user(db, payload.telegram_id)
    if player is None:
        if not payload.banned:
            raise HTTPException(status_code=404, detail="Аккаунт не найден")
        player = User(
            telegram_id=payload.telegram_id,
            nickname=f"Бан_{payload.telegram_id}",
            race="🐱",
            is_banned=True,
        )
        db.add(player)
    else:
        player.is_banned = payload.banned
    await db.commit()
    await db.refresh(player)
    event = (
        f"🔨 Заблокирован ID {payload.telegram_id}"
        if payload.banned
        else f"🕊 Разблокирован ID {payload.telegram_id}"
    )
    await tglog(f"🛠 AdminPanel ({admin.id}): {event}", tag="#admin_panel")
    return {"event": event, "player": _serialize_admin_player(player, now)}


@router.post("/beta")
async def admin_add_beta(
    payload: BetaAddRequest,
    admin: TelegramUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Add or update a user in the closed-beta DB allowlist."""
    created = await add_beta_user(
        db,
        payload.telegram_id,
        added_by=admin.id,
        note=payload.note,
    )
    await tglog(
        f"🔑 AdminPanel beta add {payload.telegram_id} ({payload.note or '-'}) by {admin.id}",
        tag="#admin_panel",
    )
    return {
        "created": created,
        "event": (
            f"ID {payload.telegram_id} добавлен в закрытую бету"
            if created
            else f"ID {payload.telegram_id} обновлён в списке беты"
        ),
        "beta": await list_beta_entries(db, settings),
    }


@router.delete("/beta/{target_id}")
async def admin_remove_beta(
    target_id: int,
    admin: TelegramUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Remove a user from the DB beta allowlist."""
    removed = await remove_beta_user(db, target_id)
    if removed:
        await tglog(
            f"🔒 AdminPanel beta remove {target_id} by {admin.id}",
            tag="#admin_panel",
        )
    return {
        "removed": removed,
        "event": (
            f"ID {target_id} удалён из базы беты"
            if removed
            else f"ID {target_id} не найден в таблице базы (проверьте .env BETA_USER_IDS)"
        ),
        "beta": await list_beta_entries(db, settings),
    }


@router.post("/players/{target_id}/action")
async def admin_player_action(
    target_id: int,
    payload: AdminPlayerActionRequest,
    admin: TelegramUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Apply full moderation, inventory, state, or field updates to a player."""
    player = await get_user(db, target_id)
    if player is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Игрок не найден",
        )

    now = datetime.now(timezone.utc)
    if payload.action == "delete_player":
        if target_id == admin.id:
            raise HTTPException(status_code=400, detail="Нельзя удалить свой профиль из админки")
        nick = player.nickname
        await db.delete(player)
        await db.commit()
        event = f"🗑 Аккаунт {nick} ({target_id}) полностью удалён"
        await tglog(f"🛠 AdminPanel ({admin.id}): {event}", tag="#admin_panel")
        return {"event": event, "deleted": True}

    if payload.action == "add_money":
        if payload.amount == 0:
            raise HTTPException(status_code=400, detail="Укажите ненулевую сумму")
        player.balance = max(0, player.balance + payload.amount)
        event = f"💵 {player.nickname}: баланс {payload.amount:+,}$ (итог ${player.balance:,})"
    elif payload.action == "add_xp":
        if payload.amount == 0:
            raise HTTPException(status_code=400, detail="Укажите количество XP")
        player.xp = max(0, player.xp + payload.amount)
        player.level = compute_level(player.xp)
        event = f"✨ {player.nickname}: {payload.amount:+,} XP (Ур.{player.level})"
    elif payload.action == "restore":
        player.health = 100
        player.prison_until = None
        player.travel_destination = None
        player.travel_transport = None
        player.travel_finishes_at = None
        event = f"❤️ {player.nickname}: 100 HP, свобода и сброс поездки"
    elif payload.action == "give_item":
        if not payload.item_key or payload.item_key not in ITEMS:
            raise HTTPException(status_code=400, detail="Неизвестный ключ предмета")
        qty = payload.amount if payload.amount != 0 else 1
        if abs(qty) > 1000:
            raise HTTPException(status_code=400, detail="Количество за раз: до ±1000")
        if qty < 0:
            inv = await get_inventory_map(db, target_id)
            delta = -min(inv.get(payload.item_key, 0), abs(qty))
        else:
            delta = qty
        if delta != 0:
            await add_inventory_item(db, target_id, payload.item_key, delta)
            await unequip_mask_if_empty(db, player, payload.item_key)
        idef = ITEMS[payload.item_key]
        event = f"🎁 {player.nickname}: {idef.emoji} {idef.ru_name} ({delta:+d} шт.)"
    elif payload.action == "move_place":
        if not payload.place or payload.place not in _VALID_PLACE_SET:
            raise HTTPException(status_code=400, detail="Укажите корректный район/остановку")
        player.current_place = payload.place
        player.travel_destination = None
        player.travel_transport = None
        player.travel_finishes_at = None
        event = f"📍 {player.nickname} перемещён в «{payload.place}»"
    elif payload.action == "set_ban":
        next_ban = True if payload.banned is None else bool(payload.banned)
        if target_id == admin.id and next_ban:
            raise HTTPException(status_code=400, detail="Нельзя забанить самого себя")
        player.is_banned = next_ban
        event = (
            f"🔨 {player.nickname} заблокирован"
            if next_ban
            else f"🕊 {player.nickname} разблокирован"
        )
    elif payload.action == "set_prison":
        mins = max(0, min(1440, payload.amount))
        if mins == 0:
            player.prison_until = None
            event = f"🔓 {player.nickname} освобождён из тюрьмы"
        else:
            player.prison_until = now + timedelta(minutes=mins)
            event = f"🚔 {player.nickname} отправлен в тюрьму на {mins} мин."
    elif payload.action == "reset_tower":
        player.tower_floor = 1
        player.tower_hp = 100
        player.tower_run_wins = 0
        if payload.amount < 0:
            player.tower_best_floor = 0
            event = f"🗼 {player.nickname}: Башня и рекорд сброшены на 0"
        else:
            event = f"🗼 {player.nickname}: текущий заход в Башне сброшен на 1 этаж"
    elif payload.action == "set_fields":
        if payload.nickname is not None:
            clean_n = payload.nickname.strip()
            if not clean_n:
                raise HTTPException(status_code=400, detail="Ник не может быть пустым")
            player.nickname = clean_n[:64]
        if payload.bio is not None:
            player.bio = payload.bio.strip()[:500] or "пусто"
        if payload.balance is not None:
            player.balance = payload.balance
        if payload.health is not None:
            player.health = payload.health
        if payload.xp is not None:
            player.xp = payload.xp
            player.level = compute_level(player.xp)
        if payload.rank is not None:
            player.rank = payload.rank
        if payload.oscar_purchases is not None:
            player.oscar_purchases = payload.oscar_purchases
        event = f"✏️ Профиль {player.nickname} ({target_id}) обновлён администратором"
    else:
        raise HTTPException(status_code=400, detail="Неизвестное действие")

    await db.commit()
    await db.refresh(player)
    await tglog(f"🛠 AdminPanel ({admin.id}): {event}", tag="#admin_panel")
    return {"event": event, "player": _serialize_admin_player(player, now)}


@router.get("/clans")
async def admin_list_clans(
    _: TelegramUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    clans = (await db.execute(select(Clan).order_by(desc(Clan.balance)))).scalars().all()
    out = []
    for c in clans:
        m_cnt = (
            await db.execute(select(func.count()).select_from(User).where(User.clan_id == c.telegram_chat_id))
        ).scalar_one()
        b_cnt = (
            await db.execute(
                select(func.count()).select_from(ClanBuildingState).where(
                    ClanBuildingState.clan_id == c.telegram_chat_id
                )
            )
        ).scalar_one()
        out.append(
            {
                "telegram_chat_id": c.telegram_chat_id,
                "name": c.name,
                "clan_type": c.clan_type,
                "balance": c.balance,
                "owner_id": c.owner_id,
                "hq_place": c.hq_place,
                "address": c.address,
                "lootboxes": c.lootboxes,
                "cows": c.cows,
                "members_count": m_cnt,
                "buildings_count": b_cnt,
            }
        )
    return out


@router.post("/clans/{clan_id}/action")
async def admin_clan_action(
    clan_id: int,
    payload: AdminClanActionRequest,
    admin: TelegramUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    clan = await db.get(Clan, clan_id)
    if clan is None:
        raise HTTPException(status_code=404, detail="Клан не найден")
    if payload.action == "disband":
        cname = clan.name
        members = (
            await db.execute(select(User).where(User.clan_id == clan_id))
        ).scalars().all()
        for m in members:
            m.clan_id = None
        await db.delete(clan)
        await db.commit()
        event = f"💥 Клан «{cname}» ({clan_id}) расформирован"
        await tglog(f"🏰 AdminPanel ({admin.id}): {event}", tag="#admin_panel")
        return {"event": event, "disbanded": True}
    if payload.action == "adjust_balance":
        clan.balance = max(0, clan.balance + payload.amount)
        event = f"🏦 Казна «{clan.name}»: {payload.amount:+,}$ (стало ${clan.balance:,})"
    elif payload.action == "rename":
        clean_name = (payload.name or "").strip()
        if not clean_name:
            raise HTTPException(status_code=400, detail="Название не может быть пустым")
        clan.name = clean_name[:128]
        event = f"✏️ Клан переименован в «{clan.name}»"
    elif payload.action == "set_type":
        clan.clan_type = payload.clan_type or (
            "private" if clan.clan_type == "public" else "public"
        )
        event = f"🔐 Тип «{clan.name}»: {clan.clan_type}"
    elif payload.action == "give_lootbox":
        clan.lootboxes = max(0, clan.lootboxes + (payload.amount or 1))
        event = f"📦 Клан «{clan.name}»: лутбоксы = {clan.lootboxes}"
    else:
        raise HTTPException(status_code=400, detail="Неизвестное действие")

    await db.commit()
    await tglog(f"🏰 AdminPanel ({admin.id}): {event}", tag="#admin_panel")
    return {"event": event}


@router.get("/market")
async def admin_list_market(
    _: TelegramUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    listings = (
        await db.execute(select(MarketListing).order_by(desc(MarketListing.id)).limit(100))
    ).scalars().all()
    out = []
    for lot in listings:
        seller = await db.get(User, lot.seller_id)
        it = ITEMS.get(lot.item_key)
        out.append(
            {
                "id": lot.id,
                "seller_id": lot.seller_id,
                "seller_name": seller.nickname if seller else str(lot.seller_id),
                "item_key": lot.item_key,
                "emoji": it.emoji if it else "📦",
                "ru_name": it.ru_name if it else lot.item_key,
                "quantity": lot.quantity,
                "price": lot.price,
            }
        )
    return out


@router.delete("/market/{listing_id}")
async def admin_remove_market_listing(
    listing_id: int = Path(ge=1),
    admin: TelegramUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    lot = await db.get(MarketListing, listing_id)
    if lot is None:
        raise HTTPException(status_code=404, detail="Лот не найден")
    seller = await db.get(User, lot.seller_id)
    it = ITEMS.get(lot.item_key)
    label = f"{it.emoji} {it.ru_name}" if it else lot.item_key
    if seller is not None:
        await add_inventory_item(db, seller.telegram_id, lot.item_key, lot.quantity)
    await db.delete(lot)
    await db.commit()
    event = f"🗑 Лот #{listing_id} ({label} ×{lot.quantity}) снят с Барахолки и возвращён продавцу"
    if seller is not None:
        await notify_player_if_enabled(
            seller, f"ℹ️ Администратор снял ваш лот {label} ×{lot.quantity} с Барахолки; предмет возвращён в рюкзак."
        )
    await tglog(f"🛒 AdminPanel ({admin.id}): {event}", tag="#admin_panel")
    return {"event": event}


@router.post("/world/action")
async def admin_world_action(
    payload: AdminWorldActionRequest,
    admin: TelegramUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Trigger city treasury, 24/7 stock, crypto, weather, broadcast, or world tick controls."""
    now = datetime.now(timezone.utc)
    world: WorldState = await ensure_world_initialized(db)
    if payload.action == "adjust_treasury":
        if payload.amount == 0:
            raise HTTPException(status_code=400, detail="Укажите ненулевую сумму")
        world.treasury = max(0, world.treasury + payload.amount)
        event = f"🏦 Казна изменена на {payload.amount:+,}$ (стало ${world.treasury:,})"
    elif payload.action == "refill_shop24":
        world.limited_stock_json = {
            item: random.randint(5, 15) for item in LIMITED_ITEMS
        }
        flag_modified(world, "limited_stock_json")
        world.last_market_refill_at = now
        db.add(
            LifeEvent(
                user_id=None,
                category="city",
                text="🚚 В «Круглосуточный 24/7» внепланово завезли дефицитные товары!",
            )
        )
        event = "🚚 Запасы дефицита 24/7 обновлены"
    elif payload.action == "set_limited_stock":
        if not payload.item_key or payload.item_key not in LIMITED_ITEMS:
            raise HTTPException(status_code=400, detail="Выберите дефицитный товар 24/7")
        stock = dict(world.limited_stock_json or {})
        qty = max(0, min(999, payload.amount))
        stock[payload.item_key] = qty
        world.limited_stock_json = stock
        flag_modified(world, "limited_stock_json")
        it = ITEMS.get(payload.item_key)
        event = f"📦 24/7 остаток {it.ru_name if it else payload.item_key}: {qty} шт."
    elif payload.action == "set_crypto":
        if not payload.crypto_key:
            raise HTTPException(status_code=400, detail="Укажите криптовалюту")
        rate = await db.get(CryptoRate, payload.crypto_key)
        if rate is None:
            raise HTTPException(status_code=404, detail="Криптовалюта не найдена")
        new_val = max(5, min(1_000_000, payload.amount))
        rate.prev_value = rate.current_value
        rate.current_value = new_val
        hist = list(rate.history_json or [])
        hist.append(new_val)
        rate.history_json = hist[-12:]
        flag_modified(rate, "history_json")
        event = f"📈 Курс {ITEMS[rate.crypto_key].ru_name if rate.crypto_key in ITEMS else rate.crypto_key} установлен: ${new_val}"
    elif payload.action == "broadcast":
        clean_msg = (payload.message or "").strip()
        if not clean_msg:
            raise HTTPException(status_code=400, detail="Введите текст объявления")
        db.add(LifeEvent(user_id=None, category="city", text=f"📢 Мэрия: {clean_msg}"))
        event = f"📢 Объявление опубликовано в хронике города!"
    elif payload.action == "tick_world":
        res = await run_world_tick(db, force=True)
        await tglog(f"🌍 AdminPanel force world tick by {admin.id}: {res}", tag="#admin_panel")
        return {"event": "⚡ Мировой тик выполнен (24/7, крипта, погода, рейсы)", "results": res}
    elif payload.action == "set_weather":
        if payload.weather_code is None:
            raise HTTPException(status_code=400, detail="Укажите код погоды (0..5)")
        w = Weather(payload.weather_code)
        code = world.weather_code or "0000000"
        world.weather_code = str(int(w)) + code[1:].ljust(6, "0")[:6]
        w_emoji, w_label = WEATHER_LABELS[w]
        event = f"{w_emoji} Погода на сегодня изменена: {w_label}"
    elif payload.action == "set_city_event":
        try:
            active_ev = apply_city_event_override(
                world,
                payload.event_key,
                duration_minutes=payload.amount if payload.amount >= 10 else 120,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if payload.event_key and payload.event_key != "auto":
            db.add(
                LifeEvent(
                    user_id=None,
                    category="city",
                    text=f"⚡ Городской ивент: {active_ev['title']} ({active_ev['bonus_tag']})!",
                )
            )
            event = f"⚡ Ивент запущен: {active_ev['title']} ({active_ev['bonus_tag']})"
        else:
            event = f"🔄 Ивент переключён на авторотацию: сейчас «{active_ev['title']}»"
    elif payload.action == "finish_tower_season":
        res = await finish_arena_tower_season(db)
        event = (
            f"🏆 Сезон {res['finished_season']} Башни завершён → стартовал Сезон {res['new_season']}!"
            + (f" Призёры: {', '.join(res['winners'])}" if res["winners"] else "")
        )
        await tglog(f"🏆 AdminPanel ({admin.id}): {event}", tag="#admin_panel")
        return {"event": event, "season": res}
    elif payload.action == "finish_clan_battle":
        from ...services.clan_service import finish_clan_weekly_battle

        res = await finish_clan_weekly_battle(db)
        event = (
            f"🏴 Битва районов ({res['week_key']}) завершена!"
            + (f" Призёры: {', '.join(res['winners'])}" if res["winners"] else " Очки сброшены.")
        )
        await tglog(f"🏴 AdminPanel ({admin.id}): {event}", tag="#admin_panel")
        return {"event": event, "battle": res}
    elif payload.action == "draw_lottery":
        from ...services.mega_content_service import draw_lottery

        res = await draw_lottery(db)
        if not res:
            event = "🎟 В текущей Лотерее 19:45 пока нет билетов для розыгрыша"
        else:
            event = f"🎟 Лотерея 19:45 ({res['day_key']}): победил {res['winner_name']} (+${res['pot']})!"
        await tglog(f"🎟 AdminPanel ({admin.id}): {event}", tag="#admin_panel")
        return {"event": event, "lottery": res}
    else:
        raise HTTPException(status_code=400, detail="Неизвестное мировое действие")

    await db.commit()
    from ...services.realtime_service import broker

    broker.publish_global(
        "chronicle_update",
        {
            "kind": payload.action,
            "toast": event if payload.action in ("broadcast", "set_city_event") else None,
        },
    )
    await tglog(f"🌍 AdminPanel ({admin.id}): {event}", tag="#admin_panel")
    return {"event": event}
