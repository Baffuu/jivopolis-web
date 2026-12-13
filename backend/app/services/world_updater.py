from datetime import datetime, timedelta, timezone
import random

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from ..db.models import CryptoRate, LifeEvent, MarketListing, User, WorldState
from ..game_data import LIMITED_ITEMS
from .notify_service import notify_player_if_enabled
from .user_service import add_inventory_item, ensure_world_initialized


def _ensure_aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


async def run_world_tick(db: AsyncSession, force: bool = False) -> dict[str, bool]:
    """Run periodic world updates (24/7 refill, crypto, weather, expired market cleanup)."""
    now = datetime.now(timezone.utc)
    world: WorldState = await ensure_world_initialized(db)
    results = {
        "refilled_market": False,
        "updated_crypto": False,
        "cleaned_listings": False,
        "updated_weather": False,
    }

    # 1. Refill 24/7 limited stock once every 24h
    last_refill = _ensure_aware(world.last_market_refill_at)
    if force or last_refill is None or (now - last_refill) >= timedelta(hours=24):
        world.limited_stock_json = {
            item: random.randint(5, 15) for item in LIMITED_ITEMS
        }
        flag_modified(world, "limited_stock_json")
        world.last_market_refill_at = now
        db.add(LifeEvent(user_id=None, category="city", text="🚚 На прилавки «Круглосуточного 24/7» завезли свежие дефицитные товары!"))
        results["refilled_market"] = True

    # 2. Update crypto rates once every 4h (incorporating buy/sell trade pressure)
    last_crypto = _ensure_aware(world.last_crypto_update_at)
    if force or last_crypto is None or (now - last_crypto) >= timedelta(hours=4):
        rates = (await db.execute(select(CryptoRate))).scalars().all()
        for rate in rates:
            current = rate.current_value
            pressure = max(-150, min(150, (rate.bought_volume - rate.sold_volume) * 8))
            delta = random.randint(-500, 650) + pressure
            if current + delta <= 5:
                delta = random.randint(0, 650)
            new_val = max(5, current + delta)
            rate.prev_value = current
            rate.current_value = new_val
            rate.bought_volume = 0
            rate.sold_volume = 0
            history = list(rate.history_json or [])
            history.append(new_val)
            rate.history_json = history[-12:]
            flag_modified(rate, "history_json")
        world.last_crypto_update_at = now
        results["updated_crypto"] = True

    # 3. Remove market listings older than 7 days
    last_cleanup = _ensure_aware(world.last_market_cleanup_at)
    if force or last_cleanup is None or (now - last_cleanup) >= timedelta(hours=24):
        cutoff = now - timedelta(days=7)
        listings = (await db.execute(select(MarketListing))).scalars().all()
        for listing in listings:
            created = _ensure_aware(listing.created_at)
            if created and created < cutoff:
                await add_inventory_item(
                    db, listing.seller_id, listing.item_key, listing.quantity
                )
                await db.delete(listing)
        world.last_market_cleanup_at = now
        results["cleaned_listings"] = True

    # 4. Update 7-day weather forecast once every 24h
    last_weather = _ensure_aware(world.last_weather_update_at)
    if force or last_weather is None or (now - last_weather) >= timedelta(hours=24):
        current_code = world.weather_code or "0000000"
        next_digit = str(random.choices([0, 1, 2, 3, 4, 5], weights=[35, 25, 20, 10, 7, 3])[0])
        world.weather_code = (current_code[1:] + next_digit).ljust(7, "0")[:7]
        world.last_weather_update_at = now
        results["updated_weather"] = True

    await db.commit()

    # 5. Auto-settle arrived travelers and notify via Telegram DM
    from .travel_service import settle_player_travel

    arrived_users = (
        await db.execute(
            select(User).where(
                User.travel_destination.is_not(None),
                User.travel_finishes_at <= now,
            )
        )
    ).scalars().all()
    for traveler in arrived_users:
        was_unnotified = not getattr(traveler, "travel_notified", True)
        arr_events = await settle_player_travel(db, traveler)
        if arr_events and was_unnotified:
            await notify_player_if_enabled(traveler, arr_events[0])

    return results
