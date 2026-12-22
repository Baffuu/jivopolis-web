"""Golden Ticket 19:45 club perks, 7-day login streak, NPC orders board, newbie guide & multi-leaderboard."""

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import (
    DailyQuestState,
    LifeEvent,
    MinigameSession,
    User,
    UserFishJournal,
    UserGarage,
    UserPet,
)
from ..game_data import ITEMS, RESOURCES
from .life_service import record_life_event
from .pass_service import advance_weekly_pass
from .user_service import add_inventory_item, award_xp, get_inventory_map

PASS_1945_PRICE_CASH = 1800
PASS_1945_DURATION_DAYS = 7

PASS_1945_PERKS: list[str] = [
    "Бесплатный проезд в метро и трамвае (без траты жетонов)",
    "На 20% быстрее время в пути по городу",
    "Лимит хранения выручки ларька увеличен до 24 часов",
    "+10% к наградам за серию входов, заказы NPC и гид новичка",
    "Неоновая рамка аватара «19:45 Неон» и значок ✦ 19:45 в чате и топе",
    "Золотая акцентная карточка ваших сообщений в ЖивЧате",
]

STREAK_REWARDS: list[dict[str, Any]] = [
    {"day": 1, "money": 60, "xp": 2, "items": {}, "label": "+$60, +2 XP"},
    {"day": 2, "money": 90, "xp": 3, "items": {"apple": 2}, "label": "+$90, 2 яблока"},
    {"day": 3, "money": 120, "xp": 4, "items": {"metrotoken": 2}, "label": "+$120, 2 жетона"},
    {"day": 4, "money": 160, "xp": 5, "items": {"coffee": 1}, "label": "+$160, кофе"},
    {"day": 5, "money": 210, "xp": 6, "items": {"lootbox": 1}, "label": "+$210, лутбокс"},
    {"day": 6, "money": 280, "xp": 8, "items": {"silver_medal": 1}, "label": "+$280, серебро"},
    {"day": 7, "money": 400, "xp": 15, "items": {"lootbox": 2, "alien": 1}, "label": "+$400, 2 лутбокса и маска Пришельца"},
]

ORDER_POOL: list[dict[str, Any]] = [
    {"key": "iron_order", "npc": "Мастер Семён", "item_key": "iron", "qty": 2, "money": 140, "xp": 6},
    {"key": "apple_order", "npc": "Шеф «Енот Кебаба»", "item_key": "apple", "qty": 2, "money": 85, "xp": 4},
    {"key": "cobble_order", "npc": "Дядя Оскар", "item_key": "cobble", "qty": 5, "money": 95, "xp": 4},
    {"key": "seashell_order", "npc": "Агент Лиса", "item_key": "seashell", "qty": 1, "money": 125, "xp": 5},
    {"key": "fish_order", "npc": "Диктор 71.0 FM", "item_key": "blue_fish", "qty": 1, "money": 135, "xp": 6},
    {"key": "milk_order", "npc": "Шеф «Енот Кебаба»", "item_key": "milk", "qty": 1, "money": 90, "xp": 4},
    {"key": "coffee_order", "npc": "Диктор 71.0 FM", "item_key": "coffee", "qty": 1, "money": 120, "xp": 5},
    {"key": "shrimp_order", "npc": "Агент Лиса", "item_key": "shrimp", "qty": 1, "money": 155, "xp": 7},
]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def has_pass_1945(player: User, now: datetime | None = None) -> bool:
    until = getattr(player, "pass_1945_until", None)
    if until is None:
        return False
    ref = now or _utc_now()
    return _ensure_aware(until) > ref


def get_pass_1945_info(player: User) -> dict[str, Any]:
    now = _utc_now()
    active = has_pass_1945(player, now)
    until = getattr(player, "pass_1945_until", None)
    seconds_left = max(0, int((_ensure_aware(until) - now).total_seconds())) if (active and until) else 0
    return {
        "name": "Золотой билет 19:45",
        "active": active,
        "until": _ensure_aware(until).isoformat() if (active and until) else None,
        "seconds_left": seconds_left,
        "days_left": round(seconds_left / 86400.0, 1) if seconds_left else 0,
        "price_cash": PASS_1945_PRICE_CASH,
        "duration_days": PASS_1945_DURATION_DAYS,
        "perks": PASS_1945_PERKS,
    }


