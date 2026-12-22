import random
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import delete, desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from ..db.models import CryptoRate, MarketListing, User, UserCooldown, UserHome, WorldState
from ..game_data import ITEMS, LIMITED_ITEMS, OSCAR_TIERS, RESOURCES, SHOPS
from .city_events_service import get_active_event_key
from .life_service import advance_daily_quest, record_life_event
from .notify_service import notify_player_if_enabled, tglog
from .user_service import (
    add_inventory_item,
    ensure_world_initialized,
    format_achievement_events,
    get_inventory_map,
    increment_achievement_progress,
    unequip_mask_if_empty,
    unlock_achievement,
)


def _check_not_in_transit(player: User) -> None:
    if player.travel_finishes_at is not None and player.travel_destination:
        finishes = (
            player.travel_finishes_at
            if player.travel_finishes_at.tzinfo is not None
            else player.travel_finishes_at.replace(tzinfo=timezone.utc)
        )
        if finishes > datetime.now(timezone.utc):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Вы находитесь в пути — дождитесь прибытия",
            )


async def list_shops_for_player(
    db: AsyncSession,
    player: User,
    *,
    preloaded_world: WorldState | None = None,
    preloaded_inv: dict[str, int] | None = None,
    local_only: bool = False,
) -> list[dict[str, Any]]:
    """Return shops with availability status at player's location (reusing preloaded state when provided)."""
    world = preloaded_world if preloaded_world is not None else await ensure_world_initialized(db)
    inv = preloaded_inv if preloaded_inv is not None else await get_inventory_map(db, player.telegram_id)
    limited_stock = world.limited_stock_json or {}

    result: list[dict[str, Any]] = []
    for shop in SHOPS.values():
        if local_only and (not shop.places or player.current_place not in shop.places):
            continue
        locked_reason: str | None = None
        if shop.places and player.current_place not in shop.places:
            locked_reason = f"Нужно находиться в: {', '.join(shop.places[:3])}" + (
                "…" if len(shop.places) > 3 else ""
            )
        elif shop.required_item and inv.get(shop.required_item, 0) < 1:
            req = ITEMS[shop.required_item]
            locked_reason = f"Требуется предмет: {req.emoji} {req.ru_name}"
        elif shop.min_level > player.level:
            locked_reason = f"Доступно с уровня {shop.min_level}"

        items_out = []
        for item_key in shop.items:
            item_def = ITEMS[item_key]
            stock = (
                limited_stock.get(item_key, 0)
                if shop.key == "shop_24" and item_key in LIMITED_ITEMS
                else None
            )
            items_out.append(
                {
                    "key": item_key,
                    "ru_name": item_def.ru_name,
                    "emoji": item_def.emoji,
                    "cost": max(0, item_def.cost) + shop.tip_per_item,
                    "description": item_def.description,
                    "type": item_def.type,
                    "type_param": item_def.type_param,
                    "stock": stock,
                    "owned": inv.get(item_key, 0),
                }
            )

        result.append(
            {
                "key": shop.key,
                "name": shop.name,
                "emoji": shop.emoji,
                "description": shop.description,
                "accessible": locked_reason is None,
                "locked_reason": locked_reason,
                "places": shop.places,
                "items": items_out,
            }
        )
    return result


async def buy_from_shop(
    db: AsyncSession, player: User, shop_key: str, item_key: str, quantity: int = 1
) -> tuple[User, list[str]]:
    shop = SHOPS.get(shop_key)
    if shop is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Магазин не найден")
    if item_key not in shop.items or item_key not in ITEMS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Товар не продаётся в этом магазине")
    if not (1 <= quantity <= 50):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Количество должно быть от 1 до 50")

    if shop.places:
        _check_not_in_transit(player)
        if player.current_place not in shop.places:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Вы не находитесь рядом с этим магазином")

    inv = await get_inventory_map(db, player.telegram_id)
    if shop.required_item and inv.get(shop.required_item, 0) < 1:
        req = ITEMS[shop.required_item]
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Нужен предмет {req.ru_name}")
    if shop.min_level > player.level:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Требуется уровень {shop.min_level}")

    item_def = ITEMS[item_key]
    unit_cost = item_def.cost + shop.tip_per_item
    if item_def.cost <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Товар не продаётся")

    world = await ensure_world_initialized(db)
    if shop_key == "shop_24" and item_key in LIMITED_ITEMS:
        stock_map = dict(world.limited_stock_json or {})
        avail = int(stock_map.get(item_key, 0))
        if avail < quantity:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Дефицитный товар: осталось только {avail} шт.",
            )
        stock_map[item_key] = avail - quantity
        world.limited_stock_json = stock_map
        flag_modified(world, "limited_stock_json")

    total_cost = unit_cost * quantity
    if player.balance < total_cost:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Недостаточно средств (нужно ${total_cost})",
        )

    player.balance -= total_cost
    world.treasury += total_cost // 2
    await add_inventory_item(db, player.telegram_id, item_key, quantity)

    events = [f"🛍 Куплено: {item_def.emoji} {item_def.ru_name} x{quantity} за ${total_cost}"]
    if item_def.type == "car":
        ach = await unlock_achievement(db, player, "auto_achieve")
        events.extend(format_achievement_events(ach))

    await advance_daily_quest(db, player.telegram_id, "citizen_pulse", 1)
    record_life_event(db, player.telegram_id, "life", events[0])
    await db.commit()
    await db.refresh(player)
    return player, events


