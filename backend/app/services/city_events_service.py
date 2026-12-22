from datetime import datetime, timedelta, timezone
from typing import Any

from ..db.models import WorldState

EVENT_ROTATION_SECONDS = 2 * 3600  # Rotate automatically every 2 hours UTC


CITY_EVENTS: list[dict[str, str]] = [
    {
        "key": "fishing_boom",
        "title": "День двойного клёва",
        "short_desc": "В Морском причале косяк пошёл близко к берегу — повышенный шанс редкого улова.",
        "bonus_tag": "УЛОВ +50%",
        "icon_key": "sea_fishing",
        "accent": "sky",
    },
    {
        "key": "gold_vein",
        "title": "Золотая жила в Горном",
        "short_desc": "В шахте вскрыли богатый пласт: выше шанс руды и премия монетами за спуск.",
        "bonus_tag": "РУДА +35%",
        "icon_key": "mine_helmet",
        "accent": "gold",
    },
    {
        "key": "bazaar_fair",
        "title": "Городская ярмарка",
        "short_desc": "Скупщики на Центральном рынке и в Глинянке платят больше за товар.",
        "bonus_tag": "ПРОДАЖА +25%",
        "icon_key": "hud_coin",
        "accent": "mint",
    },
    {
        "key": "pizza_rush",
        "title": "Час пик Owlpizza",
        "short_desc": "Горячие заказы разлетаются молниеносно — увеличенные чаевые за доставку в срок.",
        "bonus_tag": "+$10 ПИЦЦА",
        "icon_key": "shop_diner",
        "accent": "gold",
    },
    {
        "key": "arena_hype",
        "title": "Жаркая Башня арены",
        "short_desc": "Трибуны Стадиона забиты до отказа: повышенные призовые за каждый этаж Башни.",
        "bonus_tag": "БАШНЯ +35%",
        "icon_key": "arena_tower",
        "accent": "red",
    },
    {
        "key": "police_patrol",
        "title": "Усиленный патруль",
        "short_desc": "Мэрия доплачивает за подработки, но охрана Живбанка стала гораздо бдительнее.",
        "bonus_tag": "ПОДРАБ. +20%",
        "icon_key": "police_siren",
        "accent": "red",
    },
]

CITY_EVENTS_BY_KEY: dict[str, dict[str, str]] = {e["key"]: e for e in CITY_EVENTS}


def _ensure_aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def get_active_city_event(
    world: WorldState, now: datetime | None = None
) -> dict[str, Any]:
    """Return the active city event (admin override if unexpired, else UTC 2h rotation)."""
    cur = now or datetime.now(timezone.utc)
    if (
        world.active_event_key
        and world.active_event_key in CITY_EVENTS_BY_KEY
        and world.active_event_until is not None
        and _ensure_aware(world.active_event_until) > cur
    ):
        ev = CITY_EVENTS_BY_KEY[world.active_event_key]
        rem = int((_ensure_aware(world.active_event_until) - cur).total_seconds())
        return {**ev, "seconds_left": max(0, rem), "is_override": True}

    ts = int(cur.timestamp())
    slot = ts // EVENT_ROTATION_SECONDS
    ev = CITY_EVENTS[slot % len(CITY_EVENTS)]
    next_change = (slot + 1) * EVENT_ROTATION_SECONDS
    return {**ev, "seconds_left": max(0, next_change - ts), "is_override": False}


def get_active_event_key(world: WorldState, now: datetime | None = None) -> str:
    return str(get_active_city_event(world, now)["key"])


def list_available_city_events() -> list[dict[str, str]]:
    return [dict(e) for e in CITY_EVENTS]


def apply_city_event_override(
    world: WorldState, event_key: str | None, duration_minutes: int = 120
) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    if not event_key or event_key == "auto":
        world.active_event_key = None
        world.active_event_until = None
    else:
        if event_key not in CITY_EVENTS_BY_KEY:
            raise ValueError(f"Неизвестный ивент: {event_key}")
        mins = max(10, min(1440, duration_minutes))
        world.active_event_key = event_key
        world.active_event_until = now + timedelta(minutes=mins)
    return get_active_city_event(world, now)