async def buy_pass_1945(
    db: AsyncSession, player: User
) -> tuple[User, dict[str, Any], list[str]]:
    if player.balance < PASS_1945_PRICE_CASH:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Для «Золотого билета 19:45» нужно ${PASS_1945_PRICE_CASH}",
        )
    now = _utc_now()
    player.balance -= PASS_1945_PRICE_CASH
    base = (
        _ensure_aware(player.pass_1945_until)
        if has_pass_1945(player, now) and player.pass_1945_until
        else now
    )
    player.pass_1945_until = base + timedelta(days=PASS_1945_DURATION_DAYS)
    msg = f"🎫 Активирован «Золотой билет 19:45» на {PASS_1945_DURATION_DAYS} дней! Метро и трамвай бесплатны, рамка 19:45 открыта."
    record_life_event(db, player.telegram_id, "life", msg)
    await db.commit()
    await db.refresh(player)
    return player, get_pass_1945_info(player), [msg]


# ---------------------------------------------------------------------------
# 7-Day Daily Check-In Streak
# ---------------------------------------------------------------------------


def get_daily_streak_info(player: User) -> dict[str, Any]:
    now = _utc_now()
    today = now.strftime("%Y-%m-%d")
    yesterday = (now - timedelta(days=1)).strftime("%Y-%m-%d")
    claimed_today = player.last_checkin_day == today
    curr = int(player.login_streak or 0)
    if not claimed_today and player.last_checkin_day != yesterday:
        next_day = 1
    else:
        next_day = curr if claimed_today else ((curr % 7) + 1)
    return {
        "claimed_today": claimed_today,
        "streak": curr,
        "next_day": next_day,
        "rewards": STREAK_REWARDS,
    }


async def claim_daily_streak(
    db: AsyncSession, player: User
) -> tuple[User, dict[str, Any], list[str]]:
    now = _utc_now()
    today = now.strftime("%Y-%m-%d")
    yesterday = (now - timedelta(days=1)).strftime("%Y-%m-%d")
    if player.last_checkin_day == today:
        raise HTTPException(status_code=400, detail="Вы уже забрали ежедневную награду сегодня!")

    curr = int(player.login_streak or 0)
    next_streak = (curr + 1) if player.last_checkin_day == yesterday else 1
    reward_day = ((next_streak - 1) % 7) + 1
    rdef = STREAK_REWARDS[reward_day - 1]
    mult = 1.10 if has_pass_1945(player, now) else 1.0
    cash = int(round(int(rdef["money"]) * mult))

    player.login_streak = next_streak
    player.last_checkin_day = today
    player.balance += cash
    await award_xp(db, player, int(rdef["xp"]))
    for ik, q in rdef["items"].items():
        await add_inventory_item(db, player.telegram_id, ik, int(q))
    await advance_weekly_pass(db, player.telegram_id, "social", 1)

    club_note = " (✦ +10% 19:45)" if mult > 1.0 else ""
    msg = f"📅 День {reward_day} подряд! Награда: +${cash}, +{rdef['xp']} XP{club_note} ({rdef['label']})"
    record_life_event(db, player.telegram_id, "quest", msg)
    await db.commit()
    await db.refresh(player)
    return player, get_daily_streak_info(player), [msg]


# ---------------------------------------------------------------------------
# Newbie Onboarding Guide ("Первые шаги")
# ---------------------------------------------------------------------------


async def get_onboarding_guide(db: AsyncSession, player: User) -> dict[str, Any]:
    day_key = _utc_now().strftime("%Y-%m-%d")
    claimed_row = (
        await db.execute(
            select(DailyQuestState).where(
                DailyQuestState.user_id == player.telegram_id,
                DailyQuestState.quest_key == "onboard_bonus",
            )
        )
    ).scalar_one_or_none()
    claimed = bool(claimed_row and claimed_row.claimed)

    events_txt = " ".join(
        (
            await db.execute(
                select(LifeEvent.text)
                .where(LifeEvent.user_id == player.telegram_id)
                .limit(60)
            )
        ).scalars().all()
    ).lower()

    step_walk = "прогул" in events_txt or "нашли" in events_txt or "осматривая" in events_txt
    step_travel = player.current_place != "Вокзальная" or "прибыли в местность" in events_txt
    step_encounter = any(
        w in events_txt for w in ("саксофон", "енот и сын", "трамвай-призрак", "котёнок", "кейс", "жетонов", "owlpizza", "курьер")
    )
    step_work = player.xp >= 5 or player.tower_best_floor > 0 or player.duel_wins > 0

    steps = [
        {"key": "walk", "title": "Прогуляйтесь по улице («Пройтись»)", "done": step_walk},
        {"key": "travel", "title": "Уедьте на любую станцию («Ехать»)", "done": step_travel},
        {"key": "encounter", "title": "Пройдите уличную сценку («Пройтись»)", "done": step_encounter},
        {"key": "work", "title": "Наберите 5 XP (смена, Башня или дуэль)", "done": step_work},
    ]
    all_done = all(s["done"] for s in steps)
    return {
        "steps": steps,
        "done_count": sum(1 for s in steps if s["done"]),
        "total": len(steps),
        "all_done": all_done,
        "claimed": claimed,
        "reward_label": "+$200, +10 XP и Лутбокс",
        "day_key": day_key,
    }


