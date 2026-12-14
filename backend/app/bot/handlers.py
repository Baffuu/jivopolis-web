from datetime import datetime, timezone
import hashlib
from html import escape
import secrets
from urllib.parse import urlencode

from aiogram import F, Router
from aiogram.enums import ChatMemberStatus
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (
    CallbackQuery,
    ChosenInlineResult,
    ErrorEvent,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InlineQuery,
    InlineQueryResultArticle,
    InputTextMessageContent,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
    WebAppInfo,
)
from loguru import logger
from sqlalchemy import desc, func, select

from ..core.config import get_settings
from ..db import async_session_factory
from ..db.models import Clan, User, WorldState
from ..game_data import ITEMS
from ..services.beta_service import (
    add_beta_user,
    is_user_allowed_db,
    list_beta_entries,
    remove_beta_user,
)
from ..services.bot_ops_service import (
    buy_bot_inline_slot,
    cancel_bot_inline_slot,
    check_player_can_interact,
    claim_bot_cheque,
    handle_chosen_inline_cheque,
    handle_chosen_inline_slot,
    parse_cheque_query,
    parse_inline_slot_query,
)
from ..services.life_service import record_life_event
from ..services.minigames_service import open_lootbox
from ..services.notify_service import notify_user_dm, tglog
from ..services.user_service import add_inventory_item, compute_level, get_inventory_map, get_user

router = Router()


def _webapp_markup(start_arg: str | None = None) -> InlineKeyboardMarkup | None:
    settings = get_settings()
    if not settings.webapp_url.startswith("https://"):
        return None
    launch_url = settings.webapp_url
    if start_arg:
        sep = "&" if "?" in launch_url else "?"
        launch_url = f"{launch_url}{sep}{urlencode({'startapp': start_arg})}"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🎮 Открыть Живополис",
                    web_app=WebAppInfo(url=launch_url),
                )
            ]
        ]
    )


def _is_admin(user_id: int) -> bool:
    return user_id in get_settings().admin_ids


async def _staff_rank(user_id: int) -> int:
    if _is_admin(user_id):
        return 3
    async with async_session_factory() as db:
        u = await get_user(db, user_id)
        return int(u.rank) if u else 0


async def _edit_callback_message(callback: CallbackQuery, new_text: str) -> None:
    """Update either regular chat message or inline_message_id safely."""
    try:
        if callback.inline_message_id and callback.bot is not None:
            await callback.bot.edit_message_text(
                inline_message_id=callback.inline_message_id,
                text=new_text,
                reply_markup=None,
            )
        elif callback.message is not None:
            await callback.message.edit_text(new_text, reply_markup=None)
    except Exception:
        pass


@router.error()
async def on_bot_error(event: ErrorEvent) -> None:
    logger.exception(f"Bot update error: {event.exception}")
    await tglog(f"⚠️ Ошибка бота: <code>{escape(str(event.exception)[:300])}</code>", tag="#exception")


@router.message(Command("id"))
async def cmd_id(message: Message) -> None:
    if message.from_user is None:
        return
    await message.answer(
        f"🆔 Ваш Telegram ID: <code>{message.from_user.id}</code>\n"
        f"💬 ID этого чата: <code>{message.chat.id}</code>"
    )


@router.message(F.chat.type == "private", CommandStart())
async def cmd_start(message: Message, command: CommandObject) -> None:
    if message.from_user is None:
        return

    settings = get_settings()
    uid = message.from_user.id
    arg = (command.args or "").strip()

    async with async_session_factory() as db:
        allowed = await is_user_allowed_db(db, settings, uid)
        if not allowed:
            await message.answer(
                "🔒 <b>Закрытый бета-тест Живополиса</b>\n\n"
                "Доступ сейчас открыт только для участников теста.\n"
                f"Ваш Telegram ID: <code>{uid}</code>\n"
                "Отправьте этот ID владельцу бота для включения в белый список."
            )
            return

        if arg.isdigit():
            target = await get_user(db, int(arg))
            if target is not None and not target.is_banned:
                bal_part = (
                    f" | 💵 ${target.balance:,}"
                    if (target.profile_type == "public" or target.telegram_id == uid)
                    else ""
                )
                place_part = (
                    f"\n📍 Местность: <b>{escape(target.current_place)}</b>"
                    if (target.profile_type == "public" or target.telegram_id == uid)
                    else ""
                )
                markup = _webapp_markup(arg)
                await message.answer(
                    f"{target.race} <b>{escape(target.nickname)}</b> · Ур.{target.level}\n"
                    f"❤️ Здоровье: <b>{target.health}/100</b>{bal_part}{place_part}\n"
                    f"💬 «{escape(target.bio)}»",
                    reply_markup=markup,
                )
                return

    text = (
        f"🦎 Привет, <b>{escape(message.from_user.full_name)}</b>!\n"
        "Добро пожаловать в <b>Живополис</b> — симулятор жизни в формате Telegram Mini App."
    )
    markup = _webapp_markup(arg or None)
    if markup is not None:
        await message.answer(text, reply_markup=markup)
    else:
        await message.answer(
            text
            + "\n\n⚙️ <i>Dev-режим: укажите HTTPS WEBAPP_URL в .env (или запустите через run_beta.bat) для кнопки Mini App.</i>"
        )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    lines = [
        "ℹ️ <b>Команды Живополиса</b>",
        "• /start — открыть мини-приложение (в группе: привязать/показать клан)",
        "• /id — узнать свой Telegram ID и ID чата",
        "• /photo — установить фото для визитки (прикрепите фото или отправьте боту)",
        "• /delphoto — удалить фото с визитки",
        "• /clan_photo — обновить или удалить (<code>del</code>) фото клана",
        "• /donate — угостить тюленей чаем ☕ (поддержка проекта)",
        "",
        "💬 <b>Инлайн-режим в любом чате:</b>",
        "• <code>@бот $100</code> — выписать инлайн-чек на сумму",
        "• <code>@бот %50</code> — продать предмет из рюкзака (или <code>%50 -b</code> без Барахолки, <code>%0</code> — раздача)",
    ]
    rank = await _staff_rank(message.from_user.id) if message.from_user else 0
    if rank >= 2:
        lines.extend(
            [
                "",
                "🛠 <b>Команды персонала:</b>",
                "• <code>/beta_add &lt;id&gt; [заметка]</code> / <code>/beta_del &lt;id&gt;</code> / <code>/beta_list</code>",
                "• <code>/stats</code> — сводка сервера",
                "• <code>/getall [поиск]</code> — список игроков",
                "• <code>/select &lt;id&gt;</code> — карточка игрока в БД",
                "• <code>/update &lt;id&gt; &lt;поле&gt; &lt;значение&gt;</code>",
                "• <code>/give &lt;id&gt; &lt;сумма|item_key&gt; [кол-во]</code> · <code>/items [поиск]</code>",
                "• <code>/ban &lt;id&gt;</code> / <code>/globan &lt;id&gt;</code> / <code>/unban &lt;id&gt;</code>",
                "• <code>/setrank &lt;id&gt; &lt;0..3&gt;</code>",
            ]
        )
    await message.answer("\n".join(lines))


