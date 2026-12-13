from datetime import datetime, timedelta, timezone
from html import escape
import random
import re
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import BotCheque, BotInlineSlot, Clan, User, UserCooldown
from ..game_data import ITEMS
from .clan_service import (
    MINIMUM_PUBLIC_CLAN_LEVEL,
    distribute_clan_lootboxes,
    donate_to_clan,
    withdraw_clan_money,
)
from .life_service import record_life_event
from .minigames_service import open_lootbox
from .notify_service import notify_user_dm, tglog
from .social_service import transfer_money
from .user_service import (
    add_inventory_item,
    compute_level,
    get_inventory_map,
    unequip_mask_if_empty,
)

_CHEQUE_RE = re.compile(r"^\$\s*(\d{1,7})$")
_SLOT_RE = re.compile(r"^%\s*(\d{1,7})(?:\s+(-b))?$", re.IGNORECASE)
_OR_RE = re.compile(r"^живополис\s+или\s+(.+?)\s+или\s+(.+)$", re.IGNORECASE)

CHAT_RESPONSES_HELLO = (
    "👋 Привет, житель Живополиса! Как проходит день?",
    "🦎 Привет-привет! Не забудь заглянуть в мини-приложение или перекусить.",
    "🌆 Рад видеть! В Живополисе всегда кипит жизнь.",
)

