from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta, timezone
from html import escape
import re
from typing import Any

from aiogram import Bot, F, Router
from aiogram.enums import ChatMemberStatus, MessageEntityType
from aiogram.filters import ChatMemberUpdatedFilter, CommandStart, IS_MEMBER, IS_NOT_MEMBER
from aiogram.types import ChatMemberUpdated, ChatPermissions, Message
from fastapi import HTTPException

from ..core.config import get_settings
from ..db import async_session_factory
from ..db.models import Clan
from ..services.beta_service import is_user_allowed_db
from ..services.bot_ops_service import (
    bind_or_get_group_clan,
    check_clan_message_filter,
    handle_group_nonick_command,
    roll_group_gameclub_dice,
)
from ..services.clan_service import rob_clan_treasury
from ..services.minigames_service import open_lootbox
from ..services.notify_service import tglog
from ..services.social_service import attack_other_player, heal_or_resurrect_player
from ..services.user_service import get_user

group_router = Router()

_BOT_MENTION_RE = re.compile(r"@[A-Za-z0-9_]*bot\b", re.IGNORECASE)
_URL_RE = re.compile(r"(https?://|t\.me/)", re.IGNORECASE)


async def _is_chat_admin(bot: Bot | None, chat_id: int, user_id: int) -> bool:
    if user_id in get_settings().admin_ids:
        return True
    if bot is None:
        return False
    try:
        member = await bot.get_chat_member(chat_id, user_id)
        return member.status in (ChatMemberStatus.CREATOR, ChatMemberStatus.ADMINISTRATOR)
    except Exception:
        return False


def _extract_message_filter_flags(message: Message) -> dict[str, bool]:
    text = message.text or message.caption or ""
    entities = list(message.entities or ()) + list(message.caption_entities or ())
    has_link_entity = any(
        ent.type in (MessageEntityType.URL, MessageEntityType.TEXT_LINK)
        for ent in entities
    )
    return {
        "links": bool(has_link_entity or _URL_RE.search(text)),
        "bot_links": bool(_BOT_MENTION_RE.search(text)),
        "forwards": message.forward_origin is not None,
        "audio": message.audio is not None,
        "voice": message.voice is not None,
        "video": message.video is not None,
        "video_note": message.video_note is not None,
        "sticker": message.sticker is not None,
        "photo": bool(message.photo),
        "document": message.document is not None or message.animation is not None,
        "commands": text.startswith("/"),
    }


async def clan_filter_middleware(
    handler: Callable[[Message, dict[str, Any]], Awaitable[Any]],
    event: Message,
    data: dict[str, Any],
) -> Any:
    """Enforce the 11 configurable clan auto-delete filters in group chats."""
    if event.chat.type not in ("group", "supergroup") or event.from_user is None or event.from_user.is_bot:
        return await handler(event, data)

    async with async_session_factory() as db:
        clan = await db.get(Clan, event.chat.id)
        filters_json = dict(clan.filters_json or {}) if clan else {}

    if not any(filters_json.values()):
        return await handler(event, data)

    flags = _extract_message_filter_flags(event)
    violated = check_clan_message_filter(flags, filters_json)
    if not violated:
        return await handler(event, data)

    if await _is_chat_admin(event.bot, event.chat.id, event.from_user.id):
        return await handler(event, data)

    try:
        await event.delete()
        return None
    except Exception:
        return await handler(event, data)


@group_router.my_chat_member(ChatMemberUpdatedFilter(member_status_changed=IS_NOT_MEMBER >> IS_MEMBER))
async def on_bot_added_to_group(event: ChatMemberUpdated) -> None:
    """Reject non-beta group additions cleanly during closed beta."""
    if event.chat.type not in ("group", "supergroup"):
        return
    settings = get_settings()
    actor_id = event.from_user.id if event.from_user else 0

    async with async_session_factory() as db:
        allowed = await is_user_allowed_db(db, settings, actor_id) if actor_id else False

    if not allowed:
        try:
            await event.bot.send_message(
                event.chat.id,
                "🔒 <b>Закрытый бета-тест Живополиса</b>\n"
                "Добавлять бота в группы могут только участники бета-теста.",
            )
            await event.bot.leave_chat(event.chat.id)
        except Exception:
            pass
        await tglog(f"🚫 Отклонён вход в группу {event.chat.title} ({event.chat.id}) от {actor_id}", tag="#group_blocked")
        return

    try:
        await event.bot.send_message(
            event.chat.id,
            "🦎 <b>Живополис на связи!</b>\n"
            "Чтобы превратить эту группу в клан, администратор чата может ввести <code>/start</code>.\n"
            "Чтобы настроить фильтры и постройки — откройте вкладку «Кланы» в Mini App!",
        )
    except Exception:
        pass
    await tglog(f"💬 Бот добавлен в группу {event.chat.title} ({event.chat.id})", tag="#group_join")


