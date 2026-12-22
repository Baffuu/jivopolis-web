import base64
from collections import deque
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import random
import secrets
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import get_settings
from ..db.models import ConsumedQuizNonce, CryptoRate, User, UserCooldown
from ..game_data import ITEMS, RESOURCES, TRAM_ROUTE
from ..game_data.quizzes import COUNTRIES_AND_CAPITALS
from .city_events_service import get_active_event_key
from .life_service import advance_daily_quest, record_life_event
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
from .weather_service import Weather, apply_weather_damage, parse_weather

_CONSUMED_QUIZ_NONCES: deque[str] = deque(maxlen=2000)


def _check_not_in_transit(player: User) -> None:
    if player.travel_finishes_at is not None and player.travel_destination:
        if _ensure_aware(player.travel_finishes_at) > datetime.now(timezone.utc):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Вы находитесь в пути — дождитесь прибытия",
            )


async def _set_or_extend_cooldown(
    db: AsyncSession, user_id: int, action_key: str, seconds: int
) -> None:
    now = datetime.now(timezone.utc)
    new_ready = now + timedelta(seconds=seconds)
    row = (
        await db.execute(
            select(UserCooldown).where(
                UserCooldown.user_id == user_id,
                UserCooldown.action_key == action_key,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        db.add(UserCooldown(user_id=user_id, action_key=action_key, ready_at=new_ready))
    else:
        existing = _ensure_aware(row.ready_at)
        row.ready_at = max(existing, new_ready)

RARE_MASKS = ["cactus"]
EPIC_MASKS = ["tulip", "moyai", "penguin"]
LEGENDARY_MASKS = ["fan"]


def _ensure_aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


async def _get_cooldowns_map(
    db: AsyncSession, user_id: int
) -> dict[str, datetime]:
    rows = (
        await db.execute(
            select(UserCooldown).where(UserCooldown.user_id == user_id)
        )
    ).scalars().all()
    return {r.action_key: _ensure_aware(r.ready_at) for r in rows}


async def _check_and_set_cooldown(
    db: AsyncSession, user_id: int, action_key: str, seconds: int
) -> None:
    now = datetime.now(timezone.utc)
    row = (
        await db.execute(
            select(UserCooldown).where(
                UserCooldown.user_id == user_id,
                UserCooldown.action_key == action_key,
            )
        )
    ).scalar_one_or_none()
    if row is not None:
        ready = _ensure_aware(row.ready_at)
        if ready > now:
            rem = int((ready - now).total_seconds())
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Подождите ещё {rem} сек. перед следующим действием",
            )
        row.ready_at = now + timedelta(seconds=seconds)
    else:
        db.add(
            UserCooldown(
                user_id=user_id,
                action_key=action_key,
                ready_at=now + timedelta(seconds=seconds),
            )
        )


async def _reset_gears_if_needed(db: AsyncSession, player: User) -> bool:
    now = datetime.now(timezone.utc)
    row = (
        await db.execute(
            select(UserCooldown).where(
                UserCooldown.user_id == player.telegram_id,
                UserCooldown.action_key == "gears_reset",
            )
        )
    ).scalar_one_or_none()
    if row is None:
        db.add(
            UserCooldown(
                user_id=player.telegram_id,
                action_key="gears_reset",
                ready_at=now + timedelta(hours=24),
            )
        )
        return True
    elif _ensure_aware(row.ready_at) <= now:
        player.gears_today = 0
        row.ready_at = now + timedelta(hours=24)
        return True
    return False


def _quiz_secret() -> bytes:
    settings = get_settings()
    raw = settings.bot_token or "jivopolis-dev-quiz-secret"
    return raw.encode("utf-8")


def _sign_quiz_token(payload: dict[str, Any]) -> str:
    body = base64.urlsafe_b64encode(
        json.dumps(payload, separators=(",", ":")).encode("utf-8")
    ).decode("ascii")
    sig = hmac.new(_quiz_secret(), body.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{body}.{sig}"


def _verify_quiz_token(token: str) -> dict[str, Any]:
    try:
        body, sig = token.split(".", 1)
        expected = hmac.new(
            _quiz_secret(), body.encode("ascii"), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(sig, expected):
            raise ValueError("bad sig")
        return json.loads(base64.urlsafe_b64decode(body.encode("ascii")).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Некорректный токен задания",
        ) from exc


async def get_activities_status(
    db: AsyncSession,
    player: User,
    *,
    preloaded_inv: dict[str, int] | None = None,
) -> dict[str, Any]:
    cds = await _get_cooldowns_map(db, player.telegram_id)
    now = datetime.now(timezone.utc)
    dirty = False
    reset_at = cds.get("gears_reset")
    if reset_at is None:
        db.add(
            UserCooldown(
                user_id=player.telegram_id,
                action_key="gears_reset",
                ready_at=now + timedelta(hours=24),
            )
        )
        dirty = True
    elif reset_at <= now:
        dirty = await _reset_gears_if_needed(db, player)
    if player.delivery_deadline_at and _ensure_aware(player.delivery_deadline_at) <= now:
        player.delivery_place = None
        player.delivery_deadline_at = None
        dirty = True
    if dirty:
        await db.commit()

    inv = preloaded_inv if preloaded_inv is not None else await get_inventory_map(db, player.telegram_id)

    def rem_sec(key: str) -> int:
        dt = cds.get(key)
        if dt is None or dt <= now:
            return 0
        return int((dt - now).total_seconds())

    return {
        "current_place": player.current_place,
        "gears_today": player.gears_today,
        "gears_limit": 10,
        "inventory_counts": {
            "cow": inv.get("cow", 0),
            "milk": inv.get("milk", 0),
            "pickaxe": inv.get("pickaxe", 0),
            "fishing_rod": inv.get("fishing_rod", 0),
            "cobble": inv.get("cobble", 0),
            "lootbox": inv.get("lootbox", 0),
            "gun": inv.get("gun", 0),
            "bomb": inv.get("bomb", 0),
            "vest": inv.get("vest", 0),
            "poison": inv.get("poison", 0),
            "ninja": inv.get("ninja", 0),
            "pill": inv.get("pill", 0),
            "brick": inv.get("brick", 0),
            "window": inv.get("window", 0),
            "door": inv.get("door", 0),
            "shrimp": inv.get("shrimp", 0),
            "radio": inv.get("radio", 0),
            "phone": inv.get("phone", 0),
        },
        "cooldowns": {
            "milk": rem_sec("milk"),
            "mine": rem_sec("mine"),
            "proc": rem_sec("proc"),
            "fish": rem_sec("fish"),
            "math": rem_sec("math"),
            "geo": rem_sec("geo"),
            "box": rem_sec("box"),
            "gameclub": rem_sec("gameclub"),
            "owlpizza": rem_sec("owlpizza"),
            "rob_bank": rem_sec("rob_bank"),
            "odd_job": rem_sec("odd_job"),
            "explore": rem_sec("explore"),
            "encounter": rem_sec("encounter"),
            "arena": rem_sec("arena"),
            "pvp_attack": rem_sec("pvp_attack"),
        },
        "delivery": {
            "place": player.delivery_place,
            "deadline_at": player.delivery_deadline_at.isoformat()
            if player.delivery_deadline_at
            else None,
        },
    }


async def milk_cow(db: AsyncSession, player: User) -> tuple[User, list[str]]:
    _check_not_in_transit(player)
    if player.current_place != "Роща":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Ферма находится в местности Роща")
    inv = await get_inventory_map(db, player.telegram_id)
    cows = inv.get("cow", 0)
    if cows < 1:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="У вас нет коровы 🐄 (продаётся в Зоопарке)")
    await _check_and_set_cooldown(db, player.telegram_id, "milk", 45)
    yield_qty = 2 if cows >= 3 else 1
    await add_inventory_item(db, player.telegram_id, "milk", yield_qty)
    msg = (
        f"🥛 Корова дала {yield_qty} стакан(а) свежего молока и осталась пастись в хозяйстве!"
        if cows >= 3
        else "🥛 Вы подоили свою корову и получили стакан свежего молока! (корова осталась в стаде)"
    )
    await advance_daily_quest(db, player.telegram_id, "work_shift", 1)
    record_life_event(db, player.telegram_id, "life", msg)
    await db.commit()
    await db.refresh(player)
    return player, [msg]


async def go_mining(db: AsyncSession, player: User) -> tuple[User, list[str]]:
    _check_not_in_transit(player)
    if player.current_place != "Посёлок Горный":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Шахта находится в Посёлке Горный")
    await _check_and_set_cooldown(db, player.telegram_id, "mine", 120)
    await add_inventory_item(db, player.telegram_id, "pickaxe", -1)

    loot: list[str] = []
    world = await ensure_world_initialized(db)
    gold_vein = get_active_event_key(world) == "gold_vein"
    dog_bonus = 1.2 if player.race == "🐶" else 1.0
    event_bonus = 1.35 if gold_vein else 1.0
    for key, res in RESOURCES.items():
        if res.chance > 0 and random.uniform(0, 1) < min(0.95, res.chance * dog_bonus * event_bonus):
            amount = random.randint(1, res.maximum)
            await add_inventory_item(db, player.telegram_id, key, amount)
            loot.append(f"{res.ru_name} x{amount}")

    points = random.randint(2, 4)
    await award_xp(db, player, points)
    vein_note = ""
    if gold_vein:
        vein_cash = random.randint(4, 10)
        player.balance += vein_cash
        vein_note = f" +${vein_cash} (Золотая жила!)"

    events = (
        [f"⛏ Добыча в шахте: {', '.join(loot)}{vein_note} (+{points} XP)"]
        if loot
        else [f"😓 В этот раз в шахте ничего не нашлось{vein_note} (+{points} XP)"]
    )
    await advance_daily_quest(db, player.telegram_id, "work_shift", 1)
    record_life_event(db, player.telegram_id, "life", events[0])
    await db.commit()
    await db.refresh(player)
    return player, events


async def process_resources(db: AsyncSession, player: User) -> tuple[User, list[str]]:
    _check_not_in_transit(player)
    if player.current_place != "Уголь":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Завод переработки находится в местности Уголь")
    if player.balance < 10:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Нужно $10 для переработки")

    await _check_and_set_cooldown(db, player.telegram_id, "proc", 120)
    await add_inventory_item(db, player.telegram_id, "cobble", -20)
    player.balance -= 10

    coal = random.randint(1, 10)
    await add_inventory_item(db, player.telegram_id, "coal", coal)
    parts = [f"Уголь x{coal}"]

    iron = random.randint(0, 5)
    if iron > 0:
        await add_inventory_item(db, player.telegram_id, "iron", iron)
        parts.append(f"Железо x{iron}")

    events: list[str] = []
    if random.randint(1, 15) == 1:
        await add_inventory_item(db, player.telegram_id, "gold", 1)
        parts.append("Золото x1")
        events.extend(
            format_achievement_events(
                await unlock_achievement(db, player, "proc_achieve")
            )
        )

    points = random.randint(1, 2)
    await award_xp(db, player, points)
    events.insert(0, f"🏭 Переработано 20 булыжника: {', '.join(parts)} (+{points} XP)")

    await db.commit()
    await db.refresh(player)
    return player, events


async def go_fishing(db: AsyncSession, player: User) -> tuple[User, list[str]]:
    _check_not_in_transit(player)
    if player.current_place != "Морской":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Рыболовная тоня находится в местности Морской")
    await _check_and_set_cooldown(db, player.telegram_id, "fish", 60)
    await add_inventory_item(db, player.telegram_id, "fishing_rod", -1)

    world = await ensure_world_initialized(db)
    fishing_boom = get_active_event_key(world) == "fishing_boom"
    weather = parse_weather(world.weather_code, 0)
    upper_bound = {
        Weather.SUNNY: 0.9,
        Weather.RAINING: 0.75,
        Weather.THUNDERSTORM: 0.6,
        Weather.HURRICANE: 0.5,
    }.get(weather, 1.0)
    if fishing_boom:
        upper_bound = max(0.35, upper_bound * 0.67)

    caught: list[str] = []
    events: list[str] = []
    candidates: list[tuple[str, Any, float]] = []
    for key, item in ITEMS.items():
        if "FISHING" not in item.tags:
            continue
        chance_tag = next((t for t in item.tags if t.startswith("CHANCE_")), None)
        if not chance_tag:
            continue
        chance = float(chance_tag.replace("CHANCE_", "")) / 100.0
        candidates.append((key, item, chance))
    bite_prob = min(0.92, (0.62 if not fishing_boom else 0.80) * (0.90 / max(0.35, upper_bound)))
    if candidates and random.random() < min(0.92, 0.70 + (0.90 - upper_bound) * 0.35):
        weights = [c[2] for c in candidates]
        picks = random.choices(candidates, weights=weights, k=2 if (fishing_boom and random.random() < 0.25) else 1)
        for key, item, _ in picks:
            await add_inventory_item(db, player.telegram_id, key, 1)
            from .expansion_service import record_fish_catch

            await record_fish_catch(db, player.telegram_id, key)
            caught.append(f"{item.emoji} {item.ru_name}")
            if key == "seashell":
                events.extend(
                    format_achievement_events(
                        await increment_achievement_progress(db, player, "fish_achieve", 1)
                    )
                )

    points = random.randint(1, 2)
    await award_xp(db, player, points)

    header = (
        f"🎣 Улов: {', '.join(caught)} (+{points} XP)"
        if caught
        else f"😓 На этот раз ничего не клюнуло (+{points} XP)"
    )
    events.insert(0, header)
    events.extend(await apply_weather_damage(db, player))
    await advance_daily_quest(db, player.telegram_id, "work_shift", 1)
    record_life_event(db, player.telegram_id, "life", header)

    await db.commit()
    await db.refresh(player)
    return player, events


async def cast_fishing_qte(db: AsyncSession, player: User) -> dict[str, Any]:
    """Start real-time interactive QTE fishing cast with bite reaction window."""
    _check_not_in_transit(player)
    if player.current_place != "Морской":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Рыболовная тоня находится в местности Морской")
    await _check_and_set_cooldown(db, player.telegram_id, "fish", 60)
    await add_inventory_item(db, player.telegram_id, "fishing_rod", -1)

    bite_delay_ms = random.randint(2200, 3800)
    window_ms = 3500 if player.race == "🐸" else 3000
    now = datetime.now(timezone.utc)
    bite_at = now.timestamp() + bite_delay_ms / 1000.0
    expire_at = bite_at + window_ms / 1000.0 + 1.0  # slight network tolerance

    token = _sign_quiz_token(
        {
            "uid": player.telegram_id,
            "kind": "fish_qte",
            "bite": bite_at,
            "exp": expire_at,
            "nonce": secrets.token_hex(8),
        }
    )
    await db.commit()
    return {
        "cast_token": token,
        "bite_delay_ms": bite_delay_ms,
        "window_ms": window_ms,
    }


async def pull_fishing_qte(
    db: AsyncSession, player: User, cast_token: str, timed_out: bool = False
) -> tuple[User, bool, list[str]]:
    """Resolve the QTE bite reaction window and award storm-modified loot."""
    _check_not_in_transit(player)
    payload = _verify_quiz_token(cast_token)
    if payload.get("kind") != "fish_qte" or payload.get("uid") != player.telegram_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Некорректный токен поклёвки")
    nonce = str(payload.get("nonce", ""))
    if await db.get(ConsumedQuizNonce, nonce):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Этот заброс уже завершён")
    db.add(ConsumedQuizNonce(nonce=nonce))

    now_ts = datetime.now(timezone.utc).timestamp()
    bite_ts = float(payload.get("bite", 0))
    exp_ts = float(payload.get("exp", 0))

    if timed_out or now_ts > exp_ts:
        events = ["🐟 Эх, пока вы зевали — добыча сорвалась и уплыла!"]
        events.extend(await apply_weather_damage(db, player))
        record_life_event(db, player.telegram_id, "life", events[0])
        await db.commit()
        await db.refresh(player)
        return player, False, events

    if now_ts + 0.5 < bite_ts:
        events = ["🎣 Потянули слишком рано! Рыба испугалась и уплыла."]
        record_life_event(db, player.telegram_id, "life", events[0])
        await db.commit()
        await db.refresh(player)
        return player, False, events

    world = await ensure_world_initialized(db)
    fishing_boom = get_active_event_key(world) == "fishing_boom"
    weather = parse_weather(world.weather_code, 0)
    upper_bound = {
        Weather.SUNNY: 0.85,
        Weather.RAINING: 0.70,
        Weather.THUNDERSTORM: 0.55,
        Weather.HURRICANE: 0.45,
    }.get(weather, 0.90)
    if player.race == "🐸":
        upper_bound = max(0.4, upper_bound - 0.1)
    if fishing_boom:
        upper_bound = max(0.35, upper_bound * 0.67)

    caught: list[str] = []
    events: list[str] = []
    candidates: list[tuple[str, Any, float]] = []
    for key, item in ITEMS.items():
        if "FISHING" not in item.tags:
            continue
        chance_tag = next((t for t in item.tags if t.startswith("CHANCE_")), None)
        if not chance_tag:
            continue
        chance = float(chance_tag.replace("CHANCE_", "")) / 100.0
        candidates.append((key, item, chance))
    qte_catch_prob = min(0.95, 0.85 + (0.85 - upper_bound) * 0.30)
    if candidates and random.random() < qte_catch_prob:
        weights = [c[2] for c in candidates]
        bonus_pick = 2 if ((fishing_boom or weather in (Weather.THUNDERSTORM, Weather.HURRICANE)) and random.random() < 0.20) else 1
        picks = random.choices(candidates, weights=weights, k=bonus_pick)
        for key, item, _ in picks:
            await add_inventory_item(db, player.telegram_id, key, 1)
            from .expansion_service import record_fish_catch

            await record_fish_catch(db, player.telegram_id, key)
            caught.append(f"{item.emoji} {item.ru_name}")
            if key == "seashell":
                events.extend(
                    format_achievement_events(
                        await increment_achievement_progress(db, player, "fish_achieve", 1)
                    )
                )

    points = random.randint(1, 3)
    await award_xp(db, player, points)
    header = (
        f"🎣 Удачная подсечка! Улов: {', '.join(caught)} (+{points} XP)"
        if caught
        else f"🥾 Вытащили старый сапог… Зато опыта прибавилось (+{points} XP)!"
    )
    events.insert(0, header)
    events.extend(await apply_weather_damage(db, player))
    await advance_daily_quest(db, player.telegram_id, "work_shift", 1)
    record_life_event(db, player.telegram_id, "life", header)
    await db.commit()
    await db.refresh(player)
    return player, True, events


async def start_owlpizza_job(db: AsyncSession, player: User) -> tuple[User, list[str]]:
    _check_not_in_transit(player)
    if player.current_place != "Жодино":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Пиццерия находится в Жодино")
    now = datetime.now(timezone.utc)
    if player.delivery_deadline_at and _ensure_aware(player.delivery_deadline_at) > now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"У вас уже есть активный заказ в «{player.delivery_place}»")

    await _check_and_set_cooldown(db, player.telegram_id, "owlpizza", 7200)
    zhodino_idx = TRAM_ROUTE.index("Жодино")
    diff = random.randint(2, 6) * random.choice([1, -1])
    dest = TRAM_ROUTE[zhodino_idx + diff]
    player.delivery_place = dest
    player.delivery_deadline_at = now + timedelta(minutes=7)

    await db.commit()
    await db.refresh(player)
    return player, [f"🛵 Заказ принят! Доставьте пиццу в «{dest}» за 7 минут!"]


async def start_quiz(
    db: AsyncSession, player: User, game: str
) -> dict[str, Any]:
    _check_not_in_transit(player)
    if player.balance < 3:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Нужно минимум $3 на балансе для игры")

    now = datetime.now(timezone.utc)
    await _reset_gears_if_needed(db, player)
    cds = await _get_cooldowns_map(db, player.telegram_id)

    if game == "gears":
        if player.current_place not in ("Борисовский завод", "Котайский электрозавод"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Завод находится в местностях Борисовский завод или Котайский электрозавод")
        if player.gears_today >= 10:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="В Шестерёнки можно играть не более 10 раз в день")
        player.gears_today += 1
        direction = random.choice(["left", "right"])
        arrow = "↩" if direction == "left" else "↪"
        amount = random.randint(2, 7)
        correct = direction if amount % 2 == 1 else ("left" if direction == "right" else "right")
        question = f"В какую сторону будет вращаться белый круг?\n{arrow}{'⚙' * amount}⚪"
        options = [
            {"value": "left", "label": "↩ Против часовой"},
            {"value": "right", "label": "↪ По часовой"},
        ]
        duration = 12
        reward_text = "+$6 за верный ответ (штраф -$3)"
    elif game == "math":
        if player.current_place not in ("Борисовская гимназия", "Средняя школа Смиловичей"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Математика доступна в Борисовской гимназии и Школе Смиловичей")
        if (cd := cds.get("math")) and cd > now:
            rem = int((cd - now).total_seconds())
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Штрафной перерыв ещё {rem // 60} мин.")
        n1 = random.randint(25, 300)
        n2 = random.randint(25, 300)
        op = random.choice(["+", "-"])
        real_ans = n1 + n2 if op == "+" else n1 - n2
        if random.random() < 0.4:
            suggestion = real_ans
        else:
            offset = random.choice([-1, 1]) * random.randint(1, 25)
            suggestion = real_ans + offset
        correct = "yes" if suggestion == real_ans else "no"
        question = f"Верно ли утверждение?\n{n1} {op} {n2} = {suggestion}"
        options = [{"value": "yes", "label": "Да"}, {"value": "no", "label": "Нет"}]
        duration = 12
        reward_text = "+4 XP за верный ответ (штраф -$3 и бан 4ч)"
    elif game == "geo":
        if player.current_place != "Университет":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="География доступна в местности Университет")
        if (cd := cds.get("geo")) and cd > now:
            rem = int((cd - now).total_seconds())
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Штрафной перерыв ещё {rem // 60} мин.")
        idx = random.randint(0, len(COUNTRIES_AND_CAPITALS) - 1)
        if random.random() < 0.45:
            cap_idx = idx
        else:
            lo = max(0, idx - 6)
            hi = min(len(COUNTRIES_AND_CAPITALS) - 1, idx + 6)
            cap_idx = random.randint(lo, hi)
        country, _ = COUNTRIES_AND_CAPITALS[idx]
        _, capital = COUNTRIES_AND_CAPITALS[cap_idx]
        correct = "yes" if idx == cap_idx else "no"
        question = f"Верно ли, что столица государства {country} — {capital}?"
        options = [{"value": "yes", "label": "Да"}, {"value": "no", "label": "Нет"}]
        duration = 10
        reward_text = "+4 XP за верный ответ (штраф -$3 и бан 4ч)"
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Неизвестная мини-игра")

    await db.commit()
    expires_at = now + timedelta(seconds=duration)
    token = _sign_quiz_token(
        {
            "uid": player.telegram_id,
            "game": game,
            "ans": correct,
            "exp": expires_at.timestamp(),
            "nonce": secrets.token_hex(8),
        }
    )
    return {
        "game": game,
        "token": token,
        "question": question,
        "options": options,
        "duration_seconds": duration,
        "expires_at": expires_at.isoformat(),
        "reward_text": reward_text,
    }


async def answer_quiz(
    db: AsyncSession, player: User, token: str, answer: str
) -> tuple[User, bool, list[str]]:
    _check_not_in_transit(player)
    payload = _verify_quiz_token(token)
    if payload.get("uid") != player.telegram_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Чужое задание")

    nonce = str(payload.get("nonce", ""))
    already = await db.get(ConsumedQuizNonce, nonce)
    if already is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Ответ на это задание уже засчитан")
    db.add(ConsumedQuizNonce(nonce=nonce))

    now_dt = datetime.now(timezone.utc)
    now = now_dt.timestamp()
    game = str(payload.get("game"))

    is_timely = now <= float(payload.get("exp", 0))
    is_correct = is_timely and (answer == payload.get("ans"))

    if is_correct:
        if game in ("math", "geo"):
            cds = await _get_cooldowns_map(db, player.telegram_id)
            if (cd := cds.get(game)) and cd > now_dt:
                await db.commit()
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Вы отстранены от этой викторины на 4 часа за прошлую ошибку",
                )
        if game == "gears":
            player.balance += 6
            bonus_xp = 1 if player.race == "🦉" else 0
            if bonus_xp:
                await award_xp(db, player, bonus_xp)
                events = ["✅ Верно! Получено +$6 (+1 XP совы)"]
            else:
                events = ["✅ Верно! Получено +$6"]
        else:
            xp_gain = 5 if player.race == "🦉" else 4
            await award_xp(db, player, xp_gain)
            events = [f"✅ Верно! Получено +{xp_gain} XP"]
        await advance_daily_quest(db, player.telegram_id, "work_shift", 1)
    else:
        player.balance = max(0, player.balance - 3)
        reason = "Время вышло!" if not is_timely else "Неверный ответ!"
        if game in ("math", "geo"):
            await _set_or_extend_cooldown(db, player.telegram_id, game, 4 * 3600)
            events = [f"❌ {reason} Штраф -$3 и перерыв 4 часа."]
        else:
            events = [f"❌ {reason} Штраф -$3."]

    record_life_event(db, player.telegram_id, "life", events[0])
    await db.commit()
    await db.refresh(player)
    return player, is_correct, events


async def open_lootbox(db: AsyncSession, player: User) -> tuple[User, list[str]]:
    now = datetime.now(timezone.utc)
    cds = await _get_cooldowns_map(db, player.telegram_id)
    box_ready = cds.get("box")

    if box_ready is None or box_ready <= now:
        # Use free daily mailbox check
        row = (
            await db.execute(
                select(UserCooldown).where(
                    UserCooldown.user_id == player.telegram_id,
                    UserCooldown.action_key == "box",
                )
            )
        ).scalar_one_or_none()
        next_ready = now + timedelta(hours=24)
        if row is None:
            db.add(UserCooldown(user_id=player.telegram_id, action_key="box", ready_at=next_ready))
        else:
            row.ready_at = next_ready
    else:
        # Spend a lootbox from inventory
        inv = await get_inventory_map(db, player.telegram_id)
        if inv.get("lootbox", 0) < 1:
            rem = int((box_ready - now).total_seconds())
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Нет лутбоксов! Ежедневный ящик откроется через {rem // 3600} ч. {(rem % 3600) // 60} мин.",
            )
        await add_inventory_item(db, player.telegram_id, "lootbox", -1)

    roll = random.randint(1, 100)
    if roll < 50:
        amount = random.randint(1, 14)
        player.balance += amount
        msg = f"📤 На дне ящика лежала пачка денег: +${amount}"
    elif roll < 60:
        amount = random.randint(20, 60)
        player.balance += amount
        msg = f"🤩 Крупный куш из лутбокса: +${amount}"
    elif roll < 65:
        steal = random.randint(1, 4)
        player.balance = max(0, player.balance - steal)
        msg = f"💩 Из ящика вылез Большой Шлёпа и украл ${steal}!"
    elif roll < 70:
        msg = "🧌 Из ящика вылез гном, поблагодарил за ночлег и ушёл."
    elif roll < 75:
        robber_keys = [k for k, v in ITEMS.items() if v.type == "robber"]
        picked = random.choice(robber_keys)
        await add_inventory_item(db, player.telegram_id, picked, 1)
        msg = f"👿 Нелегальная посылка: {ITEMS[picked].emoji} {ITEMS[picked].ru_name}"
    elif roll < 80:
        crypto_keys = [k for k, v in ITEMS.items() if v.type == "crypto"]
        picked = random.choice(crypto_keys)
        await add_inventory_item(db, player.telegram_id, picked, 1)
        msg = f"📼 Флешка с криптой: {ITEMS[picked].emoji} {ITEMS[picked].ru_name}"
    elif roll < 95:
        picked = random.choice(["fox", "wolf", "hamster"])
        await add_inventory_item(db, player.telegram_id, picked, 1)
        msg = f"🎭 Маска из ящика: {ITEMS[picked].emoji} {ITEMS[picked].ru_name}"
    else:
        sub = random.randint(1, 100)
        if sub <= 70:
            picked = random.choice(RARE_MASKS)
        elif sub <= 90:
            picked = random.choice(EPIC_MASKS)
        else:
            picked = random.choice(LEGENDARY_MASKS)
        await add_inventory_item(db, player.telegram_id, picked, 1)
        msg = f"✨ Редкая находка: {ITEMS[picked].emoji} {ITEMS[picked].ru_name}"

    await db.commit()
    await db.refresh(player)
    return player, [msg]


async def spin_casino(db: AsyncSession, player: User) -> tuple[User, dict[str, Any], list[str]]:
    if player.balance < 2:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Недостаточно денег (ставка $2)")

    await _check_and_set_cooldown(db, player.telegram_id, "gameclub", 10)
    world = await ensure_world_initialized(db)
    player.balance -= 2
    world.treasury += 2

    roll = random.randint(1, 64)
    prize = 0
    jackpot = False
    events: list[str] = []

    if roll == 1:
        prize = random.randint(14, 16)
    elif roll in (22, 43):
        prize = random.randint(24, 28)
    elif roll == 64:
        prize = random.randint(50, 56)
        jackpot = True

    if prize > 0:
        if world.treasury < prize:
            events.append("😞 В казне игрового клуба не осталось денег на выплату выигрыша!")
            prize = 0
            jackpot = False
        else:
            world.treasury -= prize
            player.balance += prize
            if jackpot:
                player.total_jackpots += 1
                events.append(f"🎊 ДЖЕКПОТ! Вы выиграли +${prize}!")
                record_life_event(
                    db,
                    None,
                    "city",
                    f"🎰 Грандиозная удача: {player.nickname} сорвал джекпот +${prize} в Игровом клубе!",
                )
                events.extend(
                    format_achievement_events(
                        await unlock_achievement(db, player, "luck_achieve")
                    )
                )
                events.extend(
                    format_achievement_events(
                        await increment_achievement_progress(db, player, "jackpot_achieve", 1)
                    )
                )
            else:
                events.append(f"🎉 Выигрыш в автомате: +${prize}!")
                record_life_event(db, player.telegram_id, "life", events[-1])
    else:
        events.append("🎰 Мимо! Повезёт в следующий раз.")

    await db.commit()
    await db.refresh(player)
    return player, {"roll": roll, "prize": prize, "jackpot": jackpot}, events


MUSEUM_LORE_FACTS: tuple[str, ...] = (
    "📜 В 2019 году основатели Живополиса проложили первую линию метро от Крайнего Севера до Вокзальной.",
    "🚂 Пригородные поезда изначально возили только руду из Агзамогорска и Глинянки на завод Уголь.",
    "🦆 Торговцы Остинта когда-то обменивали сапфиры на домашние багеты — так родилась Лавка дяди Оскара.",
    "🎭 Все звериные маски Живополиса вырезаются вручную мастерами Зоопарка и Ботанического сада.",
    "🍕 Пиццерия Жодино доставляла заказы даже через метель — рекорд маршрута составил 6 минут 40 секунд.",
    "📻 Дикторы радио 71.0 FM вещают из секретной студии на углу Админской улицы и Площади Админов.",
)

DEV_QUOTES: tuple[str, ...] = (
    "☕ На Админской улице пахнет свежим кофе и компиляцией без ворнингов.",
    "🐈 Кто-то нарисовал мелом на асфальте кота в карнавальной маске и подписал «71.0 FM».",
    "💻 Разработчики спорят у скамейки: что круче — 100% точность рулетки или живой голос диктора.",
    "🎹 Из открытого окна доносится синтезаторный джингл вечернего выпуска новостей Живополиса.",
)


async def visit_special_location(
    db: AsyncSession, player: User, location_key: str
) -> tuple[User, list[str]]:
    """Handle interactive visits to Exchange Center, Admin Street, Med Institute, and History Museum."""
    _check_not_in_transit(player)
    now = datetime.now(timezone.utc)

    if location_key == "med_institute":
        if player.current_place != "Котайский Мединститут":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Вы не в Котайском Мединституте")
        await _check_and_set_cooldown(db, player.telegram_id, "visit_med_institute", 20 * 60)
        fee = 0 if player.health < 40 else 3
        if fee > 0 and player.balance < fee:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Нужно ${fee} за медосмотр")
        player.balance -= fee
        player.health = min(100, player.health + 20)
        await award_xp(db, player, 1)
        fee_note = "бесплатно по льготе" if fee == 0 else f"за ${fee}"
        msg = f"🩺 Вы прошли медосмотр {fee_note}: +20 ❤️, +1 XP!"
    elif location_key == "history_museum":
        if player.current_place not in ("Историческая", "Живополисский музей"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Музей находится на остановках Историческая и Живополисский музей")
        await _check_and_set_cooldown(db, player.telegram_id, "visit_history_museum", 45 * 60)
        await award_xp(db, player, 2)
        fact = random.choice(MUSEUM_LORE_FACTS)
        msg = f"🏛 {fact} (+2 XP)"
    elif location_key == "exchange_center":
        if player.current_place != "Площадь Админов":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Биржа находится на Площади Админов")
        await _check_and_set_cooldown(db, player.telegram_id, "visit_exchange_center", 30 * 60)
        rates = (await db.execute(select(CryptoRate).order_by(CryptoRate.crypto_key))).scalars().all()
        await award_xp(db, player, 1)
        if rates:
            primary = rates[0]
            prev = primary.prev_value or primary.current_value
            trend = "📈 рост" if primary.current_value >= prev else "📉 коррекция"
            summary = ", ".join(f"{r.crypto_key.upper()}: ${r.current_value}" for r in rates[:3])
            msg = f"📊 Бюллетень биржи ({trend}): {summary}. +1 XP"
        else:
            msg = "📊 Бюллетень биржи: торги открыты, +1 XP"
    elif location_key == "admin_street":
        if player.current_place != "Админская улица":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Прогулка доступна на Админской улице")
        await _check_and_set_cooldown(db, player.telegram_id, "visit_admin_street", 30 * 60)
        await award_xp(db, player, 1)
        msg = f"{random.choice(DEV_QUOTES)} (+1 XP)"
    else:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Локация не найдена")

    record_life_event(db, player.telegram_id, "life", msg)
    await db.commit()
    await db.refresh(player)
    return player, [msg]