# ---------------------------------------------------------------------------
# Player & Clan Photo Management + DM Lootbox Sticker
# ---------------------------------------------------------------------------


@router.message(F.chat.type == "private", Command("photo"))
async def cmd_photo(message: Message) -> None:
    if message.from_user is None:
        return
    uid = message.from_user.id
    photo = message.photo[-1] if message.photo else (
        message.reply_to_message.photo[-1]
        if message.reply_to_message and message.reply_to_message.photo
        else None
    )
    if photo is None:
        await message.answer(
            "📷 Просто отправьте боту фотографию (или ответьте <code>/photo</code> на фото), и она появится на вашей визитке в Паспорте!"
        )
        return
    async with async_session_factory() as db:
        player = await get_user(db, uid)
        if player is None:
            await message.answer("❌ Сначала создайте персонажа в Mini App (/start).")
            return
        player.photo_file_id = photo.file_id
        await db.commit()
    await message.answer("✅ Фотография визитки обновлена! Полюбуйтесь ею в Живофоне → Паспорт.")


@router.message(F.chat.type == "private", Command("delphoto"))
async def cmd_delphoto(message: Message) -> None:
    if message.from_user is None:
        return
    async with async_session_factory() as db:
        player = await get_user(db, message.from_user.id)
        if player is None:
            await message.answer("❌ Игрок не найден.")
            return
        player.photo_file_id = None
        await db.commit()
    await message.answer("🗑 Фотография визитки удалена (теперь отображается ваш игровой аватар).")


@router.message(Command("clan_photo"))
async def cmd_clan_photo(message: Message, command: CommandObject) -> None:
    if message.from_user is None:
        return
    uid = message.from_user.id
    arg = (command.args or "").strip().lower()
    photo = message.photo[-1] if message.photo else (
        message.reply_to_message.photo[-1]
        if message.reply_to_message and message.reply_to_message.photo
        else None
    )

    is_chat_admin = False
    if message.chat.type in ("group", "supergroup") and message.bot:
        try:
            mem = await message.bot.get_chat_member(message.chat.id, uid)
            is_chat_admin = mem.status in (ChatMemberStatus.CREATOR, ChatMemberStatus.ADMINISTRATOR)
        except Exception:
            is_chat_admin = False

    async with async_session_factory() as db:
        player = await get_user(db, uid)
        target_clan_id = (
            message.chat.id
            if message.chat.type in ("group", "supergroup")
            else (player.clan_id if player else None)
        )
        clan = await db.get(Clan, target_clan_id) if target_clan_id else None
        if clan is None:
            await message.answer("❌ Клан не найден (привяжите группу или вступите в клан).")
            return
        if clan.owner_id != uid and not is_chat_admin and not _is_admin(uid):
            await message.answer("❌ Менять фото клана может глава или администратор привязанного чата.")
            return
        if arg in ("del", "clear", "удалить"):
            clan.photo_file_id = None
            await db.commit()
            await message.answer(f"🗑 Фото клана «{escape(clan.name)}» удалено.")
            return
        if photo is None:
            await message.answer(
                "🖼 Прикрепите фото с подписью <code>/clan_photo</code> (или отправьте <code>/clan_photo del</code> для удаления)."
            )
            return
        clan.photo_file_id = photo.file_id
        await db.commit()
    await message.answer(f"✅ Фотография клана «{escape(clan.name)}» обновлена!")