async def claim_onboarding_guide(
    db: AsyncSession, player: User
) -> tuple[User, dict[str, Any], list[str]]:
    guide = await get_onboarding_guide(db, player)
    if guide["claimed"]:
        raise HTTPException(status_code=400, detail="Стартовая награда уже получена")
    if not guide["all_done"]:
        raise HTTPException(status_code=400, detail="Выполните все 4 шага новичка!")

    mult = 1.10 if has_pass_1945(player) else 1.0
    cash = int(round(200 * mult))
    player.balance += cash
    await award_xp(db, player, 10)
    await add_inventory_item(db, player.telegram_id, "lootbox", 1)
    db.add(
        DailyQuestState(
            user_id=player.telegram_id,
            day_key=guide["day_key"],
            quest_key="onboard_bonus",
            progress=4,
            target=4,
            claimed=True,
        )
    )
    msg = f"🎉 «Первые шаги» пройдены! Получено +${cash}, +10 XP и 📦 Лутбокс!"
    record_life_event(db, player.telegram_id, "quest", msg)
    await db.commit()
    await db.refresh(player)
    return player, await get_onboarding_guide(db, player), [msg]


# ---------------------------------------------------------------------------
# City NPC Orders Board (3 daily rotating deliveries)
# ---------------------------------------------------------------------------


def _todays_orders(day_str: str) -> list[dict[str, Any]]:
    seed = sum(ord(ch) for ch in day_str)
    idxs = [(seed + i * 3) % len(ORDER_POOL) for i in range(3)]
    return [ORDER_POOL[i] for i in idxs]


async def get_city_orders(db: AsyncSession, player: User) -> list[dict[str, Any]]:
    day_key = _utc_now().strftime("%Y-%m-%d")
    orders = _todays_orders(day_key)
    inv = await get_inventory_map(db, player.telegram_id)
    qkeys = [f"order_{o['key']}" for o in orders]
    done_rows = (
        await db.execute(
            select(DailyQuestState).where(
                DailyQuestState.user_id == player.telegram_id,
                DailyQuestState.day_key == day_key,
                DailyQuestState.quest_key.in_(qkeys),
            )
        )
    ).scalars().all()
    done_set = {r.quest_key for r in done_rows if r.claimed}
    mult = 1.10 if has_pass_1945(player) else 1.0

    out: list[dict[str, Any]] = []
    for o in orders:
        ik = o["item_key"]
        idef = ITEMS.get(ik)
        rdef = RESOURCES.get(ik)
        name = idef.ru_name if idef else (rdef.ru_name if rdef else ik)
        emoji = idef.emoji if idef else "⛓"
        have = inv.get(ik, 0)
        qk = f"order_{o['key']}"
        out.append(
            {
                "key": o["key"],
                "npc": o["npc"],
                "item_key": ik,
                "item_name": name,
                "emoji": emoji,
                "qty": o["qty"],
                "have": have,
                "money": int(round(o["money"] * mult)),
                "xp": o["xp"],
                "completed": qk in done_set,
                "can_claim": qk not in done_set and have >= o["qty"],
            }
        )
    return out


