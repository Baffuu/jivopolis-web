"""API routes for Golden Ticket 19:45 club, 7-day streak, NPC orders board, newbie guide & multi-leaderboard."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ...db import get_db
from ...db.models import User
from ...services.club_service import (
    buy_pass_1945,
    claim_city_order,
    claim_daily_streak,
    claim_onboarding_guide,
    get_city_orders,
    get_daily_streak_info,
    get_multi_leaderboard,
    get_onboarding_guide,
    get_pass_1945_info,
)
from ..deps import get_current_player
from .auth import to_player_response

router = APIRouter(prefix="/club", tags=["club"])


@router.get("/pass-1945")
async def pass_1945_get(
    player: User = Depends(get_current_player),
) -> dict:
    return get_pass_1945_info(player)


@router.post("/pass-1945/buy")
async def pass_1945_buy(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, info, events = await buy_pass_1945(db, player)
    return {"player": to_player_response(updated), "club": info, "events": events}


@router.get("/streak")
async def streak_get(
    player: User = Depends(get_current_player),
) -> dict:
    return get_daily_streak_info(player)


@router.post("/streak/claim")
async def streak_claim(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, info, events = await claim_daily_streak(db, player)
    return {"player": to_player_response(updated), "streak": info, "events": events}


@router.get("/onboarding")
async def onboarding_get(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await get_onboarding_guide(db, player)


@router.post("/onboarding/claim")
async def onboarding_claim(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, guide, events = await claim_onboarding_guide(db, player)
    return {"player": to_player_response(updated), "guide": guide, "events": events}


@router.get("/orders")
async def orders_get(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    return await get_city_orders(db, player)


@router.post("/orders/{order_key}/claim")
async def orders_claim(
    order_key: str,
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, orders, events = await claim_city_order(db, player, order_key)
    return {"player": to_player_response(updated), "orders": orders, "events": events}


@router.get("/leaderboard")
async def multi_leaderboard(
    category: str = Query(default="balance", max_length=20),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    return await get_multi_leaderboard(db, category)
