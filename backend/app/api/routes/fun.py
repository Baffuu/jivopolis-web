"""API routes for 'ЖивоПост' rumors & daily poll, 'Терминал 19:45' codebreaker, and daily Hidden Caches."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ...db import get_db
from ...db.models import User
from ...services.fun_service import (
    claim_daily_cache,
    get_daily_caches,
    get_rumors_feed,
    get_terminal_state,
    guess_terminal,
    post_rumor,
    start_terminal,
    toggle_rumor_like,
    vote_daily_poll,
)
from ..deps import get_current_player
from .auth import to_player_response

router = APIRouter(prefix="/fun", tags=["fun"])


class RumorBody(BaseModel):
    text: str = Field(min_length=1, max_length=220)
    is_anonymous: bool = False


class PollVoteBody(BaseModel):
    option_idx: int


class TerminalGuessBody(BaseModel):
    code: str = Field(min_length=4, max_length=4)


@router.get("/rumors")
async def rumors_get(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await get_rumors_feed(db, player)


@router.post("/rumors")
async def rumors_post(
    body: RumorBody,
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, feed, events = await post_rumor(db, player, body.text, body.is_anonymous)
    return {"player": to_player_response(updated), "feed": feed, "events": events}


@router.post("/rumors/{post_id}/like")
async def rumors_like(
    post_id: int,
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await toggle_rumor_like(db, player, post_id)


@router.post("/poll/vote")
async def poll_vote(
    body: PollVoteBody,
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, feed, events = await vote_daily_poll(db, player, body.option_idx)
    return {"player": to_player_response(updated), "feed": feed, "events": events}


@router.get("/terminal")
async def terminal_get(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await get_terminal_state(db, player)


@router.post("/terminal/start")
async def terminal_start(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, state, events = await start_terminal(db, player)
    return {"player": to_player_response(updated), "state": state, "events": events}


@router.post("/terminal/guess")
async def terminal_guess(
    body: TerminalGuessBody,
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, state, events = await guess_terminal(db, player, body.code)
    return {"player": to_player_response(updated), "state": state, "events": events}


@router.get("/caches")
async def caches_get(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    return await get_daily_caches(db, player)


@router.post("/caches/{idx}/claim")
async def caches_claim(
    idx: int,
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, caches, events = await claim_daily_cache(db, player, idx)
    return {"player": to_player_response(updated), "caches": caches, "events": events}
