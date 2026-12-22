from datetime import datetime, timedelta, timezone
from html import escape
import random
import re
import time
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import BotCheque, BotInlineSlot, Clan, MarketListing, User, UserCooldown
from ..game_data import ITEMS
from .clan_service import (
    CLAN_FILTER_LABELS,
    MINIMUM_PUBLIC_CLAN_LEVEL,
    donate_to_clan,
    withdraw_clan_money,
)
from .life_service import record_life_event
from .minigames_service import open_lootbox
from .notify_service import notify_user_dm, tglog
from .social_service import transfer_money
from .user_service import (
    add_inventory_item,
    award_xp,
    ensure_world_initialized,
    format_achievement_events,
    get_inventory_map,
    increment_achievement_progress,
    unequip_mask_if_empty,
    unlock_achievement,
)

_STARTED_MONOTONIC = time.monotonic()
_CHEQUE_RE = re.compile(r"^\$\s*(\d{1,7})$")
_SLOT_RE = re.compile(r"^%\s*(\d{1,7})(?:\s+(-b))?$", re.IGNORECASE)
_OR_RE = re.compile(r"^живополис\s+(?:или\s+)?(.+?)\s+или\s+(.+)$", re.IGNORECASE)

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

CHAT_RESPONSES_ELSE = (
    "🤔 Хм, интересный вопрос… пожалуй, оставлю это на усмотрение совета енотов!",
    "🐾 Я просто бот из Живополиса, но звучит солидно.",
    "🌆 На Вокзальной говорят, что ответ скоро объявит радио 71.0 FM!",
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def check_player_can_interact(player: User) -> str | None:
    """Return Russian denial reason if player is banned, unconscious, imprisoned, or in transit."""
    if player.is_banned:
        return "🚫 Ваш профиль заблокирован."
    if player.health < 1:
        return "🚑 Вы без сознания (0 HP) — восстановитесь в игре!"
    now = _utc_now()
    prison_until = _ensure_aware(player.prison_until)
    if prison_until and prison_until > now:
        rem = int((prison_until - now).total_seconds())
        return f"🚓 Вы в тюрьме (осталось {rem // 60}м {rem % 60}с)."
    finishes = _ensure_aware(player.travel_finishes_at)
    if player.travel_destination and finishes and finishes > now:
        return f"🚆 Подождите прибытия в «{escape(player.travel_destination)}»."
    return None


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


async def handle_chosen_inline_cheque(
    db: AsyncSession, creator: User, cheque_id: str, amount: int
) -> bool:
    """Escrow inline cheque balance when Telegram sends chosen_inline_result."""
    if amount < 1 or creator.balance < amount or creator.is_banned:
        return False
    existing = await db.get(BotCheque, cheque_id)
    if existing is not None:
        return False
    creator.balance -= amount
    db.add(
        BotCheque(
            id=cheque_id,
            creator_id=creator.telegram_id,
            amount=amount,
            claimed_by=None,
        )
    )
    await db.commit()
    return True


async def handle_chosen_inline_slot(
    db: AsyncSession,
    seller: User,
    slot_id: str,
    item_key: str,
    price: int,
    auto_list_bazaar: bool,
) -> bool:
    """Escrow 1 item and optionally mirror onto Bazaar MarketListing when sent without -b."""
    if item_key not in ITEMS or seller.is_banned:
        return False
    existing = await db.get(BotInlineSlot, slot_id)
    if existing is not None:
        return False
    inv = await get_inventory_map(db, seller.telegram_id)
    if inv.get(item_key, 0) < 1:
        return False

    await add_inventory_item(db, seller.telegram_id, item_key, -1)
    await unequip_mask_if_empty(db, seller, item_key)

    listing_id: int | None = None
    if price > 0 and auto_list_bazaar:
        listing = MarketListing(
            seller_id=seller.telegram_id,
            item_key=item_key,
            quantity=1,
            price=price,
        )
        db.add(listing)
        await db.flush()
        listing_id = listing.id

    db.add(
        BotInlineSlot(
            id=slot_id,
            seller_id=seller.telegram_id,
            item_key=item_key,
            price=price,
            market_listing_id=listing_id,
            is_closed=False,
        )
    )
    await db.commit()
    return True


async def claim_bot_cheque(
    db: AsyncSession,
    claimer: User,
    cheque_id: str,
    creator_id: int,
    amount: int,
) -> tuple[bool, str]:
    """Claim or revoke an inline cash cheque atomically (supports both escrowed and lazy modes)."""
    if amount < 1:
        return False, "❌ Некорректная сумма чека."
    existing = await db.get(BotCheque, cheque_id)
    if existing is not None and existing.claimed_by is not None:
        return False, "❌ Этот чек уже был обналичен или отозван."

    creator = await db.get(User, creator_id)
    if creator is None or creator.is_banned:
        return False, "❌ Отправитель чека недоступен."

    is_escrowed = existing is not None and existing.claimed_by is None

    if claimer.telegram_id == creator.telegram_id:
        if is_escrowed:
            creator.balance += amount
            existing.claimed_by = creator_id
        else:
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

    if block := check_player_can_interact(claimer):
        return False, block

    if is_escrowed:
        existing.claimed_by = claimer.telegram_id
        claimer.balance += amount
    else:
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
    """Purchase or claim an inline P2P item slot created with %price [-b]."""
    idef = ITEMS.get(item_key)
    if idef is None:
        return False, "❌ Предмет не найден."

    existing = await db.get(BotInlineSlot, slot_id)
    if existing is not None and existing.is_closed:
        return False, "❌ Слот уже закрыт."

    if buyer.telegram_id == seller_id:
        return False, "ℹ️ Это ваш слот — нажмите «Отменить», чтобы убрать предложение."
    if block := check_player_can_interact(buyer):
        return False, block

    seller = await db.get(User, seller_id)
    if seller is None or seller.is_banned:
        return False, "❌ Продавец недоступен."

    if buyer.balance < price:
        return False, f"❌ Нужно ${price:,} (у вас ${buyer.balance:,})."

    is_escrowed = existing is not None and not existing.is_closed
    if is_escrowed:
        if existing.market_listing_id is not None:
            listing = await db.get(MarketListing, existing.market_listing_id)
            if listing is None:
                existing.is_closed = True
                await db.commit()
                return False, "❌ Этот товар уже был куплен через Барахолку!"
            await db.delete(listing)
    else:
        seller_inv = await get_inventory_map(db, seller_id)
        if seller_inv.get(item_key, 0) < 1:
            return False, "❌ У продавца больше нет этого предмета."
        await add_inventory_item(db, seller_id, item_key, -1)
        await unequip_mask_if_empty(db, seller, item_key)

    buyer.balance -= price
    seller.balance += price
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
        if existing.market_listing_id is not None:
            listing = await db.get(MarketListing, existing.market_listing_id)
            if listing is None:
                existing.is_closed = True
                await db.commit()
                return False, "❌ Лот уже был выкуплен на Барахолке."
            await db.delete(listing)
        await add_inventory_item(db, seller_id, item_key, 1)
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
        hq = f"📍 Штаб: {escape(clan.hq_place)}, д. {clan.address or 1}\n" if clan.hq_place else ""
        club_tag = " · 🎰 Клуб" if clan.addon_gameclub else ""
        return (
            clan,
            False,
            f"🏰 Клан <b>{escape(clan.name)}</b> ({'🌐 публичный' if clan.clan_type == 'public' else '🔒 приватный'})\n"
            f"💵 Казна: <b>${clan.balance:,}</b>{club_tag}\n{hq}"
            f"ℹ️ Вся настройка и постройки доступны в Mini App → Живофон → Кланы.",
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
    for key in CLAN_FILTER_LABELS:
        if filters_json.get(key) and message_flags.get(key):
            return key
    return None


async def roll_group_gameclub_dice(
    db: AsyncSession,
    player: User,
    clan_chat_id: int,
    dice_value: int,
) -> tuple[bool, str]:
    """Process a Telegram 🎰 slot dice throw inside a clan with GameClub addon ($10 bet, treasury payouts)."""
    clan = await db.get(Clan, clan_chat_id)
    if clan is None or not clan.addon_gameclub:
        return False, ""
    if block := check_player_can_interact(player):
        return True, block
    if player.balance < 10:
        return True, f"💵 <b>{escape(player.nickname)}</b>, для ставки в клубе нужно $10."

    now = _utc_now()
    cooldown_seconds = max(5, min(300, clan.game_timeout or 10))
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
            f"⏳ <b>{escape(player.nickname)}</b>, автомат клуба отдыхает ещё {rem} сек.",
        )

    next_ready = now + timedelta(seconds=cooldown_seconds)
    if cd is None:
        db.add(UserCooldown(user_id=player.telegram_id, action_key="clan_gameclub", ready_at=next_ready))
    else:
        cd.ready_at = next_ready

    world = await ensure_world_initialized(db)
    player.balance -= 10
    clan.balance += 1
    world.treasury += 9

    jackpot = False
    if dice_value == 64:
        prize = random.randint(225, 275)
        combo = "7️⃣7️⃣7️⃣"
        jackpot = True
    elif dice_value in (22, 43):
        prize = random.randint(100, 125)
        combo = "🍇🍇🍇" if dice_value == 22 else "🍋🍋🍋"
    elif dice_value == 1:
        prize = random.randint(50, 75)
        combo = "BAR·BAR·BAR"
    else:
        prize = 0
        combo = f"#{dice_value}"

    if prize > 0:
        if world.treasury < prize:
            await db.commit()
            return True, "😞 В призовом фонде казны не хватило средств на выплату выигрыша!"
        world.treasury -= prize
        player.balance += prize
        await award_xp(db, player, 1)
        ach_notes: list[str] = []
        if jackpot:
            player.total_jackpots += 1
            record_life_event(
                db,
                None,
                "city",
                f"🎰 {player.nickname} сорвал джекпот +${prize} в групповом клубе «{clan.name}»!",
            )
            ach_notes.extend(format_achievement_events(await unlock_achievement(db, player, "luck_achieve")))
            ach_notes.extend(
                format_achievement_events(await increment_achievement_progress(db, player, "jackpot_achieve", 1))
            )
        else:
            record_life_event(
                db,
                player.telegram_id,
                "social",
                f"🎰 В клубе клана «{clan.name}» ({combo}) выиграно +${prize}!",
            )
        await db.commit()
        extra = f"\n{' '.join(ach_notes)}" if ach_notes else ""
        return (
            True,
            f"🎰 <b>{escape(player.nickname)}</b> выбил <b>{combo}</b>! Выигрыш <b>+${prize}</b> (+$1 в казну клана, +1 XP)!{extra}",
        )

    await db.commit()
    return (
        True,
        f"🎰 <b>{escape(player.nickname)}</b> крутанул автомат ({combo}) — мимо! Ставка $10 (+$1 клану, +$9 городу). КД {cooldown_seconds} сек.",
    )


async def handle_group_nonick_command(
    db: AsyncSession,
    player: User,
    raw_text: str,
    *,
    reply_target_id: int | None = None,
    is_group_admin: bool = False,
) -> tuple[bool, str]:
    """Handle playful 'живополис ...' phrases and nonick_cmds text triggers."""
    if player.is_banned:
        return False, ""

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

    has_bot_prefix = False
    cmd_lower = lower
    if lower.startswith("живополис "):
        has_bot_prefix = True
        cmd_lower = lower[len("живополис ") :].strip()
    elif not player.nonick_cmds:
        return False, ""

    if cmd_lower in ("пинг", "ping"):
        up_sec = int(time.monotonic() - _STARTED_MONOTONIC)
        return True, f"🏓 Понг! Аптайм сервера: {up_sec // 3600}ч {(up_sec % 3600) // 60}м {up_sec % 60}с."
    if cmd_lower in ("ид", "id"):
        if reply_target_id:
            return True, f"🆔 Ваш ID: <code>{player.telegram_id}</code>\n🎯 ID собеседника: <code>{reply_target_id}</code>"
        return True, f"🆔 Ваш ID: <code>{player.telegram_id}</code>"
    if cmd_lower in ("баланс", "мой баланс"):
        clan_part = ""
        if player.clan_id:
            clan = await db.get(Clan, player.clan_id)
            if clan:
                clan_part = f" | 🏰 Казна клана: <b>${clan.balance:,}</b>"
        return True, f"💵 Баланс <b>{escape(player.nickname)}</b>: <b>${player.balance:,}</b>{clan_part}"
    if cmd_lower == "профиль":
        target = await db.get(User, reply_target_id) if reply_target_id else player
        if target is None or target.is_banned:
            return True, "❌ Профиль не найден."
        if target.telegram_id != player.telegram_id and target.profile_type == "private":
            return True, f"🔒 {target.race} <b>{escape(target.nickname)}</b> (Ур.{target.level}) — приватный профиль."
        return (
            True,
            f"{target.race} <b>{escape(target.nickname)}</b> · Ур.{target.level}\n"
            f"❤️ {target.health}/100 | 💵 ${target.balance:,} | 📍 {escape(target.current_place)}",
        )

    if cmd_lower == "ящик":
        if block := check_player_can_interact(player):
            return True, block
        try:
            _, ev = await open_lootbox(db, player)
            return True, "\n".join(ev)
        except HTTPException as exc:
            return True, f"❌ {exc.detail}"

    parts = cmd_lower.split()
    if len(parts) == 2 and parts[1].isdigit() and parts[0] in ("передать", "пожертвовать", "вывести"):
        if block := check_player_can_interact(player):
            return True, block
        amt = int(parts[1])
        try:
            if parts[0] == "передать":
                if not reply_target_id:
                    return True, "ℹ️ Ответьте на сообщение игрока: <code>передать 50</code>"
                if reply_target_id == player.telegram_id:
                    return True, "🤨 Перекладывать деньги из левого кармана в правый бессмысленно!"
                _, ev = await transfer_money(db, player, reply_target_id, amt)
                return True, "\n".join(ev)
            if parts[0] == "пожертвовать":
                _, _, ev = await donate_to_clan(db, player, amt)
                return True, "\n".join(ev)
            if parts[0] == "вывести":
                if player.clan_id:
                    clan = await db.get(Clan, player.clan_id)
                    if clan and clan.balance >= 2:
                        amt = min(amt, clan.balance // 2)
                _, _, ev = await withdraw_clan_money(
                    db, player, max(1, amt), allow_chat_admin=is_group_admin
                )
                return True, "\n".join(ev)
        except HTTPException as exc:
            return True, f"❌ {exc.detail}"

    if has_bot_prefix:
        return True, random.choice(CHAT_RESPONSES_ELSE)

    return False, ""