@group_router.message(F.chat.type.in_({"group", "supergroup"}), CommandStart())
async def cmd_group_start(message: Message) -> None:
    if message.from_user is None:
        return
    uid = message.from_user.id
    settings = get_settings()
    async with async_session_factory() as db:
        if not await is_user_allowed_db(db, settings, uid):
            await message.reply("🔒 Бот сейчас в закрытом бета-тесте.")
            return
        if not await _is_chat_admin(message.bot, message.chat.id, uid):
            await message.reply("🛡 Привязать группу к клану может только администратор этого чата.")
            return
        player = await get_user(db, uid)
        if player is None:
            await message.reply("❌ Сначала создайте персонажа в личном чате с ботом (/start).")
            return
        invite_link = f"https://t.me/{message.chat.username}" if message.chat.username else None
        _, _, text = await bind_or_get_group_clan(
            db,
            message.chat.id,
            message.chat.title or "Клан Живополиса",
            player,
            invite_link=invite_link,
        )
    await message.reply(text)


@group_router.message(F.chat.type.in_({"group", "supergroup"}), F.dice.emoji == "🎰")
async def handle_group_slot_dice(message: Message) -> None:
    if message.from_user is None or message.dice is None or message.forward_origin is not None:
        return
    uid = message.from_user.id
    settings = get_settings()
    async with async_session_factory() as db:
        if not await is_user_allowed_db(db, settings, uid):
            return
        player = await get_user(db, uid)
        if player is None:
            return
        handled, reply = await roll_group_gameclub_dice(
            db, player, message.chat.id, message.dice.value
        )
    if handled and reply:
        await message.reply(reply)


async def _exec_group_mod_action(
    message: Message, action: str, arg: str = ""
) -> None:
    if message.from_user is None or message.bot is None:
        return
    chat_id = message.chat.id
    sender_id = message.from_user.id

    if action == "chat_id":
        target_part = (
            f"\n🎯 ID собеседника: <code>{message.reply_to_message.from_user.id}</code>"
            if message.reply_to_message and message.reply_to_message.from_user
            else ""
        )
        await message.reply(f"💬 ID чата: <code>{chat_id}</code>{target_part}")
        return

    if not await _is_chat_admin(message.bot, chat_id, sender_id):
        await message.reply("🛡 Команда доступна только администраторам чата.")
        return

    if action == "unpin":
        try:
            await message.bot.unpin_chat_message(chat_id)
            await message.reply("📌 Сообщение откреплено.")
        except Exception:
            await message.reply("❌ Не удалось открепить (проверьте права бота).")
        return

    reply_msg = message.reply_to_message
    if reply_msg is None:
        await message.reply("ℹ️ Ответьте (reply) на сообщение участника, чтобы применить действие.")
        return

    if action == "pin":
        try:
            await message.bot.pin_chat_message(chat_id, reply_msg.message_id, disable_notification=False)
            await message.reply("📣 Сообщение закреплено!")
        except Exception:
            await message.reply("❌ Нет прав на закрепление сообщений.")
        return

    if reply_msg.from_user is None:
        await message.reply("❌ Не удалось определить автора сообщения.")
        return
    target_id = reply_msg.from_user.id
    target_name = escape(reply_msg.from_user.full_name)

    try:
        if action == "mute":
            mins = int(arg) if arg.isdigit() else 15
            mins = max(1, min(43_200, mins))
            until = datetime.now(timezone.utc) + timedelta(minutes=mins)
            await message.bot.restrict_chat_member(
                chat_id,
                target_id,
                permissions=ChatPermissions(can_send_messages=False),
                until_date=until,
            )
            await message.reply(f"🔇 <b>{target_name}</b> обеззвучен на {mins} мин.")
        elif action == "unmute":
            await message.bot.restrict_chat_member(
                chat_id,
                target_id,
                permissions=ChatPermissions(
                    can_send_messages=True,
                    can_send_audios=True,
                    can_send_documents=True,
                    can_send_photos=True,
                    can_send_videos=True,
                    can_send_other_messages=True,
                    can_add_web_page_previews=True,
                ),
            )
            await message.reply(f"🔊 С участника <b>{target_name}</b> сняты ограничения.")
        elif action == "kick":
            await message.bot.ban_chat_member(chat_id, target_id)
            await message.bot.unban_chat_member(chat_id, target_id, only_if_banned=True)
            await message.reply(f"💥 <b>{target_name}</b> исключён из чата.")
        elif action == "ban":
            await message.bot.ban_chat_member(chat_id, target_id)
            await message.reply(f"⛔ <b>{target_name}</b> заблокирован в чате.")
        elif action == "unban":
            await message.bot.unban_chat_member(chat_id, target_id, only_if_banned=True)
            await message.reply(f"🕊 <b>{target_name}</b> разблокирован в чате.")
        elif action == "promote":
            await message.bot.promote_chat_member(
                chat_id,
                target_id,
                can_manage_chat=True,
                can_delete_messages=True,
                can_restrict_members=True,
                can_pin_messages=True,
                can_invite_users=True,
            )
            if arg:
                await message.bot.set_chat_administrator_custom_title(chat_id, target_id, arg[:16])
            await message.reply(f"👑 <b>{target_name}</b> назначен модератором чата!")
        elif action == "prefix":
            if not arg:
                await message.reply("Формат (reply): <code>!prefix Главный енот</code>")
                return
            await message.bot.set_chat_administrator_custom_title(chat_id, target_id, arg[:16])
            await message.reply(f"🏷 Префикс <b>{target_name}</b>: «{escape(arg[:16])}».")
        elif action == "demote":
            await message.bot.promote_chat_member(
                chat_id,
                target_id,
                can_manage_chat=False,
                can_delete_messages=False,
                can_restrict_members=False,
                can_pin_messages=False,
                can_invite_users=False,
                can_manage_video_chats=False,
                can_promote_members=False,
            )
            await message.reply(f"📉 С <b>{target_name}</b> сняты права администратора.")
    except Exception as exc:
        await message.reply(f"❌ Не удалось выполнить действие (проверьте права администратора у бота): {escape(str(exc)[:120])}")


