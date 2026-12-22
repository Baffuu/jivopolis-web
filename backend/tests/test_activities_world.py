from collections.abc import AsyncGenerator
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend.app.db import Base, get_db
from backend.app.db.models import MarketListing, User
from backend.app.main import create_app
from backend.app.services.minigames_service import _verify_quiz_token
from backend.app.services.user_service import (
    add_inventory_item,
    ensure_world_initialized,
    get_inventory_map,
)
from backend.app.services.world_updater import run_world_tick


@pytest.fixture
async def act_client() -> AsyncGenerator[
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
async def test_farm_mine_process_fish_and_quizzes(
    act_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, session_factory = act_client
    h = {"X-Dev-User-Id": "999001"}

    await client.post("/api/auth/register", headers=h, json={"nickname": "Шахтёр", "race": "🐸"})

    async with session_factory() as db:
        u = await db.get(User, 999001)
        assert u is not None
        u.balance = 1000
        u.current_place = "Роща"
        await add_inventory_item(db, 999001, "cow", 2)
        await add_inventory_item(db, 999001, "pickaxe", 2)
        await add_inventory_item(db, 999001, "cobble", 100)
        await add_inventory_item(db, 999001, "fishing_rod", 2)
        await db.commit()

    # Farm milk
    milk = await client.post("/api/activities/farm/milk", headers=h)
    assert milk.status_code == 200
    assert any("молока" in e for e in milk.json()["events"])

    # Cooldown prevents immediate second milk
    milk2 = await client.post("/api/activities/farm/milk", headers=h)
    assert milk2.status_code == 400

    # Mine in Посёлок Горный
    async with session_factory() as db:
        u = await db.get(User, 999001)
        assert u is not None
        u.current_place = "Посёлок Горный"
        await db.commit()

    mine = await client.post("/api/activities/mine", headers=h)
    assert mine.status_code == 200
    assert mine.json()["player"]["xp"] > 0
    bal_after_mine = mine.json()["player"]["balance"]

    # Process resources in Уголь
    async with session_factory() as db:
        u = await db.get(User, 999001)
        assert u is not None
        u.current_place = "Уголь"
        await db.commit()

    proc = await client.post("/api/activities/process", headers=h)
    assert proc.status_code == 200
    proc_data = proc.json()
    expected_bal = bal_after_mine + 150 if any("Золото x1" in ev for ev in proc_data["events"]) else bal_after_mine - 50
    assert proc_data["player"]["balance"] == expected_bal

    # Fish in Морской
    async with session_factory() as db:
        u = await db.get(User, 999001)
        assert u is not None
        u.current_place = "Морской"
        await db.commit()

    fish = await client.post("/api/activities/fish", headers=h)
    assert fish.status_code == 200

    # Gears quiz in Борисовский завод
    async with session_factory() as db:
        u = await db.get(User, 999001)
        assert u is not None
        u.current_place = "Борисовский завод"
        await db.commit()

    q_start = await client.post("/api/activities/quiz/start", headers=h, json={"game": "gears"})
    assert q_start.status_code == 200
    token = q_start.json()["token"]
    correct_ans = _verify_quiz_token(token)["ans"]

    q_ans = await client.post(
        "/api/activities/quiz/answer",
        headers=h,
        json={"token": token, "answer": correct_ans},
    )
    assert q_ans.status_code == 200
    assert q_ans.json()["correct"] is True
    assert q_ans.json()["player"]["balance"] == expected_bal + 40

    # Replay must fail
    replay = await client.post(
        "/api/activities/quiz/answer",
        headers=h,
        json={"token": token, "answer": correct_ans},
    )
    assert replay.status_code == 400


@pytest.mark.asyncio
async def test_lootbox_casino_and_world_updater(
    act_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, session_factory = act_client
    h = {"X-Dev-User-Id": "999002"}

    await client.post("/api/auth/register", headers=h, json={"nickname": "Игрок", "race": "🐱"})
    async with session_factory() as db:
        u = await db.get(User, 999002)
        assert u is not None
        u.balance = 500
        await add_inventory_item(db, 999002, "lootbox", 1)
        await db.commit()

    # Daily free mailbox + inventory lootbox
    lb1 = await client.post("/api/activities/lootbox/open", headers=h)
    assert lb1.status_code == 200
    lb2 = await client.post("/api/activities/lootbox/open", headers=h)
    assert lb2.status_code == 200
    lb3 = await client.post("/api/activities/lootbox/open", headers=h)
    assert lb3.status_code == 400

    # Casino jackpot
    monkeypatch.setattr("backend.app.services.minigames_service.random.randint", lambda a, b: 64 if b == 64 else 250)
    spin = await client.post("/api/activities/casino/spin", headers=h)
    assert spin.status_code == 200
    assert spin.json()["spin"]["jackpot"] is True
    assert spin.json()["player"]["total_jackpots"] == 1

    # World updater: expired listing cleanup + crypto + refill + weather
    async with session_factory() as db:
        await add_inventory_item(db, 999002, "apple", 1)
        old_listing = MarketListing(
            seller_id=999002,
            item_key="apple",
            quantity=1,
            price=99,
            created_at=datetime.now(timezone.utc) - timedelta(days=8),
        )
        db.add(old_listing)
        await db.commit()

        tick = await run_world_tick(db, force=True)
        assert all(tick.values())

        inv = await get_inventory_map(db, 999002)
        assert inv.get("apple", 0) == 2  # returned 1 expired apple + existing 1
