from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ...db import get_db
from ...db.models import Clan, User
from ...services.notify_service import telegram_photo_response
from ...services.clan_service import (
    build_clan_building,
    buy_clan_addon,
    buy_clan_building_item,
    call_clan_members,
    claim_clan_weekly_goal,
    clan_farm_action,
    create_clan,
    demolish_clan_hq,
    disband_clan,
    distribute_clan_lootboxes,
    donate_to_clan,
    edit_clan_profile,
    get_clan_battle_leaderboard,
    get_clan_detail,
    join_clan,
    leave_clan,
    list_clans,
    relocate_clan_hq,
    rob_clan_treasury,
    run_clan_patrol,
    sell_clan_addon,
    sell_clan_building,
    spin_clan_gameclub,
    toggle_clan_filter,
    upgrade_clan_building,
    withdraw_clan_money,
)
from ..deps import get_active_player, get_current_player
from ..schemas import ActionResultResponse
from .auth import to_player_response

router = APIRouter(prefix="/clans", tags=["clans"])
_MAX_ID = 9_223_372_036_854_775_807


class CreateClanRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=480)
    is_public: bool = True


class ClanAmountRequest(BaseModel):
    amount: int = Field(ge=1, le=1_000_000)


class ClanStoreBuyRequest(BaseModel):
    item_key: Literal["juice", "fondue", "pill"]


class ClanFarmRequest(BaseModel):
    action: Literal["donate_cow", "milk"]


class ClanProfileRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=480)
    invite_link: str | None = Field(default=None, max_length=256)
    clan_type: Literal["public", "private"] | None = None
    game_timeout: int | None = Field(default=None, ge=5, le=300)
    photo_file_id: str | None = Field(default=None, max_length=256)
    clear_photo: bool = False


class ClanFilterRequest(BaseModel):
    filter_key: str
    enabled: bool