async def get_oscar_shop(db: AsyncSession, player: User) -> dict[str, Any]:
    inv = await get_inventory_map(db, player.telegram_id)
    tiers_out = []
    for tier_key, min_purchases in OSCAR_TIERS.items():
        res_def = RESOURCES[tier_key]
        tier_tag = f"OSCAR_SHOP_{tier_key.upper()}"
        tier_items = []
        for item_key, item_def in ITEMS.items():
            if tier_tag in item_def.tags:
                res_cost = max(1, item_def.cost // res_def.cost)
                tier_items.append(
                    {
                        "key": item_key,
                        "ru_name": item_def.ru_name,
                        "emoji": item_def.emoji,
                        "description": item_def.description,
                        "resource_key": tier_key,
                        "resource_name": res_def.ru_name,
                        "resource_cost": res_cost,
                    }
                )
        tiers_out.append(
            {
                "tier": tier_key,
                "ru_name": res_def.ru_name,
                "required_purchases": min_purchases,
                "unlocked": player.oscar_purchases >= min_purchases,
                "owned_resource": inv.get(tier_key, 0),
                "items": tier_items,
            }
        )

    return {
        "at_location": player.current_place == "Деревня Остинт",
        "oscar_purchases": player.oscar_purchases,
        "tiers": tiers_out,
    }


async def buy_oscar_item(
    db: AsyncSession, player: User, item_key: str
) -> tuple[User, list[str]]:
    _check_not_in_transit(player)
    if player.current_place != "Деревня Остинт":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Лавка дяди Оскара находится в Деревне Остинт",
        )
    item_def = ITEMS.get(item_key)
    if item_def is None or not any(t.startswith("OSCAR_SHOP_") for t in item_def.tags):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Товар не продаётся у Оскара")

    tier_tag = next(t for t in item_def.tags if t.startswith("OSCAR_SHOP_"))
    tier_key = tier_tag.replace("OSCAR_SHOP_", "").lower()
    if player.oscar_purchases < OSCAR_TIERS[tier_key]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Этот отдел Оскара ещё закрыт для вас")

    res_def = RESOURCES[tier_key]
    res_cost = max(1, item_def.cost // res_def.cost)
    await add_inventory_item(db, player.telegram_id, tier_key, -res_cost)
    await add_inventory_item(db, player.telegram_id, item_key, 1)

    prev_purchases = player.oscar_purchases
    player.oscar_purchases += 1
    events = [f"🛍 Куплено у Оскара: {item_def.emoji} {item_def.ru_name} за {res_def.ru_name} x{res_cost}"]

    if prev_purchases < OSCAR_TIERS["gem"] <= player.oscar_purchases:
        events.append("✨ Дядя Оскар открыл для вас отдел «Алмазы»!")
    if prev_purchases < OSCAR_TIERS["topaz"] <= player.oscar_purchases:
        events.append("✨ Дядя Оскар открыл секретный отдел «Топазы»!")
    if item_def.type == "car":
        events.extend(format_achievement_events(await unlock_achievement(db, player, "auto_achieve")))
    if player.oscar_purchases >= OSCAR_TIERS["topaz"]:
        events.extend(format_achievement_events(await unlock_achievement(db, player, "oscar_achieve")))

    await db.commit()
    await db.refresh(player)
    return player, events


async def sell_to_state(
    db: AsyncSession, player: User, item_key: str, quantity: int = 1
) -> tuple[User, list[str]]:
    """Sell food/masks at Рынок (1/1.5x) or resources at Глинянка (1x)."""
    _check_not_in_transit(player)
    if not (1 <= quantity <= 500):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Некорректное количество")

    events: list[str] = []
    world = await ensure_world_initialized(db)
    bazaar_bonus = 1.25 if get_active_event_key(world) == "bazaar_fair" else 1.0
    if item_key in RESOURCES:
        if player.current_place != "Глинянка":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Продажа ископаемых доступна в местности Глинянка",
            )
        res = RESOURCES[item_key]
        await add_inventory_item(db, player.telegram_id, item_key, -quantity)
        mult = 1.0
        if player.race == "🦝":
            mult *= 1.10
        if bazaar_bonus > 1.0:
            mult *= bazaar_bonus
        if getattr(player, "story_ending_key", None) == "shadow":
            mult *= 1.10
        mult = min(1.25, mult)
        earned = int(round(res.cost * quantity * mult))
        player.balance += earned
        fair_tag = " (Ярмарка +25%)" if bazaar_bonus > 1.0 else ""
        events.append(f"💎 Продано {res.ru_name} x{quantity} за +${earned}{fair_tag}")
    elif item_key in ITEMS:
        if player.current_place != "Рынок":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Центральный рынок находится в местности Рынок",
            )
        item = ITEMS[item_key]
        if item.type not in ("food", "mask") or item.cost <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="На Центральном рынке принимают только еду и маски",
            )
        await add_inventory_item(db, player.telegram_id, item_key, -quantity)
        await unequip_mask_if_empty(db, player, item_key)
        unit_price = int(item.cost // 1.5)
        mult = 1.0
        if player.race == "🦝":
            mult *= 1.10
        if bazaar_bonus > 1.0:
            mult *= bazaar_bonus
        if getattr(player, "story_ending_key", None) == "shadow":
            mult *= 1.10
        home_row = await db.get(UserHome, player.telegram_id)
        if home_row and "trophy_shelf" in (home_row.decor_json or []):
            mult *= 1.10
        mult = min(1.25, mult)
        earned = int(round(unit_price * quantity * mult))
        player.balance += earned
        fair_tag = " (Ярмарка +25%)" if bazaar_bonus > 1.0 else ""
        events.append(f"🏣 Продано {item.emoji} {item.ru_name} x{quantity} за +${earned}{fair_tag}")
        ach = await increment_achievement_progress(db, player, "sell_achieve", quantity)
        events.extend(format_achievement_events(ach))
    else:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Неизвестный предмет")

    await db.commit()
    await db.refresh(player)
    return player, events


async def list_market_listings(db: AsyncSession) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(MarketListing, User)
            .join(User, MarketListing.seller_id == User.telegram_id)
            .order_by(desc(MarketListing.created_at))
        )
    ).all()

    out: list[dict[str, Any]] = []
    for listing, seller in rows:
        item = ITEMS.get(listing.item_key)
        res = RESOURCES.get(listing.item_key)
        ru_name = item.ru_name if item else (res.ru_name if res else listing.item_key)
        res_icons = {"coal": "🌑", "iron": "⚙️", "gold": "🪙", "gem": "💎", "topaz": "🔶"}
        emoji = item.emoji if item else res_icons.get(listing.item_key, "🪨")
        seller_emoji = (
            ITEMS[seller.mask_item_key].emoji
            if seller.mask_item_key and seller.mask_item_key in ITEMS
            else seller.race
        )
        out.append(
            {
                "id": listing.id,
                "seller_id": listing.seller_id,
                "seller_name": seller.nickname,
                "seller_emoji": seller_emoji,
                "item_key": listing.item_key,
                "ru_name": ru_name,
                "emoji": emoji,
                "quantity": listing.quantity,
                "price": listing.price,
                "created_at": listing.created_at.isoformat(),
            }
        )
    return out


