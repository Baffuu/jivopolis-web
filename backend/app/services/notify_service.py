from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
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
