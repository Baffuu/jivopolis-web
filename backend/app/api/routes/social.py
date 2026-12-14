from typing import Literal

from fastapi import APIRouter, Depends, Path, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ...db import get_db
from ...db.models import User
from ...services.combat_service import (
    challenge_street_duel,
    list_player_duels,
    respond_street_duel,
    submit_duel_move,
)
from ...services.social_service import (
    attack_other_player,
    get_player_card,
    get_referrals_info,
    gift_item,
    heal_or_resurrect_player,
    search_players,
    transfer_money,
)
from ..deps import get_active_player, get_current_player
from ..schemas import ActionResultResponse
from .auth import to_player_response

router = APIRouter(prefix="/social", tags=["social"])
_MAX_ID = 9_223_372_036_854_775_807


class TransferMoneyRequest(BaseModel):
    target_id: int = Field(ge=1, le=_MAX_ID)
    amount: int = Field(ge=1, le=1_000_000)


class GiftItemRequest(BaseModel):
    target_id: int = Field(ge=1, le=_MAX_ID)
    item_key: str = Field(min_length=1, max_length=64)
    quantity: int = Field(default=1, ge=1, le=100)


class TargetPlayerRequest(BaseModel):
    target_id: int = Field(ge=1, le=_MAX_ID)


class AttackPlayerRequest(BaseModel):
    target_id: int = Field(ge=1, le=_MAX_ID)
    weapon_key: Literal["gun", "poison"] = "gun"


class DuelChallengeRequest(BaseModel):
    target_id: int = Field(ge=1, le=_MAX_ID)
    stake: int = Field(default=0, ge=0, le=5000)


class DuelRespondRequest(BaseModel):
    accept: bool


class DuelMoveRequest(BaseModel):
    move: Literal["quick", "heavy", "guard", "trick"] = "quick"
    force_timeout: bool = False


@router.get("/player/{target_id}")
async def inspect_player(
    target_id: int = Path(ge=1, le=_MAX_ID),
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await get_player_card(db, player, target_id)


@router.post("/transfer", response_model=ActionResultResponse)
async def social_transfer(
    payload: TransferMoneyRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> ActionResultResponse:
    updated, events = await transfer_money(db, player, payload.target_id, payload.amount)
    return ActionResultResponse(player=to_player_response(updated), events=events)


@router.post("/gift", response_model=ActionResultResponse)
async def social_gift(
    payload: GiftItemRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> ActionResultResponse:
    updated, events = await gift_item(
        db, player, payload.target_id, payload.item_key, payload.quantity
    )
    return ActionResultResponse(player=to_player_response(updated), events=events)


@router.post("/heal", response_model=ActionResultResponse)
async def social_heal(
    payload: TargetPlayerRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> ActionResultResponse:
    updated, events = await heal_or_resurrect_player(db, player, payload.target_id)
    return ActionResultResponse(player=to_player_response(updated), events=events)


@router.post("/attack", response_model=ActionResultResponse)
async def social_attack(
    payload: AttackPlayerRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> ActionResultResponse:
    updated, events = await attack_other_player(
        db, player, payload.target_id, payload.weapon_key
    )
    return ActionResultResponse(player=to_player_response(updated), events=events)


@router.get("/search")
async def social_search(
    q: str = Query(min_length=1, max_length=64),
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    return await search_players(db, player, q)


@router.get("/referrals")
async def referrals_info(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await get_referrals_info(db, player)


@router.get("/duels")
async def social_duels_list(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await list_player_duels(db, player)


@router.post("/duels/challenge")
async def social_duel_challenge(
    payload: DuelChallengeRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, duel, events = await challenge_street_duel(
        db, player, payload.target_id, payload.stake
    )
    return {"player": to_player_response(updated), "duel": duel, "events": events}


@router.post("/duels/{duel_id}/respond")
async def social_duel_respond(
    payload: DuelRespondRequest,
    duel_id: int = Path(ge=1),
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, duel, events = await respond_street_duel(db, player, duel_id, payload.accept)
    return {"player": to_player_response(updated), "duel": duel, "events": events}


@router.post("/duels/{duel_id}/move")
async def social_duel_move(
    payload: DuelMoveRequest,
    duel_id: int = Path(ge=1),
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, duel, events = await submit_duel_move(
        db, player, duel_id, payload.move, force_timeout=payload.force_timeout
    )
    return {"player": to_player_response(updated), "duel": duel, "events": events}
