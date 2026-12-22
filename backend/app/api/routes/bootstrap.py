"""Single-round-trip lean bootstrap endpoint (reused world/inventory, no bloated off-screen catalogs)."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import Settings, get_settings
from ...core.security import TelegramUser
from ...db import get_db
from ...db.models import DirectTrade, UserPet
from ...services.clan_service import list_clans
from ...services.club_service import get_daily_streak_info, get_onboarding_guide
from ...services.combat_service import list_player_duels
from ...services.economy_service import list_shops_for_player
from ...services.expansion_service import PET_CATALOG
from ...services.life_service import get_life_feed
from ...services.mega_content_service import get_raid_boss
from ...services.minigames_service import get_activities_status
from ...services.pass_service import get_weekly_pass_overview
from ...services.story_service import get_story_state
from ...services.travel_service import (
    get_nearby_players,
    settle_player_travel,
)
from ...services.user_service import ensure_world_initialized, get_inventory_map, get_user
from ..deps import get_current_tg_user
from .auth import to_player_response
from .player import build_inventory_entries
from .world import build_world_state, get_world_meta_version

router = APIRouter(tags=["bootstrap"])


@router.get("/bootstrap")
async def bootstrap_state(
    request: Request,
    tg_user: TelegramUser = Depends(get_current_tg_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Return auth + player + main-screen state in a single lean round-trip."""
    player = await get_user(db, tg_user.id)
    bot_username = (
        getattr(request.app.state, "bot_username", None)
        or settings.bot_username
        or None
    )
    meta_version = get_world_meta_version()

    if player is None:
        return {
            "registered": False,
            "telegram_id": tg_user.id,
            "telegram_name": tg_user.full_name,
            "bot_username": bot_username,
            "is_admin": tg_user.id in settings.admin_ids,
            "meta_version": meta_version,
            "player": None,
        }

    if player.travel_finishes_at is not None and player.travel_destination:
        await settle_player_travel(db, player)

    # Preload shared singleton world state and player inventory once (eliminates duplicate SQL)
    world = await ensure_world_initialized(db)
    inv_map = await get_inventory_map(db, player.telegram_id)

    world_state = await build_world_state(db, preloaded_world=world)
    inventory = await build_inventory_entries(
        db, player, preloaded_world=world, preloaded_inv=inv_map
    )
    shops = await list_shops_for_player(
        db, player, preloaded_world=world, preloaded_inv=inv_map, local_only=True
    )
    activities_status = await get_activities_status(db, player, preloaded_inv=inv_map)
    nearby_players = await get_nearby_players(db, player)
    life_feed = await get_life_feed(db, player)
    local_clans = await list_clans(db, place=player.current_place, district_only=True)
    duels = await list_player_duels(db, player)
    story = await get_story_state(db, player)
    weekly_pass = await get_weekly_pass_overview(db, player)
    onboarding = await get_onboarding_guide(db, player)
    streak = get_daily_streak_info(player)
    raid_boss = await get_raid_boss(db, player)

    pet_row = await db.get(UserPet, player.telegram_id)
    pet_badge = None
    if pet_row is not None:
        pdef = PET_CATALOG.get(pet_row.pet_key)
        if pdef:
            pet_badge = {"emoji": pdef["emoji"], "name": pet_row.name}

    pending_trades_count = int(
        (
            await db.execute(
                select(func.count())
                .select_from(DirectTrade)
                .where(
                    DirectTrade.receiver_id == player.telegram_id,
                    DirectTrade.status == "pending",
                )
            )
        ).scalar_one()
        or 0
    )

    return {
        "registered": True,
        "telegram_id": tg_user.id,
        "telegram_name": tg_user.full_name,
        "bot_username": bot_username,
        "is_admin": tg_user.id in settings.admin_ids,
        "meta_version": meta_version,
        "player": to_player_response(player),
        "world_state": world_state,
        "inventory": inventory,
        "nearby_players": nearby_players,
        "shops": shops,
        "activities_status": activities_status,
        "life_feed": life_feed,
        "local_clans": local_clans,
        "duels": duels,
        "story": story,
        "weekly_pass": weekly_pass,
        "onboarding": onboarding,
        "streak": streak,
        "pet_badge": pet_badge,
        "pending_trades_count": pending_trades_count,
        "raid_boss": raid_boss,
    }
