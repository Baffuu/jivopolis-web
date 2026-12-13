from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from ...db import get_db
from ...db.models import User
from ...services.minigames_service import (
    answer_quiz,
    cast_fishing_qte,
    get_activities_status,
    go_fishing,
    go_mining,
    milk_cow,
    open_lootbox,
    process_resources,
    pull_fishing_qte,
    spin_casino,
    start_owlpizza_job,
    start_quiz,
    visit_special_location,
)
from ...services.user_service import do_odd_job
from ..deps import get_active_player, get_current_player
from ..schemas import ActionResultResponse
from .auth import to_player_response

router = APIRouter(prefix="/activities", tags=["activities"])


class QuizStartRequest(BaseModel):
    game: str


class QuizAnswerRequest(BaseModel):
    token: str
    answer: str


@router.get("/status")
async def activities_status(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await get_activities_status(db, player)


@router.post("/odd-job", response_model=ActionResultResponse)
async def odd_job(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> ActionResultResponse:
    updated, events = await do_odd_job(db, player)
    return ActionResultResponse(player=to_player_response(updated), events=events)


@router.post("/farm/milk", response_model=ActionResultResponse)
async def farm_milk(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> ActionResultResponse:
    updated, events = await milk_cow(db, player)
    return ActionResultResponse(player=to_player_response(updated), events=events)


@router.post("/mine", response_model=ActionResultResponse)
async def mine(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> ActionResultResponse:
    updated, events = await go_mining(db, player)
    return ActionResultResponse(player=to_player_response(updated), events=events)


@router.post("/process", response_model=ActionResultResponse)
async def process_res(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> ActionResultResponse:
    updated, events = await process_resources(db, player)
    return ActionResultResponse(player=to_player_response(updated), events=events)


@router.post("/fish", response_model=ActionResultResponse)
async def fish(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> ActionResultResponse:
    updated, events = await go_fishing(db, player)
    return ActionResultResponse(player=to_player_response(updated), events=events)


class FishPullRequest(BaseModel):
    cast_token: str
    timed_out: bool = False


@router.post("/fish/cast")
async def fish_cast(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await cast_fishing_qte(db, player)


@router.post("/fish/pull")
async def fish_pull(
    payload: FishPullRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, caught_flag, events = await pull_fishing_qte(
        db, player, payload.cast_token, payload.timed_out
    )
    return {
        "player": to_player_response(updated),
        "caught": caught_flag,
        "events": events,
    }


@router.post("/owlpizza/start", response_model=ActionResultResponse)
async def owlpizza_start(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> ActionResultResponse:
    updated, events = await start_owlpizza_job(db, player)
    return ActionResultResponse(player=to_player_response(updated), events=events)


@router.post("/quiz/start")
async def quiz_start(
    payload: QuizStartRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await start_quiz(db, player, payload.game)


@router.post("/quiz/answer")
async def quiz_answer(
    payload: QuizAnswerRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, correct, events = await answer_quiz(
        db, player, payload.token, payload.answer
    )
    return {
        "player": to_player_response(updated),
        "correct": correct,
        "events": events,
    }


@router.post("/lootbox/open", response_model=ActionResultResponse)
async def lootbox_open(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> ActionResultResponse:
    updated, events = await open_lootbox(db, player)
    return ActionResultResponse(player=to_player_response(updated), events=events)


@router.post("/casino/spin")
async def casino_spin(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, spin_info, events = await spin_casino(db, player)
    return {
        "player": to_player_response(updated),
        "spin": spin_info,
        "events": events,
    }


@router.post("/visit/{location_key}", response_model=ActionResultResponse)
async def visit_location(
    location_key: str,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> ActionResultResponse:
    updated, events = await visit_special_location(db, player, location_key)
    return ActionResultResponse(player=to_player_response(updated), events=events)