async def create_market_listing(
    db: AsyncSession, player: User, item_key: str, quantity: int, price: int
) -> MarketListing:
    if item_key not in ITEMS and item_key not in RESOURCES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Неизвестный предмет")
    if not (1 <= quantity <= 100):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Количество от 1 до 100")
    if not (1 <= price <= 10_000_000):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Цена от $1")

    await add_inventory_item(db, player.telegram_id, item_key, -quantity)
    await unequip_mask_if_empty(db, player, item_key)

    listing = MarketListing(
        seller_id=player.telegram_id,
        item_key=item_key,
        quantity=quantity,
        price=price,
    )
    db.add(listing)
    await db.commit()
    await db.refresh(listing)
    return listing


async def buy_market_listing(
    db: AsyncSession, buyer: User, listing_id: int
) -> tuple[User, list[str]]:
    listing = await db.get(MarketListing, listing_id)
    if listing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Лот уже куплен или снят")

    if listing.item_key in ITEMS:
        item_name = f"{ITEMS[listing.item_key].emoji} {ITEMS[listing.item_key].ru_name}"
    elif listing.item_key in RESOURCES:
        item_name = f"🪨 {RESOURCES[listing.item_key].ru_name}"
    else:
        item_name = listing.item_key

    if listing.seller_id != buyer.telegram_id and buyer.balance < listing.price:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Недостаточно средств")

    # Atomic claim/delete so two buyers cannot buy the same listing concurrently
    claim = await db.execute(
        delete(MarketListing).where(MarketListing.id == listing_id)
    )
    if claim.rowcount != 1:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Лот уже куплен или снят")

    if listing.seller_id == buyer.telegram_id:
        await add_inventory_item(db, buyer.telegram_id, listing.item_key, listing.quantity)
        await db.commit()
        await db.refresh(buyer)
        return buyer, [f"↩️ Лот «{item_name}» x{listing.quantity} снят и возвращён в рюкзак"]

    seller = await db.get(User, listing.seller_id)
    buyer.balance -= listing.price
    tax = int(round(listing.price * 0.05))
    seller_net = max(0, listing.price - tax)
    if seller is not None:
        seller.balance += seller_net
        tax_note = f" (налог 5%: -${tax})" if tax > 0 else ""
        record_life_event(
            db,
            seller.telegram_id,
            "market",
            f"🤝 Ваш лот {item_name} x{listing.quantity} на Барахолке купили за ${listing.price} → +${seller_net}{tax_note}!",
        )
    await add_inventory_item(db, buyer.telegram_id, listing.item_key, listing.quantity)
    await db.commit()
    await db.refresh(buyer)
    if seller is not None:
        await notify_player_if_enabled(
            seller,
            f"🤝 Ваш лот {item_name} x{listing.quantity} на Барахолке купил {buyer.nickname} за ${listing.price} (на руки +${seller_net})!",
        )
        await tglog(
            f"🤝 Покупка на Барахолке: {buyer.nickname} -> {item_name} x{listing.quantity} (${listing.price}, налог ${tax})",
            "#user_getitem",
        )
    return buyer, [f"🤝 Куплен лот {item_name} x{listing.quantity} за ${listing.price}"]


