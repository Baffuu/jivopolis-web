from urllib.parse import urlencode

from aiogram import Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    WebAppInfo,
)

from ..core.config import get_settings

router = Router()


@router.message(Command("id"))
async def cmd_id(message: Message) -> None:
    if message.from_user is None:
        return
    await message.answer(
        f"🆔 Ваш Telegram ID: <code>{message.from_user.id}</code>\n"
        "Передайте его организатору, чтобы получить доступ к закрытому бета-тесту."
    )


@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject) -> None:
    if message.from_user is None:
        return

    settings = get_settings()
    uid = message.from_user.id
    if not settings.is_user_allowed(uid):
        await message.answer(
            "🔒 <b>Закрытый бета-тест Живополиса</b>\n\n"
            "Доступ сейчас открыт только для участников теста.\n"
            f"Ваш Telegram ID: <code>{uid}</code>\n"
            "Отправьте этот ID владельцу бота для включения в белый список."
        )
        return

    text = (
        f"🦎 Привет, <b>{message.from_user.full_name}</b>!\n"
        "Добро пожаловать в <b>Живополис</b> — симулятор жизни в формате Telegram Mini App."
    )

    if settings.webapp_url.startswith("https://"):
        launch_url = settings.webapp_url
        start_arg = (command.args or "").strip()
        if start_arg:
            sep = "&" if "?" in launch_url else "?"
            launch_url = f"{launch_url}{sep}{urlencode({'startapp': start_arg})}"

        markup = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="🎮 Открыть Живополис",
                        web_app=WebAppInfo(url=launch_url),
                    )
                ]
            ]
        )
        await message.answer(text, reply_markup=markup)
    else:
        await message.answer(
            text
            + "\n\n⚙️ <i>Dev-режим: укажите HTTPS WEBAPP_URL в .env (или запустите через run_beta.ps1) для кнопки Mini App.</i>"
        )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(
        "ℹ️ Нажмите /start, чтобы открыть мини-приложение Живополис.\n"
        "Команда /id покажет ваш Telegram ID для закрытого бета-теста."
    )
