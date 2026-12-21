"""API routes for branching street encounters, Raccoon Dice, Mine Grid, and District Kiosks."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ...db import get_db
from ...db.models import User
from ...services.content_service import (
    buy_or_upgrade_business,
    cashout_dice,
    cashout_mine_grid,
    collect_business_income,
    dig_mine_tile,
    get_active_encounter,
    get_business_info,
    get_dice_state,
    get_mine_grid_state,
    resolve_encounter,
    roll_dice,
    start_dice_game,
    start_encounter,
    start_mine_grid,
)
from ..deps import get_active_player, get_current_player
from .auth import to_player_response

router = APIRouter(prefix="/content", tags=["content"])


class EncounterResolveRequest(BaseModel):
    choice_id: str = Field(min_length=1, max_length=64)


class DiceStartRequest(BaseModel):
    stake: int = 20


class MineDigRequest(BaseModel):
    tile_index: int = Field(ge=0, le=19)


class BusinessBuyRequest(BaseModel):
    business_type: str | None = None


@router.get("/encounter")
async def encounter_get(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return {"encounter": await get_active_encounter(db, player)}


@router.post("/encounter/start")
async def encounter_start(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return {"encounter": await start_encounter(db, player)}


@router.post("/encounter/resolve")
async def encounter_resolve(
    payload: EncounterResolveRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, outcome, events = await resolve_encounter(db, player, payload.choice_id)
    return {"player": to_player_response(updated), "outcome": outcome, "events": events}


@router.get("/dice")
async def dice_get(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await get_dice_state(db, player)


@router.post("/dice/start")
async def dice_start(
    payload: DiceStartRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, state, events = await start_dice_game(db, player, payload.stake)
    return {"player": to_player_response(updated), "state": state, "events": events}


@router.post("/dice/roll")
async def dice_roll(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, state, events = await roll_dice(db, player)
    return {"player": to_player_response(updated), "state": state, "events": events}


@router.post("/dice/cashout")
async def dice_cashout(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, state, events = await cashout_dice(db, player)
    return {"player": to_player_response(updated), "state": state, "events": events}


@router.get("/mine-grid")
async def mine_grid_get(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await get_mine_grid_state(db, player)


@router.post("/mine-grid/start")
async def mine_grid_start(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, state, events = await start_mine_grid(db, player)
    return {"player": to_player_response(updated), "state": state, "events": events}


@router.post("/mine-grid/dig")
async def mine_grid_dig(
    payload: MineDigRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, state, events = await dig_mine_tile(db, player, payload.tile_index)
    return {"player": to_player_response(updated), "state": state, "events": events}


@router.post("/mine-grid/cashout")
async def mine_grid_cashout(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, state, events = await cashout_mine_grid(db, player)
    return {"player": to_player_response(updated), "state": state, "events": events}


@router.get("/business")
async def business_get(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await get_business_info(db, player)


@router.post("/business/buy")
async def business_buy(
    payload: BusinessBuyRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, info, events = await buy_or_upgrade_business(db, player, payload.business_type)
    return {"player": to_player_response(updated), "business": info, "events": events}


@router.post("/business/collect")
async def business_collect(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, info, events = await collect_business_income(db, player)
    return {"player": to_player_response(updated), "business": info, "events": events}
