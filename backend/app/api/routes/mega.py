"""API routes for Raid Boss, Black Market, Blackjack 21, Memory, Careers, Garden/Buffs, Lottery 19:45 & Arc 3."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ...db import get_db
from ...db.models import User
from ...services.mega_content_service import (
    action_blackjack,
    advance_arc3,
    attack_raid_boss,
    brew_buff_meal,
    buy_black_market_deal,
    buy_lottery_ticket,
    cancel_bounty,
    create_bounty,
    do_career_shift,
    equip_gear,
    flip_memory,
    fulfill_bounty,
    get_arc3_state,
    get_blackjack,
    get_black_market,
    get_career,
    get_express_race,
    get_garden,
    get_gear_overview,
    get_lottery,
    get_memory,
    get_raid_boss,
    harvest_bed,
    list_bounties,
    plant_bed,
    select_career,
    sell_hot_demand,
    start_blackjack,
    start_memory,
)
from ..deps import get_current_player
from .auth import to_player_response

router = APIRouter(prefix="/mega", tags=["mega"])


class MoveBody(BaseModel):
    move: str = "quick"


class StakeBody(BaseModel):
    stake: int = 20


class BjActionBody(BaseModel):
    action: str


class IdxBody(BaseModel):
    idx: int


class QtyBody(BaseModel):
    qty: int = Field(default=1, ge=1, le=50)


class CareerBody(BaseModel):
    career_key: str


class PlantBody(BaseModel):
    bed_idx: int
    crop_key: str


class MealBody(BaseModel):
    meal_key: str


class Arc3AdvanceBody(BaseModel):
    step_key: str
    choice_id: str


@router.get("/raid")
async def raid_get(player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    return await get_raid_boss(db, player)


@router.post("/raid/attack")
async def raid_attack(body: MoveBody, player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    u, raid, ev = await attack_raid_boss(db, player, body.move)
    return {"player": to_player_response(u), "raid": raid, "events": ev}


@router.get("/black-market")
async def bm_get(player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    return await get_black_market(db, player)


@router.post("/black-market/buy/{slot}")
async def bm_buy(slot: int, player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    u, bm, ev = await buy_black_market_deal(db, player, slot)
    return {"player": to_player_response(u), "market": bm, "events": ev}


@router.post("/black-market/sell-hot")
async def bm_sell(body: QtyBody, player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    u, bm, ev = await sell_hot_demand(db, player, body.qty)
    return {"player": to_player_response(u), "market": bm, "events": ev}


@router.get("/blackjack")
async def bj_get(player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    return await get_blackjack(db, player)


@router.post("/blackjack/start")
async def bj_start(body: StakeBody, player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    u, state, ev = await start_blackjack(db, player, body.stake)
    return {"player": to_player_response(u), "state": state, "events": ev}


@router.post("/blackjack/action")
async def bj_act(body: BjActionBody, player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    u, state, ev = await action_blackjack(db, player, body.action)
    return {"player": to_player_response(u), "state": state, "events": ev}


@router.get("/memory")
async def mem_get(player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    return await get_memory(db, player)


@router.post("/memory/start")
async def mem_start(player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    u, state, ev = await start_memory(db, player)
    return {"player": to_player_response(u), "state": state, "events": ev}


@router.post("/memory/flip")
async def mem_flip(body: IdxBody, player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    u, state, ev = await flip_memory(db, player, body.idx)
    return {"player": to_player_response(u), "state": state, "events": ev}


@router.get("/career")
async def career_get(player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    return await get_career(db, player)


@router.post("/career/select")
async def career_select(body: CareerBody, player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    u, info, ev = await select_career(db, player, body.career_key)
    return {"player": to_player_response(u), "career": info, "events": ev}


@router.post("/career/shift")
async def career_shift(player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    u, info, ev = await do_career_shift(db, player)
    return {"player": to_player_response(u), "career": info, "events": ev}


@router.get("/garden")
async def garden_get(player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    return await get_garden(db, player)


@router.post("/garden/plant")
async def garden_plant(body: PlantBody, player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    u, info, ev = await plant_bed(db, player, body.bed_idx, body.crop_key)
    return {"player": to_player_response(u), "garden": info, "events": ev}


@router.post("/garden/harvest")
async def garden_harvest(body: IdxBody, player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    u, info, ev = await harvest_bed(db, player, body.idx)
    return {"player": to_player_response(u), "garden": info, "events": ev}


@router.post("/garden/brew")
async def garden_brew(body: MealBody, player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    u, info, ev = await brew_buff_meal(db, player, body.meal_key)
    return {"player": to_player_response(u), "garden": info, "events": ev}


@router.get("/lottery")
async def lottery_get(player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    return await get_lottery(db, player)


@router.post("/lottery/buy")
async def lottery_buy(player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    u, info, ev = await buy_lottery_ticket(db, player)
    return {"player": to_player_response(u), "lottery": info, "events": ev}


@router.get("/arc3")
async def arc3_get(player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    return await get_arc3_state(db, player)


@router.post("/arc3/advance")
async def arc3_advance(body: Arc3AdvanceBody, player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    u, state, ev, reply = await advance_arc3(db, player, body.step_key, body.choice_id)
    return {"player": to_player_response(u), "arc3": state, "events": ev, "npc_reply": reply}


class BountyCreateBody(BaseModel):
    item_key: str
    qty: int = Field(default=1, ge=1, le=20)
    reward_cash: int = Field(default=100, ge=20, le=50000)


class GearEquipBody(BaseModel):
    slot: str
    item_key: str | None = None


@router.get("/bounties")
async def bounties_get(player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    return await list_bounties(db, player)


@router.post("/bounties")
async def bounties_create(body: BountyCreateBody, player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    u, board, ev = await create_bounty(db, player, body.item_key, body.qty, body.reward_cash)
    return {"player": to_player_response(u), "bounties": board, "events": ev}


@router.post("/bounties/{bounty_id}/fulfill")
async def bounties_fulfill(bounty_id: int, player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    u, board, ev = await fulfill_bounty(db, player, bounty_id)
    return {"player": to_player_response(u), "bounties": board, "events": ev}


@router.post("/bounties/{bounty_id}/cancel")
async def bounties_cancel(bounty_id: int, player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    u, board, ev = await cancel_bounty(db, player, bounty_id)
    return {"player": to_player_response(u), "bounties": board, "events": ev}


@router.get("/gear")
async def gear_get(player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    return await get_gear_overview(db, player)


@router.post("/gear/equip")
async def gear_equip(body: GearEquipBody, player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    u, gear, ev = await equip_gear(db, player, body.slot, body.item_key)
    return {"player": to_player_response(u), "gear": gear, "events": ev}


@router.get("/express-race")
async def express_race_get(player: User = Depends(get_current_player), db: AsyncSession = Depends(get_db)) -> dict:
    return await get_express_race(db, player)
