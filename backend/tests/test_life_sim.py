from collections.abc import AsyncGenerator
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend.app.db import Base, get_db
from backend.app.db.models import Clan, User
from backend.app.game_data import ITEMS
from backend.app.main import create_app
from backend.app.services.life_service import HOME_RECIPES
from backend.app.services.user_service import add_inventory_item, ensure_world_initialized, get_inventory_map


def test_home_recipes_catalog_valid() -> None:
    for r in HOME_RECIPES.values():
        assert r["output"] in ITEMS
        for ing in r["ingredients"]:
            assert ing in ITEMS


@pytest.fixture
async def life_client() -> AsyncGenerator[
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
async def test_home_cooking_street_explore_and_daily_quests(
    life_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, session_factory = life_client
    h = {"X-Dev-User-Id": "500101"}

    await client.post("/api/auth/register", headers=h, json={"nickname": "Домосед", "race": "🐱"})
    async with session_factory() as db:
        u = await db.get(User, 500101)
        assert u is not None
        u.balance = 500
        u.health = 50
        await add_inventory_item(db, 500101, "brick", 2)
        await add_inventory_item(db, 500101, "window", 1)
        await add_inventory_item(db, 500101, "door", 1)
        await add_inventory_item(db, 500101, "shrimp", 1)
        await db.commit()

    # Build level 1 home using building materials
    b1 = await client.post("/api/life/home/build", headers=h, json={"payment_mode": "materials"})
    assert b1.status_code == 200
    assert b1.json()["home"]["level"] == 1
    assert b1.json()["home"]["address"] == 1

    # Rest on bed
    rest = await client.post("/api/life/home/rest", headers=h)
    assert rest.status_code == 200
    assert rest.json()["player"]["health"] == 85

    # Fry shrimp -> fried_shrimp!
    cook = await client.post("/api/life/home/cook", headers=h, json={"recipe_key": "fried_shrimp"})
    assert cook.status_code == 200
    async with session_factory() as db:
        inv = await get_inventory_map(db, 500101)
    assert inv.get("shrimp", 0) == 0
    assert inv.get("fried_shrimp", 0) == 1

    # Daily quest "citizen_pulse" completed via cooking -> claim reward
    claim = await client.post("/api/life/quests/citizen_pulse/claim", headers=h)
    assert claim.status_code == 200
    assert claim.json()["player"]["balance"] > 500

    # Street explore works at any place + enforces 45s cooldown
    exp1 = await client.post("/api/life/explore", headers=h)
    assert exp1.status_code == 200
    exp2 = await client.post("/api/life/explore", headers=h)
    assert exp2.status_code == 400


@pytest.mark.asyncio
async def test_arena_fishing_qte_and_radio(
    life_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, session_factory = life_client
    h = {"X-Dev-User-Id": "500102"}

    await client.post("/api/auth/register", headers=h, json={"nickname": "Боец", "race": "🐸"})
    async with session_factory() as db:
        u = await db.get(User, 500102)
        assert u is not None
        u.current_place = "Стадион"
        await add_inventory_item(db, 500102, "fishing_rod", 2)
        await db.commit()

    monkeypatch.setattr("random.random", lambda: 0.01)
    fight = await client.post(
        "/api/life/arena/fight",
        headers=h,
        json={"opponent_key": "street_cat", "stance": "guard"},
    )
    assert fight.status_code == 200
    assert fight.json()["result"]["won"] is True

    # QTE Fishing
    async with session_factory() as db:
        u = await db.get(User, 500102)
        assert u is not None
        u.current_place = "Морской"
        await db.commit()

    monkeypatch.setattr("random.randint", lambda a, b: 0 if a > 100 else b)
    cast = await client.post("/api/activities/fish/cast", headers=h)
    assert cast.status_code == 200
    tok = cast.json()["cast_token"]
    pull = await client.post(
        "/api/activities/fish/pull",
        headers=h,
        json={"cast_token": tok, "timed_out": False},
    )
    assert pull.status_code == 200
    assert pull.json()["caught"] is True

    # Radio endpoints (metadata + neural MP3 stream with mocked TTS & 503 guard)
    rad = await client.get("/api/world/radio", headers=h)
    assert rad.status_code == 200
    assert "71.0" in rad.json()["frequency"]
    assert "долларов" in rad.json()["tts_script"]
    assert "—" not in rad.json()["tts_script"]
    assert len(rad.json()["voices"]) == 2

    async def _fake_mp3(text: str, voice_key: str = "dmitry") -> bytes:
        assert voice_key in ("dmitry", "svetlana")
        assert len(text) > 10
        return b"ID3FAKE_MP3"

    monkeypatch.setattr("backend.app.api.routes.world.synthesize_radio_mp3", _fake_mp3)
    aud = await client.get("/api/world/radio/audio?voice=svetlana", headers=h)
    assert aud.status_code == 200
    assert aud.headers["content-type"].startswith("audio/mpeg")
    assert aud.content == b"ID3FAKE_MP3"

    async def _fail_mp3(text: str, voice_key: str = "dmitry") -> bytes:
        raise RuntimeError("offline")

    monkeypatch.setattr("backend.app.api.routes.world.synthesize_radio_mp3", _fail_mp3)
    aud_fail = await client.get("/api/world/radio/audio?voice=dmitry", headers=h)
    assert aud_fail.status_code == 503

    # Verify hybrid TTS falls back cleanly to local Piper neural synth if Edge drops
    from backend.app.services import radio_service

    async def _boom_edge(*args, **kwargs):
        raise RuntimeError("edge 1006")

    monkeypatch.setattr(radio_service, "_synthesize_edge_once", _boom_edge)
    monkeypatch.setattr(
        radio_service,
        "_synthesize_piper_mp3_sync",
        lambda txt, vk: f"PIPER_{vk}:{len(txt)}".encode("utf-8"),
    )
    fallback_audio = await radio_service.synthesize_radio_mp3(
        "Тест — «Живополис»", voice_key="dmitry"
    )
    assert fallback_audio.startswith(b"PIPER_dmitry:")


@pytest.mark.asyncio
async def test_social_heal_resurrect_transfer_gift_attack_and_clans(
    life_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, session_factory = life_client
    h_doc = {"X-Dev-User-Id": "500201"}
    h_pat = {"X-Dev-User-Id": "500202"}

    await client.post("/api/auth/register", headers=h_doc, json={"nickname": "Доктор", "race": "🦉"})
    await client.post(
        "/api/auth/register",
        headers=h_pat,
        json={"nickname": "Пациент", "race": "🐱", "inviter_id": 500201},
    )

    # Referral gave inviter 1 lootbox and invitee $100
    async with session_factory() as db:
        doc = await db.get(User, 500201)
        pat = await db.get(User, 500202)
        assert doc and pat
        assert pat.balance == 100
        doc.balance = 5000
        doc.xp = 45
        doc.level = 6
        pat.health = 0
        await add_inventory_item(db, 500201, "pill", 1)
        await add_inventory_item(db, 500201, "apple", 2)
        await add_inventory_item(db, 500201, "gun", 1)
        await add_inventory_item(db, 500202, "vest", 1)
        await db.commit()

    # Resurrect dead patient!
    heal = await client.post("/api/social/heal", headers=h_doc, json={"target_id": 500202})
    assert heal.status_code == 200
    assert any("воскресили" in e for e in heal.json()["events"])

    # Transfer money & gift item
    tr = await client.post("/api/social/transfer", headers=h_doc, json={"target_id": 500202, "amount": 200})
    assert tr.status_code == 200
    gift = await client.post(
        "/api/social/gift",
        headers=h_doc,
        json={"target_id": 500202, "item_key": "apple", "quantity": 1},
    )
    assert gift.status_code == 200

    # Gun attack against patient wearing vest (avoid jail via random=0.9)
    monkeypatch.setattr("random.random", lambda: 0.9 if True else 0.1)
    # Use small deterministic sequence so hit passes (<=0.5) and jail avoids (>=0.66)
    seq = iter([0.2, 0.9])
    monkeypatch.setattr("random.random", lambda: next(seq))
    atk = await client.post(
        "/api/social/attack",
        headers=h_doc,
        json={"target_id": 500202, "weapon_key": "gun"},
    )
    assert atk.status_code == 200
    assert any("бронежилет" in e for e in atk.json()["events"])

    # Clans workflow
    c_create = await client.post(
        "/api/clans/create",
        headers=h_doc,
        json={"name": "Лига Фонарей", "description": "Уют", "is_public": True},
    )
    assert c_create.status_code == 200
    clan_id = c_create.json()["clan"]["clan_id"]

    c_join = await client.post(f"/api/clans/{clan_id}/join", headers=h_pat)
    assert c_join.status_code == 200

    c_don = await client.post("/api/clans/donate", headers=h_doc, json={"amount": 2000})
    assert c_don.status_code == 200

    c_bld = await client.post("/api/clans/buildings/canteen", headers=h_doc)
    assert c_bld.status_code == 200

    c_buy = await client.post("/api/clans/store/buy", headers=h_pat, json={"item_key": "juice"})
    assert c_buy.status_code == 200

    # Referrals info check
    ref = await client.get("/api/social/referrals", headers=h_doc)
    assert ref.status_code == 200
    assert ref.json()["invited_count"] == 1

    # Clan patrol & cooldown
    patrol = await client.post("/api/clans/patrol", headers=h_doc)
    assert patrol.status_code == 200
    assert any("Клановый патруль" in e for e in patrol.json()["events"])
    patrol2 = await client.post("/api/clans/patrol", headers=h_doc)
    assert patrol2.status_code == 400

    # Notification toggle & Telegram Stars donation link
    prof = await client.patch(
        "/api/player/profile", headers=h_doc, json={"notifications_enabled": False}
    )
    assert prof.status_code == 200
    assert prof.json()["notifications_enabled"] is False

    don_off = await client.post(
        "/api/player/donate-link", headers=h_doc, json={"tier": "tea"}
    )
    assert don_off.status_code == 503

    from backend.app.services import notify_service

    class _FakeBot:
        async def create_invoice_link(self, **kwargs):
            assert kwargs["currency"] == "XTR"
            assert kwargs["amount"] if "amount" in kwargs else kwargs["prices"][0].amount == 25
            return "https://t.me/$fake_stars_invoice"

    monkeypatch.setattr(notify_service, "_ACTIVE_BOT", _FakeBot())
    don_on = await client.post(
        "/api/player/donate-link", headers=h_doc, json={"tier": "tea"}
    )
    assert don_on.status_code == 200
    assert don_on.json()["invoice_url"].startswith("https://t.me/")
    assert don_on.json()["currency"] == "XTR"


@pytest.mark.asyncio
async def test_db_beta_allowlist_service(
    life_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    from backend.app.core.config import Settings
    from backend.app.services.beta_service import (
        add_beta_user,
        is_user_allowed_db,
        list_beta_entries,
        remove_beta_user,
    )

    _, session_factory = life_client
    cfg = Settings(ADMIN_IDS="90001", BETA_USER_IDS="")
    async with session_factory() as db:
        # Both empty -> open
        assert await is_user_allowed_db(db, cfg, 11111) is True
        assert await add_beta_user(db, 22222, added_by=90001, note="friend") is True
        assert await is_user_allowed_db(db, cfg, 22222) is True
        assert await is_user_allowed_db(db, cfg, 90001) is True
        assert await is_user_allowed_db(db, cfg, 11111) is False
        entries = await list_beta_entries(db, cfg)
        assert len(entries["db_entries"]) == 1  # type: ignore[arg-type]
        assert await remove_beta_user(db, 22222) is True
        assert await is_user_allowed_db(db, cfg, 11111) is True