CHAT_RESPONSES_MOOD = (
    "📻 Отлично! Только вот думаю, какой трек поставить следующим на 71.0 FM.",
    "✨ Бодро! Считаю казну города и слежу за курсом ЖВК.",
    "☕ Нормально — пью чай с тюленями и навожу порядок в районах.",
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def parse_cheque_query(raw: str) -> int | None:
    m = _CHEQUE_RE.match((raw or "").strip())
    if not m:
        return None
    amt = int(m.group(1))
    return amt if 1 <= amt <= 1_000_000 else None


def parse_inline_slot_query(raw: str) -> tuple[int, bool] | None:
    m = _SLOT_RE.match((raw or "").strip())
    if not m:
        return None
    price = int(m.group(1))
    if price < 0 or price > 1_000_000:
        return None
    return price, bool(m.group(2))


async def claim_bot_cheque(
    db: AsyncSession,
    claimer: User,
    cheque_id: str,
    creator_id: int,
    amount: int,
) -> tuple[bool, str]:
    """Claim or revoke an inline cash cheque atomically."""
    if amount < 1:
        return False, "❌ Некорректная сумма чека."
    existing = await db.get(BotCheque, cheque_id)
    if existing is not None:
        return False, "❌ Этот чек уже был обналичен или отозван."

    creator = await db.get(User, creator_id)
    if creator is None or creator.is_banned:
        return False, "❌ Отправитель чека недоступен."

    if claimer.telegram_id == creator.telegram_id:
        db.add(
            BotCheque(
                id=cheque_id,
                creator_id=creator_id,
                amount=amount,
                claimed_by=creator_id,
            )
        )
        await db.commit()
        return True, f"🔙 <b>{escape(creator.nickname)}</b> отозвал чек на <b>${amount:,}</b>."

    if claimer.is_banned or claimer.health < 1:
        return False, "❌ Ваш профиль сейчас не может принимать переводы."
    if claimer.prison_until and _ensure_aware(claimer.prison_until) > _utc_now():
        return False, "🚓 В тюрьме нельзя обналичивать чеки."
    if creator.balance < amount:
        return False, f"❌ У отправителя уже недостаточно средств на чек (${amount:,})."

    creator.balance -= amount
    claimer.balance += amount
    db.add(
        BotCheque(
            id=cheque_id,
            creator_id=creator_id,
            amount=amount,
            claimed_by=claimer.telegram_id,
        )
    )
    record_life_event(
        db,
        claimer.telegram_id,
        "social",
        f"💵 Вы обналичили инлайн-чек от {creator.nickname} на +${amount:,}!",
    )
    record_life_event(
        db,
        creator.telegram_id,
        "social",
        f"🧾 {claimer.nickname} обналичил ваш чек на ${amount:,}.",
    )
    await db.commit()
    await notify_user_dm(
        creator.telegram_id,
        f"🧾 Ваш чек на ${amount:,} обналичил {claimer.nickname}!",
    )
    await tglog(
        f"🧾 Чек ${amount:,}: {creator.nickname} → {claimer.nickname}",
        tag="#inline_cheque",
    )
    return (
        True,
        f"✅ <b>{escape(claimer.nickname)}</b> обналичил чек на <b>${amount:,}</b> от <b>{escape(creator.nickname)}</b>!",
    )


async def buy_bot_inline_slot(
    db: AsyncSession,
    buyer: User,
    slot_id: str,
    seller_id: int,
    item_key: str,
    price: int,
) -> tuple[bool, str]:
    """Purchase or claim an inline P2P item slot created with %price."""
    idef = ITEMS.get(item_key)
    if idef is None:
        return False, "❌ Предмет не найден."

    existing = await db.get(BotInlineSlot, slot_id)
    if existing is not None and existing.is_closed:
        return False, "❌ Слот уже закрыт."

    if buyer.telegram_id == seller_id:
        return False, "ℹ️ Это ваш слот — нажмите «Отменить», чтобы убрать предложение."
    if buyer.is_banned or buyer.health < 1:
        return False, "❌ Вы не можете совершать сделки в текущем состоянии."
    if buyer.prison_until and _ensure_aware(buyer.prison_until) > _utc_now():
        return False, "🚓 В тюрьме сделки запрещены."

    seller = await db.get(User, seller_id)
    if seller is None or seller.is_banned:
        return False, "❌ Продавец недоступен."

    seller_inv = await get_inventory_map(db, seller_id)
    if seller_inv.get(item_key, 0) < 1:
        return False, "❌ У продавца больше нет этого предмета."
    if buyer.balance < price:
        return False, f"❌ Нужно ${price:,} (у вас ${buyer.balance:,})."

    buyer.balance -= price
    seller.balance += price
    await add_inventory_item(db, seller_id, item_key, -1)
    await unequip_mask_if_empty(db, seller, item_key)
    await add_inventory_item(db, buyer.telegram_id, item_key, 1)

    if existing is None:
        db.add(
            BotInlineSlot(
                id=slot_id,
                seller_id=seller_id,
                item_key=item_key,
                price=price,
                buyer_id=buyer.telegram_id,
                is_closed=True,
            )
        )
    else:
        existing.buyer_id = buyer.telegram_id
        existing.is_closed = True

    price_label = "бесплатно 🎁" if price == 0 else f"за ${price:,}"
    record_life_event(
        db,
        buyer.telegram_id,
        "market",
        f"🤝 Вы получили {idef.emoji} {idef.ru_name} от {seller.nickname} ({price_label}).",
    )
    record_life_event(
        db,
        seller.telegram_id,
        "market",
        f"💸 {buyer.nickname} забрал {idef.emoji} {idef.ru_name} через инлайн-слот ({price_label}).",
    )
    await db.commit()
    await notify_user_dm(
        seller.telegram_id,
        f"💸 {buyer.nickname} забрал ваш инлайн-лот {idef.emoji} {idef.ru_name} ({price_label})!",
    )
    await tglog(
        f"🤝 Инлайн-слот {idef.emoji} {item_key} ({price_label}): {seller.nickname} → {buyer.nickname}",
        tag="#inline_slot",
    )
    return (
        True,
        f"✅ <b>{escape(buyer.nickname)}</b> забрал <b>{idef.emoji} {escape(idef.ru_name)}</b> ({escape(price_label)}) у <b>{escape(seller.nickname)}</b>!",
    )


async def cancel_bot_inline_slot(
    db: AsyncSession,
    caller_id: int,
    slot_id: str,
    seller_id: int,
    item_key: str,
    price: int,
) -> tuple[bool, str]:
    if caller_id != seller_id:
        return False, "❌ Отменить слот может только продавец."
    existing = await db.get(BotInlineSlot, slot_id)
    if existing is not None and existing.is_closed:
        return False, "❌ Слот уже завершён."
    if existing is None:
        db.add(
            BotInlineSlot(
                id=slot_id,
                seller_id=seller_id,
                item_key=item_key,
                price=price,
                is_closed=True,
            )
        )
    else:
        existing.is_closed = True
    await db.commit()
    idef = ITEMS.get(item_key)
    label = f"{idef.emoji} {idef.ru_name}" if idef else item_key
    return True, f"❌ Слот <b>{escape(label)}</b> отменён владельцем."


async def bind_or_get_group_clan(
    db: AsyncSession,
    chat_id: int,
    chat_title: str,
    owner: User,
    invite_link: str | None = None,
) -> tuple[Clan, bool, str]:
    """Bind a Telegram group chat to a Clan entity or inspect existing binding."""
    clan = await db.get(Clan, chat_id)
    if clan is not None:
        updated = False
        clean_title = (chat_title or clan.name).strip()[:120]
        if clean_title and clean_title != clan.name:
            clan.name = clean_title
            updated = True
        if invite_link and invite_link != clan.invite_link:
            clan.invite_link = invite_link[:240]
            updated = True
        if updated:
            await db.commit()
        return (
            clan,
            False,
            f"🏰 Группа уже привязана к клану <b>{escape(clan.name)}</b> (казна: <b>${clan.balance:,}</b>).",
        )

    is_public = owner.level >= MINIMUM_PUBLIC_CLAN_LEVEL
    clan = Clan(
        telegram_chat_id=chat_id,
        name=(chat_title or "Клан Живополиса").strip()[:120],
        clan_type="public" if is_public else "private",
        balance=0,
        owner_id=owner.telegram_id,
        invite_link=invite_link[:240] if invite_link else None,
    )
    db.add(clan)
    await db.flush()
    if owner.clan_id is None:
        owner.clan_id = chat_id
    record_life_event(
        db,
        None,
        "city",
        f"🏰 Telegram-группа «{clan.name}» подключена как клан Живополиса!",
    )
    await db.commit()
    await tglog(f"🏰 Новый чат-клан: {clan.name} ({chat_id}), владелец {owner.telegram_id}", tag="#clan_group")
    return (
        clan,
        True,
        f"🎉 Группа подключена как клан <b>{escape(clan.name)}</b>! Тип: <b>{'публичный' if is_public else 'приватный'}</b>.",
    )


def check_clan_message_filter(
    message_flags: dict[str, bool], filters_json: dict[str, Any] | None
) -> str | None:
    """Return the first violated active clan filter key, or None."""
    if not filters_json:
        return None
    for key in (
        "links",
        "bot_links",
        "forwards",
        "audio",
        "voice",
        "video",
        "video_note",
        "sticker",
        "photo",
        "document",
        "commands",
    ):
        if filters_json.get(key) and message_flags.get(key):
            return key
    return None


async def roll_group_gameclub_dice(
    db: AsyncSession,
    player: User,
    clan_chat_id: int,
    dice_value: int,
) -> tuple[bool, str]:
    """Process a Telegram 🎰 slot dice throw inside a clan with GameClub addon."""
    clan = await db.get(Clan, clan_chat_id)
    if clan is None or not clan.addon_gameclub:
        return False, ""
    if player.is_banned or player.health < 1:
        return True, "🚑 Вы не можете крутить автомат в текущем состоянии."
    if player.prison_until and _ensure_aware(player.prison_until) > _utc_now():
        return True, "🚓 В тюрьме игровой клуб недоступен."

    now = _utc_now()
    cooldown_minutes = max(5, clan.game_timeout or 10)
    cd = (
        await db.execute(
            select(UserCooldown).where(
                UserCooldown.user_id == player.telegram_id,
                UserCooldown.action_key == "clan_gameclub",
            )
        )
    ).scalar_one_or_none()
    if cd and _ensure_aware(cd.ready_at) > now:
        rem = int((_ensure_aware(cd.ready_at) - now).total_seconds())
        return (
            True,
            f"⏳ <b>{escape(player.nickname)}</b>, автомат клуба отдыхает ещё {rem // 60} мин. {rem % 60} сек.",
        )

    next_ready = now + timedelta(minutes=cooldown_minutes)
    if cd is None:
        db.add(UserCooldown(user_id=player.telegram_id, action_key="clan_gameclub", ready_at=next_ready))
    else:
        cd.ready_at = next_ready

    if dice_value == 64:
        total_win = 150
        combo = "7️⃣7️⃣7️⃣"
    elif dice_value in (1, 22, 43):
        total_win = 60
        combo = {1: "BAR·BAR·BAR", 22: "🍇🍇🍇", 43: "🍋🍋🍋"}[dice_value]
    else:
        total_win = 0
        combo = f"#{dice_value}"

    if total_win > 0:
        player_share = total_win // 2
        clan_share = total_win - player_share
        player.balance += player_share
        clan.balance += clan_share
        player.xp += 1
        player.level = compute_level(player.xp)
        record_life_event(
            db,
            player.telegram_id,
            "social",
            f"🎰 В клубе клана «{clan.name}» ({combo}) выиграно ${total_win} (+${player_share} вам, +${clan_share} клану)!",
        )
        await db.commit()
        return (
            True,
            f"🎰 <b>{escape(player.nickname)}</b> выбил <b>{combo}</b>! Выигрыш <b>${total_win}</b>: +${player_share} игроку, +${clan_share} в казну клана и +1 XP!",
        )

    await db.commit()
    return (
        True,
        f"🎰 <b>{escape(player.nickname)}</b> крутанул автомат ({combo}) — мимо! Следующая попытка через {cooldown_minutes} мин.",
    )


async def handle_group_nonick_command(
    db: AsyncSession,
    player: User,
    raw_text: str,
    *,
    reply_target_id: int | None = None,
) -> tuple[bool, str]:
    """Handle playful 'живополис ...' phrases and nonick_cmds text triggers."""
    text = (raw_text or "").strip()
    lower = text.lower()

    if lower in ("живополис привет", "живополис ку", "живополис здарова"):
        return True, random.choice(CHAT_RESPONSES_HELLO)
    if lower in ("живополис как дела", "живополис чё как", "живополис че как"):
        return True, random.choice(CHAT_RESPONSES_MOOD)
    if lower.startswith("живополис казино"):
        lucky = random.randint(1, 100)
        return True, f"🎲 Колесо Живополиса показало: <b>{lucky}</b>!"
    if m := _OR_RE.match(text):
        opt_a, opt_b = m.group(1).strip(), m.group(2).strip()
        return True, f"🔮 Я выбираю: <b>{escape(random.choice((opt_a, opt_b)))}</b>"

    if not player.nonick_cmds:
        return False, ""

    if lower in ("пинг", "ping"):
        return True, "🏓 Понг! Живополис на связи."
    if lower in ("ид", "id"):
        if reply_target_id:
            return True, f"🆔 Ваш ID: <code>{player.telegram_id}</code>\n🎯 ID собеседника: <code>{reply_target_id}</code>"
        return True, f"🆔 Ваш ID: <code>{player.telegram_id}</code>"
    if lower == "баланс":
        clan_part = ""
        if player.clan_id:
            clan = await db.get(Clan, player.clan_id)
            if clan:
                clan_part = f" | 🏰 Казна клана: <b>${clan.balance:,}</b>"
        return True, f"💵 Баланс <b>{escape(player.nickname)}</b>: <b>${player.balance:,}</b>{clan_part}"
    if lower == "профиль":
        return (
            True,
            f"{player.race} <b>{escape(player.nickname)}</b> · Ур.{player.level}\n"
            f"❤️ {player.health}/100 | 💵 ${player.balance:,} | 📍 {escape(player.current_place)}",
        )
    if lower == "ящик":
        try:
            if player.clan_id:
                clan = await db.get(Clan, player.clan_id)
                if clan and clan.owner_id == player.telegram_id:
                    _, _, ev = await distribute_clan_lootboxes(db, player)
                    return True, "\n".join(ev)
            _, ev = await open_lootbox(db, player)
            return True, "\n".join(ev)
        except HTTPException as exc:
            return True, f"❌ {exc.detail}"

    parts = lower.split()
    if len(parts) == 2 and parts[1].isdigit():
        amt = int(parts[1])
        try:
            if parts[0] == "передать":
                if not reply_target_id:
                    return True, "ℹ️ Ответьте на сообщение игрока: <code>передать 50</code>"
                _, ev = await transfer_money(db, player, reply_target_id, amt)
                return True, "\n".join(ev)
            if parts[0] == "пожертвовать":
                _, _, ev = await donate_to_clan(db, player, amt)
                return True, "\n".join(ev)
            if parts[0] == "вывести":
                _, _, ev = await withdraw_clan_money(db, player, amt)
                return True, "\n".join(ev)
        except HTTPException as exc:
            return True, f"❌ {exc.detail}"

    return False, ""
