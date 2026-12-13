from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.security import TelegramUser
from ...db import get_db
from ...db.models import User
from ...services.travel_service import (
    buy_ticket,
    get_nearby_players,
    get_travel_options,
    settle_player_travel,
    start_travel,
    switch_metro_line,
)
from ...services.user_service import get_user
from ..deps import get_active_player, get_current_player, get_current_tg_user
from ..schemas import (
    BuyTicketRequest,
    PlayerResponse,
    StartTravelRequest,
    SwitchLineRequest,
    TravelActionResponse,
)
from .auth import to_player_response

router = APIRouter(prefix="/travel", tags=["travel"])


@router.get("/options")
async def travel_options(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await get_travel_options(db, player)


@router.post("/start", response_model=TravelActionResponse)
async def travel_start(
    payload: StartTravelRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> TravelActionResponse:
    result = await start_travel(db, player, payload.mode, payload.destination)
    return TravelActionResponse(
        player=to_player_response(result["player"]),
        crashed=result["crashed"],
        events=result["events"],
    )


@router.post("/complete", response_model=TravelActionResponse)
async def travel_complete(
    tg_user: TelegramUser = Depends(get_current_tg_user),
    db: AsyncSession = Depends(get_db),
) -> TravelActionResponse:
    player = await get_user(db, tg_user.id)
    if player is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Player not registered",
        )
    if player.is_banned:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Player is banned",
        )
    events = await settle_player_travel(db, player)
    return TravelActionResponse(
        player=to_player_response(player),
        crashed=False,
        events=events,
    )


@router.post("/metro-line", response_model=PlayerResponse)
async def travel_switch_metro_line(
    payload: SwitchLineRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> PlayerResponse:
    updated = await switch_metro_line(db, player, payload.line_index)
    return to_player_response(updated)


@router.post("/tickets/buy", response_model=PlayerResponse)
async def travel_buy_ticket(
    payload: BuyTicketRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> PlayerResponse:
    updated = await buy_ticket(db, player, payload.item_key, payload.quantity)
    return to_player_response(updated)


@router.get("/nearby")
async def travel_nearby_players(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    return await get_nearby_players(db, player)
