"""API routes for Live Chat, Friends, Direct Trade, Titles, Pets, Garage, Conveyor, Fish Journal & Arc 2."""

from fastapi import APIRouter, Depends, Path, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ...db import get_db
from ...db.models import User
from ...services.expansion_service import (
    add_friend,
    adopt_pet,
    advance_arc2,
    claim_fish_milestone,
    create_direct_trade,
    feed_pet,
    finish_conveyor,
    get_arc2_state,
    get_fish_journal,
    get_garage_info,
    get_pet_info,
    get_titles_overview,
    list_chat_messages,
    list_direct_trades,
    list_friends,
    remove_friend,
    respond_direct_trade,
    run_taxi_gig,
    send_chat_message,
    start_conveyor,
    update_title_frame_mood,
    upgrade_or_select_garage,
)
from ..deps import get_active_player, get_current_player
from .auth import to_player_response

router = APIRouter(prefix="/plus", tags=["plus"])
_MAX_ID = 9_223_372_036_854_775_807


class ChatSendRequest(BaseModel):
    channel: str = Field(default="global", max_length=64)
    text: str = Field(min_length=1, max_length=240)


class TitleUpdateRequest(BaseModel):
    title_key: str | None = None
    frame_key: str | None = None
    mood_status: str | None = Field(default=None, max_length=80)


class FriendRequest(BaseModel):
    target_id: int = Field(ge=1, le=_MAX_ID)


class TradeOfferRequest(BaseModel):
    target_id: int = Field(ge=1, le=_MAX_ID)
    offer_item_key: str | None = None
    offer_item_qty: int = Field(default=0, ge=0, le=100)
    offer_cash: int = Field(default=0, ge=0, le=500_000)
    request_item_key: str | None = None
    request_item_qty: int = Field(default=0, ge=0, le=100)
    request_cash: int = Field(default=0, ge=0, le=500_000)


class TradeRespondRequest(BaseModel):
    accept: bool


class PetAdoptRequest(BaseModel):
    pet_key: str
    custom_name: str = Field(default="", max_length=40)


class PetFeedRequest(BaseModel):
    item_key: str = "apple"


class GarageActionRequest(BaseModel):
    action: str
    car_key: str | None = None


class ConveyorFinishRequest(BaseModel):
    answers: list[str] = Field(default_factory=list, max_length=10)


class Arc2AdvanceRequest(BaseModel):
    step_key: str
    choice_id: str


@router.get("/chat")
async def chat_list(
    channel: str = Query(default="global", max_length=64),
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    ch = "global" if channel == "global" else player.current_place
    return await list_chat_messages(db, ch)


@router.post("/chat")
async def chat_send(
    payload: ChatSendRequest,
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await send_chat_message(db, player, payload.channel, payload.text)


@router.get("/titles")
async def titles_get(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await get_titles_overview(db, player)


@router.post("/titles")
async def titles_set(
    payload: TitleUpdateRequest,
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, ov, events = await update_title_frame_mood(
        db, player, payload.title_key, payload.frame_key, payload.mood_status
    )
    return {"player": to_player_response(updated), "titles": ov, "events": events}


@router.get("/friends")
async def friends_list(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    return await list_friends(db, player)


@router.post("/friends")
async def friends_add(
    payload: FriendRequest,
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    friends, events = await add_friend(db, player, payload.target_id)
    return {"friends": friends, "events": events}


@router.delete("/friends/{target_id}")
async def friends_remove(
    target_id: int = Path(ge=1, le=_MAX_ID),
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    friends, events = await remove_friend(db, player, target_id)
    return {"friends": friends, "events": events}


@router.get("/trades")
async def trades_list(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    return await list_direct_trades(db, player)


@router.post("/trades")
async def trades_create(
    payload: TradeOfferRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    trades, events = await create_direct_trade(
        db,
        player,
        payload.target_id,
        payload.offer_item_key,
        payload.offer_item_qty,
        payload.offer_cash,
        payload.request_item_key,
        payload.request_item_qty,
        payload.request_cash,
    )
    return {"trades": trades, "events": events}


@router.post("/trades/{trade_id}/respond")
async def trades_respond(
    payload: TradeRespondRequest,
    trade_id: int = Path(ge=1),
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, trades, events = await respond_direct_trade(db, player, trade_id, payload.accept)
    return {"player": to_player_response(updated), "trades": trades, "events": events}


@router.get("/pet")
async def pet_get(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await get_pet_info(db, player)


@router.post("/pet/adopt")
async def pet_adopt(
    payload: PetAdoptRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, pet, events = await adopt_pet(db, player, payload.pet_key, payload.custom_name)
    return {"player": to_player_response(updated), "pet": pet, "events": events}


@router.post("/pet/feed")
async def pet_feed(
    payload: PetFeedRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, pet, events = await feed_pet(db, player, payload.item_key)
    return {"player": to_player_response(updated), "pet": pet, "events": events}


@router.get("/garage")
async def garage_get(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await get_garage_info(db, player)


@router.post("/garage/action")
async def garage_action(
    payload: GarageActionRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, garage, events = await upgrade_or_select_garage(
        db, player, payload.action, payload.car_key
    )
    return {"player": to_player_response(updated), "garage": garage, "events": events}


@router.post("/garage/ride")
async def garage_ride(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, garage, events = await run_taxi_gig(db, player)
    return {"player": to_player_response(updated), "garage": garage, "events": events}


@router.post("/conveyor/start")
async def conveyor_start(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await start_conveyor(db, player)


@router.post("/conveyor/finish")
async def conveyor_finish(
    payload: ConveyorFinishRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, result, events = await finish_conveyor(db, player, payload.answers)
    return {"player": to_player_response(updated), "result": result, "events": events}


@router.get("/fish-journal")
async def fish_journal_get(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await get_fish_journal(db, player)


@router.post("/fish-journal/claim/{count_req}")
async def fish_journal_claim(
    count_req: int = Path(ge=1, le=10),
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, journal, events = await claim_fish_milestone(db, player, count_req)
    return {"player": to_player_response(updated), "journal": journal, "events": events}


@router.get("/arc2")
async def arc2_get(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await get_arc2_state(db, player)


@router.post("/arc2/advance")
async def arc2_advance(
    payload: Arc2AdvanceRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, arc2, events, reply = await advance_arc2(db, player, payload.step_key, payload.choice_id)
    return {"player": to_player_response(updated), "arc2": arc2, "events": events, "npc_reply": reply}