@router.message(F.chat.type == "private", F.photo)
async def handle_private_photo(message: Message) -> None:
    if message.from_user is None or not message.photo:
        return
    uid = message.from_user.id
    caption = (message.caption or "").strip().lower()
    file_id = message.photo[-1].file_id

    async with async_session_factory() as db:
        settings = get_settings()
        if not await is_user_allowed_db(db, settings, uid):
            return
        player = await get_user(db, uid)
        if player is None:
            await message.answer("Создайте персонажа через /start, затем отправьте фото.")
            return
        if caption.startswith("/clan_photo"):
            clan = await db.get(Clan, player.clan_id) if player.clan_id else None
            if clan is None or clan.owner_id != uid:
                await message.answer("❌ Менять фото клана может только глава.")
                return
            clan.photo_file_id = file_id
            await db.commit()
            await message.answer(f"✅ Фото клана «{escape(clan.name)}» обновлено!")
            return
        player.photo_file_id = file_id
        await db.commit()
    await message.answer("📷 Фото сохранено как обложка вашей визитки в Живополисе!")


@router.message(F.chat.type == "private", F.sticker)
async def handle_private_lootbox_sticker(message: Message) -> None:
    if message.from_user is None or message.sticker is None or message.sticker.emoji != "📦":
        return
    uid = message.from_user.id
    settings = get_settings()
    async with async_session_factory() as db:
        if not await is_user_allowed_db(db, settings, uid):
            return
        player = await get_user(db, uid)
        if player is None:
            return
        if block := check_player_can_interact(player):
            await message.reply(block)
            return
        try:
            _, ev = await open_lootbox(db, player)
            await message.reply("\n".join(ev))
        except Exception as exc:
            detail = getattr(exc, "detail", str(exc))
            await message.reply(f"❌ {escape(str(detail))}")


# ---------------------------------------------------------------------------
# Telegram Stars / Provider Donations («Тюленям на чай»)
# ---------------------------------------------------------------------------


@router.message(Command("donate"))
async def cmd_donate(message: Message) -> None:
    if message.from_user is None:
        return
    settings = get_settings()
    use_provider = bool(settings.payments_provider_token.strip())
    currency = "USD" if use_provider else "XTR"
    amount = 200 if use_provider else 25
    provider_token = settings.payments_provider_token if use_provider else ""

    await message.answer_invoice(
        title="☕ Тюленям на чай (Живополис)",
        description=(
            "Поддержка разработки Живополиса! В награду вы получите +$2 500 и 📦 лутбокс благодарности."
        ),
        payload=f"donate:tea:{message.from_user.id}",
        provider_token=provider_token,
        currency=currency,
        prices=[LabeledPrice(label="☕ Тюленям на чай", amount=amount)],
    )


@router.pre_checkout_query()
async def handle_pre_checkout(query: PreCheckoutQuery) -> None:
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def handle_successful_payment(message: Message) -> None:
    if message.from_user is None or message.successful_payment is None:
        return
    payload = message.successful_payment.invoice_payload or ""
    is_mega = ":mega:" in payload
    bonus_cash = 10_000 if is_mega else 2_500
    uid = message.from_user.id

    async with async_session_factory() as db:
        player = await get_user(db, uid)
        if player is not None:
            player.balance += bonus_cash
            await add_inventory_item(db, uid, "lootbox", 1)
            record_life_event(
                db,
                None,
                "city",
                f"🍩 {player.nickname} угостил тюленей чаем (+${bonus_cash:,} и 📦 лутбокс)!",
            )
            await db.commit()

    await tglog(f"☕ Донат от {uid}: +${bonus_cash:,}", tag="#donate")
    await message.answer(
        f"🍩 Спасибо за поддержку Живополиса!\n"
        f"Начислено <b>+${bonus_cash:,}</b> и <b>📦 Лутбокс x1</b> в рюкзак!"
    )


# ---------------------------------------------------------------------------
# Closed-Beta & Staff Admin Commands
# ---------------------------------------------------------------------------


@router.message(Command("beta_add"))
async def cmd_beta_add(message: Message, command: CommandObject) -> None:
    if message.from_user is None or await _staff_rank(message.from_user.id) < 3:
        return
    parts = (command.args or "").strip().split(maxsplit=1)
    if not parts or not parts[0].lstrip("-").isdigit():
        await message.answer("Формат: <code>/beta_add &lt;telegram_id&gt; [заметка]</code>")
        return
    target_id = int(parts[0])
    note = parts[1] if len(parts) > 1 else None
    async with async_session_factory() as db:
        created = await add_beta_user(db, target_id, added_by=message.from_user.id, note=note)
    status_txt = "добавлен" if created else "уже в списке (обновлён)"
    await tglog(f"🔑 Beta add {target_id} ({note or '-'}) by {message.from_user.id}", tag="#beta")
    await message.answer(f"✅ ID <code>{target_id}</code> {status_txt} в закрытую бету.")


