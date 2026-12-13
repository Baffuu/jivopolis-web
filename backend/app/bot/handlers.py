from html import escape
from urllib.parse import urlencode

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (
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
from sqlalchemy import func, select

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
from ..services.life_service import record_life_event
from ..services.user_service import add_inventory_item, get_user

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

    text = (
        f"🦎 Привет, <b>{escape(message.from_user.full_name)}</b>!\n"
        "Добро пожаловать в <b>Живополис</b> — симулятор жизни в формате Telegram Mini App."
    )
    markup = _webapp_markup((command.args or "").strip() or None)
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
        "• /start — открыть мини-приложение",
        "• /id — узнать свой Telegram ID для беты",
        "• /donate — угостить тюленей чаем ☕ (поддержка проекта)",
    ]
    if message.from_user and _is_admin(message.from_user.id):
        lines.extend(
            [
                "",
                "🛠 <b>Админ-команды беты:</b>",
                "• <code>/beta_add &lt;id&gt; [заметка]</code> — выдать доступ",
                "• <code>/beta_del &lt;id&gt;</code> — забрать доступ",
                "• <code>/beta_list</code> — список тестеров",
                "• <code>/stats</code> — сводка сервера",
                "• <code>/give &lt;id&gt; &lt;сумма|item_key&gt; [кол-во]</code>",
                "• <code>/ban &lt;id&gt;</code> / <code>/unban &lt;id&gt;</code>",
            ]
        )
    await message.answer("\n".join(lines))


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

    await message.answer(
        f"🍩 Спасибо за поддержку Живополиса!\n"
        f"Начислено <b>+${bonus_cash:,}</b> и <b>📦 Лутбокс x1</b> в рюкзак!"
    )


# ---------------------------------------------------------------------------
# Closed-Beta Admin Commands (guarded by ADMIN_IDS)
# ---------------------------------------------------------------------------


@router.message(Command("beta_add"))
async def cmd_beta_add(message: Message, command: CommandObject) -> None:
    if message.from_user is None or not _is_admin(message.from_user.id):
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
    await message.answer(f"✅ ID <code>{target_id}</code> {status_txt} в закрытую бету.")


@router.message(Command("beta_del"))
async def cmd_beta_del(message: Message, command: CommandObject) -> None:
    if message.from_user is None or not _is_admin(message.from_user.id):
        return
    arg = (command.args or "").strip()
    if not arg.lstrip("-").isdigit():
        await message.answer("Формат: <code>/beta_del &lt;telegram_id&gt;</code>")
        return
    target_id = int(arg)
    async with async_session_factory() as db:
        removed = await remove_beta_user(db, target_id)
    await message.answer(
        f"🗑 ID <code>{target_id}</code> удалён из базы беты."
        if removed
        else f"ℹ️ ID <code>{target_id}</code> не найден в таблице беты (проверьте .env BETA_USER_IDS)."
    )


@router.message(Command("beta_list"))
async def cmd_beta_list(message: Message) -> None:
    if message.from_user is None or not _is_admin(message.from_user.id):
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
    if message.from_user is None or not _is_admin(message.from_user.id):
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


@router.message(Command("give"))
async def cmd_give(message: Message, command: CommandObject) -> None:
    if message.from_user is None or not _is_admin(message.from_user.id):
        return
    parts = (command.args or "").strip().split()
    if len(parts) < 2 or not parts[0].lstrip("-").isdigit():
        await message.answer("Формат: <code>/give &lt;telegram_id&gt; &lt;сумма|item_key&gt; [кол-во]</code>")
        return
    target_id = int(parts[0])
    what = parts[1]
    qty = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 1

    async with async_session_factory() as db:
        player = await get_user(db, target_id)
        if player is None:
            await message.answer(f"❌ Игрок <code>{target_id}</code> ещё не зарегистрирован в Mini App.")
            return
        if what.lstrip("-").isdigit():
            cash = int(what)
            player.balance = max(0, player.balance + cash)
            await db.commit()
            await message.answer(f"💵 Игроку {escape(player.nickname)} начислено ${cash:+,} (баланс: ${player.balance:,}).")
            return
        if what not in ITEMS:
            await message.answer(f"❌ Неизвестный предмет <code>{escape(what)}</code>.")
            return
        await add_inventory_item(db, target_id, what, qty)
        await db.commit()
        idef = ITEMS[what]
        await message.answer(f"🎁 Игроку {escape(player.nickname)} выдано: {idef.emoji} {idef.ru_name} x{qty}.")


@router.message(Command("ban", "unban"))
async def cmd_ban_toggle(message: Message, command: CommandObject) -> None:
    if message.from_user is None or not _is_admin(message.from_user.id):
        return
    is_ban = (message.text or "").startswith("/ban")
    arg = (command.args or "").strip()
    if not arg.lstrip("-").isdigit():
        await message.answer("Формат: <code>/ban &lt;telegram_id&gt;</code> или <code>/unban &lt;telegram_id&gt;</code>")
        return
    target_id = int(arg)
    async with async_session_factory() as db:
        player = await get_user(db, target_id)
        if player is None:
            await message.answer("❌ Игрок не найден.")
            return
        player.is_banned = is_ban
        await db.commit()
    await message.answer(
        f"{'🔨 Забанен' if is_ban else '🕊 Разбанен'} игрок {escape(player.nickname)} (<code>{target_id}</code>)."
    )


# ---------------------------------------------------------------------------
# Inline Mode (@bot query in any chat)
# ---------------------------------------------------------------------------


@router.inline_query()
async def handle_inline_query(query: InlineQuery) -> None:
    settings = get_settings()
    uid = query.from_user.id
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

    if player.is_banned:
        await query.answer(
            [
                InlineQueryResultArticle(
                    id="banned",
                    title="🚫 Профиль заблокирован",
                    description="Доступ к инлайн-карточкам закрыт",
                    input_message_content=InputTextMessageContent(
                        message_text="🚫 Игрок заблокирован в Живополисе."
                    ),
                )
            ],
            cache_time=30,
            is_personal=True,
        )
        return

    emoji = (
        ITEMS[player.mask_item_key].emoji
        if player.mask_item_key and player.mask_item_key in ITEMS
        else player.race
    )
    nick = escape(player.nickname)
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
            description="Друг получит $100 на старт, а вы — редкий 📦 лутбокс",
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