async def get_crypto_overview(db: AsyncSession, player: User) -> list[dict[str, Any]]:
    await ensure_world_initialized(db)
    rates = (await db.execute(select(CryptoRate))).scalars().all()
    inv = await get_inventory_map(db, player.telegram_id)
    out = []
    for r in rates:
        item = ITEMS.get(r.crypto_key)
        prev = r.prev_value or r.current_value
        change_pct = round(((r.current_value - prev) / prev * 100) if prev else 0.0, 2)
        out.append(
            {
                "crypto_key": r.crypto_key,
                "ru_name": item.ru_name if item else r.crypto_key,
                "emoji": item.emoji if item else "💎",
                "current_value": r.current_value,
                "prev_value": r.prev_value,
                "change_pct": change_pct,
                "history": r.history_json or [r.current_value],
                "owned": inv.get(r.crypto_key, 0),
            }
        )
    return out


async def trade_crypto(
    db: AsyncSession, player: User, crypto_key: str, side: str, quantity: int
) -> tuple[User, list[str]]:
    await ensure_world_initialized(db)
    rate = await db.get(CryptoRate, crypto_key)
    if rate is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Криптовалюта не найдена")
    if quantity < 1 or quantity > 1000:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Количество от 1 до 1000")

    unit_price = max(1, rate.current_value)
    total = unit_price * quantity
    fee = max(1, int(round(total * 0.015)))
    item = ITEMS[crypto_key]

    if side == "buy":
        if player.balance < total + fee:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Недостаточно средств (нужно ${total + fee}, вкл. комиссию ${fee})",
            )
        player.balance -= total + fee
        await add_inventory_item(db, player.telegram_id, crypto_key, quantity)
        rate.bought_volume += quantity
        msg = f"📈 Куплено {item.emoji} {item.ru_name} x{quantity} за ${total} (комиссия 1.5%: ${fee})"
    elif side == "sell":
        await add_inventory_item(db, player.telegram_id, crypto_key, -quantity)
        net = max(0, total - fee)
        player.balance += net
        rate.sold_volume += quantity
        msg = f"📉 Продано {item.emoji} {item.ru_name} x{quantity} за +${net} (комиссия 1.5%: -${fee})"
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Неизвестное направление сделки")

    await db.commit()
    await db.refresh(player)
    return player, [msg]


