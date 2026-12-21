import random
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import and_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import User
from ..game_data import (
    ACHIEVEMENTS,
    AUTOSTATIONS,
    CITY_STATIONS,
    EXPRESS_TRAIN_STATIONS,
    ITEMS,
    METRO_LINE_NAMES,
    METRO_LINES,
    MINIMUM_TAXI_LEVEL,
    REGTRAIN_STATIONS,
    TRAM_CRASH_CHANCE,
    TRAM_ROUTE,
    TRANSPORT_COSTS,
    VILLAGE_BUS_STATIONS,
    get_walk_neighbors,
)
from .city_events_service import get_active_event_key
from .life_service import advance_daily_quest, record_life_event
from .user_service import (
    add_inventory_item,
    ensure_world_initialized,
    get_inventory_map,
    increment_achievement_progress,
    unlock_achievement,
)
from .weather_service import apply_weather_damage

TICKET_ITEMS = (
    "metrotoken",
    "trolleytoken",
    "tramtoken",
    "regtraintoken",
    "traintoken",
)

REGTRAIN_PLACE_TO_STATION = {s["place"]: s["station"] for s in REGTRAIN_STATIONS}
REGTRAIN_PLACES = [s["place"] for s in REGTRAIN_STATIONS]
EXPRESS_PLACES = {s["place"]: s for s in EXPRESS_TRAIN_STATIONS}


def _ensure_aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _format_ach_events(keys: list[str]) -> list[str]:
    events: list[str] = []
    for key in keys:
        ach = ACHIEVEMENTS.get(key)
        if ach:
            events.append(f"🏆 Новое достижение: {ach.ru_name} (+${ach.money_reward}, +{ach.xp_reward} XP)")
    return events


async def settle_player_travel(db: AsyncSession, player: User) -> list[str]:
    """Atomically complete any finished trip and settle arrival events."""
    if player.travel_finishes_at is None or not player.travel_destination:
        return []

    now = datetime.now(timezone.utc)
    arrival_time = _ensure_aware(player.travel_finishes_at)
    if arrival_time > now:
        return []

    origin = player.current_place
    destination = player.travel_destination
    transport = player.travel_transport

    # Atomic claim so concurrent GETs cannot settle the same trip twice
    claim = await db.execute(
        update(User)
        .where(
            and_(
                User.telegram_id == player.telegram_id,
                User.travel_destination == destination,
                User.travel_finishes_at.is_not(None),
            )
        )
        .values(
            current_place=destination,
            travel_destination=None,
            travel_transport=None,
            travel_finishes_at=None,
            travel_notified=True,
        )
    )
    if claim.rowcount != 1:
        await db.refresh(player)
        return []

    player.current_place = destination
    player.travel_destination = None
    player.travel_transport = None
    player.travel_finishes_at = None
    player.travel_notified = True

    events: list[str] = [f"📍 Вы прибыли в местность: {destination}"]

    # Align metro line if arriving at a metro station
    if destination not in METRO_LINES[player.metro_line]:
        for idx, line in enumerate(METRO_LINES):
            if destination in line:
                player.metro_line = idx
                break

    # Arrival achievements & weather exposure
    unlocked: list[str] = []
    if transport == "walk":
        unlocked.extend(await increment_achievement_progress(db, player, "walk_achieve", 1))
        events.extend(await apply_weather_damage(db, player))
    elif transport in ("bus", "shuttle", "tram", "regtrain", "train"):
        events.extend(await apply_weather_damage(db, player))
        if transport == "shuttle" and destination not in AUTOSTATIONS:
            unlocked.extend(await unlock_achievement(db, player, "shuttle_achieve"))
    elif transport == "plane":
        player.metro_line = 2 if destination == "Национальный аэропорт" else 1
        unlocked.extend(await unlock_achievement(db, player, "plane_achieve"))
    elif transport == "taxi":
        if origin in CITY_STATIONS and destination in CITY_STATIONS:
            dist = abs(CITY_STATIONS.index(destination) - CITY_STATIONS.index(origin))
            if dist == len(CITY_STATIONS) - 1:
                unlocked.extend(await unlock_achievement(db, player, "cab_achieve"))

    events.extend(_format_ach_events(unlocked))

    # Pizza delivery check (uses actual arrival_time so late API poll doesn't fail on-time arrival)
    if player.delivery_place and player.delivery_deadline_at:
        deadline = _ensure_aware(player.delivery_deadline_at)
        if arrival_time <= deadline and player.delivery_place == destination:
            world = await ensure_world_initialized(db)
            rush_bonus = 45 if get_active_event_key(world) == "pizza_rush" else 0
            wage = random.randint(150, 300) + (25 if player.race == "🦉" else 0) + rush_bonus
            player.balance += wage
            target = player.delivery_place
            player.delivery_place = None
            player.delivery_deadline_at = None
            rush_note = " (🔥 Час пик +$45!)" if rush_bonus > 0 else ""
            events.append(f"🍕 Заказ доставлен! Зарплата: +${wage}{rush_note}")
            if target == "Борисовский завод":
                c_ach = await unlock_achievement(db, player, "courier_achieve")
                events.extend(_format_ach_events(c_ach))
        elif now > deadline:
            player.delivery_place = None
            player.delivery_deadline_at = None
            events.append("😟 Вы опоздали с доставкой пиццы и провалили заказ.")

    await advance_daily_quest(db, player.telegram_id, "street_life", 1)
    record_life_event(db, player.telegram_id, "life", events[0])
    await db.commit()
    await db.refresh(player)
    return events


