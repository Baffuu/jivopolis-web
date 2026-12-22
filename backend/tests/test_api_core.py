import hashlib
import hmac
import json
import time
from collections.abc import AsyncGenerator
from typing import Any
from urllib.parse import urlencode

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend.app.core.security import verify_telegram_init_data
from backend.app.db import Base, get_db
from backend.app.main import create_app
from backend.app.services.user_service import add_inventory_item, ensure_world_initialized


def _build_init_data(bot_token: str, user_payload: dict) -> str:
    params = {
        "auth_date": str(int(time.time())),
        "query_id": "AAHdF6IQAAAAAN0XohDhrOrc",
        "user": json.dumps(user_payload, separators=(",", ":")),
    }
    data_check_string = "\n".join(
        f"{k}={v}" for k, v in sorted(params.items(), key=lambda x: x[0])
    )
    secret_key = hmac.new(
        b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256
    ).digest()
    params["hash"] = hmac.new(
        secret_key, data_check_string.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return urlencode(params)


def test_telegram_init_data_verification() -> None:
    token = "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11"
    raw = _build_init_data(token, {"id": 998877, "first_name": "Alice"})
    user = verify_telegram_init_data(raw, token)
    assert user.id == 998877
    assert user.first_name == "Alice"

    with pytest.raises(Exception):
        verify_telegram_init_data(raw + "tamper", token)


@pytest.fixture
async def api_client() -> AsyncGenerator[tuple[AsyncClient, async_sessionmaker[AsyncSession]], None]:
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
async def test_auth_profile_inventory_and_world(
    api_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, session_factory = api_client
    headers = {"X-Dev-User-Id": "555001"}

    # Health & world meta
    res = await client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    meta = await client.get("/api/world/meta")
    assert meta.status_code == 200
    assert len(meta.json()["races"]) == 5

    state = await client.get("/api/world/state")
    assert state.status_code == 200
    assert len(state.json()["crypto_rates"]) == 4

    # Unregistered check
    me_before = await client.get("/api/auth/me", headers=headers)
    assert me_before.status_code == 200
    assert me_before.json()["registered"] is False

    # Register
    reg = await client.post(
        "/api/auth/register",
        headers=headers,
        json={"nickname": "Бобёр", "race": "🦝"},
    )
    assert reg.status_code == 200
    assert reg.json()["nickname"] == "Бобёр"
    assert reg.json()["race"] == "🦝"
    assert reg.json()["balance"] == 25

    # Update profile
    patch = await client.patch(
        "/api/player/profile",
        headers=headers,
        json={"bio": "Люблю Живополис"},
    )
    assert patch.status_code == 200
    assert patch.json()["bio"] == "Люблю Живополис"

    # Seed a mask and food in inventory, lower health, then equip & eat
    async with session_factory() as db:
        await add_inventory_item(db, 555001, "fox", 1)
        await add_inventory_item(db, 555001, "apple", 1)
        from backend.app.db.models import User

        user = await db.get(User, 555001)
        assert user is not None
        user.health = 70
        await db.commit()

    inv = await client.get("/api/player/inventory", headers=headers)
    assert inv.status_code == 200
    keys = {item["item_key"] for item in inv.json()}
    assert {"fox", "apple"} <= keys

    mask_res = await client.post(
        "/api/player/mask", headers=headers, json={"item_key": "fox"}
    )
    assert mask_res.status_code == 200
    assert mask_res.json()["mask_item_key"] == "fox"
    assert mask_res.json()["display_emoji"] == "🦊"
    # Mask achievement unlocked (+$5 and +5 XP)
    assert mask_res.json()["balance"] == 30
    assert mask_res.json()["xp"] == 5

    eat_res = await client.post(
        "/api/player/eat", headers=headers, json={"item_key": "apple"}
    )
    assert eat_res.status_code == 200
    assert eat_res.json()["health"] > 70

    ach_res = await client.get("/api/player/achievements", headers=headers)
    assert ach_res.status_code == 200
    mask_ach = next(a for a in ach_res.json() if a["key"] == "mask_achieve")
    assert mask_ach["unlocked"] is True

    lb_res = await client.get("/api/player/leaderboard")
    assert lb_res.status_code == 200
    assert len(lb_res.json()) == 1


@pytest.mark.asyncio
async def test_closed_beta_allowlist_and_prod_initdata_guard(
    api_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from backend.app.core.config import get_settings

    client, _ = api_client
    token = "999888:ABC-BetaTestToken-XYZ"
    monkeypatch.setenv("ENV", "prod")
    monkeypatch.setenv("BOT_TOKEN", token)
    monkeypatch.setenv("ADMIN_IDS", "888001")
    monkeypatch.setenv("BETA_USER_IDS", "777001")
    get_settings.cache_clear()
    try:
        unauth = await client.get("/api/auth/me", headers={"X-Dev-User-Id": "777001"})
        assert unauth.status_code == 401

        outsider_init = _build_init_data(token, {"id": 999001, "first_name": "Outsider"})
        outsider = await client.get(
            "/api/auth/me", headers={"X-Telegram-Init-Data": outsider_init}
        )
        assert outsider.status_code == 403
        assert "999001" in outsider.json()["detail"]

        beta_init = _build_init_data(token, {"id": 777001, "first_name": "BetaUser"})
        beta_res = await client.get(
            "/api/auth/me", headers={"X-Telegram-Init-Data": beta_init}
        )
        assert beta_res.status_code == 200
        assert beta_res.json()["telegram_id"] == 777001

        admin_init = _build_init_data(token, {"id": 888001, "first_name": "AdminUser"})
        admin_res = await client.get(
            "/api/auth/me", headers={"X-Telegram-Init-Data": admin_init}
        )
        assert admin_res.status_code == 200
        assert admin_res.json()["telegram_id"] == 888001
    finally:
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_spa_serving_and_api_404_isolation(
    api_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    from backend.app.main import FRONTEND_DIST_DIR

    client, _ = api_client
    api_404 = await client.get("/api/does-not-exist")
    assert api_404.status_code == 404

    if FRONTEND_DIST_DIR.is_dir():
        root_res = await client.get("/")
        assert root_res.status_code == 200
        assert "text/html" in root_res.headers["content-type"]

        # Path traversal outside dist must not serve host files
        escape_res = await client.get("/../../pyproject.toml")
        assert "[tool.pytest" not in escape_res.text


@pytest.mark.asyncio
async def test_race_immutable_and_admin_panel_permissions(
    api_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from backend.app.core.config import get_settings

    client, _ = api_client
    monkeypatch.setenv("ADMIN_IDS", "888001")
    monkeypatch.setenv("BETA_USER_IDS", "")
    get_settings.cache_clear()
    try:
        user_headers = {"X-Dev-User-Id": "555002"}
        admin_headers = {"X-Dev-User-Id": "888001"}

        # Register normal user with frog race
        reg_u = await client.post(
            "/api/auth/register",
            headers=user_headers,
            json={"nickname": "Жабка", "race": "🐸"},
        )
        assert reg_u.status_code == 200
        assert reg_u.json()["race"] == "🐸"
        assert reg_u.json()["is_admin"] is False

        # Attempting to change race via PATCH /profile must fail with 400
        race_attempt = await client.patch(
            "/api/player/profile",
            headers=user_headers,
            json={"race": "🐱"},
        )
        assert race_attempt.status_code == 400
        prof_after = await client.get("/api/player/profile", headers=user_headers)
        assert prof_after.json()["race"] == "🐸"

        # Non-admin must receive 403 on all admin routes
        for method, path in [
            ("GET", "/api/admin/overview"),
            ("GET", "/api/admin/players"),
            ("POST", "/api/admin/beta"),
            ("POST", "/api/admin/world/action"),
        ]:
            if method == "GET":
                denied = await client.get(path, headers=user_headers)
            else:
                denied = await client.post(path, headers=user_headers, json={})
            assert denied.status_code == 403

        # Admin check on auth/me & register
        me_admin = await client.get("/api/auth/me", headers=admin_headers)
        assert me_admin.status_code == 200
        assert me_admin.json()["is_admin"] is True

        reg_a = await client.post(
            "/api/auth/register",
            headers=admin_headers,
            json={"nickname": "Мэр", "race": "🦉"},
        )
        assert reg_a.status_code == 200
        assert reg_a.json()["is_admin"] is True

        # Admin overview + players list
        ov = await client.get("/api/admin/overview", headers=admin_headers)
        assert ov.status_code == 200
        assert ov.json()["stats"]["total_users"] == 2

        plist = await client.get("/api/admin/players?q=жабка", headers=admin_headers)
        assert plist.status_code == 200
        assert len(plist.json()) == 1
        assert plist.json()[0]["telegram_id"] == 555002

        # Beta allowlist CRUD via admin endpoints
        add_b = await client.post(
            "/api/admin/beta",
            headers=admin_headers,
            json={"telegram_id": 999555, "note": "QA друг"},
        )
        assert add_b.status_code == 200
        assert add_b.json()["created"] is True
        del_b = await client.delete("/api/admin/beta/999555", headers=admin_headers)
        assert del_b.status_code == 200
        assert del_b.json()["removed"] is True

        # Player moderation actions
        money_res = await client.post(
            "/api/admin/players/555002/action",
            headers=admin_headers,
            json={"action": "add_money", "amount": 500},
        )
        assert money_res.status_code == 200
        assert money_res.json()["player"]["balance"] == 525

        xp_res = await client.post(
            "/api/admin/players/555002/action",
            headers=admin_headers,
            json={"action": "add_xp", "amount": 100},
        )
        assert xp_res.status_code == 200
        assert xp_res.json()["player"]["xp"] == 100
        assert xp_res.json()["player"]["level"] >= 1

        move_res = await client.post(
            "/api/admin/players/555002/action",
            headers=admin_headers,
            json={"action": "move_place", "place": "Живбанк"},
        )
        assert move_res.status_code == 200
        assert move_res.json()["player"]["current_place"] == "Живбанк"

        # Admin cannot self-ban
        self_ban = await client.post(
            "/api/admin/players/888001/action",
            headers=admin_headers,
            json={"action": "set_ban", "banned": True},
        )
        assert self_ban.status_code == 400

        # Admin can ban & unban target
        ban_res = await client.post(
            "/api/admin/players/555002/action",
            headers=admin_headers,
            json={"action": "set_ban", "banned": True},
        )
        assert ban_res.status_code == 200
        assert ban_res.json()["player"]["is_banned"] is True

        unban_res = await client.post(
            "/api/admin/players/555002/action",
            headers=admin_headers,
            json={"action": "set_ban", "banned": False},
        )
        assert unban_res.status_code == 200
        assert unban_res.json()["player"]["is_banned"] is False

        # World actions (weather & treasury)
        w_res = await client.post(
            "/api/admin/world/action",
            headers=admin_headers,
            json={"action": "set_weather", "weather_code": 3},
        )
        assert w_res.status_code == 200
        t_res = await client.post(
            "/api/admin/world/action",
            headers=admin_headers,
            json={"action": "adjust_treasury", "amount": 2500},
        )
        assert t_res.status_code == 200

        # Extended Full Admin Panel endpoints: player detail, set_fields, prison, clans, market, crypto, broadcast
        det = await client.get("/api/admin/players/555002", headers=admin_headers)
        assert det.status_code == 200
        assert det.json()["player"]["nickname"] == "Жабка"

        sf = await client.post(
            "/api/admin/players/555002/action",
            headers=admin_headers,
            json={"action": "set_fields", "nickname": "ЖабкаПро", "balance": 1200, "rank": 1},
        )
        assert sf.status_code == 200
        assert sf.json()["player"]["nickname"] == "ЖабкаПро"
        assert sf.json()["player"]["balance"] == 1200
        assert sf.json()["player"]["rank"] == 1

        preban = await client.post(
            "/api/admin/players/preban",
            headers=admin_headers,
            json={"telegram_id": 777999, "banned": True},
        )
        assert preban.status_code == 200
        assert preban.json()["player"]["is_banned"] is True

        first_crypto = ov.json()["world"]["crypto_rates"][0]["crypto_key"]
        cr = await client.post(
            "/api/admin/world/action",
            headers=admin_headers,
            json={"action": "set_crypto", "crypto_key": first_crypto, "amount": 777},
        )
        assert cr.status_code == 200

        br = await client.post(
            "/api/admin/world/action",
            headers=admin_headers,
            json={"action": "broadcast", "message": "Тест Мэрии"},
        )
        assert br.status_code == 200

        clans_res = await client.get("/api/admin/clans", headers=admin_headers)
        assert clans_res.status_code == 200

        mkt_res = await client.get("/api/admin/market", headers=admin_headers)
        assert mkt_res.status_code == 200
    finally:
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_street_pvp_duels_same_place_and_tactical_combat(
    api_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, session_factory = api_client
    h1 = {"X-Dev-User-Id": "610001"}
    h2 = {"X-Dev-User-Id": "610002"}

    await client.post("/api/auth/register", headers=h1, json={"nickname": "БоецОдин", "race": "🐶"})
    await client.post("/api/auth/register", headers=h2, json={"nickname": "БоецДва", "race": "🐸"})

    from backend.app.db.models import StreetDuel, User

    # Put fighter 2 on another stop first -> duel must fail
    async with session_factory() as db:
        u1 = await db.get(User, 610001)
        u2 = await db.get(User, 610002)
        assert u1 is not None and u2 is not None
        u1.balance = 500
        u2.balance = 500
        u2.current_place = "Стадион"
        await db.commit()

    far_try = await client.post(
        "/api/social/duels/challenge", headers=h1, json={"target_id": 610002, "stake": 100}
    )
    assert far_try.status_code == 400
    assert "одной улице" in far_try.json()["detail"].lower()

    # Bring fighter 2 to same street -> challenge & decline refund test
    async with session_factory() as db:
        u2 = await db.get(User, 610002)
        assert u2 is not None
        u2.current_place = "Вокзальная"
        await db.commit()

    ch1 = await client.post(
        "/api/social/duels/challenge", headers=h1, json={"target_id": 610002, "stake": 100}
    )
    assert ch1.status_code == 200
    assert ch1.json()["player"]["balance"] == 400
    duel_id = ch1.json()["duel"]["id"]

    dec = await client.post(f"/api/social/duels/{duel_id}/respond", headers=h2, json={"accept": False})
    assert dec.status_code == 200
    assert dec.json()["duel"]["status"] == "declined"

    p1_after_decline = await client.get("/api/player/profile", headers=h1)
    assert p1_after_decline.json()["balance"] == 500

    # Challenge again and accept -> play tactical turns until finished!
    ch2 = await client.post(
        "/api/social/duels/challenge", headers=h1, json={"target_id": 610002, "stake": 100}
    )
    assert ch2.status_code == 200
    duel_id2 = ch2.json()["duel"]["id"]

    acc = await client.post(f"/api/social/duels/{duel_id2}/respond", headers=h2, json={"accept": True})
    assert acc.status_code == 200
    assert acc.json()["duel"]["status"] == "active"

    # Exchange moves across rounds until one fighter wins (max 12 rounds)
    status_now = "active"
    for r in range(12):
        # Refresh current energies
        d_state = (await client.get("/api/social/duels", headers=h1)).json()["active"]
        if d_state is None:
            break
        c_move = "heavy" if d_state["challenger"]["energy"] >= 2 else "quick"
        o_move = "trick" if d_state["opponent"]["energy"] >= 1 and r % 2 == 0 else "quick"
        m1 = await client.post(
            f"/api/social/duels/{duel_id2}/move",
            headers=h1,
            json={"move": c_move, "force_timeout": False},
        )
        assert m1.status_code == 200
        m2 = await client.post(
            f"/api/social/duels/{duel_id2}/move",
            headers=h2,
            json={"move": o_move, "force_timeout": False},
        )
        assert m2.status_code == 200
        status_now = m2.json()["duel"]["status"]
        if status_now == "finished":
            break

    assert status_now == "finished"
    feed_after = (await client.get("/api/social/duels", headers=h1)).json()
    assert feed_after["active"] is None
    assert len(feed_after["recent"]) >= 1

    # Also ensure Duel record persisted and balances sum cleanly ($1000 total)
    async with session_factory() as db:
        u1 = await db.get(User, 610001)
        u2 = await db.get(User, 610002)
        drow = await db.get(StreetDuel, duel_id2)
        assert u1 is not None and u2 is not None and drow is not None
        assert u1.balance + u2.balance == 1000
        assert (u1.duel_wins + u2.duel_wins) in (0, 1)


@pytest.mark.asyncio
async def test_arena_infinite_tower_leaderboard_and_reset_on_defeat(
    api_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, session_factory = api_client
    h = {"X-Dev-User-Id": "620001"}

    await client.post("/api/auth/register", headers=h, json={"nickname": "БашенныйКот", "race": "🐱"})
    from backend.app.db.models import ArenaTowerRun, User

    # Move to Стадион
    async with session_factory() as db:
        u = await db.get(User, 620001)
        assert u is not None
        u.current_place = "Стадион"
        await db.commit()

    # Check endless generator works at arbitrary high floor including Boss 25 and 250
    from backend.app.services.combat_service import generate_tower_enemy

    boss25 = generate_tower_enemy(25, 12345)
    assert boss25["is_boss"] is True
    high250 = generate_tower_enemy(250, 999)
    assert high250["is_boss"] is True
    assert high250["max_hp"] > boss25["max_hp"]

    # Start Floor 1
    st = await client.post("/api/life/arena/tower/start", headers=h)
    assert st.status_code == 200
    assert st.json()["tower"]["active_run"]["floor"] == 1

    # Lower enemy HP cleanly in DB so next turn conquers Floor 1 reliably
    async with session_factory() as db:
        run_row = await db.get(ArenaTowerRun, 620001)
        assert run_row is not None
        run_row.enemy_hp = 2
        await db.commit()

    t_after_win: dict[str, Any] = {}
    for _ in range(6):
        win_turn = await client.post("/api/life/arena/tower/turn", headers=h, json={"move": "quick"})
        assert win_turn.status_code == 200
        t_after_win = win_turn.json()["tower"]
        if t_after_win["last_outcome"] != "ongoing":
            break
    assert t_after_win["last_outcome"] == "won"
    assert t_after_win["tower_floor"] == 2
    assert t_after_win["tower_best_floor"] == 1
    assert t_after_win["active_run"] is None

    # Leaderboard must now show player at #1 with best_floor == 1
    lb = await client.get("/api/life/arena/tower/leaderboard", headers=h)
    assert lb.status_code == 200
    assert lb.json()[0]["nickname"] == "БашенныйКот"
    assert lb.json()[0]["tower_best_floor"] == 1

    # Enter Floor 2, simulate lethal enemy counter -> must IMMEDIATELY reset back to Floor 1!
    st2 = await client.post("/api/life/arena/tower/start", headers=h)
    assert st2.status_code == 200
    assert st2.json()["tower"]["active_run"]["floor"] == 2

    async with session_factory() as db:
        run_row = await db.get(ArenaTowerRun, 620001)
        assert run_row is not None
        run_row.player_hp = 1
        run_row.enemy_atk = 40
        run_row.enemy_energy = 5
        run_row.enemy_style = "aggressive"
        await db.commit()

    lose_turn = await client.post("/api/life/arena/tower/turn", headers=h, json={"move": "quick"})
    assert lose_turn.status_code == 200
    t_after_loss = lose_turn.json()["tower"]
    assert t_after_loss["last_outcome"] == "lost"
    assert t_after_loss["tower_floor"] == 1
    assert t_after_loss["tower_run_wins"] == 0
    assert t_after_loss["tower_best_floor"] == 1
    assert t_after_loss["active_run"] is None


@pytest.mark.asyncio
async def test_tower_milestones_and_city_events_override(
    api_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from backend.app.core.config import get_settings

    client, session_factory = api_client
    monkeypatch.setenv("ADMIN_IDS", "888001")
    monkeypatch.setenv("BETA_USER_IDS", "")
    get_settings.cache_clear()
    h = {"X-Dev-User-Id": "630001"}
    admin_h = {"X-Dev-User-Id": "888001"}
    try:
        await client.post("/api/auth/register", headers=h, json={"nickname": "ТрофейныйПёс", "race": "🐶"})
        from backend.app.db.models import ArenaTowerRun, User

        # Move player to Стадион on Floor 3 and clear it -> must award Floor 3 milestone ONCE
        async with session_factory() as db:
            u = await db.get(User, 630001)
            assert u is not None
            u.current_place = "Стадион"
            u.tower_floor = 3
            await db.commit()

        st = await client.post("/api/life/arena/tower/start", headers=h)
        assert st.status_code == 200
        async with session_factory() as db:
            run_row = await db.get(ArenaTowerRun, 630001)
            assert run_row is not None
            run_row.enemy_hp = 2
            await db.commit()

        events_seen: list[str] = []
        t_res: dict[str, Any] = {}
        for _ in range(6):
            turn = await client.post("/api/life/arena/tower/turn", headers=h, json={"move": "quick"})
            assert turn.status_code == 200
            data = turn.json()
            events_seen.extend(data["events"])
            t_res = data["tower"]
            if t_res["last_outcome"] != "ongoing":
                break
        assert t_res["last_outcome"] == "won"
        assert any("Разведчик арены" in e for e in events_seen)
        ms3 = next(m for m in t_res["milestones"] if m["floor"] == 3)
        assert ms3["claimed"] is True

        # Reset back to floor 3 and beat again -> must NOT double-award milestone
        async with session_factory() as db:
            u = await db.get(User, 630001)
            assert u is not None
            u.tower_floor = 3
            await db.commit()
        await client.post("/api/life/arena/tower/start", headers=h)
        async with session_factory() as db:
            run_row = await db.get(ArenaTowerRun, 630001)
            assert run_row is not None
            run_row.enemy_hp = 2
            await db.commit()
        events_repeat: list[str] = []
        for _ in range(6):
            turn = await client.post("/api/life/arena/tower/turn", headers=h, json={"move": "quick"})
            assert turn.status_code == 200
            data = turn.json()
            events_repeat.extend(data["events"])
            if data["tower"]["last_outcome"] != "ongoing":
                break
        assert not any("Разведчик арены" in e for e in events_repeat)

        # Admin city event override + auto rotation + world state exposure
        ev_resp = await client.post(
            "/api/admin/world/action",
            headers=admin_h,
            json={"action": "set_city_event", "event_key": "arena_hype", "amount": 90},
        )
        assert ev_resp.status_code == 200
        ws = await client.get("/api/world/state")
        assert ws.status_code == 200
        active_ev = ws.json()["active_event"]
        assert active_ev["key"] == "arena_hype"
        assert active_ev["is_override"] is True

        # Tower overview reflects active +35% bonus
        tower_ov = await client.get("/api/life/arena/tower", headers=h)
        assert tower_ov.status_code == 200
        assert tower_ov.json()["event_bonus_active"] is True

        # Switch back to auto rotation cleanly
        auto_resp = await client.post(
            "/api/admin/world/action",
            headers=admin_h,
            json={"action": "set_city_event", "event_key": "auto"},
        )
        assert auto_resp.status_code == 200
        ws2 = await client.get("/api/world/state")
        assert ws2.json()["active_event"]["is_override"] is False
    finally:
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_story_campaign_all_races_and_full_ending(
    api_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, session_factory = api_client
    from backend.app.db.models import User

    # Verify all 5 races get distinct prologue titles & dialogues
    titles_seen: set[str] = set()
    for idx, race in enumerate(("🐱", "🐶", "🦝", "🐸", "🦉")):
        rh = {"X-Dev-User-Id": str(710000 + idx)}
        await client.post("/api/auth/register", headers=rh, json={"nickname": f"Герой{idx}", "race": race})
        st = await client.get("/api/story", headers=rh)
        assert st.status_code == 200
        body = st.json()
        assert body["current_chapter"]["step_key"] == "act1_start"
        assert body["can_advance"] is True
        titles_seen.add(body["current_chapter"]["title"])
    assert len(titles_seen) == 5

    # Play full campaign for Raccoon (hidden council_bluff & raccoon_haggle!) to 'shadow' ending
    h = {"X-Dev-User-Id": "710002"}
    s1 = await client.post("/api/story/advance", headers=h, json={"step_key": "act1_start", "choice_id": "council_bluff"})
    assert s1.status_code == 200
    assert s1.json()["story"]["tokens_found"] == 1
    assert s1.json()["story"]["current_chapter"]["step_key"] == "act1_lead"
    # Wrong location blocked cleanly
    assert s1.json()["story"]["can_advance"] is False
    bad = await client.post("/api/story/advance", headers=h, json={"step_key": "act1_lead", "choice_id": "take_token_2"})
    assert bad.status_code == 400

    async def _move(place: str, best_floor: int | None = None) -> None:
        async with session_factory() as db:
            u = await db.get(User, 710002)
            assert u is not None
            u.current_place = place
            if best_floor is not None:
                u.tower_best_floor = best_floor
            await db.commit()

    await _move("Рынок")
    s2 = await client.post("/api/story/advance", headers=h, json={"step_key": "act1_lead", "choice_id": "take_token_2"})
    assert s2.status_code == 200 and s2.json()["story"]["tokens_found"] == 2
    assert s2.json()["story"]["current_chapter"]["step_key"] == "act2_metro_ghost"

    # Act II: Площадь Максима + Университет
    await _move("Площадь Максима")
    s2b = await client.post("/api/story/advance", headers=h, json={"step_key": "act2_metro_ghost", "choice_id": "disconnect_beacon"})
    assert s2b.status_code == 200 and s2b.json()["story"]["current_chapter"]["step_key"] == "act2_university_archive"

    await _move("Университет")
    s2c = await client.post("/api/story/advance", headers=h, json={"step_key": "act2_university_archive", "choice_id": "copy_blueprint"})
    assert s2c.status_code == 200 and s2c.json()["story"]["current_chapter"]["step_key"] == "act2_semen"

    # Act III: Three Keys
    await _move("Борисовский завод")
    s3 = await client.post("/api/story/advance", headers=h, json={"step_key": "act2_semen", "choice_id": "clean_repair"})
    assert s3.status_code == 200 and s3.json()["story"]["tokens_found"] == 3

    await _move("Деревня Остинт")
    s4 = await client.post("/api/story/advance", headers=h, json={"step_key": "act2_oscar", "choice_id": "raccoon_haggle"})
    assert s4.status_code == 200 and s4.json()["story"]["tokens_found"] == 4

    # Warden requires tower_best_floor >= 1
    await _move("Стадион", best_floor=0)
    blocked_w = await client.post("/api/story/advance", headers=h, json={"step_key": "act2_warden", "choice_id": "take_token_5"})
    assert blocked_w.status_code == 400
    await _move("Стадион", best_floor=1)
    s5 = await client.post("/api/story/advance", headers=h, json={"step_key": "act2_warden", "choice_id": "take_token_5"})
    assert s5.status_code == 200 and s5.json()["story"]["tokens_found"] == 5

    # Act IV: Pier twist (ally with Agent Fox to unlock secret ending!) + Arena floor 2 check
    await _move("Морской")
    s6 = await client.post("/api/story/advance", headers=h, json={"step_key": "act4_pier_drop", "choice_id": "ally_fox"})
    assert s6.status_code == 200 and s6.json()["story"]["current_chapter"]["step_key"] == "act4_arena_gauntlet"

    await _move("Стадион", best_floor=1)
    blocked_g = await client.post("/api/story/advance", headers=h, json={"step_key": "act4_arena_gauntlet", "choice_id": "claim_pass"})
    assert blocked_g.status_code == 400
    await _move("Стадион", best_floor=2)
    s7 = await client.post("/api/story/advance", headers=h, json={"step_key": "act4_arena_gauntlet", "choice_id": "claim_pass"})
    assert s7.status_code == 200 and s7.json()["story"]["current_chapter"]["step_key"] == "act3_finale"

    # Act V: Finale at Живбанк -> secret 4th ending unlocked by ally_fox!
    await _move("Живбанк")
    st_fin = await client.get("/api/story", headers=h)
    assert any(c["id"] == "secret" for c in st_fin.json()["current_chapter"]["choices"])
    fin = await client.post("/api/story/advance", headers=h, json={"step_key": "act3_finale", "choice_id": "secret"})
    assert fin.status_code == 200
    fin_body = fin.json()
    assert fin_body["story"]["is_finished"] is True
    assert fin_body["story"]["ending"]["key"] == "secret"
    assert fin_body["story"]["completed_count"] == 10

    # Cannot advance again after epilogue
    again = await client.post("/api/story/advance", headers=h, json={"step_key": "act3_finale", "choice_id": "people"})
    assert again.status_code == 400

    # Side case works even after epilogue & blocks double-claim
    await _move("Рынок")
    sc = await client.post("/api/story/side-case", headers=h, json={"case_key": "side_bazaar_ring", "choice_id": "expose_scam"})
    assert sc.status_code == 200
    assert any(c["key"] == "side_bazaar_ring" and c["completed"] for c in sc.json()["story"]["side_cases"])
    sc_dup = await client.post("/api/story/side-case", headers=h, json={"case_key": "side_bazaar_ring", "choice_id": "expose_scam"})
    assert sc_dup.status_code == 400

    # Verify fox mask reward added to inventory
    inv = await client.get("/api/player/inventory", headers=h)
    assert any(it["item_key"] == "fox" and it["quantity"] >= 1 for it in inv.json())

    # Verify all 5 side cases exposed + story ending title/perk surfaced in profile & radio!
    assert len(sc.json()["story"]["side_cases"]) == 5
    prof = await client.get("/api/player/profile", headers=h)
    assert prof.status_code == 200
    assert prof.json()["story_ending_key"] == "secret"
    assert prof.json()["story_title"] == "Союз 19:45"

    radio = await client.get("/api/world/radio", headers=h)
    assert radio.status_code == 200
    assert "Союзу 19:45" in radio.json()["script"]


@pytest.mark.asyncio
async def test_admin_finish_arena_tower_season_awards_top_and_resets(
    api_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from backend.app.core.config import get_settings
    from backend.app.db.models import User

    client, session_factory = api_client
    monkeypatch.setenv("ADMIN_IDS", "888001")
    monkeypatch.setenv("BETA_USER_IDS", "")
    get_settings.cache_clear()
    try:
        h1 = {"X-Dev-User-Id": "720001"}
        h2 = {"X-Dev-User-Id": "720002"}
        admin_h = {"X-Dev-User-Id": "888001"}
        await client.post("/api/auth/register", headers=h1, json={"nickname": "Чемпион", "race": "🐱"})
        await client.post("/api/auth/register", headers=h2, json={"nickname": "Второй", "race": "🐸"})
        async with session_factory() as db:
            u1 = await db.get(User, 720001)
            u2 = await db.get(User, 720002)
            assert u1 is not None and u2 is not None
            u1.tower_best_floor = 12
            u1.tower_floor = 13
            u2.tower_best_floor = 7
            u2.tower_floor = 8
            await db.commit()

        fin = await client.post(
            "/api/admin/world/action",
            headers=admin_h,
            json={"action": "finish_tower_season"},
        )
        assert fin.status_code == 200
        assert fin.json()["season"]["finished_season"] == 1
        assert fin.json()["season"]["new_season"] == 2

        async with session_factory() as db:
            u1_after = await db.get(User, 720001)
            u2_after = await db.get(User, 720002)
            assert u1_after is not None and u2_after is not None
            assert u1_after.balance >= 375
            assert u2_after.balance >= 225
            assert u1_after.tower_best_floor == 0
            assert u1_after.tower_floor == 1

        ov = await client.get("/api/life/arena/tower", headers=h1)
        assert ov.status_code == 200
        assert ov.json()["arena_season"] == 2
        assert len(ov.json()["season_history"]) == 1
        assert ov.json()["season_history"][0]["winners"][0]["nickname"] == "Чемпион"

        hist_resp = await client.get("/api/life/arena/tower/seasons")
        assert hist_resp.status_code == 200
        assert hist_resp.json()[0]["season"] == 1
    finally:
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_map_markers_pass_home_decor_showcase_and_clan_battle(
    api_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    from backend.app.db.models import User, UserStoryState
    from backend.app.services.clan_service import advance_clan_weekly_goal
    from backend.app.services.pass_service import advance_weekly_pass
    from backend.app.services.realtime_service import RealtimeBroker
    from backend.app.services.user_service import add_inventory_item

    client, session_factory = api_client
    h = {"X-Dev-User-Id": "730001"}
    await client.post("/api/auth/register", headers=h, json={"nickname": "Ветеран", "race": "🦉"})

    # 1. Map markers endpoint exposes online count, event pins, and story pins
    markers = await client.get("/api/travel/map-markers", headers=h)
    assert markers.status_code == 200
    mbody = markers.json()
    assert mbody["online_by_place"].get("Вокзальная", 0) >= 1
    assert isinstance(mbody["story_places"], list)
    assert isinstance(mbody["side_places"], list)

    # 2. Seed ending, home, items, pass XP, and level for clan creation
    async with session_factory() as db:
        u = await db.get(User, 730001)
        assert u is not None
        u.balance = 5000
        u.xp = 60
        u.level = 6
        u.story_ending_key = "secret"
        u.current_place = "Морской"
        ss = await db.get(UserStoryState, 730001)
        if ss is None:
            ss = UserStoryState(user_id=730001, current_step_key="epilogue", tokens_found=5, ending_key="secret")
            db.add(ss)
        else:
            ss.current_step_key = "epilogue"
            ss.tokens_found = 5
            ss.ending_key = "secret"
        await add_inventory_item(db, 730001, "fox", 1)
        await add_inventory_item(db, 730001, "gold_medal", 1)
        await advance_weekly_pass(db, 730001, "combat", 4)  # 120 XP -> unlocks tier 1 (80 XP)
        await db.commit()

    # 3. Post-story faction contract works once per day and adds NPC key
    st = await client.get("/api/story", headers=h)
    assert st.status_code == 200
    contracts = st.json()["contracts"]
    assert len(contracts) == 2
    assert contracts[0]["npc"]["key"] == "agent_fox"
    ct_ok = await client.post("/api/story/contract", headers=h, json={"contract_key": "secret_pier_signal"})
    assert ct_ok.status_code == 200
    ct_dup = await client.post("/api/story/contract", headers=h, json={"contract_key": "secret_pier_signal"})
    assert ct_dup.status_code == 400

    # 4. Weekly pass overview & claim tier 1
    wp = await client.get("/api/life/pass", headers=h)
    assert wp.status_code == 200 and wp.json()["xp"] >= 120
    wp_claim = await client.post("/api/life/pass/claim/1", headers=h)
    assert wp_claim.status_code == 200
    assert any(t["tier"] == 1 and t["claimed"] for t in wp_claim.json()["pass_info"]["tiers"])
    wp_dup = await client.post("/api/life/pass/claim/1", headers=h)
    assert wp_dup.status_code == 400

    # 5. Home build + decor upgrade ('trophy_shelf')
    hb = await client.post("/api/life/home/build", headers=h, json={"payment_mode": "cash"})
    assert hb.status_code == 200
    hd = await client.post(
        "/api/life/home/decor",
        headers=h,
        json={"decor_key": "trophy_shelf", "payment_mode": "cash"},
    )
    assert hd.status_code == 200
    assert any(d["key"] == "trophy_shelf" and d["owned"] for d in hd.json()["home"]["decor"])

    # 6. Trophy showcase pins owned items & exposes them on public card
    sc_bad = await client.post("/api/player/showcase", headers=h, json={"item_keys": ["robot"]})
    assert sc_bad.status_code == 400
    sc_ok = await client.post("/api/player/showcase", headers=h, json={"item_keys": ["fox", "gold_medal"]})
    assert sc_ok.status_code == 200
    assert sc_ok.json()["showcase_items"] == ["fox", "gold_medal"]
    card = await client.get("/api/social/player/730001", headers=h)
    assert card.status_code == 200
    assert len(card.json()["showcase_items"]) == 2

    # 7. Clan weekly goals + district battle standings
    cc = await client.post(
        "/api/clans/create",
        headers=h,
        json={"name": "Ночные Совы", "description": "Штаб", "is_public": True},
    )
    assert cc.status_code == 200
    clan_id = cc.json()["clan"]["clan_id"]
    async with session_factory() as db:
        await advance_clan_weekly_goal(db, clan_id, "patrols", 5, points=75)
        await db.commit()
    cg = await client.post("/api/clans/goals/patrols/claim", headers=h)
    assert cg.status_code == 200
    assert any(g["key"] == "patrols" and g["claimed_by_me"] for g in cg.json()["clan"]["weekly"]["goals"])
    battle = await client.get("/api/clans/battle")
    assert battle.status_code == 200
    assert battle.json()["standings"][0]["name"] == "Ночные Совы"

    # 8. Realtime SSE broker unit test (user + global delivery)
    brk = RealtimeBroker()
    q1 = brk.subscribe(101)
    q2 = brk.subscribe(202)
    brk.publish_user(101, "duel_update", {"id": 7})
    brk.publish_global("chronicle_update", {"ok": True})
    ev1 = q1.get_nowait()
    ev1b = q1.get_nowait()
    ev2 = q2.get_nowait()
    assert ev1["type"] == "duel_update" and ev1b["type"] == "chronicle_update"
    assert ev2["type"] == "chronicle_update"
    brk.unsubscribe(101, q1)
    brk.unsubscribe(202, q2)


@pytest.mark.asyncio
async def test_encounters_dice_mine_grid_kiosk_clan_finish_and_economy_cap(
    api_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import datetime, timedelta, timezone
    from backend.app.core.config import get_settings
    from backend.app.db.models import MinigameSession, User, UserBusiness, UserHome
    from backend.app.services.city_events_service import apply_city_event_override
    from backend.app.services.clan_service import advance_clan_weekly_goal
    from backend.app.services.user_service import add_inventory_item, ensure_world_initialized

    client, session_factory = api_client
    monkeypatch.setenv("ADMIN_IDS", "888001")
    monkeypatch.setenv("BETA_USER_IDS", "")
    get_settings.cache_clear()
    try:
        h = {"X-Dev-User-Id": "740001"}
        admin_h = {"X-Dev-User-Id": "888001"}
        await client.post("/api/auth/register", headers=h, json={"nickname": "МастерДвижа", "race": "🦝"})
        async with session_factory() as db:
            u = await db.get(User, 740001)
            assert u is not None
            u.balance = 3000
            u.xp = 80
            u.level = 7
            u.current_place = "Посёлок Горный"
            u.story_ending_key = "shadow"
            db.add(UserHome(user_id=740001, district="Посёлок Горный", address=1, level=1, decor_json=["trophy_shelf"]))
            await add_inventory_item(db, 740001, "apple", 1)
            world = await ensure_world_initialized(db)
            apply_city_event_override(world, "bazaar_fair", duration_minutes=60)
            await db.commit()

        # 1. Branching street encounter
        enc = await client.post("/api/content/encounter/start", headers=h)
        assert enc.status_code == 200
        ch_id = enc.json()["encounter"]["choices"][-1]["id"]
        res_enc = await client.post("/api/content/encounter/resolve", headers=h, json={"choice_id": ch_id})
        assert res_enc.status_code == 200 and res_enc.json()["outcome"]
        cd_enc = await client.post("/api/content/encounter/start", headers=h)
        assert cd_enc.status_code == 400

        # 2. Raccoon Dice (deterministic safe roll -> cashout)
        ds = await client.post("/api/content/dice/start", headers=h, json={"stake": 15})
        assert ds.status_code == 200 and ds.json()["state"]["active"] is True
        monkeypatch.setattr("random.randint", lambda a, b: 4)
        dr = await client.post("/api/content/dice/roll", headers=h)
        assert dr.status_code == 200 and dr.json()["state"]["bank"] > 15
        dc = await client.post("/api/content/dice/cashout", headers=h)
        assert dc.status_code == 200 and dc.json()["state"]["payout"] > 15

        # 3. Mine Grid 5x4 excavation (find a guaranteed non-trap tile & cash out)
        ms = await client.post("/api/content/mine-grid/start", headers=h)
        assert ms.status_code == 200
        async with session_factory() as db:
            from sqlalchemy import select

            sess = (
                await db.execute(
                    select(MinigameSession).where(
                        MinigameSession.user_id == 740001, MinigameSession.kind == "mine_grid"
                    )
                )
            ).scalar_one()
            safe_idx = next(i for i, v in enumerate(sess.state_json["board"]) if v != "trap")
        dig = await client.post("/api/content/mine-grid/dig", headers=h, json={"tile_index": safe_idx})
        assert dig.status_code == 200 and dig.json()["state"]["cash_bank"] > 0
        mc = await client.post("/api/content/mine-grid/cashout", headers=h)
        assert mc.status_code == 200 and mc.json()["state"]["ended"] is True

        # 4. Passive District Kiosk business buy -> collect -> upgrade
        bb = await client.post("/api/content/business/buy", headers=h, json={"business_type": "shawarma_cart"})
        assert bb.status_code == 200 and bb.json()["business"]["owned"] is True
        async with session_factory() as db:
            biz = await db.get(UserBusiness, 740001)
            assert biz is not None
            biz.last_collected_at = datetime.now(timezone.utc) - timedelta(hours=3)
            await db.commit()
        col = await client.post("/api/content/business/collect", headers=h)
        assert col.status_code == 200 and col.json()["business"]["total_earned"] >= 36
        up = await client.post("/api/content/business/buy", headers=h, json={})
        assert up.status_code == 200 and up.json()["business"]["level"] == 2

        # 5. Stacked economy sell multiplier cap (1.45x max!)
        async with session_factory() as db:
            u2 = await db.get(User, 740001)
            assert u2 is not None
            u2.current_place = "Рынок"
            await add_inventory_item(db, 740001, "wolf", 1)
            before_bal = u2.balance
            await db.commit()
        from backend.app.game_data import ITEMS

        sell = await client.post("/api/economy/sell-state", headers=h, json={"item_key": "wolf", "quantity": 1})
        assert sell.status_code == 200
        gained = sell.json()["player"]["balance"] - before_bal
        unit = int(ITEMS["wolf"].cost // 1.5)
        assert gained == int(round(unit * 1.25))

        # 6. Admin finish weekly Clan District Battle & archive
        cc = await client.post("/api/clans/create", headers=h, json={"name": "Гроза Района", "is_public": True})
        assert cc.status_code == 200
        cid = cc.json()["clan"]["clan_id"]
        async with session_factory() as db:
            await advance_clan_weekly_goal(db, cid, "patrols", 2, points=55)
            await db.commit()
        fin = await client.post("/api/admin/world/action", headers=admin_h, json={"action": "finish_clan_battle"})
        assert fin.status_code == 200
        assert fin.json()["battle"]["winners"]
        battle = await client.get("/api/clans/battle")
        assert battle.status_code == 200
        assert len(battle.json()["history"]) >= 1
        assert battle.json()["history"][0]["winners"][0]["name"] == "Гроза Района"
    finally:
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_plus_expansion_chat_friends_trade_pet_garage_conveyor_fish_and_arc2(
    api_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    from backend.app.db.models import User, UserStoryState
    from backend.app.game_data.encounters import STREET_ENCOUNTERS
    from backend.app.services.expansion_service import record_fish_catch
    from backend.app.services.user_service import add_inventory_item

    client, session_factory = api_client
    h1 = {"X-Dev-User-Id": "750001"}
    h2 = {"X-Dev-User-Id": "750002"}
    await client.post("/api/auth/register", headers=h1, json={"nickname": "Капитан", "race": "🐱"})
    await client.post("/api/auth/register", headers=h2, json={"nickname": "Боцман", "race": "🐶"})
    assert len(STREET_ENCOUNTERS) >= 18

    async with session_factory() as db:
        u1 = await db.get(User, 750001)
        u2 = await db.get(User, 750002)
        assert u1 is not None and u2 is not None
        u1.balance = 2000
        u2.balance = 500
        u1.story_ending_key = "people"
        u1.current_place = "Морской"
        db.add(UserStoryState(user_id=750001, current_step_key="epilogue", tokens_found=5, ending_key="people"))
        await add_inventory_item(db, 750001, "apple", 3)
        for sp in ("seashell", "blue_fish"):
            await record_fish_catch(db, 750001, sp)
        await db.commit()

    # 1. Live chat global & local
    m1 = await client.post("/api/plus/chat", headers=h1, json={"channel": "global", "text": "Привет всем!"})
    assert m1.status_code == 200
    cl = await client.get("/api/plus/chat?channel=global", headers=h2)
    assert cl.status_code == 200 and cl.json()[0]["text"] == "Привет всем!"

    # 2. Friends & Direct 1-on-1 Trade (apple for $40)
    af = await client.post("/api/plus/friends", headers=h1, json={"target_id": 750002})
    assert af.status_code == 200 and len(af.json()["friends"]) == 1
    tr = await client.post(
        "/api/plus/trades",
        headers=h1,
        json={"target_id": 750002, "offer_item_key": "apple", "offer_item_qty": 1, "request_cash": 40},
    )
    assert tr.status_code == 200
    tid = tr.json()["trades"][0]["id"]
    acc = await client.post(f"/api/plus/trades/{tid}/respond", headers=h2, json={"accept": True})
    assert acc.status_code == 200
    assert acc.json()["player"]["balance"] == 460

    # 3. Companion Pet adopt & feed
    ad = await client.post("/api/plus/pet/adopt", headers=h1, json={"pet_key": "corgi", "custom_name": "Барсик"})
    assert ad.status_code == 200 and ad.json()["pet"]["owned"] is True
    fd = await client.post("/api/plus/pet/feed", headers=h1, json={"item_key": "apple"})
    assert fd.status_code == 200 and fd.json()["pet"]["hunger"] >= 95

    # 4. Garage upgrade & taxi gig
    gr = await client.get("/api/plus/garage", headers=h1)
    assert gr.status_code == 200
    up = await client.post("/api/plus/garage/action", headers=h1, json={"action": "upgrade"})
    assert up.status_code == 200 and up.json()["garage"]["level"] == 2
    ride = await client.post("/api/plus/garage/ride", headers=h1)
    assert ride.status_code == 200 and ride.json()["garage"]["rides_done"] == 1

    # 5. Factory Conveyor mini-game
    cs = await client.post("/api/plus/conveyor/start", headers=h1)
    assert cs.status_code == 200
    seq = cs.json()["sequence"]
    cf = await client.post("/api/plus/conveyor/finish", headers=h1, json={"answers": seq})
    assert cf.status_code == 200 and cf.json()["result"]["correct"] == 6

    # 6. Fish Encyclopedia & milestone claim
    fj = await client.get("/api/plus/fish-journal", headers=h1)
    assert fj.status_code == 200 and fj.json()["unique_count"] == 2
    fc = await client.post("/api/plus/fish-journal/claim/2", headers=h1)
    assert fc.status_code == 200

    # 7. Titles, frames & mood status
    tt = await client.post("/api/plus/titles", headers=h1, json={"title_key": "story_hero", "frame_key": "gold", "mood_status": "В порту"})
    assert tt.status_code == 200 and tt.json()["player"]["title_key"] == "story_hero"

    # 8. Story Arc 2 («Тайна Старого Порта», 5 chapters!)
    async def _mv(place: str) -> None:
        async with session_factory() as db:
            u = await db.get(User, 750001)
            assert u is not None
            u.current_place = place
            await db.commit()

    for place, step, ch in (
        ("Морской", "port_1_whisper", "trace_wake"),
        ("Деревня Остинт", "port_2_ledger", "pay_map"),
        ("Борисовский завод", "port_3_boiler", "help_weld"),
        ("Стадион", "port_4_arena_debt", "spar_show"),
        ("Первоапрельская", "port_5_beacon", "open_port"),
    ):
        await _mv(place)
        resp = await client.post("/api/plus/arc2/advance", headers=h1, json={"step_key": step, "choice_id": ch})
        assert resp.status_code == 200
    assert resp.json()["arc2"]["is_finished"] is True
    assert resp.json()["player"]["title_key"] == "port_captain"


@pytest.mark.asyncio
async def test_club_1945_streak_onboarding_orders_leaderboard_and_radio(
    api_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    from datetime import datetime, timedelta, timezone
    from backend.app.db.models import ClanBattleHistory, User, UserBusiness, UserPet
    from backend.app.services.club_service import _todays_orders
    from backend.app.services.expansion_service import record_fish_catch
    from backend.app.services.user_service import add_inventory_item

    client, session_factory = api_client
    h = {"X-Dev-User-Id": "760001"}
    await client.post("/api/auth/register", headers=h, json={"nickname": "Билетный", "race": "🐱"})

    today_orders = _todays_orders(datetime.now(timezone.utc).strftime("%Y-%m-%d"))
    first_order = today_orders[0]

    async with session_factory() as db:
        u = await db.get(User, 760001)
        assert u is not None
        u.balance = 3000
        u.xp = 15
        u.current_place = "Автопарк им. Кота"
        u.metro_line = 1
        u.title_key = "port_captain"
        u.tower_best_floor = 7
        u.duel_wins = 4
        db.add(UserPet(user_id=760001, pet_key="kitten", name="Мурзик"))
        db.add(
            UserBusiness(
                user_id=760001,
                business_type="shawarma_cart",
                place="Автопарк им. Кота",
                level=1,
                last_collected_at=datetime.now(timezone.utc) - timedelta(hours=30),
            )
        )
        db.add(
            ClanBattleHistory(
                week_key="2026-W51",
                winners_json=[{"place": 1, "clan_id": 1, "name": "Северные Волки", "points": 99}],
            )
        )
        await add_inventory_item(db, 760001, first_order["item_key"], first_order["qty"])
        await record_fish_catch(db, 760001, "blue_fish")
        await db.commit()

    # 1. Buy «Золотой билет 19:45»
    buy = await client.post("/api/club/pass-1945/buy", headers=h)
    assert buy.status_code == 200
    assert buy.json()["club"]["active"] is True
    assert buy.json()["player"]["pass_1945_active"] is True
    assert buy.json()["player"]["balance"] == 2400

    # 2. Free metro ride without metro tokens + 20% faster duration
    tr = await client.post("/api/travel/start", headers=h, json={"mode": "metro", "destination": "Вокзальная"})
    assert tr.status_code == 200
    assert tr.json()["player"]["travel_destination"] == "Вокзальная"
    assert tr.json()["player"]["balance"] == 2400

    # 3. Kiosk 24h cap (vs 12h default)
    biz = await client.get("/api/content/business", headers=h)
    assert biz.status_code == 200
    assert biz.json()["hours_ready"] >= 23.9

    # 4. Live chat includes is_club=True badge flag
    cm = await client.post("/api/plus/chat", headers=h, json={"channel": "global", "text": "Клуб 19:45 на связи"})
    assert cm.status_code == 200 and cm.json()["is_club"] is True
    ch = await client.get("/api/plus/chat?channel=global", headers=h)
    assert ch.status_code == 200 and ch.json()[0]["is_club"] is True

    # 5. 7-Day login streak with +10% club bonus ($12 -> $13)
    st = await client.post("/api/club/streak/claim", headers=h)
    assert st.status_code == 200
    assert st.json()["streak"]["streak"] == 1
    assert st.json()["streak"]["claimed_today"] is True
    assert st.json()["player"]["balance"] == 2413

    # 6. NPC Order Board claim (+10% club bonus)
    ord_list = await client.get("/api/club/orders", headers=h)
    assert ord_list.status_code == 200 and len(ord_list.json()) == 3
    oc = await client.post(f"/api/club/orders/{first_order['key']}/claim", headers=h)
    assert oc.status_code == 200
    expected_bonus = int(round(first_order["money"] * 1.10))
    assert oc.json()["player"]["balance"] == 2413 + expected_bonus

    # 7. Onboarding newbie guide (seed walk & encounter log entries -> claimable +10% cash)
    async with session_factory() as db:
        from backend.app.db.models import LifeEvent

        db.add(LifeEvent(user_id=760001, category="life", text="Прогулка: вы нашли монетку"))
        db.add(LifeEvent(user_id=760001, category="life", text="Старик на саксофоне сыграл джаз"))
        await db.commit()
    ob = await client.get("/api/club/onboarding", headers=h)
    assert ob.status_code == 200 and ob.json()["all_done"] is True
    obc = await client.post("/api/club/onboarding/claim", headers=h)
    assert obc.status_code == 200
    assert obc.json()["guide"]["claimed"] is True
    assert obc.json()["player"]["balance"] == 2413 + expected_bonus + 50

    # 8. Multi-category Leaderboard ("ЗверьФорбс") with club badge
    for cat in ("balance", "tower", "duels", "fish", "taxi"):
        lb = await client.get(f"/api/club/leaderboard?category={cat}", headers=h)
        assert lb.status_code == 200
        if cat != "taxi":
            assert lb.json()[0]["is_club"] is True

    # 9. Upgraded 71.0 FM Radio mentions Arc 2 title, pet name, club ticket, and winning clan
    rad = await client.get("/api/world/radio", headers=h)
    assert rad.status_code == 200
    script = rad.json()["script"]
    assert "Капитану Причала" in script
    assert "Мурзик" in script
    assert "Золотого билета 19:45" in script
    assert "Северные Волки" in script


@pytest.mark.asyncio
async def test_fun_rumors_poll_terminal_caches_and_24_encounters(
    api_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    from datetime import datetime, timezone
    from sqlalchemy import select
    from backend.app.db.models import MinigameSession, User
    from backend.app.game_data.encounters import STREET_ENCOUNTERS
    from backend.app.services.fun_service import _todays_caches

    client, session_factory = api_client
    h1 = {"X-Dev-User-Id": "770001"}
    h2 = {"X-Dev-User-Id": "770002"}
    await client.post("/api/auth/register", headers=h1, json={"nickname": "Шепотун", "race": "🦝"})
    await client.post("/api/auth/register", headers=h2, json={"nickname": "Слушатель", "race": "🦉"})
    assert len(STREET_ENCOUNTERS) == 24

    # 1. 'ЖивоПост' anonymous rumor + like + daily poll vote
    rp = await client.post("/api/fun/rumors", headers=h1, json={"text": "В 19:45 пахло шавермой!", "is_anonymous": True})
    assert rp.status_code == 200
    post_id = rp.json()["feed"]["posts"][0]["id"]
    assert rp.json()["feed"]["posts"][0]["author_name"] == "Аноним с угла"
    assert rp.json()["feed"]["posts"][0]["user_id"] is None

    lk = await client.post(f"/api/fun/rumors/{post_id}/like", headers=h2)
    assert lk.status_code == 200 and lk.json()["posts"][0]["likes_count"] == 1

    pv = await client.post("/api/fun/poll/vote", headers=h1, json={"option_idx": 0})
    assert pv.status_code == 200
    assert pv.json()["feed"]["poll"]["my_vote"] == 0
    assert pv.json()["feed"]["poll"]["total_votes"] == 1
    assert pv.json()["player"]["balance"] == 33  # 25 + 8 poll reward

    # 2. 'Терминал 19:45' codebreaker: first try today is FREE, wrong guess returns marks, exact guess pays!
    ts = await client.post("/api/fun/terminal/start", headers=h1)
    assert ts.status_code == 200 and ts.json()["state"]["active"] is True
    assert ts.json()["player"]["balance"] == 33
    async with session_factory() as db:
        sess = (
            await db.execute(
                select(MinigameSession).where(
                    MinigameSession.user_id == 770001, MinigameSession.kind == "terminal"
                )
            )
        ).scalar_one()
        secret = sess.state_json["secret"]
    wrong_guess = secret[1:] + secret[0]
    gw = await client.post("/api/fun/terminal/guess", headers=h1, json={"code": wrong_guess})
    assert gw.status_code == 200 and gw.json()["state"]["history"][0]["marks"] == ["near", "near", "near", "near"]
    gc = await client.post("/api/fun/terminal/guess", headers=h1, json={"code": secret})
    assert gc.status_code == 200 and gc.json()["state"]["won"] is True
    assert gc.json()["player"]["balance"] >= 58  # 33 + 25 (2nd attempt)

    # 3. Daily Hidden Caches scavenger hunt (clue never leaks station until claimed)
    day_key = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    target_cache = _todays_caches(day_key)[0]
    cl0 = await client.get("/api/fun/caches", headers=h1)
    assert cl0.status_code == 200 and len(cl0.json()) == 3
    assert cl0.json()[0]["place_revealed"] is None

    async with session_factory() as db:
        u = await db.get(User, 770001)
        assert u is not None
        u.current_place = target_cache["place"]
        await db.commit()

    cl_here = await client.get("/api/fun/caches", headers=h1)
    assert cl_here.status_code == 200 and cl_here.json()[0]["at_cache"] is True
    cc = await client.post("/api/fun/caches/0/claim", headers=h1)
    assert cc.status_code == 200
    assert cc.json()["caches"][0]["found"] is True
    assert cc.json()["caches"][0]["place_revealed"] == target_cache["place"]

    # 4. Activities status exposes 'encounter' cooldown key
    act = await client.get("/api/activities/status", headers=h1)
    assert act.status_code == 200 and "encounter" in act.json()["cooldowns"]


@pytest.mark.asyncio
async def test_mega_pack_raid_bm_blackjack_memory_career_garden_lottery_arc3(
    api_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    from datetime import datetime, timedelta, timezone
    from backend.app.db.models import User, UserGarden, UserStoryState
    from backend.app.services.user_service import add_inventory_item

    client, session_factory = api_client
    h = {"X-Dev-User-Id": "780001"}
    await client.post("/api/auth/register", headers=h, json={"nickname": "Рейдер", "race": "🐱"})
    async with session_factory() as db:
        u = await db.get(User, 780001)
        assert u is not None
        u.balance = 1500
        u.story_ending_key = "people"
        db.add(UserStoryState(user_id=780001, current_step_key="epilogue", tokens_found=5, ending_key="people"))
        await db.commit()

    # 1. Co-op Raid Boss
    rb = await client.get("/api/mega/raid", headers=h)
    assert rb.status_code == 200 and rb.json()["hp"] > 0
    atk = await client.post("/api/mega/raid/attack", headers=h, json={"move": "heavy"})
    assert atk.status_code == 200 and atk.json()["raid"]["my_damage"] > 0

    # 2. Rotating Black Market buy + hot demand sell
    bm = await client.get("/api/mega/black-market", headers=h)
    assert bm.status_code == 200 and len(bm.json()["deals"]) == 3
    bb = await client.post("/api/mega/black-market/buy/0", headers=h)
    assert bb.status_code == 200 and bb.json()["market"]["deals"][0]["bought"] is True
    hot_key = bm.json()["hot_demand"]["item_key"]
    async with session_factory() as db:
        await add_inventory_item(db, 780001, hot_key, 2)
        await db.commit()
    bs = await client.post("/api/mega/black-market/sell-hot", headers=h, json={"qty": 1})
    assert bs.status_code == 200

    # 3. Blackjack 21
    bjs = await client.post("/api/mega/blackjack/start", headers=h, json={"stake": 15})
    assert bjs.status_code == 200
    if bjs.json()["state"]["active"]:
        bja = await client.post("/api/mega/blackjack/action", headers=h, json={"action": "stand"})
        assert bja.status_code == 200 and bja.json()["state"]["active"] is False

    # 4. Archive Memory (free today)
    ms = await client.post("/api/mega/memory/start", headers=h)
    assert ms.status_code == 200 and len(ms.json()["state"]["tiles"]) == 12
    mf = await client.post("/api/mega/memory/flip", headers=h, json={"idx": 0})
    assert mf.status_code == 200 and mf.json()["state"]["flips"] == 1

    # 5. Careers & Professions
    cs = await client.post("/api/mega/career/select", headers=h, json={"career_key": "guard"})
    assert cs.status_code == 200 and cs.json()["career"]["level"] == 1
    sh = await client.post("/api/mega/career/shift", headers=h)
    assert sh.status_code == 200 and sh.json()["career"]["shifts_done"] == 1

    # 6. Home Garden & Buff Meal
    gp = await client.post("/api/mega/garden/plant", headers=h, json={"bed_idx": 0, "crop_key": "mint"})
    assert gp.status_code == 200 and gp.json()["garden"]["beds"][0]["empty"] is False
    async with session_factory() as db:
        g = await db.get(UserGarden, 780001)
        assert g is not None
        g.beds_json = [{"crop_key": "mint", "ready_at": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()}, {}, {}]
        await db.commit()
    gh = await client.post("/api/mega/garden/harvest", headers=h, json={"idx": 0})
    assert gh.status_code == 200 and gh.json()["garden"]["crops"]["mint"] >= 1
    gb = await client.post("/api/mega/garden/brew", headers=h, json={"meal_key": "xp_10"})
    assert gb.status_code == 200 and gb.json()["player"]["active_buff_key"] == "xp_10"

    # 7. City Lottery 19:45
    lb = await client.post("/api/mega/lottery/buy", headers=h)
    assert lb.status_code == 200 and lb.json()["lottery"]["my_tickets"] == 1

    # 8. Story Arc 3 ('Последний Рейс 71.0 FM', 5 chapters -> title 'radio_keeper')
    for place, step, ch in (
        ("Площадь Максима", "fm_1_tomorrow_news", "record_clip"),
        ("Университет", "fm_2_square_echo", "borrow_ledger"),
        ("Вокзальная", "fm_3_dispatcher_tape", "laugh_together"),
        ("Первоапрельская", "fm_4_antenna_vault", "keep_easter"),
        ("Первоапрельская", "fm_5_final_broadcast", "warm_outro"),
    ):
        async with session_factory() as db:
            u2 = await db.get(User, 780001)
            assert u2 is not None
            u2.current_place = place
            await db.commit()
        r3 = await client.post("/api/mega/arc3/advance", headers=h, json={"step_key": step, "choice_id": ch})
        assert r3.status_code == 200
    assert r3.json()["arc3"]["is_finished"] is True
    assert r3.json()["player"]["title_key"] == "radio_keeper"


@pytest.mark.asyncio
async def test_lottery_draw_radio_bounties_gear_and_express_race(
    api_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    from backend.app.core.config import get_settings
    from backend.app.db.models import User
    from backend.app.services.user_service import add_inventory_item

    client, session_factory = api_client
    h1 = {"X-Dev-User-Id": "790001"}
    h2 = {"X-Dev-User-Id": "790002"}
    admin_h = {"X-Dev-User-Id": "999999"}
    await client.post("/api/auth/register", headers=h1, json={"nickname": "Заказчик", "race": "🐱"})
    await client.post("/api/auth/register", headers=h2, json={"nickname": "Исполнитель", "race": "🐶"})

    async with session_factory() as db:
        u1 = await db.get(User, 790001)
        u2 = await db.get(User, 790002)
        assert u1 is not None and u2 is not None
        u1.balance = 1000
        u2.balance = 500
        await add_inventory_item(db, 790002, "iron", 3)
        await add_inventory_item(db, 790002, "pickaxe", 1)
        await add_inventory_item(db, 790002, "gold_medal", 1)
        await db.commit()

    # 1. Lottery 19:45 buy + admin draw + last_winner exposed
    lb = await client.post("/api/mega/lottery/buy", headers=h1)
    assert lb.status_code == 200
    import os

    old_admins = os.environ.get("ADMIN_IDS")
    os.environ["ADMIN_IDS"] = "999999"
    get_settings.cache_clear()
    try:
        dr = await client.post("/api/admin/world/action", headers=admin_h, json={"action": "draw_lottery"})
        assert dr.status_code == 200 and dr.json()["lottery"]["winner_name"] == "Заказчик"
    finally:
        if old_admins is None:
            os.environ.pop("ADMIN_IDS", None)
        else:
            os.environ["ADMIN_IDS"] = old_admins
        get_settings.cache_clear()

    lot = await client.get("/api/mega/lottery", headers=h1)
    assert lot.status_code == 200 and lot.json()["last_winner"]["winner_name"] == "Заказчик"

    # 2. P2P Bounty Board escrow -> fulfill -> Express Race points!
    cb = await client.post("/api/mega/bounties", headers=h1, json={"item_key": "iron", "qty": 2, "reward_cash": 180})
    assert cb.status_code == 200 and len(cb.json()["bounties"]["open"]) == 1
    bid = cb.json()["bounties"]["open"][0]["id"]
    fb = await client.post(f"/api/mega/bounties/{bid}/fulfill", headers=h2)
    assert fb.status_code == 200 and fb.json()["player"]["balance"] == 671

    # 3. 3-Slot Gear equip (Tool + Charm)
    gt = await client.post("/api/mega/gear/equip", headers=h2, json={"slot": "tool", "item_key": "pickaxe"})
    gc = await client.post("/api/mega/gear/equip", headers=h2, json={"slot": "charm", "item_key": "gold_medal"})
    assert gt.status_code == 200 and gt.json()["gear"]["tool"] == "pickaxe"
    assert gc.status_code == 200 and gc.json()["gear"]["charm"] == "gold_medal"

    # 4. Express Race leaderboard captures bounty points
    er = await client.get("/api/mega/express-race", headers=h2)
    assert er.status_code == 200 and er.json()["my_points"] >= 18

    # 5. Raid Boss + Black Market + Lottery winner live inside 71.0 FM radio broadcast!
    await client.get("/api/mega/raid", headers=h1)
    rad = await client.get("/api/world/radio", headers=h1)
    assert rad.status_code == 200
    script = rad.json()["script"]
    assert "Лотереи 19:45" in script
    assert "Чёрном рынке +30%" in script
    assert "рейд-босс" in script or "бродит" in script


@pytest.mark.asyncio
async def test_bootstrap_etag_and_gzip_headers(
    api_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    """Ensure /api/world/meta supports ETag 304 + GZip and /api/bootstrap replaces 21 calls."""
    client, _ = api_client
    h = {"X-Dev-User-Id": "799001"}

    # Unregistered bootstrap returns meta_version immediately
    b0 = await client.get("/api/bootstrap", headers=h)
    assert b0.status_code == 200
    assert b0.json()["registered"] is False
    meta_ver = b0.json()["meta_version"]
    assert isinstance(meta_ver, str) and len(meta_ver) >= 8

    # /api/world/meta returns ETag, Cache-Control, and gzip when requested
    m1 = await client.get("/api/world/meta", headers={"Accept-Encoding": "gzip"})
    assert m1.status_code == 200
    assert m1.headers.get("etag") == f'"{meta_ver}"'
    assert "max-age=" in (m1.headers.get("cache-control") or "")
    assert m1.headers.get("content-encoding") == "gzip"

    # Revalidation with matching ETag returns 304 Not Modified
    m2 = await client.get("/api/world/meta", headers={"If-None-Match": f'"{meta_ver}"'})
    assert m2.status_code == 304

    # Registered bootstrap returns full main-screen payload in one round-trip
    reg = await client.post("/api/auth/register", headers=h, json={"nickname": "Спидран", "race": "🐱"})
    assert reg.status_code == 200
    b1 = await client.get("/api/bootstrap", headers={**h, "Accept-Encoding": "gzip"})
    assert b1.status_code == 200
    body = b1.json()
    assert body["registered"] is True
    assert body["player"]["nickname"] == "Спидран"
    for key in (
        "world_state",
        "inventory",
        "travel_options",
        "nearby_players",
        "shops",
        "activities_status",
        "life_feed",
        "local_clans",
        "duels",
        "story",
        "weekly_pass",
        "onboarding",
        "streak",
        "pending_trades_count",
        "raid_boss",
    ):
        assert key in body, f"missing {key} in /api/bootstrap"
