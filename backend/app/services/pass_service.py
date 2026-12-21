"""Weekly Season Pass progression (8 free reward tiers) & post-story faction contracts."""

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from ..db.models import LifeEvent, User, WeeklyPassProgress
from ..game_data import ITEMS
from .user_service import add_inventory_item, award_xp


def current_week_key(now: datetime | None = None) -> str:
    dt = now or datetime.now(timezone.utc)
    iso_year, iso_week, _ = dt.isocalendar()
    return f"{iso_year}-W{iso_week:02d}"


def week_seconds_left(now: datetime | None = None) -> int:
    dt = now or datetime.now(timezone.utc)
    days_until_monday = (7 - dt.weekday()) % 7
    if days_until_monday == 0:
        days_until_monday = 7
    next_monday = datetime(
        dt.year, dt.month, dt.day, tzinfo=timezone.utc
    ) + timedelta(days=days_until_monday)
    return max(0, int((next_monday - dt).total_seconds()))


PASS_METRIC_XP: dict[str, int] = {
    "explore": 15,
    "work": 22,
    "combat": 30,
    "social": 20,
}

PASS_TIERS: list[dict[str, Any]] = [
    {"tier": 1, "xp_req": 80, "title": "Уличный пропуск", "money": 120, "xp": 4, "items": {"apple": 2}, "reward_label": "+$120, +4 XP, 2 яблока"},
    {"tier": 2, "xp_req": 180, "title": "Кофейный тайм", "money": 180, "xp": 6, "items": {"coffee": 1}, "reward_label": "+$180, +6 XP, кофе"},
    {"tier": 3, "xp_req": 300, "title": "Посылка с вокзала", "money": 250, "xp": 8, "items": {"lootbox": 1}, "reward_label": "+$250, +8 XP, лутбокс"},
    {"tier": 4, "xp_req": 440, "title": "Бронза недели", "money": 320, "xp": 10, "items": {"bronze_medal": 1}, "reward_label": "+$320, +10 XP, Бронзовая медаль"},
    {"tier": 5, "xp_req": 600, "title": "Деловой запас", "money": 420, "xp": 12, "items": {"lootbox": 1, "cake": 1}, "reward_label": "+$420, +12 XP, лутбокс и торт"},
    {"tier": 6, "xp_req": 780, "title": "Серебряный ритм", "money": 550, "xp": 15, "items": {"silver_medal": 1}, "reward_label": "+$550, +15 XP, Серебряная медаль"},
    {"tier": 7, "xp_req": 980, "title": "Ночной фаворит", "money": 750, "xp": 18, "items": {"lootbox": 2}, "reward_label": "+$750, +18 XP, 2 лутбокса"},
    {"tier": 8, "xp_req": 1200, "title": "Легенда недели", "money": 1100, "xp": 25, "items": {"gold_medal": 1, "owl": 1}, "reward_label": "+$1100, +25 XP, Золотая медаль и маска Совы"},
]


async def ensure_weekly_pass(
    db: AsyncSession, user_id: int, week_key: str | None = None
) -> WeeklyPassProgress:
    wk = week_key or current_week_key()
    row = (
        await db.execute(
            select(WeeklyPassProgress).where(
                WeeklyPassProgress.user_id == user_id,
                WeeklyPassProgress.week_key == wk,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        row = WeeklyPassProgress(
            user_id=user_id,
            week_key=wk,
            xp=0,
            claimed_tiers_json=[],
            counters_json={"explore": 0, "work": 0, "combat": 0, "social": 0},
        )
        db.add(row)
        await db.flush()
    return row


async def advance_weekly_pass(
    db: AsyncSession, user_id: int, metric: str, count: int = 1
) -> None:
    """Award weekly pass XP inside caller's DB transaction without failing caller."""
    xp_unit = PASS_METRIC_XP.get(metric)
    if xp_unit is None or count <= 0:
        return
    row = await ensure_weekly_pass(db, user_id)
    row.xp += xp_unit * count
    counters = dict(row.counters_json or {})
    counters[metric] = int(counters.get(metric, 0)) + count
    row.counters_json = counters
    flag_modified(row, "counters_json")


async def get_weekly_pass_overview(db: AsyncSession, player: User) -> dict[str, Any]:
    wk = current_week_key()
    row = await ensure_weekly_pass(db, player.telegram_id, wk)
    await db.commit()
    claimed = {int(t) for t in (row.claimed_tiers_json or [])}
    max_xp = PASS_TIERS[-1]["xp_req"]
    tiers_out = [
        {
            **t,
            "unlocked": row.xp >= t["xp_req"],
            "claimed": t["tier"] in claimed,
        }
        for t in PASS_TIERS
    ]
    return {
        "week_key": wk,
        "seconds_left": week_seconds_left(),
        "xp": row.xp,
        "max_xp": max_xp,
        "counters": dict(row.counters_json or {}),
        "tiers": tiers_out,
    }


async def claim_weekly_pass_tier(
    db: AsyncSession, player: User, tier: int
) -> tuple[User, dict[str, Any], list[str]]:
    tdef = next((t for t in PASS_TIERS if t["tier"] == tier), None)
    if tdef is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Ступень пропуска не найдена"
        )
    row = await ensure_weekly_pass(db, player.telegram_id)
    claimed = {int(t) for t in (row.claimed_tiers_json or [])}
    if tier in claimed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Эта награда уже получена"
        )
    if row.xp < tdef["xp_req"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Нужно {tdef['xp_req']} XP пропуска (сейчас {row.xp})",
        )

    claimed.add(tier)
    row.claimed_tiers_json = sorted(claimed)
    flag_modified(row, "claimed_tiers_json")

    player.balance += int(tdef["money"])
    await award_xp(db, player, int(tdef["xp"]))
    item_labels: list[str] = []
    for item_k, qty in tdef["items"].items():
        await add_inventory_item(db, player.telegram_id, item_k, int(qty))
        idef = ITEMS.get(item_k)
        if idef:
            item_labels.append(f"{idef.emoji} {idef.ru_name}" + (f" ×{qty}" if qty > 1 else ""))

    msg = f"🎟 Ступень {tier} пропуска «{tdef['title']}»: {tdef['reward_label']}!"
    db.add(LifeEvent(user_id=player.telegram_id, category="quest", text=msg))
    await db.commit()
    await db.refresh(player)
    overview = await get_weekly_pass_overview(db, player)
    return player, overview, [msg]