@router.message(Command("beta_del"))
async def cmd_beta_del(message: Message, command: CommandObject) -> None:
    if message.from_user is None or await _staff_rank(message.from_user.id) < 3:
        return
    arg = (command.args or "").strip()
    if not arg.lstrip("-").isdigit():
        await message.answer("Формат: <code>/beta_del &lt;telegram_id&gt;</code>")
        return
    target_id = int(arg)
    async with async_session_factory() as db:
        removed = await remove_beta_user(db, target_id)
    if removed:
        await tglog(f"🔒 Beta del {target_id} by {message.from_user.id}", tag="#beta")
    await message.answer(
        f"🗑 ID <code>{target_id}</code> удалён из базы беты."
        if removed
        else f"ℹ️ ID <code>{target_id}</code> не найден в таблице беты (проверьте .env BETA_USER_IDS)."
    )


@router.message(Command("beta_list"))
async def cmd_beta_list(message: Message) -> None:
    if message.from_user is None or await _staff_rank(message.from_user.id) < 3:
        return
    settings = get_settings()
    async with async_session_factory() as db:
        data = await list_beta_entries(db, settings)
    env_ids: list[int] = data["env_ids"]  # type: ignore[assignment]
    admin_ids: list[int] = data["admin_ids"]  # type: ignore[assignment]
    db_entries: list[dict] = data["db_entries"]  # type: ignore[assignment]

    mode = "ОТКРЫТЫЙ (оба списка пусты)" if not env_ids and not db_entries else "ЗАКРЫТЫЙ"
    lines = [
        f"🔐 <b>Режим доступа:</b> {mode}",
        f"👑 <b>ADMIN_IDS:</b> {', '.join(map(str, admin_ids)) or '—'}",
        f"📄 <b>.env BETA_USER_IDS:</b> {', '.join(map(str, env_ids)) or '—'}",
        f"🗄 <b>База беты ({len(db_entries)}):</b>",
    ]
    for item in db_entries[:40]:
        note = f" — {escape(item['note'])}" if item.get("note") else ""
        lines.append(f"• <code>{item['telegram_id']}</code>{note}")
    await message.answer("\n".join(lines))


@router.message(Command("stats"))
async def cmd_stats(message: Message) -> None:
    if message.from_user is None or await _staff_rank(message.from_user.id) < 2:
        return
    async with async_session_factory() as db:
        total_users = (await db.execute(select(func.count()).select_from(User))).scalar_one()
        dead_users = (await db.execute(select(func.count()).select_from(User).where(User.health < 1))).scalar_one()
        traveling = (
            await db.execute(select(func.count()).select_from(User).where(User.travel_destination.is_not(None)))
        ).scalar_one()
        total_clans = (await db.execute(select(func.count()).select_from(Clan))).scalar_one()
        world = await db.get(WorldState, 1)

    treasury = world.treasury if world else 0
    await message.answer(
        "📊 <b>Сводка Живополиса</b>\n"
        f"• Игроков: <b>{total_users}</b> (в пути: {traveling}, без сознания: {dead_users})\n"
        f"• Кланов: <b>{total_clans}</b>\n"
        f"• Казна города: <b>${treasury:,}</b>"
    )


@router.message(Command("getall"))
async def cmd_getall(message: Message, command: CommandObject) -> None:
    if message.from_user is None or await _staff_rank(message.from_user.id) < 2:
        return
    search = (command.args or "").strip().lower()
    async with async_session_factory() as db:
        rows = (
            await db.execute(select(User).order_by(desc(User.balance)).limit(200))
        ).scalars().all()
    if search:
        rows = [
            u
            for u in rows
            if search in u.nickname.lower() or search == str(u.telegram_id)
        ]
    lines = [f"👥 <b>Игроки Живополиса ({len(rows[:35])} показаны)</b>"]
    for u in rows[:35]:
        ban_tag = " 🚫" if u.is_banned else ""
        rank_tag = f" [R{u.rank}]" if u.rank else ""
        lines.append(
            f"• <code>{u.telegram_id}</code> · {u.race} <b>{escape(u.nickname)}</b> "
            f"(Ур.{u.level}, ${u.balance:,}){rank_tag}{ban_tag}"
        )
    await message.answer("\n".join(lines))


@router.message(Command("select"))
async def cmd_select(message: Message, command: CommandObject) -> None:
    if message.from_user is None or await _staff_rank(message.from_user.id) < 2:
        return
    arg = (command.args or "").strip()
    if arg in ("", "self"):
        tid = message.from_user.id
    elif arg.lstrip("-").isdigit():
        tid = int(arg)
    else:
        await message.answer("Формат: <code>/select &lt;telegram_id|self&gt;</code>")
        return
    async with async_session_factory() as db:
        u = await get_user(db, tid)
        if u is None:
            await message.answer("❌ Игрок не найден.")
            return
        inv = await get_inventory_map(db, tid)
    await message.answer(
        f"🔍 <b>{u.race} {escape(u.nickname)}</b> (<code>{u.telegram_id}</code>)\n"
        f"💵 Баланс: <b>${u.balance:,}</b> | Ур.<b>{u.level}</b> ({u.xp} XP)\n"
        f"❤️ Здоровье: <b>{u.health}</b> | 📍 {escape(u.current_place)}\n"
        f"🛡 Rank: <b>{u.rank}</b> | Бан: <b>{u.is_banned}</b> | Профиль: <b>{u.profile_type}</b>\n"
        f"🏰 Клан ID: <code>{u.clan_id}</code> | Оскар: <b>{u.oscar_purchases}</b> | Inviter: <code>{u.inviter_id}</code>\n"
        f"🎒 Предметов в рюкзаке: <b>{sum(inv.values())}</b> ({len(inv)} типов)"
    )


