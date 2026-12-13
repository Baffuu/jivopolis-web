from fastapi import APIRouter, Depends, Path
from sqlalchemy.ext.asyncio import AsyncSession

from ...db import get_db
from ...db.models import User
from ...services.economy_service import (
    buy_from_shop,
    buy_market_listing,
    buy_oscar_item,
    create_market_listing,
    donate_to_treasury,
    get_crypto_overview,
    get_oscar_shop,
    list_market_listings,
    list_shops_for_player,
    rob_bank,
    sell_to_state,
    trade_crypto,
)
from ..deps import get_active_player, get_current_player
from ..schemas import (
    ActionResultResponse,
    BankDonateRequest,
    CryptoTradeRequest,
    MarketListRequest,
    OscarBuyRequest,
    SellStateRequest,
    ShopBuyRequest,
)
from .auth import to_player_response

router = APIRouter(prefix="/economy", tags=["economy"])
_MAX_ID = 9_223_372_036_854_775_807


@router.get("/shops")
async def get_shops(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    return await list_shops_for_player(db, player)


@router.post("/shops/buy", response_model=ActionResultResponse)
async def shop_buy(
    payload: ShopBuyRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> ActionResultResponse:
    updated, events = await buy_from_shop(
        db, player, payload.shop_key, payload.item_key, payload.quantity
    )
    return ActionResultResponse(player=to_player_response(updated), events=events)


@router.get("/oscar")
async def oscar_overview(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await get_oscar_shop(db, player)


@router.post("/oscar/buy", response_model=ActionResultResponse)
async def oscar_buy(
    payload: OscarBuyRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> ActionResultResponse:
    updated, events = await buy_oscar_item(db, player, payload.item_key)
    return ActionResultResponse(player=to_player_response(updated), events=events)


@router.post("/sell-state", response_model=ActionResultResponse)
async def sell_state(
    payload: SellStateRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> ActionResultResponse:
    updated, events = await sell_to_state(
        db, player, payload.item_key, payload.quantity
    )
    return ActionResultResponse(player=to_player_response(updated), events=events)


@router.get("/market")
async def market_list(db: AsyncSession = Depends(get_db)) -> list[dict]:
    return await list_market_listings(db)


@router.post("/market/list")
async def market_create(
    payload: MarketListRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    listing = await create_market_listing(
        db, player, payload.item_key, payload.quantity, payload.price
    )
    return {
        "id": listing.id,
        "status": "listed",
        "player": to_player_response(player),
    }


@router.post("/market/{listing_id}/buy", response_model=ActionResultResponse)
async def market_buy(
    listing_id: int = Path(ge=-_MAX_ID, le=_MAX_ID),
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> ActionResultResponse:
    updated, events = await buy_market_listing(db, player, listing_id)
    return ActionResultResponse(player=to_player_response(updated), events=events)


@router.get("/crypto")
async def crypto_overview(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    return await get_crypto_overview(db, player)


@router.post("/crypto/trade", response_model=ActionResultResponse)
async def crypto_trade(
    payload: CryptoTradeRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> ActionResultResponse:
    updated, events = await trade_crypto(
        db, player, payload.crypto_key, payload.side, payload.quantity
    )
    return ActionResultResponse(player=to_player_response(updated), events=events)


@router.post("/bank/donate", response_model=ActionResultResponse)
async def bank_donate(
    payload: BankDonateRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> ActionResultResponse:
    updated, treasury, events = await donate_to_treasury(db, player, payload.amount)
    return ActionResultResponse(
        player=to_player_response(updated), events=events, treasury=treasury
    )


@router.post("/bank/rob", response_model=ActionResultResponse)
async def bank_rob(
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> ActionResultResponse:
    updated, treasury, events = await rob_bank(db, player)
    return ActionResultResponse(
        player=to_player_response(updated), events=events, treasury=treasury
    )
