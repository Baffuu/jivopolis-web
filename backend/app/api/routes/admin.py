from datetime import datetime, timezone
import random
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from ...core.config import Settings, get_settings
from ...core.security import TelegramUser
from ...db import get_db
from ...db.models import Clan, LifeEvent, User, WorldState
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
from ...services.notify_service import tglog
from ...services.user_service import (
    add_inventory_item,
    compute_level,
    ensure_world_initialized,
    get_inventory_map,
    get_user,
)
from ...services.weather_service import WEATHER_LABELS, Weather, parse_weather
from ...services.world_updater import run_world_tick
from ..deps import get_current_tg_user

router = APIRouter(prefix="/admin", tags=["admin"])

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
        "race": u.race,
        "balance": u.balance,
        "health": u.health,
        "level": u.level,
        "xp": u.xp,
        "current_place": u.current_place,
        "rank": u.rank,
        "is_banned": u.is_banned,
        "is_dead": u.health < 1,
        "is_imprisoned": prison_left > 0,
        "prison_seconds_left": prison_left,
        "clan_id": u.clan_id,
    }


class BetaAddRequest(BaseModel):
    telegram_id: int = Field(ge=1, le=9_223_372_036_854_775_807)
    note: str | None = Field(default=None, max_length=128)


class AdminPlayerActionRequest(BaseModel):
    action: Literal["add_money", "add_xp", "restore", "give_item", "move_place", "set_ban"]
    amount: int = Field(default=0, ge=-1_000_000_000, le=1_000_000_000)
    item_key: str | None = Field(default=None, max_length=64)
    place: str | None = Field(default=None, max_length=128)
    banned: bool | None = None


class AdminWorldActionRequest(BaseModel):
    action: Literal["adjust_treasury", "refill_shop24", "tick_world", "set_weather"]
    amount: int = Field(default=0, ge=-1_000_000_000, le=1_000_000_000)
    weather_code: int | None = Field(default=None, ge=0, le=5)


@router.get("/overview")
async def get_admin_overview(
    _: TelegramUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Return high-level server metrics, beta list, and static catalogs for admins."""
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
            "treasury": world.treasury,
        },
        "world": {
            "weather_code": world.weather_code,
            "weather_today": {"code": int(w_today), "emoji": w_emoji, "label": w_label},
            "seasonal_mode": "winter" if now.month in (12, 1, 2) else "warm",
            "limited_stock": world.limited_stock_json,
        },
        "beta": beta,
        "items_catalog": [
            {"key": k, "ru_name": it.ru_name, "emoji": it.emoji, "cost": it.cost}
            for k, it in ITEMS.items()
        ],
        "places": _VALID_PLACES,
    }


@router.get("/players")
async def admin_list_players(
    q: str = Query(default="", max_length=64),
    _: TelegramUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """List or search players for admin moderation (Unicode case-insensitive)."""
    now = datetime.now(timezone.utc)
    clean_q = q.strip()
    if not clean_q:
        rows = (
            await db.execute(
                select(User).order_by(desc(User.last_seen_at), desc(User.balance)).limit(50)
            )
        ).scalars().all()
        return [_serialize_admin_player(u, now) for u in rows]

    q_low = clean_q.lower()
    exact_id = int(clean_q) if clean_q.lstrip("-").isdigit() else None
    all_rows = (
        await db.execute(
            select(User).order_by(desc(User.last_seen_at), desc(User.balance)).limit(500)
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
    """Apply moderation or grant actions to a registered player."""
    player = await get_user(db, target_id)
    if player is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Игрок не найден",
        )

    now = datetime.now(timezone.utc)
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
        event = f"❤️ {player.nickname}: 100 HP и освобождение из тюрьмы"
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
    else:
        raise HTTPException(status_code=400, detail="Неизвестное действие")

    await db.commit()
    await db.refresh(player)
    await tglog(f"🛠 AdminPanel ({admin.id}): {event}", tag="#admin_panel")
    return {"event": event, "player": _serialize_admin_player(player, now)}


@router.post("/world/action")
async def admin_world_action(
    payload: AdminWorldActionRequest,
    admin: TelegramUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Trigger city treasury, shop restock, weather, or world tick controls."""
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
    else:
        raise HTTPException(status_code=400, detail="Неизвестное мировое действие")

    await db.commit()
    await tglog(f"🌍 AdminPanel ({admin.id}): {event}", tag="#admin_panel")
    return {"event": event}