@router.message(Command("update"))
async def cmd_update(message: Message, command: CommandObject) -> None:
    if message.from_user is None or await _staff_rank(message.from_user.id) < 3:
        return
    parts = (command.args or "").strip().split(maxsplit=2)
    if len(parts) < 3 or not parts[0].lstrip("-").isdigit():
        await message.answer(
            "Формат: <code>/update &lt;id&gt; &lt;balance|health|xp|level|rank|current_place|nickname|bio|race|profile_type|clan_id|oscar_purchases|nonick_cmds&gt; &lt;val&gt;</code>"
        )
        return
    tid, field, val = int(parts[0]), parts[1], parts[2].strip()
    allowed_fields = {
        "balance",
        "health",
        "xp",
        "level",
        "rank",
        "current_place",
        "nickname",
        "bio",
        "race",
        "profile_type",
        "clan_id",
        "oscar_purchases",
        "nonick_cmds",
    }
    if field not in allowed_fields:
        await message.answer(f"❌ Поле <code>{escape(field)}</code> нельзя менять через /update.")
        return

    async with async_session_factory() as db:
        u = await get_user(db, tid)
        if u is None:
            await message.answer("❌ Игрок не найден.")
            return
        if field in {"balance", "health", "xp", "level", "rank", "oscar_purchases"}:
            if not val.lstrip("-").isdigit():
                await message.answer("❌ Нужно целое число.")
                return
            num = int(val)
            if field == "health":
                num = max(0, min(100, num))
            elif field == "rank":
                num = max(0, min(3, num))
            setattr(u, field, max(0, num))
            if field == "xp":
                u.level = compute_level(u.xp)
        elif field == "clan_id":
            u.clan_id = None if val.lower() in {"none", "null", "0"} else int(val)
        elif field == "nonick_cmds":
            u.nonick_cmds = val.lower() in {"1", "true", "yes", "on", "да"}
        elif field == "profile_type":
            if val not in ("public", "private"):
                await message.answer("❌ profile_type должен быть public или private.")
                return
            u.profile_type = val
        else:
            setattr(u, field, val[:500 if field == "bio" else 64])
        await db.commit()

    await tglog(f"🛠 Staff {message.from_user.id}: {tid}.{field} = {val}", tag="#staff_update")
    await message.answer(f"✅ Обновлено: <code>{tid}.{field} = {escape(val)}</code>")


@router.message(Command("items"))
async def cmd_items(message: Message, command: CommandObject) -> None:
    if message.from_user is None or await _staff_rank(message.from_user.id) < 2:
        return
    q = (command.args or "").strip().lower()
    matched = [
        it for k, it in ITEMS.items()
        if not q or q in k.lower() or q in it.ru_name.lower()
    ]
    lines = [f"📦 <b>Предметы ({len(matched[:40])} показаны)</b>"]
    for it in matched[:40]:
        lines.append(f"• <code>{it.key}</code> — {it.emoji} {escape(it.ru_name)} (${it.price})")
    await message.answer("\n".join(lines))


@router.message(Command("setrank"))
async def cmd_setrank(message: Message, command: CommandObject) -> None:
    if message.from_user is None or await _staff_rank(message.from_user.id) < 3:
        return
    parts = (command.args or "").strip().split()
    if len(parts) != 2 or not parts[0].lstrip("-").isdigit() or not parts[1].isdigit():
        await message.answer("Формат: <code>/setrank &lt;telegram_id&gt; &lt;0..3&gt;</code>")
        return
    tid, new_rank = int(parts[0]), max(0, min(3, int(parts[1])))
    async with async_session_factory() as db:
        u = await get_user(db, tid)
        if u is None:
            await message.answer("❌ Игрок не найден.")
            return
        u.rank = new_rank
        await db.commit()
    await tglog(f"👑 Rank {tid} -> {new_rank} by {message.from_user.id}", tag="#setrank")
    await message.answer(f"👑 Игроку {escape(u.nickname)} установлен ранг <b>{new_rank}</b>.")


@router.message(Command("give"))
async def cmd_give(message: Message, command: CommandObject) -> None:
    if message.from_user is None or await _staff_rank(message.from_user.id) < 3:
        return
    parts = (command.args or "").strip().split()
    if len(parts) < 2 or not parts[0].lstrip("-").isdigit():
        await message.answer("Формат: <code>/give &lt;telegram_id&gt; &lt;сумма|item_key&gt; [+-кол-во]</code>")
        return
    target_id = int(parts[0])
    what = parts[1]
    qty = int(parts[2]) if len(parts) > 2 and parts[2].lstrip("+-").isdigit() else 1

    async with async_session_factory() as db:
        player = await get_user(db, target_id)
        if player is None:
            await message.answer(f"❌ Игрок <code>{target_id}</code> ещё не зарегистрирован в Mini App.")
            return
        if what.lstrip("+-").isdigit():
            cash = int(what)
            player.balance = max(0, player.balance + cash)
            await db.commit()
            await tglog(f"💵 Give ${cash:+,} -> {target_id} by {message.from_user.id}", tag="#give")
            await message.answer(f"💵 Игроку {escape(player.nickname)} начислено ${cash:+,} (баланс: ${player.balance:,}).")
            return
        if what not in ITEMS:
            await message.answer(f"❌ Неизвестный предмет <code>{escape(what)}</code> (список: /items).")
            return
        if qty < 0:
            inv = await get_inventory_map(db, target_id)
            cur = inv.get(what, 0)
            delta = -min(cur, abs(qty))
            await add_inventory_item(db, target_id, what, delta)
        else:
            delta = qty
            await add_inventory_item(db, target_id, what, delta)
        await db.commit()
        idef = ITEMS[what]
        await tglog(f"🎁 Give {what} {delta:+d} -> {target_id} by {message.from_user.id}", tag="#give")
        await message.answer(f"🎁 Игроку {escape(player.nickname)}: {idef.emoji} {idef.ru_name} ({delta:+d} шт.).")


