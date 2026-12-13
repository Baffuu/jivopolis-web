from collections.abc import AsyncGenerator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend.app.db import Base, get_db
from backend.app.db.models import User
from backend.app.game_data import ITEMS, SHOPS
from backend.app.main import create_app
from backend.app.services.user_service import add_inventory_item, ensure_world_initialized


def test_all_shop_items_exist_in_catalog() -> None:
    for shop in SHOPS.values():
        for item_key in shop.items:
            assert item_key in ITEMS, f"Missing {item_key} in shop {shop.key}"
            assert ITEMS[item_key].cost > 0, f"Zero cost item {item_key} in {shop.key}"


@pytest.fixture
async def econ_client() -> AsyncGenerator[
    tuple[AsyncClient, async_sessionmaker[AsyncSession]], None
]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as db:
        await ensure_world_initialized(db)

    app = create_app()

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client, session_factory

    await engine.dispose()


@pytest.mark.asyncio
async def test_shops_market_crypto_oscar_and_bank(
    econ_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, session_factory = econ_client
    h1 = {"X-Dev-User-Id": "888001"}
    h2 = {"X-Dev-User-Id": "888002"}

    await client.post("/api/auth/register", headers=h1, json={"nickname": "Торговец", "race": "🦝"})
    await client.post("/api/auth/register", headers=h2, json={"nickname": "Покупатель", "race": "🐱"})

    async with session_factory() as db:
        u1 = await db.get(User, 888001)
        u2 = await db.get(User, 888002)
        assert u1 and u2
        u1.balance = 5000
        u2.balance = 5000
        await add_inventory_item(db, 888001, "gold", 10)
        await add_inventory_item(db, 888001, "apple", 2)
        await db.commit()

    # Shop 24/7 limited stock buy
    buy_res = await client.post(
        "/api/economy/shops/buy",
        headers=h1,
        json={"shop_key": "shop_24", "item_key": "tea", "quantity": 2},
    )
    assert buy_res.status_code == 200
    assert buy_res.json()["player"]["balance"] < 5000

    # Location-locked shop fails when away
    bad_shop = await client.post(
        "/api/economy/shops/buy",
        headers=h1,
        json={"shop_key": "zoo_shop", "item_key": "fox", "quantity": 1},
    )
    assert bad_shop.status_code == 400

    # Crypto buy & sell
    c_buy = await client.post(
        "/api/economy/crypto/trade",
        headers=h1,
        json={"crypto_key": "fyCoin", "side": "buy", "quantity": 3},
    )
    assert c_buy.status_code == 200
    c_sell = await client.post(
        "/api/economy/crypto/trade",
        headers=h1,
        json={"crypto_key": "fyCoin", "side": "sell", "quantity": 2},
    )
    assert c_sell.status_code == 200

    # Marketplace list & buy
    lst = await client.post(
        "/api/economy/market/list",
        headers=h1,
        json={"item_key": "apple", "quantity": 1, "price": 150},
    )
    assert lst.status_code == 200
    listing_id = lst.json()["id"]

    market_items = await client.get("/api/economy/market")
    assert len(market_items.json()) == 1

    m_buy = await client.post(f"/api/economy/market/{listing_id}/buy", headers=h2)
    assert m_buy.status_code == 200
    assert m_buy.json()["player"]["balance"] == 4850

    # Move u1 to Деревня Остинт and test Oscar shop + achievement
    async with session_factory() as db:
        u1 = await db.get(User, 888001)
        assert u1 is not None
        u1.current_place = "Деревня Остинт"
        u1.oscar_purchases = 14
        await db.commit()

    oscar_buy = await client.post(
        "/api/economy/oscar/buy",
        headers=h1,
        json={"item_key": "cow"},
    )
    assert oscar_buy.status_code == 200
    assert oscar_buy.json()["player"]["oscar_purchases"] == 15
    assert any("Оскар" in e for e in oscar_buy.json()["events"])

    # Move u1 to Живбанк and donate
    async with session_factory() as db:
        u1 = await db.get(User, 888001)
        assert u1 is not None
        u1.current_place = "Живбанк"
        await db.commit()

    donate = await client.post(
        "/api/economy/bank/donate",
        headers=h1,
        json={"amount": 200},
    )
    assert donate.status_code == 200
    assert donate.json()["treasury"] >= 10200
