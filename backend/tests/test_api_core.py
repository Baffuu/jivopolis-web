import hashlib
import hmac
import json
import time
from collections.abc import AsyncGenerator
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
    assert reg.json()["balance"] == 50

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
    # Mask achievement unlocked (+25$ and +5 XP)
    assert mask_res.json()["balance"] == 75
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