@router.message(Command("ban", "globan", "unban"))
async def cmd_ban_toggle(message: Message, command: CommandObject) -> None:
    if message.from_user is None or await _staff_rank(message.from_user.id) < 2:
        return
    cmd_text = (message.text or "").lower()
    is_globan = cmd_text.startswith("/globan")
    is_ban = cmd_text.startswith(("/ban", "/globan"))
    arg = (command.args or "").strip()
    if not arg.lstrip("-").isdigit():
        await message.answer("Формат: <code>/ban &lt;id&gt;</code>, <code>/globan &lt;id&gt;</code> или <code>/unban &lt;id&gt;</code>")
        return
    target_id = int(arg)
    async with async_session_factory() as db:
        player = await get_user(db, target_id)
        if player is None:
            if not is_globan:
                await message.answer("❌ Игрок не найден (используйте /globan для превентивного бана).")
                return
            player = User(
                telegram_id=target_id,
                nickname=f"Бан_{target_id}",
                race="🐱",
                is_banned=True,
            )
            db.add(player)
        else:
            player.is_banned = is_ban
        await db.commit()
    tag = "#globan" if is_globan else ("#ban" if is_ban else "#unban")
    await tglog(f"{tag}: {player.nickname} ({target_id}) by {message.from_user.id}", tag=tag)
    if is_ban:
        await notify_user_dm(target_id, "🚫 Ваш профиль в Живополисе был заблокирован модерацией.", include_webapp_button=False)
    await message.answer(
        f"{'🔨 Глобально забанен' if is_globan else ('🔨 Забанен' if is_ban else '🕊 Разбанен')} игрок {escape(player.nickname)} (<code>{target_id}</code>)."
    )


# ---------------------------------------------------------------------------
# Inline Mode (@bot query / $cheque / %slot [-b] + chosen_inline_result)
# ---------------------------------------------------------------------------