async def claim_city_order(
    db: AsyncSession, player: User, order_key: str
) -> tuple[User, list[dict[str, Any]], list[str]]:
    day_key = _utc_now().strftime("%Y-%m-%d")
    orders = _todays_orders(day_key)
    odef = next((o for o in orders if o["key"] == order_key), None)
    if odef is None:
        raise HTTPException(status_code=404, detail="Заказ сегодня недоступен")
    qk = f"order_{order_key}"
    existing = (
        await db.execute(
            select(DailyQuestState).where(
                DailyQuestState.user_id == player.telegram_id,
                DailyQuestState.day_key == day_key,
                DailyQuestState.quest_key == qk,
            )
        )
    ).scalar_one_or_none()
    if existing and existing.claimed:
        raise HTTPException(status_code=400, detail="Этот заказ уже сдан сегодня")

    inv = await get_inventory_map(db, player.telegram_id)
    if inv.get(odef["item_key"], 0) < int(odef["qty"]):
        raise HTTPException(status_code=400, detail="В рюкзаке не хватает нужного предмета")

    await add_inventory_item(db, player.telegram_id, odef["item_key"], -int(odef["qty"]))
    mult = 1.10 if has_pass_1945(player) else 1.0
    cash = int(round(int(odef["money"]) * mult))
    player.balance += cash
    await award_xp(db, player, int(odef["xp"]))
    await advance_weekly_pass(db, player.telegram_id, "work", 1)
    if existing is None:
        db.add(
            DailyQuestState(
                user_id=player.telegram_id,
                day_key=day_key,
                quest_key=qk,
                progress=1,
                target=1,
                claimed=True,
            )
        )
    else:
        existing.claimed = True
    msg = f"📦 Заказ для «{odef['npc']}» выполнен: +${cash}, +{odef['xp']} XP!"
    record_life_event(db, player.telegram_id, "quest", msg)
    await db.commit()
    await db.refresh(player)
    return player, await get_city_orders(db, player), [msg]


# ---------------------------------------------------------------------------
# Expanded Multi-Category Leaderboard ("ЗверьФорбс")
# ---------------------------------------------------------------------------


async def get_multi_leaderboard(
    db: AsyncSession, category: str = "balance", limit: int = 12
) -> list[dict[str, Any]]:
    now = _utc_now()
    if category == "fish":
        rows = (
            await db.execute(
                select(User, UserFishJournal)
                .join(UserFishJournal, UserFishJournal.user_id == User.telegram_id)
                .where(User.is_banned.is_(False), User.profile_type == "public")
            )
        ).all()
        scored = [
            (u, sum((j.catches_json or {}).values()), len(j.catches_json or {}))
            for u, j in rows
        ]
        scored.sort(key=lambda x: (x[2], x[1], x[0].level), reverse=True)
        return [
            {
                "telegram_id": u.telegram_id,
                "nickname": u.nickname,
                "race": u.race,
                "level": u.level,
                "is_club": has_pass_1945(u, now),
                "metric_label": f"{uniq} видов · {tot} шт.",
                "value": tot,
            }
            for u, tot, uniq in scored[:limit]
        ]

    if category == "taxi":
        rows = (
            await db.execute(
                select(User, UserGarage)
                .join(UserGarage, UserGarage.user_id == User.telegram_id)
                .where(User.is_banned.is_(False), User.profile_type == "public", UserGarage.rides_done > 0)
                .order_by(desc(UserGarage.rides_done), desc(User.level))
                .limit(limit)
            )
        ).all()
        return [
            {
                "telegram_id": u.telegram_id,
                "nickname": u.nickname,
                "race": u.race,
                "level": u.level,
                "is_club": has_pass_1945(u, now),
                "metric_label": f"{g.rides_done} рейсов",
                "value": g.rides_done,
            }
            for u, g in rows
        ]

    order_col = {
        "tower": User.tower_best_floor,
        "duels": User.duel_wins,
    }.get(category, User.balance)
    users = (
        await db.execute(
            select(User)
            .where(User.is_banned.is_(False), User.profile_type == "public")
            .order_by(desc(order_col), desc(User.level))
            .limit(limit)
        )
    ).scalars().all()
    return [
        {
            "telegram_id": u.telegram_id,
            "nickname": u.nickname,
            "race": u.race,
            "level": u.level,
            "is_club": has_pass_1945(u, now),
            "metric_label": (
                f"{u.tower_best_floor} эт."
                if category == "tower"
                else f"{u.duel_wins} побед"
                if category == "duels"
                else f"${u.balance:,}"
            ),
            "value": (
                u.tower_best_floor
                if category == "tower"
                else u.duel_wins
                if category == "duels"
                else u.balance
            ),
        }
        for u in users
    ]