def _min_stop_distance(route: list[str], src: str, dst: str) -> int:
    src_indices = [i for i, x in enumerate(route) if x == src]
    dst_indices = [i for i, x in enumerate(route) if x == dst]
    return min(abs(i - j) for i in src_indices for j in dst_indices)


def _align_metro_line(player: User) -> int:
    if player.current_place in METRO_LINES[player.metro_line]:
        return player.metro_line
    for idx, line in enumerate(METRO_LINES):
        if player.current_place in line:
            return idx
    return player.metro_line


async def get_travel_options(db: AsyncSession, player: User) -> dict[str, Any]:
    """Return all available transport modes and destinations from player's current_place."""
    place = player.current_place
    inv = await get_inventory_map(db, player.telegram_id)

    tickets = {
        key: {
            "key": key,
            "ru_name": ITEMS[key].ru_name,
            "emoji": ITEMS[key].emoji,
            "cost": ITEMS[key].cost,
            "owned": inv.get(key, 0),
        }
        for key in TICKET_ITEMS
    }

    has_car = any(inv.get(c, 0) > 0 for c in ("red_car", "blue_car", "racing_car"))
    has_racing_car = inv.get("racing_car", 0) > 0

    modes: list[dict[str, Any]] = []

    # 1. Metro / Citylines
    metro_lines_here = [idx for idx, line in enumerate(METRO_LINES) if place in line]
    if metro_lines_here:
        active_line = _align_metro_line(player)
        if active_line != player.metro_line:
            player.metro_line = active_line
            await db.commit()
        line_stations = METRO_LINES[active_line]
        dests = []
        seen = set()
        for st in line_stations:
            if st == place or st in seen:
                continue
            seen.add(st)
            stops = _min_stop_distance(line_stations, place, st)
            dur = min(45, 15 + max(0, stops - 1) * 5)
            dests.append(
                {
                    "place": st,
                    "label": st,
                    "duration_seconds": dur,
                    "cost": 0,
                    "stops": stops,
                }
            )
        transfers = [
            {"line_index": idx, "name": METRO_LINE_NAMES[idx]}
            for idx in metro_lines_here
            if idx != active_line
        ]
        modes.append(
            {
                "mode": "metro",
                "title": "Метро / Городская электричка",
                "emoji": "🚇" if active_line in (1, 3) else "🚉",
                "ticket_key": "metrotoken",
                "ticket_count": inv.get("metrotoken", 0),
                "flat_cost": 0,
                "locked_reason": None,
                "current_line": active_line,
                "current_line_name": METRO_LINE_NAMES[active_line],
                "line_is_citylines": active_line in (0, 2),
                "route_stops": line_stations,
                "transfers": transfers,
                "destinations": dests,
            }
        )

    # 2. Trolleybus (CITY_STATIONS)
    if place in CITY_STATIONS:
        seen = set()
        dests = []
        for st in CITY_STATIONS:
            if st == place or st in seen:
                continue
            seen.add(st)
            stops = _min_stop_distance(CITY_STATIONS, place, st)
            dur = min(40, 10 + max(0, stops - 1) * 2)
            dests.append(
                {"place": st, "label": st, "duration_seconds": dur, "cost": 0, "stops": stops}
            )
        modes.append(
            {
                "mode": "trolleybus",
                "title": "Троллейбус",
                "emoji": "🚎",
                "ticket_key": "trolleytoken",
                "ticket_count": inv.get("trolleytoken", 0),
                "flat_cost": 0,
                "locked_reason": None,
                "route_stops": CITY_STATIONS,
                "destinations": dests,
            }
        )

    # 3. Borisov Tram
    if place in TRAM_ROUTE:
        curr_idx = TRAM_ROUTE.index(place)
        dests = []
        for idx, st in enumerate(TRAM_ROUTE):
            if st == place:
                continue
            stops = abs(idx - curr_idx)
            dur = min(40, 17 + max(0, stops - 1) * 3)
            dests.append(
                {"place": st, "label": st, "duration_seconds": dur, "cost": 0, "stops": stops}
            )
        modes.append(
            {
                "mode": "tram",
                "title": "Борисовский трамвай",
                "emoji": "🚋",
                "ticket_key": "tramtoken",
                "ticket_count": inv.get("tramtoken", 0),
                "flat_cost": 0,
                "locked_reason": None,
                "route_stops": TRAM_ROUTE,
                "destinations": dests,
            }
        )

    # 4. Regional Train (Электричка)
    if place in REGTRAIN_PLACE_TO_STATION:
        curr_idx = REGTRAIN_PLACES.index(place)
        dests = []
        for idx, st in enumerate(REGTRAIN_STATIONS):
            if st["place"] == place:
                continue
            stops = abs(idx - curr_idx)
            dur = min(50, 20 + max(0, stops - 1) * 2)
            dests.append(
                {
                    "place": st["place"],
                    "label": f"{st['station']} ({st['place']})",
                    "duration_seconds": dur,
                    "cost": 0,
                    "stops": stops,
                }
            )
        modes.append(
            {
                "mode": "regtrain",
                "title": "Пригородная электричка",
                "emoji": "🚆",
                "ticket_key": "regtraintoken",
                "ticket_count": inv.get("regtraintoken", 0),
                "flat_cost": 0,
                "locked_reason": None,
                "route_stops": REGTRAIN_PLACES,
                "destinations": dests,
            }
        )

    # 5. Express Train (Бизнес-класс)
    if place in EXPRESS_PLACES:
        dests = [
            {
                "place": st["place"],
                "label": f"{st['short_name']} ({st['full_name']})",
                "duration_seconds": 45,
                "cost": 0,
            }
            for st in EXPRESS_TRAIN_STATIONS
            if st["place"] != place
        ]
        modes.append(
            {
                "mode": "train",
                "title": "Скоростной поезд",
                "emoji": "🚄",
                "ticket_key": "traintoken",
                "ticket_count": inv.get("traintoken", 0),
                "flat_cost": 0,
                "locked_reason": None,
                "destinations": dests,
            }
        )

    # 6. Intercity Bus
    if place in AUTOSTATIONS:
        dests = [
            {"place": st, "label": st, "duration_seconds": 25, "cost": TRANSPORT_COSTS["regbus"]}
            for st in AUTOSTATIONS
            if st != place
        ]
        modes.append(
            {
                "mode": "bus",
                "title": "Междугородний автобус",
                "emoji": "🚌",
                "ticket_key": None,
                "ticket_count": 0,
                "flat_cost": TRANSPORT_COSTS["regbus"],
                "locked_reason": None,
                "destinations": dests,
            }
        )

    # 7. Village Shuttle (Маршрутка)
    if place in VILLAGE_BUS_STATIONS:
        target_pool = VILLAGE_BUS_STATIONS if place in AUTOSTATIONS else AUTOSTATIONS
        dests = [
            {"place": st, "label": st, "duration_seconds": 25, "cost": TRANSPORT_COSTS["bus"]}
            for st in target_pool
            if st != place and (target_pool == AUTOSTATIONS or st not in AUTOSTATIONS)
        ]
        modes.append(
            {
                "mode": "shuttle",
                "title": "Пригородная маршрутка",
                "emoji": "🚐",
                "ticket_key": None,
                "ticket_count": 0,
                "flat_cost": TRANSPORT_COSTS["bus"],
                "locked_reason": None,
                "destinations": dests,
            }
        )

    # 8. Airplane
    if place in ("Национальный аэропорт", "Аэропорт Борисов"):
        target = (
            "Аэропорт Борисов"
            if place == "Национальный аэропорт"
            else "Национальный аэропорт"
        )
        modes.append(
            {
                "mode": "plane",
                "title": "Самолёт",
                "emoji": "✈️",
                "ticket_key": None,
                "ticket_count": 0,
                "flat_cost": TRANSPORT_COSTS["plane"],
                "locked_reason": None,
                "destinations": [
                    {
                        "place": target,
                        "label": target,
                        "duration_seconds": 90,
                        "cost": TRANSPORT_COSTS["plane"],
                    }
                ],
            }
        )

    # 9. Taxi (City stops, level >= 4)
    if place in CITY_STATIONS:
        seen = set()
        dests = []
        for st in CITY_STATIONS:
            if st == place or st in seen:
                continue
            seen.add(st)
            dist = (
                len(CITY_STATIONS) - 1
                if {place, st} == {CITY_STATIONS[0], CITY_STATIONS[-1]}
                else _min_stop_distance(CITY_STATIONS, place, st)
            )
            cost = TRANSPORT_COSTS["cab"] * dist
            dests.append(
                {"place": st, "label": st, "duration_seconds": 15, "cost": cost}
            )
        locked = (
            f"Доступно с уровня {MINIMUM_TAXI_LEVEL}"
            if player.level < MINIMUM_TAXI_LEVEL
            else None
        )
        modes.append(
            {
                "mode": "taxi",
                "title": "Такси",
                "emoji": "🚕",
                "ticket_key": None,
                "ticket_count": 0,
                "flat_cost": None,
                "locked_reason": locked,
                "destinations": dests,
            }
        )

    # 10. Personal Car
    if place in CITY_STATIONS and has_car:
        seen = set()
        dests = []
        for st in CITY_STATIONS:
            if st == place or st in seen:
                continue
            seen.add(st)
            dests.append(
                {
                    "place": st,
                    "label": st,
                    "duration_seconds": 10 if has_racing_car else 15,
                    "cost": 0,
                }
            )
        modes.append(
            {
                "mode": "car",
                "title": "Личный автомобиль",
                "emoji": "🏎️" if has_racing_car else "🚗",
                "ticket_key": None,
                "ticket_count": 0,
                "flat_cost": 0,
                "locked_reason": None,
                "destinations": dests,
            }
        )

    # 11. Walking
    walk_links = get_walk_neighbors(place)
    if walk_links:
        modes.append(
            {
                "mode": "walk",
                "title": "Пешком",
                "emoji": "🚶",
                "ticket_key": None,
                "ticket_count": 0,
                "flat_cost": 0,
                "locked_reason": None,
                "destinations": [
                    {
                        "place": w.to_place,
                        "label": w.to_place,
                        "duration_seconds": w.duration_seconds,
                        "cost": 0,
                    }
                    for w in walk_links
                ],
            }
        )

    return {
        "current_place": place,
        "metro_line": player.metro_line,
        "tickets": list(tickets.values()),
        "modes": modes,
    }