async def donate_to_treasury(
    db: AsyncSession, player: User, amount: int
) -> tuple[User, int, list[str]]:
    _check_not_in_transit(player)
    if player.current_place != "Живбанк":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Живбанк находится в местности Живбанк")
    if amount <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Сумма должна быть положительной")
    if player.balance < amount:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Недостаточно средств")

    world = await ensure_world_initialized(db)
    player.balance -= amount
    world.treasury += amount
    await db.commit()
    await db.refresh(player)
    await db.refresh(world)
    return player, world.treasury, [f"🏛 Вы пожертвовали ${amount} в казну Живополиса!"]


async def rob_bank(db: AsyncSession, player: User) -> tuple[User, int, list[str]]:
    _check_not_in_transit(player)
    if player.current_place != "Живбанк":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Вы не находитесь в Живбанке")

    now = datetime.now(timezone.utc)
    cd = (
        await db.execute(
            select(UserCooldown).where(
                UserCooldown.user_id == player.telegram_id,
                UserCooldown.action_key == "rob_bank",
            )
        )
    ).scalar_one_or_none()

    if cd and (cd.ready_at if cd.ready_at.tzinfo else cd.ready_at.replace(tzinfo=timezone.utc)) > now:
        rem = int(((cd.ready_at if cd.ready_at.tzinfo else cd.ready_at.replace(tzinfo=timezone.utc)) - now).total_seconds())
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Следующее ограбление возможно через {rem} сек.",
        )

    inv = await get_inventory_map(db, player.telegram_id)
    if inv.get("bomb", 0) < 1 and inv.get("gun", 0) < 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Для ограбления нужна Бомба 💣 или Пистолет 🔫",
        )

    world = await ensure_world_initialized(db)
    if world.treasury <= 50:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="В хранилище Живбанка сейчас пусто — нечего грабить!",
        )

    ready_at = now + timedelta(minutes=15)
    if cd is None:
        db.add(UserCooldown(user_id=player.telegram_id, action_key="rob_bank", ready_at=ready_at))
    else:
        cd.ready_at = ready_at

    # Gear improves success odds & payout (making darkweb items genuinely tactical!)
    success_chance = 0.50
    if inv.get("gun", 0) > 0:
        success_chance += 0.10
    if inv.get("ninja", 0) > 0:
        success_chance += 0.12
    if get_active_event_key(world) == "police_patrol":
        success_chance = max(0.25, success_chance - 0.12)

    if random.random() < min(0.85, success_chance):
        base_loot = min(300, max(15, int(world.treasury * 0.12)))
        if inv.get("bomb", 0) > 0 and world.treasury >= base_loot + 100:
            await add_inventory_item(db, player.telegram_id, "bomb", -1)
            bonus = min(120, max(30, int((world.treasury - base_loot) * 0.08)))
            loot = base_loot + bonus
            note = " (💣 Бомба вскрыла главный сейф!)"
        else:
            loot = base_loot
            note = ""
        world.treasury -= loot
        player.balance += loot
        events = [f"💰 Ограбление удалось!{note} Вы вынесли из Живбанка ${loot}"]
        record_life_event(
            db,
            None,
            "crime",
            f"💰 Срочный выпуск: {player.nickname} вынес ${loot} из хранилища Живбанка!",
        )
    else:
        mins = 2 if inv.get("vest", 0) > 0 else 3
        sentence = now + timedelta(minutes=mins)
        if player.prison_until is not None:
            existing = (
                player.prison_until
                if player.prison_until.tzinfo is not None
                else player.prison_until.replace(tzinfo=timezone.utc)
            )
            sentence = max(existing, sentence)
        player.prison_until = sentence
        events = [f"🚓 Сработала сигнализация! Вас поймала полиция — {mins} мин. тюрьмы."]
        record_life_event(
            db,
            None,
            "crime",
            f"🚓 Попытка ограбить Живбанк провалилась — {player.nickname} отправлен за решётку.",
        )

    await db.commit()
    await db.refresh(player)
    await db.refresh(world)
    return player, world.treasury, events
