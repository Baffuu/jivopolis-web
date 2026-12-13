from collections.abc import AsyncGenerator
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend.app.db import Base, get_db
from backend.app.db.models import User
from backend.app.game_data import CITY_STATIONS
from backend.app.main import create_app
from backend.app.services.user_service import ensure_world_initialized


@pytest.fixture
async def travel_client() -> AsyncGenerator[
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
async def test_metro_tickets_switch_and_travel_cycle(
    travel_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, session_factory = travel_client
    headers = {"X-Dev-User-Id": "777001"}

    await client.post(
        "/api/auth/register",
        headers=headers,
        json={"nickname": "Путешественник", "race": "🐱"},
    )

    # Buy 1 metro ticket ($25 out of $50 starting balance)
    buy_res = await client.post(
        "/api/travel/tickets/buy",
        headers=headers,
        json={"item_key": "metrotoken", "quantity": 1},
    )
    assert buy_res.status_code == 200
    assert buy_res.json()["balance"] == 25

    opts = await client.get("/api/travel/options", headers=headers)
    assert opts.status_code == 200
    data = opts.json()
    assert data["current_place"] == "Вокзальная"
    metro = next(m for m in data["modes"] if m["mode"] == "metro")
    assert metro["ticket_count"] == 1
    assert any(t["line_index"] == 1 for t in metro["transfers"])

    # Switch to line 1 at interchange Вокзальная
    sw = await client.post(
        "/api/travel/metro-line", headers=headers, json={"line_index": 1}
    )
    assert sw.status_code == 200
    assert sw.json()["metro_line"] == 1

    # Start metro trip to Живбанк
    start = await client.post(
        "/api/travel/start",
        headers=headers,
        json={"mode": "metro", "destination": "Живбанк"},
    )
    assert start.status_code == 200
    assert start.json()["player"]["travel_destination"] == "Живбанк"

    # Cannot start another trip while in transit
    blocked = await client.post(
        "/api/travel/start",
        headers=headers,
        json={"mode": "trolleybus", "destination": "ТЦ МиГ"},
    )
    assert blocked.status_code == 400

    # Fast-forward travel_finishes_at in DB and complete
    async with session_factory() as db:
        user = await db.get(User, 777001)
        assert user is not None
        user.travel_finishes_at = datetime.now(timezone.utc) - timedelta(seconds=5)
        await db.commit()

    done = await client.post("/api/travel/complete", headers=headers)
    assert done.status_code == 200
    assert done.json()["player"]["current_place"] == "Живбанк"
    assert done.json()["player"]["travel_destination"] is None
    assert any("Живбанк" in e for e in done.json()["events"])


@pytest.mark.asyncio
async def test_plane_walk_taxi_and_tram_crash(
    travel_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, session_factory = travel_client
    headers = {"X-Dev-User-Id": "777002"}

    await client.post(
        "/api/auth/register",
        headers=headers,
        json={"nickname": "Авиатор", "race": "🦉"},
    )
    # Give enough balance, level, and tram token
    async with session_factory() as db:
        user = await db.get(User, 777002)
        assert user is not None
        user.balance = 5000
        user.level = 5
        user.current_place = "Национальный аэропорт"
        await db.commit()

    # Walk from Национальный аэропорт -> Аэродромная
    walk_res = await client.post(
        "/api/travel/start",
        headers=headers,
        json={"mode": "walk", "destination": "Аэродромная"},
    )
    assert walk_res.status_code == 200

    async with session_factory() as db:
        user = await db.get(User, 777002)
        assert user is not None
        user.travel_finishes_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        await db.commit()

    done_walk = await client.post("/api/travel/complete", headers=headers)
    assert done_walk.status_code == 200
    assert done_walk.json()["player"]["current_place"] == "Аэродромная"

    # Walk back to Национальный аэропорт and fly to Аэропорт Борисов
    async with session_factory() as db:
        user = await db.get(User, 777002)
        assert user is not None
        user.current_place = "Национальный аэропорт"
        await db.commit()

    fly = await client.post(
        "/api/travel/start",
        headers=headers,
        json={"mode": "plane", "destination": "Аэропорт Борисов"},
    )
    assert fly.status_code == 200
    assert fly.json()["player"]["balance"] == 4925

    async with session_factory() as db:
        user = await db.get(User, 777002)
        assert user is not None
        user.travel_finishes_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        await db.commit()

    fly_done = await client.post("/api/travel/complete", headers=headers)
    assert fly_done.status_code == 200
    assert fly_done.json()["player"]["current_place"] == "Аэропорт Борисов"
    assert any("plane" in e or "полёт" in e.lower() for e in fly_done.json()["events"])

    # Buy tram ticket and force tram crash
    await client.post(
        "/api/travel/tickets/buy",
        headers=headers,
        json={"item_key": "tramtoken", "quantity": 1},
    )
    monkeypatch.setattr("backend.app.services.travel_service.random.random", lambda: 0.0)
    crash = await client.post(
        "/api/travel/start",
        headers=headers,
        json={"mode": "tram", "destination": "Енотогорск"},
    )
    assert crash.status_code == 200
    assert crash.json()["crashed"] is True
    assert crash.json()["player"]["current_place"] == "Аэропорт Борисов"

    # Taxi cab_achieve test (first -> last CITY_STATIONS)
    async with session_factory() as db:
        user = await db.get(User, 777002)
        assert user is not None
        user.current_place = CITY_STATIONS[0]
        await db.commit()

    taxi = await client.post(
        "/api/travel/start",
        headers=headers,
        json={"mode": "taxi", "destination": CITY_STATIONS[-1]},
    )
    assert taxi.status_code == 200

    async with session_factory() as db:
        user = await db.get(User, 777002)
        assert user is not None
        user.travel_finishes_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        await db.commit()

    taxi_done = await client.post("/api/travel/complete", headers=headers)
    assert taxi_done.status_code == 200
    assert taxi_done.json()["player"]["current_place"] == CITY_STATIONS[-1]
    assert any("Дорого-богато" in e for e in taxi_done.json()["events"])
