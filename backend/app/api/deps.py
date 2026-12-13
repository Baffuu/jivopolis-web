from datetime import datetime, timezone

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import Settings, get_settings
from ..core.security import TelegramUser, verify_telegram_init_data
from ..db import get_db
from ..db.models import User
from ..services.beta_service import is_user_allowed_db
from ..services.travel_service import settle_player_travel
from ..services.user_service import get_user

_MAX_SQLITE_INT = 9_223_372_036_854_775_807


def _ensure_aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


async def get_current_tg_user(
    x_telegram_init_data: str | None = Header(default=None),
    x_dev_user_id: int | None = Header(default=None, ge=1, le=_MAX_SQLITE_INT),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> TelegramUser:
    """Authenticate request via Telegram initData or dev fallback, enforcing closed beta."""
    tg_user: TelegramUser | None = None
    if x_telegram_init_data:
        tg_user = verify_telegram_init_data(x_telegram_init_data, settings.bot_token)
    elif settings.env == "dev":
        uid = x_dev_user_id or settings.dev_user_id
        tg_user = TelegramUser(id=uid, first_name=settings.dev_user_name)
    else:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Откройте Живополис через Telegram-бота (отсутствует подпись initData)",
        )

    if not await is_user_allowed_db(db, settings, tg_user.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Закрытый бета-тест Живополиса. Ваш Telegram ID: {tg_user.id} "
                "— передайте его администратору для доступа."
            ),
        )
    return tg_user


async def get_current_player(
    tg_user: TelegramUser = Depends(get_current_tg_user),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Load registered player and auto-settle finished trips."""
    player = await get_user(db, tg_user.id)
    if player is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Player not registered",
        )
    if player.is_banned:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Player is banned",
        )

    if player.travel_finishes_at is not None and player.travel_destination:
        if _ensure_aware(player.travel_finishes_at) <= datetime.now(timezone.utc):
            await settle_player_travel(db, player)

    return player


async def get_active_player(
    player: User = Depends(get_current_player),
) -> User:
    """Enforce vitality and prison checks before performing gameplay actions."""
    if player.health < 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Вы погибли — восстановитесь в городской клинике",
        )
    if player.prison_until is not None:
        until = _ensure_aware(player.prison_until)
        now = datetime.now(timezone.utc)
        if until > now:
            rem = int((until - now).total_seconds())
            mins, secs = divmod(rem, 60)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Вы находитесь в тюрьме (осталось {mins} мин {secs} сек)",
            )
    return player


def ensure_not_in_transit(player: User) -> None:
    """Reject location-bound actions while player is actively traveling."""
    if player.travel_finishes_at is not None and player.travel_destination:
        if _ensure_aware(player.travel_finishes_at) > datetime.now(timezone.utc):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Вы находитесь в пути и не можете выполнять действия на остановке",
            )