async def switch_metro_line(
    db: AsyncSession, player: User, line_index: int
) -> User:
    if not (0 <= line_index < len(METRO_LINES)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Неверная линия метро")
    if player.current_place not in METRO_LINES[line_index]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="На этой станции нет перехода на выбранную линию",
        )
    player.metro_line = line_index
    await db.commit()
    await db.refresh(player)
    return player


async def buy_ticket(
    db: AsyncSession, player: User, item_key: str, quantity: int = 1
) -> User:
    if item_key not in TICKET_ITEMS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Неверный тип билета")
    if not (1 <= quantity <= 50):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Количество должно быть от 1 до 50")

    unit_cost = ITEMS[item_key].cost
    total_cost = unit_cost * quantity
    if player.balance < total_cost:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Недостаточно средств (нужно ${total_cost})",
        )

    world = await ensure_world_initialized(db)
    player.balance -= total_cost
    world.treasury += total_cost // 2
    await add_inventory_item(db, player.telegram_id, item_key, quantity)
    await db.commit()
    await db.refresh(player)
    return player


async def start_travel(
    db: AsyncSession,
    player: User,
    mode: str,
    destination: str,
) -> dict[str, Any]:
    """Validate and start a trip using any supported transport mode."""
    now = datetime.now(timezone.utc)

    if player.health < 1:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Вы мертвы — сначала нужно воскрешение")
    if player.prison_until and _ensure_aware(player.prison_until) > now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Вы находитесь в тюрьме")
    if player.travel_finishes_at and _ensure_aware(player.travel_finishes_at) > now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Вы уже находитесь в пути")
    if destination == player.current_place:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Вы уже находитесь здесь")

    options = await get_travel_options(db, player)
    mode_entry = next((m for m in options["modes"] if m["mode"] == mode), None)
    if mode_entry is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Этот вид транспорта недоступен на текущей остановке",
        )
    if mode_entry["locked_reason"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=mode_entry["locked_reason"],
        )

    dest_entry = next(
        (d for d in mode_entry["destinations"] if d["place"] == destination), None
    )
    if dest_entry is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Нельзя добраться до выбранной точки этим транспортом",
        )

    cost = int(dest_entry.get("cost") or 0)
    ticket_key: str | None = mode_entry.get("ticket_key")
    from .club_service import has_pass_1945

    is_club = has_pass_1945(player)
    free_club_ride = is_club and mode in ("metro", "tram")

    if ticket_key and not free_club_ride:
        inv = await get_inventory_map(db, player.telegram_id)
        if inv.get(ticket_key, 0) < 1:
            ticket_name = ITEMS[ticket_key].ru_name
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Недостаточно билетов ({ticket_name}). Купите их в кассе!",
            )
        await add_inventory_item(db, player.telegram_id, ticket_key, -1)
    elif cost > 0 and not free_club_ride:
        if player.balance < cost:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Недостаточно средств (нужно ${cost})",
            )
        player.balance -= cost

    events: list[str] = []

    # Borisov tram crash check
    if mode == "tram" and random.random() < TRAM_CRASH_CHANCE:
        unlocked = await unlock_achievement(db, player, "tram_achieve")
        events.append("😣 Дряхлый борисовский трамвай сломался! Вы остались на остановке.")
        events.extend(_format_ach_events(unlocked))
        await db.commit()
        await db.refresh(player)
        return {"player": player, "crashed": True, "events": events}

    duration = int(dest_entry["duration_seconds"])
    if is_club:
        duration = max(5, int(round(duration * 0.8)))
    player.travel_destination = destination
    player.travel_transport = mode
    player.travel_finishes_at = now + timedelta(seconds=duration)
    player.travel_notified = False
    events.append(f"{mode_entry['emoji']} Вы отправились в «{destination}» ({duration} сек.)")

    await db.commit()
    await db.refresh(player)
    return {"player": player, "crashed": False, "events": events}


async def get_nearby_players(db: AsyncSession, player: User) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(User)
            .where(
                User.current_place == player.current_place,
                User.profile_type == "public",
                User.is_banned.is_(False),
                User.telegram_id != player.telegram_id,
            )
            .limit(30)
        )
    ).scalars().all()

    out = []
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
                "level": u.level,
            }
        )
    return out