@router.inline_query()
async def handle_inline_query(query: InlineQuery) -> None:
    settings = get_settings()
    uid = query.from_user.id
    raw_q = (query.query or "").strip()

    async with async_session_factory() as db:
        allowed = await is_user_allowed_db(db, settings, uid)
        if not allowed:
            await query.answer(
                [
                    InlineQueryResultArticle(
                        id="beta_locked",
                        title="🔒 Закрытый бета-тест Живополиса",
                        description="Доступ только по приглашению",
                        input_message_content=InputTextMessageContent(
                            message_text="🔒 <b>Живополис</b> сейчас в закрытом бета-тесте."
                        ),
                    )
                ],
                cache_time=15,
                is_personal=True,
            )
            return

        player = await get_user(db, uid)
        clan = await db.get(Clan, player.clan_id) if (player and player.clan_id) else None
        inv = await get_inventory_map(db, uid) if player else {}

    bot_me = await query.bot.get_me() if query.bot else None
    bot_user = bot_me.username if bot_me and bot_me.username else settings.bot_username
    invite_url = f"https://t.me/{bot_user}?startapp=ref_{uid}" if bot_user else settings.webapp_url

    if player is None:
        btn_row = (
            [[InlineKeyboardButton(text="🎮 Зайти в Живополис", url=invite_url)]]
            if invite_url.startswith("https://")
            else []
        )
        await query.answer(
            [
                InlineQueryResultArticle(
                    id="register",
                    title="🦎 Создать жителя в Живополисе",
                    description="Нажмите, чтобы отправить приглашение в игру",
                    input_message_content=InputTextMessageContent(
                        message_text="🦎 Залетай в <b>Живополис</b> — симулятор жизни прямо в Telegram!"
                    ),
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=btn_row) if btn_row else None,
                )
            ],
            cache_time=10,
            is_personal=True,
        )
        return

    if block := check_player_can_interact(player):
        await query.answer(
            [
                InlineQueryResultArticle(
                    id="blocked",
                    title=block,
                    description="Инлайн-функции временно недоступны",
                    input_message_content=InputTextMessageContent(message_text=block),
                )
            ],
            cache_time=5,
            is_personal=True,
        )
        return

    nick = escape(player.nickname)

    # 1) $<amount> Inline Cash Cheque
    cheque_amt = parse_cheque_query(raw_q)
    if cheque_amt is not None:
        if cheque_amt > player.balance:
            await query.answer(
                [
                    InlineQueryResultArticle(
                        id="cheque_nomoney",
                        title=f"❌ Недостаточно средств на чек ${cheque_amt:,}",
                        description=f"Ваш баланс: ${player.balance:,}",
                        input_message_content=InputTextMessageContent(
                            message_text=f"😓 Не хватило денег на чек ($<b>{player.balance:,}</b> доступно)."
                        ),
                    )
                ],
                cache_time=1,
                is_personal=True,
            )
            return
        nonce = secrets.token_hex(4)
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"💵 Забрать ${cheque_amt:,}",
                        callback_data=f"check:{uid}:{cheque_amt}:{nonce}",
                    )
                ]
            ]
        )
        await query.answer(
            [
                InlineQueryResultArticle(
                    id=f"chk:{uid}:{cheque_amt}:{nonce}",
                    title=f"🧾 Выписать чек на ${cheque_amt:,}",
                    description=f"Нажмите, чтобы отправить чек (ваш баланс: ${player.balance:,})",
                    input_message_content=InputTextMessageContent(
                        message_text=(
                            f"🧾 <b>Именной чек Живополиса</b>\n"
                            f"Отправитель: <b>{nick}</b>\n"
                            f"Сумма: <b>${cheque_amt:,}</b>\n\n"
                            "Нажмите кнопку ниже, чтобы забрать деньги (или отправитель может отозвать)."
                        )
                    ),
                    reply_markup=kb,
                )
            ],
            cache_time=1,
            is_personal=True,
        )
        return

    # 2) %<price> [-b] Inline P2P Item Slots
    slot_spec = parse_inline_slot_query(raw_q)
    if slot_spec is not None:
        price, flag_b = slot_spec
        auto_bazaar = 1 if (price > 0 and not flag_b) else 0
        slot_results: list[InlineQueryResultArticle] = []
        nonce = secrets.token_hex(3)
        for item_key, qty in inv.items():
            if qty < 1 or item_key not in ITEMS:
                continue
            idef = ITEMS[item_key]
            buy_cb = f"slot:buy:{uid}:{item_key}:{price}:{nonce}"
            del_cb = f"slot:del:{uid}:{item_key}:{price}:{nonce}"
            result_id = f"slt:{uid}:{item_key}:{price}:{auto_bazaar}:{nonce}"
            if len(buy_cb.encode("utf-8")) > 64 or len(result_id.encode("utf-8")) > 64:
                continue
            price_text = "🎁 Бесплатная раздача" if price == 0 else f"💵 ${price:,}"
            btn_text = "🎁 Забрать бесплатно" if price == 0 else f"💵 Купить за ${price:,}"
            bazaar_note = " (дублируется на Барахолке)" if auto_bazaar else ""
            slot_results.append(
                InlineQueryResultArticle(
                    id=result_id,
                    title=f"{idef.emoji} {idef.ru_name} (x{qty}) · {price_text}",
                    description=f"{idef.description[:75]}{bazaar_note}",
                    input_message_content=InputTextMessageContent(
                        message_text=(
                            f"🤝 <b>Инлайн-слот Живополиса</b>\n"
                            f"Продавец: <b>{nick}</b>\n"
                            f"Товар: <b>{idef.emoji} {escape(idef.ru_name)}</b>\n"
                            f"Цена: <b>{escape(price_text)}</b>"
                        )
                    ),
                    reply_markup=InlineKeyboardMarkup(
                        inline_keyboard=[
                            [
                                InlineKeyboardButton(text=btn_text, callback_data=buy_cb),
                                InlineKeyboardButton(text="❌ Отменить", callback_data=del_cb),
                            ]
                        ]
                    ),
                )
            )
            if len(slot_results) >= 20:
                break

        if not slot_results:
            slot_results.append(
                InlineQueryResultArticle(
                    id="slot_empty",
                    title="🎒 Рюкзак пуст — нечего выставить",
                    description="Купите или добудьте предметы в Живополисе",
                    input_message_content=InputTextMessageContent(
                        message_text="🎒 В рюкзаке пока нет предметов для передачи."
                    ),
                )
            )
        await query.answer(slot_results, cache_time=1, is_personal=True)
        return

    # 3) Standard Card / Invite / Location Articles
    emoji = (
        ITEMS[player.mask_item_key].emoji
        if player.mask_item_key and player.mask_item_key in ITEMS
        else player.race
    )
    clan_line = f"\n🏰 Клан: <b>{escape(clan.name)}</b>" if clan else ""
    bal_line = f" | 💵 ${player.balance:,}" if player.profile_type == "public" else ""
    kb = (
        InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🎮 Открыть Живополис (+$100 другу)", url=invite_url)]
            ]
        )
        if invite_url.startswith("https://")
        else None
    )

    results = [
        InlineQueryResultArticle(
            id="card",
            title=f"{emoji} Визитка · {player.nickname} (Ур.{player.level})",
            description=f"📍 {player.current_place} · ❤️ {player.health} HP{bal_line}",
            input_message_content=InputTextMessageContent(
                message_text=(
                    f"{emoji} <b>{nick}</b> · Ур.{player.level}\n"
                    f"📍 Местность: <b>{escape(player.current_place)}</b>\n"
                    f"❤️ Здоровье: <b>{player.health}/100</b>{bal_line}{clan_line}"
                )
            ),
            reply_markup=kb,
        ),
        InlineQueryResultArticle(
            id="invite",
            title="🎁 Пригласить в Живополис (+$100 бонус)",
            description="Подсказка: введите $100 для чека или %50 [-b] для продажи предмета",
            input_message_content=InputTextMessageContent(
                message_text=(
                    f"🎁 <b>{nick}</b> зовёт тебя в <b>Живополис</b>!\n"
                    "Начни с бонусными <b>$100</b> — выбери расу, катайся на транспорте, строй дом и зарабатывай!"
                )
            ),
            reply_markup=kb,
        ),
        InlineQueryResultArticle(
            id="where",
            title=f"📍 Сейчас на остановке «{player.current_place}»",
            description="Поделиться своей текущей локацией в городе",
            input_message_content=InputTextMessageContent(
                message_text=(
                    f"🌆 {emoji} <b>{nick}</b> сейчас в районе <b>{escape(player.current_place)}</b>."
                )
            ),
            reply_markup=kb,
        ),
    ]
    await query.answer(results, cache_time=5, is_personal=True)


