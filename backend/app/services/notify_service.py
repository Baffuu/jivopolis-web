from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from fastapi import HTTPException, Response, status
from fastapi.responses import RedirectResponse
from loguru import logger

from ..core.config import get_settings
from ..db.models import User

_ACTIVE_BOT: Bot | None = None


def set_active_bot(bot: Bot | None) -> None:
    global _ACTIVE_BOT
    _ACTIVE_BOT = bot


def get_active_bot() -> Bot | None:
    return _ACTIVE_BOT


async def notify_user_dm(
    target_id: int, text: str, include_webapp_button: bool = True
) -> bool:
    """Send a best-effort Telegram DM push notification without raising."""
    bot = _ACTIVE_BOT
    if bot is None or target_id <= 0:
        return False

    settings = get_settings()
    markup = None
    if include_webapp_button and settings.webapp_url.startswith("https://"):
        markup = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="🎮 Открыть Живополис",
                        web_app=WebAppInfo(url=settings.webapp_url),
                    )
                ]
            ]
        )

    try:
        await bot.send_message(target_id, text, reply_markup=markup)
        return True
    except Exception as exc:
        logger.debug(f"DM notify skipped for {target_id}: {exc}")
        return False


async def notify_player_if_enabled(player: User, text: str) -> bool:
    if not getattr(player, "notifications_enabled", True):
        return False
    return await notify_user_dm(player.telegram_id, text)


async def tglog(text: str, tag: str = "") -> None:
    """Send structured audit event to configured LOG_CHAT_ID (no-op if disabled)."""
    bot = _ACTIVE_BOT
    if bot is None:
        return
    settings = get_settings()
    if not settings.log_chat_id:
        return
    msg = f"{text}\n\n{tag}".strip() if tag else text
    try:
        await bot.send_message(settings.log_chat_id, msg, disable_notification=True)
    except Exception as exc:
        logger.debug(f"tglog skipped: {exc}")


async def telegram_photo_response(photo_file_id: str | None) -> Response:
    """Serve a stored external URL redirect or Telegram file_id bytes cleanly."""
    if not photo_file_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Фото не установлено")
    if photo_file_id.startswith(("https://", "http://")):
        return RedirectResponse(url=photo_file_id)
    bot = get_active_bot()
    if bot is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Бот не активен")
    try:
        file_info = await bot.get_file(photo_file_id)
        if not file_info.file_path:
            raise RuntimeError("Empty Telegram file path")
        buf = await bot.download_file(file_info.file_path)
        data = buf.read() if buf is not None else b""
        if not data:
            raise RuntimeError("Empty downloaded photo")
        return Response(
            content=data,
            media_type="image/jpeg",
            headers={"Cache-Control": "private, max-age=300"},
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Фото недоступно") from exc