@router.get("/")
async def clans_list(
    place: str | None = None,
    address: int | None = Query(default=None, ge=1, le=100_000),
    district_only: bool = False,
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    return await list_clans(db, place=place, address=address, district_only=district_only)


@router.get("/mine")
async def my_clan(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict | None:
    return await get_clan_detail(db, player)


@router.get("/battle")
async def clan_battle(
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await get_clan_battle_leaderboard(db)


@router.post("/goals/{goal_key}/claim")
async def clan_goal_claim(
    goal_key: str,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, detail, events = await claim_clan_weekly_goal(db, player, goal_key)
    return {"player": to_player_response(updated), "clan": detail, "events": events}


@router.get("/photo/{clan_id}")
async def clan_photo(
    clan_id: int = Path(ge=-_MAX_ID, le=_MAX_ID),
    db: AsyncSession = Depends(get_db),
) -> Response:
    clan = await db.get(Clan, clan_id)
    if clan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Клан не найден")
    return await telegram_photo_response(clan.photo_file_id)


@router.get("/{clan_id}")
async def clan_detail(
    clan_id: int = Path(ge=-_MAX_ID, le=_MAX_ID),
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict | None:
    return await get_clan_detail(db, player, clan_id=clan_id)


@router.post("/create")
async def clan_create(
    payload: CreateClanRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, detail, events = await create_clan(
        db, player, payload.name, payload.description, payload.is_public
    )
    return {"player": to_player_response(updated), "clan": detail, "events": events}


@router.post("/{clan_id}/join")
async def clan_join(
    clan_id: int = Path(ge=-_MAX_ID, le=_MAX_ID),
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, detail, events = await join_clan(db, player, clan_id)
    return {"player": to_player_response(updated), "clan": detail, "events": events}


@router.post("/leave", response_model=ActionResultResponse)
async def clan_leave(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> ActionResultResponse:
    updated, events = await leave_clan(db, player)
    return ActionResultResponse(player=to_player_response(updated), events=events)


@router.post("/donate")
async def clan_donate(
    payload: ClanAmountRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, detail, events = await donate_to_clan(db, player, payload.amount)
    return {"player": to_player_response(updated), "clan": detail, "events": events}


@router.post("/relocate")
async def clan_relocate(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, detail, events = await relocate_clan_hq(db, player)
    return {"player": to_player_response(updated), "clan": detail, "events": events}


@router.post("/addon/{addon_key}")
async def clan_addon(
    addon_key: str,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, detail, events = await buy_clan_addon(db, player, addon_key)
    return {"player": to_player_response(updated), "clan": detail, "events": events}


@router.post("/buildings/{building_key}")
async def clan_building(
    building_key: str,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, detail, events = await build_clan_building(db, player, building_key)
    return {"player": to_player_response(updated), "clan": detail, "events": events}


@router.post("/mail/distribute")
async def clan_mail_distribute(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, detail, events = await distribute_clan_lootboxes(db, player)
    return {"player": to_player_response(updated), "clan": detail, "events": events}


@router.post("/store/buy", response_model=ActionResultResponse)
async def clan_store_buy(
    payload: ClanStoreBuyRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> ActionResultResponse:
    updated, events = await buy_clan_building_item(db, player, payload.item_key)
    return ActionResultResponse(player=to_player_response(updated), events=events)


@router.post("/farm/action")
async def clan_farm(
    payload: ClanFarmRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, detail, events = await clan_farm_action(db, player, payload.action)
    return {"player": to_player_response(updated), "clan": detail, "events": events}


@router.post("/{clan_id}/rob", response_model=ActionResultResponse)
async def clan_rob(
    clan_id: int = Path(ge=-_MAX_ID, le=_MAX_ID),
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> ActionResultResponse:
    updated, events = await rob_clan_treasury(db, player, clan_id)
    return ActionResultResponse(player=to_player_response(updated), events=events)


@router.post("/patrol")
async def clan_patrol(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, detail, events = await run_clan_patrol(db, player)
    return {"player": to_player_response(updated), "clan": detail, "events": events}


@router.post("/buildings/{building_key}/upgrade")
async def clan_building_upgrade(
    building_key: str,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, detail, events = await upgrade_clan_building(db, player, building_key)
    return {"player": to_player_response(updated), "clan": detail, "events": events}


@router.delete("/buildings/{building_key}")
async def clan_building_sell(
    building_key: str,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, detail, events = await sell_clan_building(db, player, building_key)
    return {"player": to_player_response(updated), "clan": detail, "events": events}


@router.delete("/addon/{addon_key}")
async def clan_addon_sell(
    addon_key: str,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, detail, events = await sell_clan_addon(db, player, addon_key)
    return {"player": to_player_response(updated), "clan": detail, "events": events}


@router.post("/withdraw")
async def clan_withdraw(
    payload: ClanAmountRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, detail, events = await withdraw_clan_money(db, player, payload.amount)
    return {"player": to_player_response(updated), "clan": detail, "events": events}


@router.patch("/profile")
async def clan_edit_profile(
    payload: ClanProfileRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, detail, events = await edit_clan_profile(
        db,
        player,
        name=payload.name,
        description=payload.description,
        invite_link=payload.invite_link,
        clan_type=payload.clan_type,
        game_timeout=payload.game_timeout,
        photo_file_id=payload.photo_file_id,
        clear_photo=payload.clear_photo,
    )
    return {"player": to_player_response(updated), "clan": detail, "events": events}


@router.post("/hq/demolish")
async def clan_hq_demolish(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, detail, events = await demolish_clan_hq(db, player)
    return {"player": to_player_response(updated), "clan": detail, "events": events}


@router.delete("/mine", response_model=ActionResultResponse)
async def clan_disband(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> ActionResultResponse:
    updated, events = await disband_clan(db, player)
    return ActionResultResponse(player=to_player_response(updated), events=events)


@router.patch("/filters")
async def clan_set_filter(
    payload: ClanFilterRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, detail, events = await toggle_clan_filter(
        db, player, payload.filter_key, payload.enabled
    )
    return {"player": to_player_response(updated), "clan": detail, "events": events}


@router.post("/call")
async def clan_call(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, detail, events = await call_clan_members(db, player)
    return {"player": to_player_response(updated), "clan": detail, "events": events}


@router.post("/casino/spin")
async def clan_casino_spin(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated, detail, spin, events = await spin_clan_gameclub(db, player)
    return {"player": to_player_response(updated), "clan": detail, "spin": spin, "events": events}
