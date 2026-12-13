from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, status
from aiogram.types import LabeledPrice
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import Settings, get_settings
from ...db import get_db
from ...db.models import User, UserAchievement
from ...game_data import ACHIEVEMENTS, ITEMS, RACES, RESOURCES
from ...services.notify_service import get_active_bot
from ...services.user_service import (
    eat_food,
    get_inventory_map,
    get_leaderboard,
    respawn_player,
    set_mask,
)
from ..deps import get_active_player, get_current_player
from ..schemas import (
    AchievementEntryResponse,
    ActionResultResponse,
    InventoryEntryResponse,
    LeaderboardEntryResponse,
    MaskRequest,
    PlayerResponse,
    UpdateProfileRequest,
    UseItemRequest,
)
from .auth import to_player_response

router = APIRouter(prefix="/player", tags=["player"])


@router.get("/profile", response_model=PlayerResponse)
async def get_profile(
    player: User = Depends(get_current_player),
) -> PlayerResponse:
    return to_player_response(player)


@router.patch("/profile", response_model=PlayerResponse)
async def update_profile(
    payload: UpdateProfileRequest,
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> PlayerResponse:
    if payload.nickname is not None:
        clean_nick = payload.nickname.strip()
        if not clean_nick:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Имя не может быть пустым",
            )
        player.nickname = clean_nick
    if payload.bio is not None:
        player.bio = payload.bio.strip() or "пусто"
    if payload.profile_type is not None:
        player.profile_type = payload.profile_type
    if payload.nonick_cmds is not None:
        player.nonick_cmds = payload.nonick_cmds
    if payload.is_ready is not None:
        player.is_ready = payload.is_ready
    if payload.notifications_enabled is not None:
        player.notifications_enabled = payload.notifications_enabled
    if payload.race is not None:
        if payload.race not in RACES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid race",
            )
        player.race = payload.race

    await db.commit()
    await db.refresh(player)
    return to_player_response(player)


@router.get("/inventory", response_model=list[InventoryEntryResponse])
async def get_inventory(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> list[InventoryEntryResponse]:
    inv = await get_inventory_map(db, player.telegram_id)
    entries: list[InventoryEntryResponse] = []
    for key, qty in inv.items():
        if key in ITEMS:
            item = ITEMS[key]
            entries.append(
                InventoryEntryResponse(
                    item_key=key,
                    quantity=qty,
                    ru_name=item.ru_name,
                    emoji=item.emoji,
                    type=item.type,
                    type_param=item.type_param,
                    cost=item.cost,
                    description=item.description,
                )
            )
        elif key in RESOURCES:
            res = RESOURCES[key]
            entries.append(
                InventoryEntryResponse(
                    item_key=key,
                    quantity=qty,
                    ru_name=res.ru_name,
                    emoji="🪨",
                    type="resource",
                    cost=res.cost,
                    description="Ресурс из шахты",
                )
            )
    return entries


@router.post("/mask", response_model=PlayerResponse)
async def change_mask(
    payload: MaskRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> PlayerResponse:
    updated = await set_mask(db, player, payload.item_key)
    return to_player_response(updated)


@router.post("/eat", response_model=PlayerResponse)
async def consume_item(
    payload: UseItemRequest,
    player: User = Depends(get_active_player),
    db: AsyncSession = Depends(get_db),
) -> PlayerResponse:
    updated, _events = await eat_food(db, player, payload.item_key)
    return to_player_response(updated)


@router.post("/respawn", response_model=ActionResultResponse)
async def respawn(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> ActionResultResponse:
    updated, events = await respawn_player(db, player)
    return ActionResultResponse(player=to_player_response(updated), events=events)


@router.get("/achievements", response_model=list[AchievementEntryResponse])
async def list_achievements(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> list[AchievementEntryResponse]:
    rows = (
        await db.execute(
            select(UserAchievement).where(
                UserAchievement.user_id == player.telegram_id
            )
        )
    ).scalars().all()
    user_map = {r.achievement_key: r for r in rows}

    result: list[AchievementEntryResponse] = []
    for key, ach_def in ACHIEVEMENTS.items():
        if not ach_def.implemented:
            continue
        row = user_map.get(key)
        result.append(
            AchievementEntryResponse(
                key=key,
                ru_name=ach_def.ru_name,
                description=ach_def.description,
                category=ach_def.category,
                money_reward=ach_def.money_reward,
                xp_reward=ach_def.xp_reward,
                special_reward=ach_def.special_reward,
                completion_progress=ach_def.completion_progress,
                progress=row.progress if row else 0,
                unlocked=row.unlocked if row else False,
                unlocked_at=row.unlocked_at if row else None,
            )
        )
    return result


@router.get("/leaderboard", response_model=list[LeaderboardEntryResponse])
async def leaderboard(
    db: AsyncSession = Depends(get_db),
) -> list[LeaderboardEntryResponse]:
    leaders = await get_leaderboard(db, limit=10)
    out: list[LeaderboardEntryResponse] = []
    for user in leaders:
        mask_emoji = (
            ITEMS[user.mask_item_key].emoji
            if user.mask_item_key and user.mask_item_key in ITEMS
            else None
        )
        out.append(
            LeaderboardEntryResponse(
                telegram_id=user.telegram_id,
                nickname=user.nickname,
                race=user.race,
                display_emoji=mask_emoji or user.race,
                balance=user.balance,
                level=user.level,
            )
        )
    return out


class DonateLinkRequest(BaseModel):
    tier: Literal["tea", "mega"] = "tea"


@router.post("/donate-link")
async def create_donate_link(
    payload: DonateLinkRequest,
    player: User = Depends(get_current_player),
    settings: Settings = Depends(get_settings),
) -> dict[str, object]:
    """Create a Telegram Stars (XTR) or provider invoice link for «Тюленям на чай»."""
    bot = get_active_bot()
    if bot is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Бот сейчас не подключён — для доната запустите мини-апп через Telegram-бота.",
        )

    is_mega = payload.tier == "mega"
    stars_amount = 75 if is_mega else 25
    title = "🚀 Мега-чай тюленям (Живополис)" if is_mega else "☕ Тюленям на чай (Живополис)"
    desc = (
        "Поддержка разработки Живополиса! В награду: +$10 000 и редкий лутбокс."
        if is_mega
        else "Тёплый чай разработчикам! В награду: +$2 500 и лутбокс благодарности."
    )

    use_provider = bool(settings.payments_provider_token.strip())
    currency = "USD" if use_provider else "XTR"
    price_amount = (500 if is_mega else 200) if use_provider else stars_amount
    provider_token = settings.payments_provider_token if use_provider else ""

    invoice_url = await bot.create_invoice_link(
        title=title,
        description=desc,
        payload=f"donate:{payload.tier}:{player.telegram_id}",
        provider_token=provider_token,
        currency=currency,
        prices=[LabeledPrice(label=title, amount=price_amount)],
    )
    return {"invoice_url": invoice_url, "currency": currency, "amount": price_amount}
