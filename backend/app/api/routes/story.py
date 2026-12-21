from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ...db import get_db
from ...db.models import User
from ...services.story_service import (
    advance_story,
    claim_story_contract,
    complete_side_case,
    get_story_state,
)
from ..deps import get_current_player
from .auth import to_player_response

router = APIRouter(prefix="/story", tags=["story"])


class StoryAdvanceRequest(BaseModel):
    step_key: str = Field(min_length=1, max_length=64)
    choice_id: str = Field(min_length=1, max_length=64)


class SideCaseRequest(BaseModel):
    case_key: str = Field(min_length=1, max_length=64)
    choice_id: str = Field(min_length=1, max_length=64)


class StoryContractRequest(BaseModel):
    contract_key: str = Field(min_length=1, max_length=64)


@router.get("")
async def get_story(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await get_story_state(db, player)


@router.post("/advance")
async def post_story_advance(
    payload: StoryAdvanceRequest,
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated_player, story_state, events, npc_reply = await advance_story(
        db, player, payload.step_key, payload.choice_id
    )
    return {
        "player": to_player_response(updated_player),
        "story": story_state,
        "events": events,
        "npc_reply": npc_reply,
    }


@router.post("/side-case")
async def post_side_case(
    payload: SideCaseRequest,
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated_player, story_state, events, npc_reply = await complete_side_case(
        db, player, payload.case_key, payload.choice_id
    )
    return {
        "player": to_player_response(updated_player),
        "story": story_state,
        "events": events,
        "npc_reply": npc_reply,
    }


@router.post("/contract")
async def post_story_contract(
    payload: StoryContractRequest,
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated_player, story_state, events, npc_reply = await claim_story_contract(
        db, player, payload.contract_key
    )
    return {
        "player": to_player_response(updated_player),
        "story": story_state,
        "events": events,
        "npc_reply": npc_reply,
    }