@group_router.message(F.chat.type.in_({"group", "supergroup"}), F.text.startswith("!"))
async def handle_group_bang_commands(message: Message) -> None:
    if not message.text:
        return
    parts = message.text.strip().split(maxsplit=1)
    cmd = parts[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""
    mapping = {
        "!mute": "mute",
        "!мут": "mute",
        "!unmute": "unmute",
        "!размут": "unmute",
        "!promote": "promote",
        "!повысить": "promote",
        "!prefix": "prefix",
        "!префикс": "prefix",
        "!demote": "demote",
        "!разжаловать": "demote",
        "!pin": "pin",
        "!закреп": "pin",
        "!unpin": "unpin",
        "!откреп": "unpin",
        "!ban": "ban",
        "!бан": "ban",
        "!unban": "unban",
        "!разбан": "unban",
        "!kick": "kick",
        "!кик": "kick",
        "!chat_id": "chat_id",
    }
    action = mapping.get(cmd)
    if action is not None:
        await _exec_group_mod_action(message, action, arg)


@group_router.message(F.chat.type.in_({"group", "supergroup"}), F.sticker)
async def handle_group_stickers(message: Message) -> None:
    if message.from_user is None or message.sticker is None:
        return
    emoji = message.sticker.emoji or ""

    mod_stickers = {"⛔": "ban", "📣": "pin", "👑": "promote", "💥": "kick", "📌": "pin"}
    if emoji in mod_stickers:
        if await _is_chat_admin(message.bot, message.chat.id, message.from_user.id):
            await _exec_group_mod_action(message, mod_stickers[emoji])
        return

    if emoji not in {"📦", "🖥", "💊", "🔫", "🧪"}:
        return

    settings = get_settings()
    uid = message.from_user.id
    reply_target_id = (
        message.reply_to_message.from_user.id
        if message.reply_to_message and message.reply_to_message.from_user
        else None
    )

    async with async_session_factory() as db:
        if not await is_user_allowed_db(db, settings, uid):
            return
        player = await get_user(db, uid)
        if player is None:
            return
        try:
            if emoji == "📦":
                _, ev = await open_lootbox(db, player)
                await message.reply("\n".join(ev))
            elif emoji == "🖥":
                target_clan_id = message.chat.id
                if reply_target_id:
                    target_u = await get_user(db, reply_target_id)
                    if target_u and target_u.clan_id:
                        target_clan_id = target_u.clan_id
                _, ev = await rob_clan_treasury(db, player, target_clan_id)
                await message.reply("\n".join(ev))
            elif emoji == "💊":
                if not reply_target_id:
                    return
                _, ev = await heal_or_resurrect_player(db, player, reply_target_id)
                await message.reply("\n".join(ev))
            elif emoji in {"🔫", "🧪"}:
                if not reply_target_id:
                    return
                weapon = "gun" if emoji == "🔫" else "poison"
                _, ev = await attack_other_player(db, player, reply_target_id, weapon)
                await message.reply("\n".join(ev))
        except HTTPException as exc:
            await message.reply(f"❌ {exc.detail}")


@group_router.message(F.chat.type.in_({"group", "supergroup"}), F.text)
async def handle_group_text_triggers(message: Message) -> None:
    if message.from_user is None or not message.text:
        return
    text = message.text.strip()
    if text.lower() == "живополис выйди":
        if await _is_chat_admin(message.bot, message.chat.id, message.from_user.id) and message.bot:
            try:
                await message.reply("👋 До встречи в Живополисе!")
                await message.bot.leave_chat(message.chat.id)
            except Exception:
                pass
        return

    settings = get_settings()
    uid = message.from_user.id
    reply_target_id = (
        message.reply_to_message.from_user.id
        if message.reply_to_message and message.reply_to_message.from_user
        else None
    )

    async with async_session_factory() as db:
        if not await is_user_allowed_db(db, settings, uid):
            return
        player = await get_user(db, uid)
        if player is None:
            return
        handled, reply = await handle_group_nonick_command(
            db, player, text, reply_target_id=reply_target_id
        )

    if handled and reply:
        await message.reply(reply)