@router.chosen_inline_result()
async def on_chosen_inline(result: ChosenInlineResult) -> None:
    rid = result.result_id or ""
    uid = result.from_user.id
    parts = rid.split(":")

    if rid.startswith("chk:") and len(parts) == 4 and parts[1].lstrip("-").isdigit() and parts[2].isdigit():
        creator_id = int(parts[1])
        amount = int(parts[2])
        nonce = parts[3]
        if creator_id != uid:
            return
        cheque_id = hashlib.sha1(f"{creator_id}:{amount}:{nonce}".encode()).hexdigest()[:24]
        async with async_session_factory() as db:
            creator = await get_user(db, uid)
            if creator:
                await handle_chosen_inline_cheque(db, creator, cheque_id, amount)
        return

    if (
        rid.startswith("slt:")
        and len(parts) == 6
        and parts[1].lstrip("-").isdigit()
        and parts[3].isdigit()
        and parts[4] in ("0", "1")
    ):
        seller_id = int(parts[1])
        item_key = parts[2]
        price = int(parts[3])
        auto_bazaar = parts[4] == "1"
        nonce = parts[5]
        if seller_id != uid:
            return
        slot_id = hashlib.sha1(f"{seller_id}:{item_key}:{price}:{nonce}".encode()).hexdigest()[:24]
        async with async_session_factory() as db:
            seller = await get_user(db, uid)
            if seller:
                await handle_chosen_inline_slot(db, seller, slot_id, item_key, price, auto_bazaar)


@router.callback_query(F.data.startswith("check:"))
async def handle_cheque_callback(callback: CallbackQuery) -> None:
    if callback.from_user is None or not callback.data:
        return
    parts = callback.data.split(":")
    if len(parts) != 4 or not parts[1].lstrip("-").isdigit() or not parts[2].isdigit():
        await callback.answer("Некорректный чек.", show_alert=True)
        return
    creator_id = int(parts[1])
    amount = int(parts[2])
    nonce = parts[3]
    cheque_id = hashlib.sha1(f"{creator_id}:{amount}:{nonce}".encode()).hexdigest()[:24]

    settings = get_settings()
    async with async_session_factory() as db:
        if not await is_user_allowed_db(db, settings, callback.from_user.id):
            await callback.answer("Доступ только для участников бета-теста.", show_alert=True)
            return
        claimer = await get_user(db, callback.from_user.id)
        if claimer is None:
            await callback.answer("Сначала создайте персонажа в Mini App (/start)!", show_alert=True)
            return
        ok, text = await claim_bot_cheque(db, claimer, cheque_id, creator_id, amount)

    if ok:
        await _edit_callback_message(callback, text)
        await callback.answer("Готово!", show_alert=False)
    else:
        await callback.answer(text, show_alert=True)


@router.callback_query(F.data.startswith("slot:"))
async def handle_slot_callback(callback: CallbackQuery) -> None:
    if callback.from_user is None or not callback.data:
        return
    parts = callback.data.split(":")
    if len(parts) != 6 or parts[1] not in ("buy", "del") or not parts[2].lstrip("-").isdigit() or not parts[4].isdigit():
        await callback.answer("Некорректный слот.", show_alert=True)
        return

    action = parts[1]
    seller_id = int(parts[2])
    item_key = parts[3]
    price = int(parts[4])
    nonce = parts[5]
    slot_id = hashlib.sha1(f"{seller_id}:{item_key}:{price}:{nonce}".encode()).hexdigest()[:24]

    settings = get_settings()
    async with async_session_factory() as db:
        if action == "del":
            ok, text = await cancel_bot_inline_slot(
                db, callback.from_user.id, slot_id, seller_id, item_key, price
            )
        else:
            if not await is_user_allowed_db(db, settings, callback.from_user.id):
                await callback.answer("Доступ только для участников беты.", show_alert=True)
                return
            buyer = await get_user(db, callback.from_user.id)
            if buyer is None:
                await callback.answer("Сначала создайте персонажа в Mini App (/start)!", show_alert=True)
                return
            ok, text = await buy_bot_inline_slot(db, buyer, slot_id, seller_id, item_key, price)

    if ok:
        await _edit_callback_message(callback, text)
        await callback.answer("Выполнено!", show_alert=False)
    else:
        await callback.answer(text, show_alert=True)
