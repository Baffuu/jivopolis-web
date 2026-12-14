from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ...db import get_db
from ...db.models import User
from ...services.combat_service import (
    get_tower_leaderboard,
    get_tower_overview,
    play_tower_turn,
    start_tower_floor_fight,
)
from ...services.life_service import (
    build_or_upgrade_home,
    claim_daily_quest,
    cook_home_recipe,
    explore_street,
    fight_arena,
    get_arena_status,
    get_home_info,
    get_life_feed,
    rest_at_home,
)
from ..deps import get_active_player, get_current_player
from ..schemas import ActionResultResponse
from .auth import to_player_response

router = APIRouter(prefix="/life", tags=["life"])


class HomeBuildRequest(BaseModel):
    payment_mode: Literal["cash", "materials"] = "cash"


class HomeCookRequest(BaseModel):
    recipe_key: str = Field(min_length=1, max_length=64)


class ArenaFightRequest(BaseModel):
    opponent_key: str = Field(min_length=1, max_length=64)
    stance: Literal["strike", "guard", "trick"] = "strike"


class TowerTurnRequest(BaseModel):
    move: Literal["quick", "heavy", "guard", "trick"]


@router.get("/feed")
async def life_feed(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await get_life_feed(db, player)


@router.post("/explore", response_model=ActionResultResponse)
async def life_explore(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> ActionResultResponse:
    updated, events = await explore_street(db, player)
    return ActionResultResponse(player=to_player_response(updated), events=events)


@router.post("/quests/{quest_key}/claim", response_model=ActionResultResponse)
async def quest_claim(
    quest_key: str,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> ActionResultResponse:
    updated, events = await claim_daily_quest(db, player, quest_key)
    return ActionResultResponse(player=to_player_response(updated), events=events)


@router.get("/home")
async def home_info(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await get_home_info(db, player) or {}


@router.post("/home/build")
async def home_build(
    payload: HomeBuildRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, events = await build_or_upgrade_home(db, player, payload.payment_mode)
    home = await get_home_info(db, updated)
    return {"player": to_player_response(updated), "home": home, "events": events}


@router.post("/home/rest")
async def home_rest(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, events = await rest_at_home(db, player)
    home = await get_home_info(db, updated)
    return {"player": to_player_response(updated), "home": home, "events": events}


@router.post("/home/cook")
async def home_cook(
    payload: HomeCookRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, events = await cook_home_recipe(db, player, payload.recipe_key)
    home = await get_home_info(db, updated)
    return {"player": to_player_response(updated), "home": home, "events": events}


@router.get("/arena")
async def arena_status(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await get_arena_status(db, player)


@router.post("/arena/fight")
async def arena_fight(
    payload: ArenaFightRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, result, events = await fight_arena(
        db, player, payload.opponent_key, payload.stance
    )
    arena = await get_arena_status(db, updated)
    return {
        "player": to_player_response(updated),
        "result": result,
        "arena": arena,
        "events": events,
    }


@router.get("/arena/tower")
async def arena_tower_overview(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await get_tower_overview(db, player)


@router.post("/arena/tower/start")
async def arena_tower_start(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, tower, events = await start_tower_floor_fight(db, player)
    return {
        "player": to_player_response(updated),
        "tower": tower,
        "events": events,
    }


@router.post("/arena/tower/turn")
async def arena_tower_turn(
    payload: TowerTurnRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, tower, events = await play_tower_turn(db, player, payload.move)
    return {
        "player": to_player_response(updated),
        "tower": tower,
        "events": events,
    }


@router.get("/arena/tower/leaderboard")
async def arena_tower_leaderboard(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    return await get_tower_leaderboard(db)
