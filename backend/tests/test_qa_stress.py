from collections.abc import AsyncGenerator
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend.app.db import Base, get_db
from backend.app.db.models import User, WorldState
from backend.app.game_data import ITEMS, SHOPS, TRAM_ROUTE
from backend.app.main import create_app
from backend.app.services.minigames_service import (
    _CONSUMED_QUIZ_NONCES,
    _sign_quiz_token,
    _verify_quiz_token,
)
from backend.app.services.user_service import (
    add_inventory_item,
    ensure_world_initialized,
    get_inventory_map,
)


@pytest.fixture
async def qa_client() -> AsyncGenerator[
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


async def _register_player(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    uid: int,
    *,
    nickname: str = "QATester",
    race: str = "🐱",
    balance: int = 5000,
    health: int = 100,
    level: int = 5,
    xp: int = 30,
    place: str = "Вокзальная",
    prison_until: datetime | None = None,
) -> dict[str, str]:
    headers = {"X-Dev-User-Id": str(uid)}
    res = await client.post(
        "/api/auth/register",
        headers=headers,
        json={"nickname": nickname, "race": race},
    )
    assert res.status_code == 200
    async with session_factory() as db:
        user = await db.get(User, uid)
        assert user is not None
        user.balance = balance
        user.health = health
        user.level = level
        user.xp = xp
        user.current_place = place
        user.prison_until = prison_until
        await db.commit()
    return headers


def _parse_utc(dt_str: str) -> datetime:
    dt = datetime.fromisoformat(dt_str)
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# 1. Dead (health = 0) & Imprisoned (prison_until > now) players
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_dead_player_travel_blocked_and_action_endpoints_probed(
    qa_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    """Dead player (health=0) must be blocked from gameplay actions, not just travel."""
    client, session_factory = qa_client
    h = await _register_player(
        client, session_factory, 600001, health=0, place="Вокзальная", balance=5000
    )

    async with session_factory() as db:
        await add_inventory_item(db, 600001, "metrotoken", 2)
        await add_inventory_item(db, 600001, "apple", 3)
        await add_inventory_item(db, 600001, "pill", 1)
        await add_inventory_item(db, 600001, "pickaxe", 2)
        await add_inventory_item(db, 600001, "cow", 2)
        await add_inventory_item(db, 600001, "cobble", 100)
        await add_inventory_item(db, 600001, "fishing_rod", 2)
        await add_inventory_item(db, 600001, "gun", 1)
        await add_inventory_item(db, 600001, "gold", 5)
        await db.commit()

    # Travel is properly blocked when dead
    tr = await client.post(
        "/api/travel/start",
        headers=h,
        json={"mode": "metro", "destination": "Роща"},
    )
    assert tr.status_code == 400

    # Probe every action endpoint while health=0
    allowed_while_dead: list[str] = []

    async def _reset_dead(place: str = "Вокзальная") -> None:
        async with session_factory() as db:
            u = await db.get(User, 600001)
            assert u is not None
            u.health = 0
            u.current_place = place
            await db.commit()

    probes: list[tuple[str, str, str, dict | None]] = [
        ("Вокзальная", "POST", "/api/economy/shops/buy", {"shop_key": "shop_24", "item_key": "ramen", "quantity": 1}),
        ("Вокзальная", "POST", "/api/travel/tickets/buy", {"item_key": "metrotoken", "quantity": 1}),
        ("Вокзальная", "POST", "/api/economy/crypto/trade", {"crypto_key": "fyCoin", "side": "buy", "quantity": 1}),
        ("Вокзальная", "POST", "/api/economy/market/list", {"item_key": "apple", "quantity": 1, "price": 50}),
        ("Рынок", "POST", "/api/economy/sell-state", {"item_key": "apple", "quantity": 1}),
        ("Деревня Остинт", "POST", "/api/economy/oscar/buy", {"item_key": "cow"}),
        ("Живбанк", "POST", "/api/economy/bank/donate", {"amount": 10}),
        ("Живбанк", "POST", "/api/economy/bank/rob", None),
        ("Вокзальная", "POST", "/api/activities/casino/spin", None),
        ("Вокзальная", "POST", "/api/activities/lootbox/open", None),
        ("Посёлок Горный", "POST", "/api/activities/mine", None),
        ("Роща", "POST", "/api/activities/farm/milk", None),
        ("Уголь", "POST", "/api/activities/process", None),
        ("Морской", "POST", "/api/activities/fish", None),
        ("Жодино", "POST", "/api/activities/owlpizza/start", None),
        ("Университет", "POST", "/api/activities/quiz/start", {"game": "geo"}),
        ("Вокзальная", "POST", "/api/player/eat", {"item_key": "apple"}),
        ("Вокзальная", "POST", "/api/player/eat", {"item_key": "pill"}),
    ]

    for place, method, path, body in probes:
        await _reset_dead(place)
        res = await client.request(method, path, headers=h, json=body)
        if res.status_code == 200:
            label = f"{method} {path}" + (f" ({body.get('item_key')})" if body and "item_key" in body and path.endswith("/eat") else "")
            allowed_while_dead.append(label)

    assert not allowed_while_dead, (
        "Dead player (health=0) was allowed to perform actions:\n- "
        + "\n- ".join(allowed_while_dead)
    )


@pytest.mark.asyncio
async def test_imprisoned_player_travel_blocked_and_action_endpoints_probed(
    qa_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    """Imprisoned player (prison_until in future) must be blocked from actions and sentence must not shorten."""
    client, session_factory = qa_client
    long_sentence = datetime.now(timezone.utc) + timedelta(hours=1)
    h = await _register_player(
        client,
        session_factory,
        600002,
        health=50,
        place="Вокзальная",
        balance=5000,
        prison_until=long_sentence,
    )

    async with session_factory() as db:
        await add_inventory_item(db, 600002, "metrotoken", 2)
        await add_inventory_item(db, 600002, "apple", 3)
        await add_inventory_item(db, 600002, "pill", 1)
        await add_inventory_item(db, 600002, "pickaxe", 2)
        await add_inventory_item(db, 600002, "cow", 2)
        await add_inventory_item(db, 600002, "cobble", 100)
        await add_inventory_item(db, 600002, "fishing_rod", 2)
        await add_inventory_item(db, 600002, "gun", 1)
        await db.commit()

    # Travel is properly blocked when imprisoned
    tr = await client.post(
        "/api/travel/start",
        headers=h,
        json={"mode": "metro", "destination": "Роща"},
    )
    assert tr.status_code == 400

    allowed_in_prison: list[str] = []

    async def _move(place: str) -> None:
        async with session_factory() as db:
            u = await db.get(User, 600002)
            assert u is not None
            u.current_place = place
            await db.commit()

    probes: list[tuple[str, str, dict | None]] = [
        ("Вокзальная", "/api/economy/shops/buy", {"shop_key": "shop_24", "item_key": "ramen", "quantity": 1}),
        ("Вокзальная", "/api/travel/tickets/buy", {"item_key": "metrotoken", "quantity": 1}),
        ("Вокзальная", "/api/economy/crypto/trade", {"crypto_key": "fyCoin", "side": "buy", "quantity": 1}),
        ("Вокзальная", "/api/economy/market/list", {"item_key": "apple", "quantity": 1, "price": 50}),
        ("Рынок", "/api/economy/sell-state", {"item_key": "apple", "quantity": 1}),
        ("Живбанк", "/api/economy/bank/donate", {"amount": 10}),
        ("Вокзальная", "/api/activities/casino/spin", None),
        ("Вокзальная", "/api/activities/lootbox/open", None),
        ("Посёлок Горный", "/api/activities/mine", None),
        ("Роща", "/api/activities/farm/milk", None),
        ("Уголь", "/api/activities/process", None),
        ("Морской", "/api/activities/fish", None),
        ("Жодино", "/api/activities/owlpizza/start", None),
        ("Университет", "/api/activities/quiz/start", {"game": "geo"}),
        ("Вокзальная", "/api/player/eat", {"item_key": "pill"}),
    ]

    for place, path, body in probes:
        await _move(place)
        res = await client.post(path, headers=h, json=body)
        if res.status_code == 200:
            allowed_in_prison.append(f"POST {path}")

    # Separately test bank/rob while serving a 1h sentence (and check sentence shortening!)
    await _move("Живбанк")
    rob_res = await client.post("/api/economy/bank/rob", headers=h)
    if rob_res.status_code == 200:
        new_prison_raw = rob_res.json()["player"]["prison_until"]
        if new_prison_raw and _parse_utc(new_prison_raw) < long_sentence - timedelta(minutes=10):
            allowed_in_prison.append(
                "POST /api/economy/bank/rob (allowed in prison AND shortened 1h sentence to 3m!)"
            )
        else:
            allowed_in_prison.append("POST /api/economy/bank/rob")

    assert not allowed_in_prison, (
        "Imprisoned player (prison_until in future) was allowed to perform actions:\n- "
        + "\n- ".join(allowed_in_prison)
    )


@pytest.mark.asyncio
async def test_bank_rob_while_imprisoned_shortens_sentence(
    qa_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Failing bank rob while already serving a longer prison sentence overwrites prison_until to 3m."""
    client, session_factory = qa_client
    long_sentence = datetime.now(timezone.utc) + timedelta(hours=2)
    h = await _register_player(
        client,
        session_factory,
        600050,
        place="Живбанк",
        balance=500,
        prison_until=long_sentence,
    )
    async with session_factory() as db:
        await add_inventory_item(db, 600050, "bomb", 1)
        await db.commit()

    monkeypatch.setattr("backend.app.services.economy_service.random.random", lambda: 0.99)
    rob = await client.post("/api/economy/bank/rob", headers=h)
    # Should either be blocked (400) or never reduce an existing longer sentence
    if rob.status_code == 200:
        new_until = _parse_utc(rob.json()["player"]["prison_until"])
        assert new_until >= long_sentence - timedelta(seconds=5), (
            f"Failing bank/rob reduced prison_until from {long_sentence.isoformat()} to {new_until.isoformat()}!"
        )


# ---------------------------------------------------------------------------
# 2. Negative / zero / huge quantities and prices
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_negative_zero_and_overmax_quantities_and_prices(
    qa_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    """Validate rejection of <=0, floats, and over-max integer inputs."""
    client, session_factory = qa_client
    h = await _register_player(
        client, session_factory, 600003, balance=100_000_000, place="Рынок"
    )
    async with session_factory() as db:
        await add_inventory_item(db, 600003, "apple", 200)
        await add_inventory_item(db, 600003, "fyCoin", 200)
        await db.commit()

    for bad_qty in (-5, -1, 0, 51, 10**18, 1.5):
        r = await client.post(
            "/api/economy/shops/buy",
            headers=h,
            json={"shop_key": "shop_24", "item_key": "ramen", "quantity": bad_qty},
        )
        assert r.status_code == 422, f"shops/buy unexpected {r.status_code} for {bad_qty}"

    for bad_qty in (-1, 0, 51, 10**20, 2.5):
        r = await client.post(
            "/api/travel/tickets/buy",
            headers=h,
            json={"item_key": "metrotoken", "quantity": bad_qty},
        )
        assert r.status_code == 422, f"tickets/buy unexpected {r.status_code} for {bad_qty}"

    for bad_qty in (-10, 0, 101, 10**15):
        r = await client.post(
            "/api/economy/market/list",
            headers=h,
            json={"item_key": "apple", "quantity": bad_qty, "price": 100},
        )
        assert r.status_code == 422, f"market/list qty unexpected {r.status_code} for {bad_qty}"

    for bad_price in (-100, 0, 10_000_001, 10**30):
        r = await client.post(
            "/api/economy/market/list",
            headers=h,
            json={"item_key": "apple", "quantity": 1, "price": bad_price},
        )
        assert r.status_code == 422, f"market/list price unexpected {r.status_code} for {bad_price}"

    for bad_qty in (-1, 0, 1001, 10**25):
        r = await client.post(
            "/api/economy/crypto/trade",
            headers=h,
            json={"crypto_key": "fyCoin", "side": "buy", "quantity": bad_qty},
        )
        assert r.status_code == 422, f"crypto/trade unexpected {r.status_code} for {bad_qty}"

    r_bad_side = await client.post(
        "/api/economy/crypto/trade",
        headers=h,
        json={"crypto_key": "fyCoin", "side": "short", "quantity": 1},
    )
    assert r_bad_side.status_code == 422

    async with session_factory() as db:
        u = await db.get(User, 600003)
        assert u is not None
        u.current_place = "Живбанк"
        await db.commit()

    for bad_amt in (-500, 0, 1_000_001, 10**30):
        r = await client.post(
            "/api/economy/bank/donate",
            headers=h,
            json={"amount": bad_amt},
        )
        assert r.status_code == 422, f"bank/donate unexpected {r.status_code} for {bad_amt}"

    async with session_factory() as db:
        u = await db.get(User, 600003)
        assert u is not None
        u.current_place = "Рынок"
        await db.commit()

    for bad_qty in (-1, 0, 501, 10**30):
        r = await client.post(
            "/api/economy/sell-state",
            headers=h,
            json={"item_key": "apple", "quantity": bad_qty},
        )
        assert r.status_code == 422, f"sell-state unexpected {r.status_code} for {bad_qty}"

    for bad_line in (-1, 4, 10**30):
        r = await client.post(
            "/api/travel/metro-line", headers=h, json={"line_index": bad_line}
        )
        assert r.status_code == 400


@pytest.mark.asyncio
async def test_profile_whitespace_nickname_becomes_empty(
    qa_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    """PATCH /api/player/profile with whitespace-only nickname must not produce ''."""
    client, session_factory = qa_client
    h = await _register_player(client, session_factory, 600051, nickname="ValidName")

    prof_res = await client.patch(
        "/api/player/profile", headers=h, json={"nickname": "   "}
    )
    # Either reject 400/422 or preserve non-empty nickname
    if prof_res.status_code == 200:
        assert prof_res.json()["nickname"] != "", (
            "PATCH /api/player/profile with whitespace-only nickname set nickname to empty string ''"
        )


@pytest.mark.asyncio
async def test_unbounded_huge_int_params_do_not_cause_500(
    qa_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    """Huge integer IDs (>64-bit SQLite int) in path/body/headers must return 4xx, never 500."""
    client, session_factory = qa_client
    h = await _register_player(client, session_factory, 600004)
    huge_int = 10**30

    server_errors: list[str] = []

    for label, coro in [
        (
            "POST /api/economy/market/{huge}/buy",
            client.post(f"/api/economy/market/{huge_int}/buy", headers=h),
        ),
        (
            f"POST /api/auth/register (inviter_id={huge_int})",
            client.post(
                "/api/auth/register",
                headers={"X-Dev-User-Id": "600005"},
                json={"nickname": "Invitee", "race": "🐱", "inviter_id": huge_int},
            ),
        ),
        (
            f"GET /api/auth/me (X-Dev-User-Id={huge_int})",
            client.get("/api/auth/me", headers={"X-Dev-User-Id": str(huge_int)}),
        ),
    ]:
        try:
            res = await coro
            if res.status_code >= 500:
                server_errors.append(f"{label} returned {res.status_code}")
        except Exception as exc:
            server_errors.append(f"{label} raised {type(exc).__name__}: {exc}")

    assert not server_errors, "Unhandled 500/Overflow on huge integers:\n- " + "\n- ".join(
        server_errors
    )


# ---------------------------------------------------------------------------
# 3. Equipped mask clearing when listing on market or selling to state
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_equipped_mask_on_market_list_and_cancel(
    qa_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    """Listing equipped mask keeps mask if qty > 0 remaining, and clears it if qty hits 0."""
    client, session_factory = qa_client
    h = await _register_player(client, session_factory, 600006, race="🐸")

    async with session_factory() as db:
        await add_inventory_item(db, 600006, "fox", 2)
        await db.commit()

    eq = await client.post("/api/player/mask", headers=h, json={"item_key": "fox"})
    assert eq.status_code == 200
    assert eq.json()["mask_item_key"] == "fox"
    assert eq.json()["display_emoji"] == "🦊"

    # List 1 out of 2 -> 1 left, mask stays equipped
    lst1 = await client.post(
        "/api/economy/market/list",
        headers=h,
        json={"item_key": "fox", "quantity": 1, "price": 100},
    )
    assert lst1.status_code == 200
    prof1 = await client.get("/api/player/profile", headers=h)
    assert prof1.json()["mask_item_key"] == "fox"
    assert prof1.json()["display_emoji"] == "🦊"

    # List remaining 1 -> 0 left, mask MUST clear
    lst2 = await client.post(
        "/api/economy/market/list",
        headers=h,
        json={"item_key": "fox", "quantity": 1, "price": 100},
    )
    assert lst2.status_code == 200
    prof2 = await client.get("/api/player/profile", headers=h)
    assert prof2.json()["mask_item_key"] is None
    assert prof2.json()["display_emoji"] == "🐸"

    # Cancel listing -> returns item to inventory
    cancel = await client.post(
        f"/api/economy/market/{lst2.json()['id']}/buy", headers=h
    )
    assert cancel.status_code == 200
    inv = await client.get("/api/player/inventory", headers=h)
    assert any(i["item_key"] == "fox" and i["quantity"] == 1 for i in inv.json())


@pytest.mark.asyncio
async def test_equipped_mask_cleared_when_sold_to_state(
    qa_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    """Selling last equipped mask at Рынок MUST clear mask_item_key."""
    client, session_factory = qa_client
    h = await _register_player(
        client, session_factory, 600007, race="🦝", place="Рынок"
    )
    async with session_factory() as db:
        await add_inventory_item(db, 600007, "fox", 1)
        await db.commit()

    await client.post("/api/player/mask", headers=h, json={"item_key": "fox"})
    sell_res = await client.post(
        "/api/economy/sell-state",
        headers=h,
        json={"item_key": "fox", "quantity": 1},
    )
    assert sell_res.status_code == 200

    async with session_factory() as db:
        inv = await get_inventory_map(db, 600007)
    assert inv.get("fox", 0) == 0
    assert sell_res.json()["player"]["mask_item_key"] is None, (
        f"mask_item_key stayed {sell_res.json()['player']['mask_item_key']!r} after selling last mask at Рынок!"
    )
    assert sell_res.json()["player"]["display_emoji"] == "🦝"


@pytest.mark.asyncio
async def test_persistent_cow_herd_milking_keeps_cow_and_mask(
    qa_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    """Milking at Роща yields milk cleanly without destroying the player's $250 cow."""
    client, session_factory = qa_client
    h = await _register_player(
        client, session_factory, 600052, race="🦉", place="Роща"
    )
    async with session_factory() as db:
        await add_inventory_item(db, 600052, "cow", 1)
        await db.commit()

    await client.post("/api/player/mask", headers=h, json={"item_key": "cow"})
    milk_res = await client.post("/api/activities/farm/milk", headers=h)
    assert milk_res.status_code == 200
    assert milk_res.json()["player"]["mask_item_key"] == "cow"

    async with session_factory() as db:
        inv = await get_inventory_map(db, 600052)
    assert inv.get("cow", 0) == 1
    assert inv.get("milk", 0) == 1


# ---------------------------------------------------------------------------
# 4. Buying 24/7 limited items down to 0 stock and trying 1 more
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_shop_24_limited_stock_depletion_and_guards(
    qa_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, session_factory = qa_client
    h_rich = await _register_player(
        client, session_factory, 600008, balance=10_000, place="Вокзальная"
    )
    h_poor = await _register_player(
        client, session_factory, 600009, balance=10, place="Вокзальная"
    )

    too_many = await client.post(
        "/api/economy/shops/buy",
        headers=h_rich,
        json={"shop_key": "shop_24", "item_key": "baguette", "quantity": 11},
    )
    assert too_many.status_code == 400

    # Insufficient funds must NOT mutate stock
    poor_buy = await client.post(
        "/api/economy/shops/buy",
        headers=h_poor,
        json={"shop_key": "shop_24", "item_key": "baguette", "quantity": 5},
    )
    assert poor_buy.status_code == 400

    state_before = await client.get("/api/world/state")
    assert state_before.json()["limited_stock"]["baguette"] == 10

    b1 = await client.post(
        "/api/economy/shops/buy",
        headers=h_rich,
        json={"shop_key": "shop_24", "item_key": "baguette", "quantity": 6},
    )
    assert b1.status_code == 200
    b2 = await client.post(
        "/api/economy/shops/buy",
        headers=h_rich,
        json={"shop_key": "shop_24", "item_key": "baguette", "quantity": 4},
    )
    assert b2.status_code == 200

    state_after = await client.get("/api/world/state")
    assert state_after.json()["limited_stock"]["baguette"] == 0

    shops_res = await client.get("/api/economy/shops", headers=h_rich)
    shop_24 = next(s for s in shops_res.json() if s["key"] == "shop_24")
    baguette_entry = next(i for i in shop_24["items"] if i["key"] == "baguette")
    assert baguette_entry["stock"] == 0
    assert baguette_entry["owned"] == 10

    b3 = await client.post(
        "/api/economy/shops/buy",
        headers=h_rich,
        json={"shop_key": "shop_24", "item_key": "baguette", "quantity": 1},
    )
    assert b3.status_code == 400
    assert "0" in b3.json()["detail"]

    state_final = await client.get("/api/world/state")
    assert state_final.json()["limited_stock"]["baguette"] == 0


# ---------------------------------------------------------------------------
# 5. Owlpizza delivery flow
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_owlpizza_delivery_success_borisov_factory_and_other_stop(
    qa_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, session_factory = qa_client

    # --- Case A: Delivery to Борисовский завод before deadline ---
    h1 = await _register_player(
        client, session_factory, 600010, balance=500, place="Национальный аэропорт"
    )
    bad_place = await client.post("/api/activities/owlpizza/start", headers=h1)
    assert bad_place.status_code == 400

    async with session_factory() as db:
        u = await db.get(User, 600010)
        assert u is not None
        u.current_place = "Жодино"
        await add_inventory_item(db, 600010, "tramtoken", 5)
        await db.commit()

    # random module is shared across services: dispatch by (a, b) range!
    def mock_randint(a: int, b: int) -> int:
        if (a, b) == (2, 6):
            return 2  # Жодино (7) + 2 = Борисовский завод (9)
        if (a, b) == (150, 300):
            return 225
        return a

    monkeypatch.setattr("random.randint", mock_randint)
    monkeypatch.setattr("random.choice", lambda seq: 1 if 1 in seq else seq[0])
    monkeypatch.setattr("random.random", lambda: 0.99)  # prevent tram crash

    start_res = await client.post("/api/activities/owlpizza/start", headers=h1)
    assert start_res.status_code == 200
    assert start_res.json()["player"]["delivery_place"] == "Борисовский завод"
    assert start_res.json()["player"]["delivery_deadline_at"] is not None

    dup_res = await client.post("/api/activities/owlpizza/start", headers=h1)
    assert dup_res.status_code == 400

    # Stop at intermediate stop Борисов-Восточный -> delivery stays active
    t_mid = await client.post(
        "/api/travel/start",
        headers=h1,
        json={"mode": "tram", "destination": "Борисов-Восточный"},
    )
    assert t_mid.status_code == 200
    async with session_factory() as db:
        u = await db.get(User, 600010)
        assert u is not None
        u.travel_finishes_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        await db.commit()
    c_mid = await client.post("/api/travel/complete", headers=h1)
    assert c_mid.status_code == 200
    assert c_mid.json()["player"]["delivery_place"] == "Борисовский завод"

    # Arrive at Борисовский завод before deadline
    t_dest = await client.post(
        "/api/travel/start",
        headers=h1,
        json={"mode": "tram", "destination": "Борисовский завод"},
    )
    assert t_dest.status_code == 200
    async with session_factory() as db:
        u = await db.get(User, 600010)
        assert u is not None
        u.travel_finishes_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        await db.commit()

    done = await client.post("/api/travel/complete", headers=h1)
    assert done.status_code == 200
    p = done.json()["player"]
    assert p["current_place"] == "Борисовский завод"
    assert p["delivery_place"] is None
    assert p["delivery_deadline_at"] is None
    rush_bonus = 45 if any("Час пик" in e for e in done.json()["events"]) else 0
    assert p["balance"] == 500 + 225 + 75 + rush_bonus
    assert p["xp"] == 30 + 9
    assert any("Заказ доставлен" in e for e in done.json()["events"])

    ach = await client.get("/api/player/achievements", headers=h1)
    courier = next(a for a in ach.json() if a["key"] == "courier_achieve")
    assert courier["unlocked"] is True

    # --- Case B: Delivery to another stop (Морской, idx 7 + 3 = 10) does NOT grant courier_achieve ---
    h2 = await _register_player(
        client, session_factory, 600011, balance=500, place="Жодино"
    )
    async with session_factory() as db:
        await add_inventory_item(db, 600011, "tramtoken", 2)
        await db.commit()

    def mock_randint_morskoy(a: int, b: int) -> int:
        if (a, b) == (2, 6):
            return 3  # Жодино (7) + 3 = Морской (10)
        if (a, b) == (150, 300):
            return 225
        return a

    monkeypatch.setattr("random.randint", mock_randint_morskoy)
    s2 = await client.post("/api/activities/owlpizza/start", headers=h2)
    assert s2.status_code == 200
    assert s2.json()["player"]["delivery_place"] == TRAM_ROUTE[10]

    t2 = await client.post(
        "/api/travel/start",
        headers=h2,
        json={"mode": "tram", "destination": "Морской"},
    )
    assert t2.status_code == 200
    async with session_factory() as db:
        u = await db.get(User, 600011)
        assert u is not None
        u.travel_finishes_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        await db.commit()

    d2 = await client.post("/api/travel/complete", headers=h2)
    assert d2.status_code == 200
    rush_bonus2 = 45 if any("Час пик" in e for e in d2.json()["events"]) else 0
    assert d2.json()["player"]["balance"] == 500 + 225 + rush_bonus2
    ach2 = await client.get("/api/player/achievements", headers=h2)
    courier2 = next(a for a in ach2.json() if a["key"] == "courier_achieve")
    assert courier2["unlocked"] is False


@pytest.mark.asyncio
async def test_owlpizza_delivery_expired_fails_cleanly(
    qa_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, session_factory = qa_client
    h = await _register_player(
        client, session_factory, 600012, balance=500, place="Жодино"
    )
    async with session_factory() as db:
        await add_inventory_item(db, 600012, "tramtoken", 4)
        await db.commit()

    monkeypatch.setattr("random.randint", lambda a, b: 2 if (a, b) == (2, 6) else 200)
    monkeypatch.setattr("random.choice", lambda seq: 1 if 1 in seq else seq[0])
    monkeypatch.setattr("random.random", lambda: 0.99)

    s = await client.post("/api/activities/owlpizza/start", headers=h)
    assert s.status_code == 200
    assert s.json()["player"]["delivery_place"] == "Борисовский завод"

    t = await client.post(
        "/api/travel/start",
        headers=h,
        json={"mode": "tram", "destination": "Борисовский завод"},
    )
    assert t.status_code == 200
    async with session_factory() as db:
        u = await db.get(User, 600012)
        assert u is not None
        now = datetime.now(timezone.utc)
        u.delivery_deadline_at = now - timedelta(seconds=30)
        u.travel_finishes_at = now - timedelta(seconds=5)
        await db.commit()

    done = await client.post("/api/travel/complete", headers=h)
    assert done.status_code == 200
    assert done.json()["player"]["balance"] == 500
    assert done.json()["player"]["delivery_place"] is None
    assert done.json()["player"]["delivery_deadline_at"] is None
    assert any("опоздали" in e for e in done.json()["events"])


@pytest.mark.asyncio
async def test_owlpizza_cannot_start_while_already_in_transit(
    qa_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Player already in transit out of Жодино should not be able to accept a delivery order."""
    client, session_factory = qa_client
    h = await _register_player(
        client, session_factory, 600013, balance=500, place="Жодино"
    )
    async with session_factory() as db:
        await add_inventory_item(db, 600013, "tramtoken", 2)
        await db.commit()

    monkeypatch.setattr("random.random", lambda: 0.99)
    t_in_flight = await client.post(
        "/api/travel/start",
        headers=h,
        json={"mode": "tram", "destination": "Борисовский завод"},
    )
    assert t_in_flight.status_code == 200
    mid_trip_job = await client.post("/api/activities/owlpizza/start", headers=h)
    assert mid_trip_job.status_code == 400, (
        "Player already in transit out of Жодино was allowed to accept an Owlpizza delivery!"
    )


@pytest.mark.asyncio
async def test_owlpizza_ontime_arrival_settled_after_deadline(
    qa_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """If travel_finishes_at <= delivery_deadline_at, settling slightly later should still pay out."""
    client, session_factory = qa_client
    h = await _register_player(
        client, session_factory, 600014, balance=500, place="Жодино"
    )
    async with session_factory() as db:
        await add_inventory_item(db, 600014, "tramtoken", 2)
        await db.commit()

    monkeypatch.setattr("random.randint", lambda a, b: 2 if (a, b) == (2, 6) else 200)
    monkeypatch.setattr("random.choice", lambda seq: 1 if 1 in seq else seq[0])
    monkeypatch.setattr("random.random", lambda: 0.99)

    s_lp = await client.post("/api/activities/owlpizza/start", headers=h)
    assert s_lp.status_code == 200
    t_lp = await client.post(
        "/api/travel/start",
        headers=h,
        json={"mode": "tram", "destination": "Борисовский завод"},
    )
    assert t_lp.status_code == 200
    async with session_factory() as db:
        u = await db.get(User, 600014)
        assert u is not None
        now = datetime.now(timezone.utc)
        u.travel_finishes_at = now - timedelta(seconds=60)
        u.delivery_deadline_at = now - timedelta(seconds=10)
        await db.commit()

    settled = await client.post("/api/travel/complete", headers=h)
    assert settled.status_code == 200
    assert settled.json()["player"]["balance"] > 500, (
        "Delivery failed even though travel_finishes_at was 50s before delivery_deadline_at!"
    )


# ---------------------------------------------------------------------------
# 6. Casino empty treasury payout handling & rapid spin cooldown
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_casino_treasury_shortfall_and_cooldown(
    qa_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, session_factory = qa_client
    h = await _register_player(client, session_factory, 600015, balance=200)

    async with session_factory() as db:
        world = await db.get(WorldState, 1)
        assert world is not None
        world.treasury = 0
        await db.commit()

    monkeypatch.setattr("random.randint", lambda a, b: 64 if b == 64 else 250)
    spin1 = await client.post("/api/activities/casino/spin", headers=h)
    assert spin1.status_code == 200
    data1 = spin1.json()
    assert data1["player"]["balance"] == 190
    assert data1["player"]["total_jackpots"] == 0
    assert data1["spin"]["prize"] == 0
    assert any("не осталось денег" in e for e in data1["events"])

    async with session_factory() as db:
        world = await db.get(WorldState, 1)
        assert world is not None
        assert world.treasury == 10

    # Rapid second spin must be blocked by 10s cooldown
    rapid = await client.post("/api/activities/casino/spin", headers=h)
    assert rapid.status_code == 400

    # Non-jackpot win (roll=1, prize=60) when treasury=5 (+5=10 < 60)
    h2 = await _register_player(client, session_factory, 600016, balance=100)
    monkeypatch.setattr("random.randint", lambda a, b: 1 if b == 64 else 60)
    spin2 = await client.post("/api/activities/casino/spin", headers=h2)
    assert spin2.status_code == 200
    assert spin2.json()["spin"]["prize"] == 0
    assert spin2.json()["player"]["balance"] == 90

    # Exact boundary: treasury=45 + 5 = 50 == prize 50 -> pays out cleanly!
    h3 = await _register_player(client, session_factory, 600017, balance=100)
    async with session_factory() as db:
        world = await db.get(WorldState, 1)
        assert world is not None
        world.treasury = 40
        await db.commit()
    monkeypatch.setattr("random.randint", lambda a, b: 1 if b == 64 else 50)
    spin3 = await client.post("/api/activities/casino/spin", headers=h3)
    assert spin3.status_code == 200
    assert spin3.json()["spin"]["prize"] == 50
    assert spin3.json()["player"]["balance"] == 140
    async with session_factory() as db:
        world = await db.get(WorldState, 1)
        assert world is not None
        assert world.treasury == 0

    h_poor = await _register_player(client, session_factory, 600018, balance=9)
    spin_poor = await client.post("/api/activities/casino/spin", headers=h_poor)
    assert spin_poor.status_code == 400

    # Finally assert spin.jackpot flag consistency when treasury < jackpot prize
    assert data1["spin"]["jackpot"] is False, (
        "Casino returned spin.jackpot=True even though treasury shortfall reduced prize to 0!"
    )


# ---------------------------------------------------------------------------
# 7. Quiz timeout, wrong answer punishment, and replay prevention
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_quiz_timeout_wrong_answer_punishment_and_replay(
    qa_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, session_factory = qa_client
    h1 = await _register_player(
        client, session_factory, 600019, balance=100, place="Университет"
    )
    h2 = await _register_player(
        client, session_factory, 600020, balance=100, place="Университет"
    )

    # Expired token even with CORRECT answer -> punished (-$10, 4h cooldown)
    expired_token = _sign_quiz_token(
        {
            "uid": 600019,
            "game": "geo",
            "ans": "yes",
            "exp": (datetime.now(timezone.utc) - timedelta(seconds=30)).timestamp(),
            "nonce": "expired-geo-nonce-1",
        }
    )
    exp_res = await client.post(
        "/api/activities/quiz/answer",
        headers=h1,
        json={"token": expired_token, "answer": "yes"},
    )
    assert exp_res.status_code == 200
    assert exp_res.json()["correct"] is False
    assert exp_res.json()["player"]["balance"] == 90
    assert any("Время вышло" in e for e in exp_res.json()["events"])

    blocked_geo = await client.post(
        "/api/activities/quiz/start", headers=h1, json={"game": "geo"}
    )
    assert blocked_geo.status_code == 400

    replay_exp = await client.post(
        "/api/activities/quiz/answer",
        headers=h1,
        json={"token": expired_token, "answer": "yes"},
    )
    assert replay_exp.status_code == 400

    # Math wrong answer -> -$10 and 4h cooldown
    async with session_factory() as db:
        u = await db.get(User, 600019)
        assert u is not None
        u.current_place = "Борисовская гимназия"
        await db.commit()

    math_start = await client.post(
        "/api/activities/quiz/start", headers=h1, json={"game": "math"}
    )
    assert math_start.status_code == 200
    math_token = math_start.json()["token"]
    math_correct = _verify_quiz_token(math_token)["ans"]
    math_wrong = "no" if math_correct == "yes" else "yes"

    # Cross-user submission returns 403 and must NOT burn h1's nonce
    stolen = await client.post(
        "/api/activities/quiz/answer",
        headers=h2,
        json={"token": math_token, "answer": math_correct},
    )
    assert stolen.status_code == 403

    wrong_res = await client.post(
        "/api/activities/quiz/answer",
        headers=h1,
        json={"token": math_token, "answer": math_wrong},
    )
    assert wrong_res.status_code == 200
    assert wrong_res.json()["correct"] is False
    assert wrong_res.json()["player"]["balance"] == 80

    blocked_math = await client.post(
        "/api/activities/quiz/start", headers=h1, json={"game": "math"}
    )
    assert blocked_math.status_code == 400

    status_res = await client.get("/api/activities/status", headers=h1)
    assert status_res.status_code == 200
    assert status_res.json()["cooldowns"]["math"] > 14000
    assert status_res.json()["cooldowns"]["geo"] > 14000

    replay_math = await client.post(
        "/api/activities/quiz/answer",
        headers=h1,
        json={"token": math_token, "answer": math_correct},
    )
    assert replay_math.status_code == 400

    bad_tok = await client.post(
        "/api/activities/quiz/answer",
        headers=h1,
        json={"token": math_token + "x", "answer": "yes"},
    )
    assert bad_tok.status_code == 400
    bad_game = await client.post(
        "/api/activities/quiz/start", headers=h1, json={"game": "unknown"}
    )
    assert bad_game.status_code == 400

    # Gears wrong answer does NOT impose 4h cooldown, but caps at 10/day
    async with session_factory() as db:
        u = await db.get(User, 600019)
        assert u is not None
        u.current_place = "Котайский электрозавод"
        u.gears_today = 9
        await db.commit()

    g1 = await client.post(
        "/api/activities/quiz/start", headers=h1, json={"game": "gears"}
    )
    assert g1.status_code == 200
    g_tok = g1.json()["token"]
    g_ans = _verify_quiz_token(g_tok)["ans"]
    g_wrong = "left" if g_ans == "right" else "right"
    g_res = await client.post(
        "/api/activities/quiz/answer",
        headers=h1,
        json={"token": g_tok, "answer": g_wrong},
    )
    assert g_res.status_code == 200
    assert g_res.json()["correct"] is False
    assert g_res.json()["player"]["balance"] == 70

    g_cap = await client.post(
        "/api/activities/quiz/start", headers=h1, json={"game": "gears"}
    )
    assert g_cap.status_code == 400


@pytest.mark.asyncio
async def test_quiz_token_stacking_win_after_ban(
    qa_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    """Pre-started quiz token should not grant +4 XP after player triggers a 4h ban."""
    client, session_factory = qa_client
    h = await _register_player(
        client, session_factory, 600021, balance=100, xp=0, place="Университет"
    )

    q1 = await client.post("/api/activities/quiz/start", headers=h, json={"game": "geo"})
    q2 = await client.post("/api/activities/quiz/start", headers=h, json={"game": "geo"})
    assert q1.status_code == 200
    assert q2.status_code == 200

    t1, t2 = q1.json()["token"], q2.json()["token"]
    w1 = "no" if _verify_quiz_token(t1)["ans"] == "yes" else "yes"
    c2 = _verify_quiz_token(t2)["ans"]

    a1 = await client.post("/api/activities/quiz/answer", headers=h, json={"token": t1, "answer": w1})
    assert a1.status_code == 200
    assert a1.json()["correct"] is False

    a2 = await client.post("/api/activities/quiz/answer", headers=h, json={"token": t2, "answer": c2})
    assert a2.status_code == 400 or a2.json()["player"]["xp"] == 0, (
        "Pre-started geo quiz #2 awarded +4 XP even though player was already under 4h penalty cooldown!"
    )


@pytest.mark.asyncio
async def test_quiz_double_wrong_answer_skips_second_penalty(
    qa_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    """Answering two stacked math quizzes wrong hits _check_and_set_cooldown error and skips -$10 fine."""
    client, session_factory = qa_client
    h = await _register_player(
        client, session_factory, 600022, balance=100, place="Средняя школа Смиловичей"
    )
    m1 = await client.post("/api/activities/quiz/start", headers=h, json={"game": "math"})
    m2 = await client.post("/api/activities/quiz/start", headers=h, json={"game": "math"})
    mt1, mt2 = m1.json()["token"], m2.json()["token"]
    mw1 = "no" if _verify_quiz_token(mt1)["ans"] == "yes" else "yes"
    mw2 = "no" if _verify_quiz_token(mt2)["ans"] == "yes" else "yes"

    r1 = await client.post("/api/activities/quiz/answer", headers=h, json={"token": mt1, "answer": mw1})
    assert r1.status_code == 200
    r2 = await client.post("/api/activities/quiz/answer", headers=h, json={"token": mt2, "answer": mw2})
    assert r2.status_code == 200 and r2.json()["player"]["balance"] == 80, (
        f"Double wrong answer on stacked math quizzes returned {r2.status_code} ({r2.json()}) and skipped -$10 penalty!"
    )


@pytest.mark.asyncio
async def test_quiz_replay_after_inmemory_nonce_eviction(
    qa_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    """In-memory _CONSUMED_QUIZ_NONCES deque loses replay protection across restart/eviction."""
    client, session_factory = qa_client
    h = await _register_player(
        client, session_factory, 600023, balance=100, place="Борисовский завод"
    )

    q = await client.post("/api/activities/quiz/start", headers=h, json={"game": "gears"})
    assert q.status_code == 200
    tok = q.json()["token"]
    ans = _verify_quiz_token(tok)["ans"]

    ok1 = await client.post("/api/activities/quiz/answer", headers=h, json={"token": tok, "answer": ans})
    assert ok1.status_code == 200
    assert ok1.json()["player"]["balance"] == 140

    # Simulate server restart / 2000-entry deque eviction
    _CONSUMED_QUIZ_NONCES.clear()

    replay = await client.post("/api/activities/quiz/answer", headers=h, json={"token": tok, "answer": ans})
    assert replay.status_code == 400, (
        f"Unexpired quiz token was successfully replayed for +$15 after nonce eviction/restart (balance={replay.json()['player']['balance']})!"
    )


# ---------------------------------------------------------------------------
# 8. GET /api/economy/shops & GET /api/travel/options across tricky places
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("place", "expected_shops", "expected_modes"),
    [
        (
            "ТЦ МиГ",
            {"shop_24", "japan_shop", "enot_kebab_shop", "xmas_shop", "mask_shop"},
            {"metro", "trolleybus", "taxi"},
        ),
        (
            "Площадь Максима",
            {"shop_24", "japan_shop", "enot_kebab_shop", "phone_shop", "building_shop"},
            {"walk"},
        ),
        (
            "Рынок",
            {"shop_24"},
            {"walk"},
        ),
        (
            "Глинянка",
            {"shop_24"},
            {"regtrain"},
        ),
        (
            "Деревня Остинт",
            {"shop_24", "enot_kebab_shop"},
            {"regtrain", "shuttle"},
        ),
        (
            "Борисов-Центральный",
            {"shop_24", "enot_kebab_shop"},
            {"tram", "regtrain", "train"},
        ),
        (
            "Национальный аэропорт",
            {"shop_24", "enot_kebab_shop"},
            {"trolleybus", "bus", "shuttle", "plane", "taxi", "walk"},
        ),
        (
            "Старокотай",
            {"shop_24", "enot_kebab_shop"},
            {"shuttle", "walk"},
        ),
    ],
)
async def test_tricky_places_shops_and_travel_options(
    qa_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
    place: str,
    expected_shops: set[str],
    expected_modes: set[str],
) -> None:
    client, session_factory = qa_client
    h = await _register_player(
        client, session_factory, 600030, balance=2000, level=2, place=place
    )

    shops_res = await client.get("/api/economy/shops", headers=h)
    assert shops_res.status_code == 200
    shops_data = shops_res.json()
    assert len(shops_data) == len(SHOPS)
    accessible_shops = {s["key"] for s in shops_data if s["accessible"]}
    assert accessible_shops == expected_shops

    travel_res = await client.get("/api/travel/options", headers=h)
    assert travel_res.status_code == 200
    travel_data = travel_res.json()
    assert travel_data["current_place"] == place
    modes_map = {m["mode"]: m for m in travel_data["modes"]}
    assert set(modes_map.keys()) == expected_modes

    for mode_name, mode_obj in modes_map.items():
        dests = [d["place"] for d in mode_obj["destinations"]]
        assert len(dests) > 0, f"{place} mode {mode_name} has 0 destinations"
        assert len(dests) == len(set(dests)), f"{place} mode {mode_name} has duplicate destinations"
        assert place not in dests, f"{place} mode {mode_name} lists self as destination"

    if "taxi" in modes_map:
        assert modes_map["taxi"]["locked_reason"] is not None

    async with session_factory() as db:
        u = await db.get(User, 600030)
        assert u is not None
        u.level = 8
        await add_inventory_item(db, 600030, "phone", 1)
        await add_inventory_item(db, 600030, "key", 1)
        await add_inventory_item(db, 600030, "racing_car", 1)
        await db.commit()

    shops_rich = await client.get("/api/economy/shops", headers=h)
    assert shops_rich.status_code == 200
    accessible_rich = {s["key"] for s in shops_rich.json() if s["accessible"]}
    assert accessible_rich == expected_shops | {"delivery", "darkweb"}

    travel_rich = await client.get("/api/travel/options", headers=h)
    assert travel_rich.status_code == 200
    modes_rich = {m["mode"]: m for m in travel_rich.json()["modes"]}
    if "taxi" in modes_rich:
        assert modes_rich["taxi"]["locked_reason"] is None
        assert "car" in modes_rich
        assert all(d["duration_seconds"] == 10 for d in modes_rich["car"]["destinations"])
    else:
        assert "car" not in modes_rich


@pytest.mark.asyncio
async def test_tricky_place_interactions_and_misc_invariants(
    qa_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    """Verify place-specific economy/travel actions at tricky spots & misc edge cases."""
    client, session_factory = qa_client
    h = await _register_player(
        client, session_factory, 600040, balance=10000, level=8, place="Площадь Максима"
    )

    buy_phone = await client.post(
        "/api/economy/shops/buy",
        headers=h,
        json={"shop_key": "phone_shop", "item_key": "phone", "quantity": 1},
    )
    assert buy_phone.status_code == 200

    # Глинянка: sell resources (yes), sell food (no), delivery shop (yes with +$15 tip)
    async with session_factory() as db:
        u = await db.get(User, 600040)
        assert u is not None
        u.current_place = "Глинянка"
        await add_inventory_item(db, 600040, "apple", 2)
        await add_inventory_item(db, 600040, "cobble", 3)
        await add_inventory_item(db, 600040, "brick", 1)
        await db.commit()

    bad_sell_food = await client.post(
        "/api/economy/sell-state",
        headers=h,
        json={"item_key": "apple", "quantity": 1},
    )
    assert bad_sell_food.status_code == 400

    good_sell_res = await client.post(
        "/api/economy/sell-state",
        headers=h,
        json={"item_key": "cobble", "quantity": 3},
    )
    assert good_sell_res.status_code == 200
    assert good_sell_res.json()["player"]["balance"] == 9200 + 30

    deliv_buy = await client.post(
        "/api/economy/shops/buy",
        headers=h,
        json={"shop_key": "delivery", "item_key": "clown", "quantity": 1},
    )
    assert deliv_buy.status_code == 200
    assert deliv_buy.json()["player"]["balance"] == 9230 - (ITEMS["clown"].cost + 15)

    # Рынок: sell food/masks (yes), sell resource or building_material (no)
    async with session_factory() as db:
        u = await db.get(User, 600040)
        assert u is not None
        u.current_place = "Рынок"
        await db.commit()

    assert (
        await client.post("/api/economy/sell-state", headers=h, json={"item_key": "cobble", "quantity": 1})
    ).status_code == 400
    assert (
        await client.post("/api/economy/sell-state", headers=h, json={"item_key": "brick", "quantity": 1})
    ).status_code == 400
    assert (
        await client.post("/api/economy/sell-state", headers=h, json={"item_key": "apple", "quantity": 2})
    ).status_code == 200

    # Национальный аэропорт: shuttle vs bus vs plane
    async with session_factory() as db:
        u = await db.get(User, 600040)
        assert u is not None
        u.current_place = "Национальный аэропорт"
        await db.commit()

    airport_opts = (await client.get("/api/travel/options", headers=h)).json()
    airport_modes = {m["mode"]: m for m in airport_opts["modes"]}
    bus_dests = {d["place"] for d in airport_modes["bus"]["destinations"]}
    shuttle_dests = {d["place"] for d in airport_modes["shuttle"]["destinations"]}
    assert bus_dests.isdisjoint(shuttle_dests)
    assert "Аэропорт Борисов" in shuttle_dests
    assert "Старокотай" in shuttle_dests
    assert airport_modes["plane"]["destinations"][0]["place"] == "Аэропорт Борисов"

    # Деревня Остинт: shuttle goes only to autostations, Oscar tier lock check
    async with session_factory() as db:
        u = await db.get(User, 600040)
        assert u is not None
        u.current_place = "Деревня Остинт"
        u.oscar_purchases = 0
        await add_inventory_item(db, 600040, "gem", 30)
        await db.commit()

    ostint_opts = (await client.get("/api/travel/options", headers=h)).json()
    ostint_modes = {m["mode"]: m for m in ostint_opts["modes"]}
    assert {d["place"] for d in ostint_modes["shuttle"]["destinations"]} == bus_dests | {
        "Национальный аэропорт"
    }

    locked_oscar = await client.post(
        "/api/economy/oscar/buy", headers=h, json={"item_key": "red_car"}
    )
    assert locked_oscar.status_code == 400

    # Negative/missing listing IDs and invalid mask equip
    assert (await client.post("/api/economy/market/-1/buy", headers=h)).status_code == 404
    assert (await client.post("/api/economy/market/0/buy", headers=h)).status_code == 404
    assert (
        await client.post("/api/player/mask", headers=h, json={"item_key": "japanese_goblin"})
    ).status_code == 400
    assert (
        await client.post("/api/player/eat", headers=h, json={"item_key": "fox"})
    ).status_code == 400
