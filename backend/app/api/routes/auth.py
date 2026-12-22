from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import Settings, get_settings
from ...core.security import TelegramUser
from ...db import get_db
from ...db.models import User
from ...game_data import ITEMS, LEVEL_THRESHOLDS
from ...game_data.story import STORY_ENDINGS
from ...services.travel_service import settle_player_travel
from ...services.user_service import get_user, register_user
from ..deps import get_current_tg_user
from ..schemas import AuthMeResponse, PlayerResponse, RegisterRequest

router = APIRouter(prefix="/auth", tags=["auth"])


def to_player_response(player: User) -> PlayerResponse:
    mask_emoji = (
        ITEMS[player.mask_item_key].emoji
        if player.mask_item_key and player.mask_item_key in ITEMS
        else None
    )
    curr_xp = (
        LEVEL_THRESHOLDS[player.level]
        if player.level < len(LEVEL_THRESHOLDS)
        else 0
    )
    next_xp = (
        LEVEL_THRESHOLDS[player.level + 1]
        if player.level + 1 < len(LEVEL_THRESHOLDS)
        else None
    )
    now = datetime.now(timezone.utc)
    prison_left = 0
    if player.prison_until is not None:
        until = (
            player.prison_until
            if player.prison_until.tzinfo is not None
            else player.prison_until.replace(tzinfo=timezone.utc)
        )
        if until > now:
            prison_left = int((until - now).total_seconds())

    return PlayerResponse(
        telegram_id=player.telegram_id,
        nickname=player.nickname,
        bio=player.bio,
        race=player.race,
        mask_item_key=player.mask_item_key,
        display_emoji=mask_emoji or player.race,
        profile_type=player.profile_type,
        nonick_cmds=player.nonick_cmds,
        balance=player.balance,
        health=player.health,
        level=player.level,
        xp=player.xp,
        current_level_xp=curr_xp,
        next_level_xp=next_xp,
        is_dead=player.health < 1,
        is_imprisoned=prison_left > 0,
        prison_seconds_left=prison_left,
        oscar_purchases=player.oscar_purchases,
        current_place=player.current_place,
        metro_line=player.metro_line,
        travel_destination=player.travel_destination,
        travel_transport=player.travel_transport,
        travel_finishes_at=player.travel_finishes_at,
        delivery_place=player.delivery_place,
        delivery_deadline_at=player.delivery_deadline_at,
        prison_until=player.prison_until,
        clan_id=player.clan_id,
        rank=player.rank,
        is_ready=player.is_ready,
        notifications_enabled=getattr(player, "notifications_enabled", True),
        photo_file_id=player.photo_file_id,
        inviter_id=player.inviter_id,
        created_at=player.created_at,
        last_seen_at=player.last_seen_at,
        total_jackpots=player.total_jackpots,
        gears_today=player.gears_today,
        tower_floor=getattr(player, "tower_floor", 1),
        tower_best_floor=getattr(player, "tower_best_floor", 0),
        tower_hp=getattr(player, "tower_hp", 100),
        tower_run_wins=getattr(player, "tower_run_wins", 0),
        duel_wins=getattr(player, "duel_wins", 0),
        duel_losses=getattr(player, "duel_losses", 0),
        story_ending_key=getattr(player, "story_ending_key", None),
        story_title=(
            STORY_ENDINGS[player.story_ending_key]["title"]
            if getattr(player, "story_ending_key", None) in STORY_ENDINGS
            else None
        ),
        story_perk_label=(
            STORY_ENDINGS[player.story_ending_key]["perk_label"]
            if getattr(player, "story_ending_key", None) in STORY_ENDINGS
            else None
        ),
        showcase_items=list(getattr(player, "showcase_items_json", None) or [])[:4],
        title_key=getattr(player, "title_key", None),
        frame_key=getattr(player, "frame_key", None),
        mood_status=getattr(player, "mood_status", None),
        pass_1945_active=bool(
            getattr(player, "pass_1945_until", None)
            and (
                player.pass_1945_until
                if player.pass_1945_until.tzinfo is not None
                else player.pass_1945_until.replace(tzinfo=timezone.utc)
            )
            > now
        ),
        pass_1945_until=getattr(player, "pass_1945_until", None),
        login_streak=int(getattr(player, "login_streak", 0) or 0),
        active_buff_key=(
            getattr(player, "active_buff_key", None)
            if (
                getattr(player, "active_buff_until", None)
                and (
                    player.active_buff_until
                    if player.active_buff_until.tzinfo is not None
                    else player.active_buff_until.replace(tzinfo=timezone.utc)
                )
                > now
            )
            else None
        ),
        active_buff_label=(
            {
                "income_15": "Раф Бодрости (+15% $)",
                "xp_10": "Мятный настой (+10% XP)",
                "raid_25": "Ночной Суп (+25% рейд)",
            }.get(getattr(player, "active_buff_key", None) or "")
            if (
                getattr(player, "active_buff_until", None)
                and (
                    player.active_buff_until
                    if player.active_buff_until.tzinfo is not None
                    else player.active_buff_until.replace(tzinfo=timezone.utc)
                )
                > now
            )
            else None
        ),
        active_buff_until=(
            getattr(player, "active_buff_until", None)
            if (
                getattr(player, "active_buff_until", None)
                and (
                    player.active_buff_until
                    if player.active_buff_until.tzinfo is not None
                    else player.active_buff_until.replace(tzinfo=timezone.utc)
                )
                > now
            )
            else None
        ),
        gear_tool_key=getattr(player, "gear_tool_key", None),
        gear_charm_key=getattr(player, "gear_charm_key", None),
        is_admin=player.telegram_id in get_settings().admin_ids,
    )


@router.get("/me", response_model=AuthMeResponse)
async def auth_me(
    request: Request,
    tg_user: TelegramUser = Depends(get_current_tg_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthMeResponse:
    player = await get_user(db, tg_user.id)
    if player is not None and player.travel_finishes_at is not None:
        await settle_player_travel(db, player)
    bot_username = getattr(request.app.state, "bot_username", None) or settings.bot_username or None
    return AuthMeResponse(
        registered=player is not None,
        telegram_id=tg_user.id,
        telegram_name=tg_user.full_name,
        player=to_player_response(player) if player is not None else None,
        bot_username=bot_username,
        is_admin=tg_user.id in settings.admin_ids,
    )


@router.post("/register", response_model=PlayerResponse)
async def register(
    payload: RegisterRequest,
    tg_user: TelegramUser = Depends(get_current_tg_user),
    db: AsyncSession = Depends(get_db),
) -> PlayerResponse:
    player = await register_user(
        db=db,
        tg_user=tg_user,
        nickname=payload.nickname,
        race=payload.race,
        inviter_id=payload.inviter_id,
    )
    return to_player_response(player)
