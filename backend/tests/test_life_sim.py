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


@pytest.mark.asyncio
async def test_legacy_clan_full_lifecycle(
    life_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, session_factory = life_client
    h_lead = {"X-Dev-User-Id": "600101"}
    h_mate = {"X-Dev-User-Id": "600102"}

    # Level-0 player can create a PRIVATE clan
    r1 = await client.post("/api/auth/register", headers=h_lead, json={"nickname": "Атаман", "race": "🐱"})
    assert r1.status_code == 200
    r2 = await client.post("/api/auth/register", headers=h_mate, json={"nickname": "Боец", "race": "🐶"})
    assert r2.status_code == 200

    priv = await client.post(
        "/api/clans/create",
        headers=h_lead,
        json={"name": "Тайная Ложа", "description": "Секрет", "is_public": False},
    )
    assert priv.status_code == 200
    assert priv.json()["clan"]["clan_type"] == "private"
    clan_id = priv.json()["clan"]["clan_id"]

    # Private clan rejects join
    assert (await client.post(f"/api/clans/{clan_id}/join", headers=h_mate)).status_code == 403

    # Level up leader to 5, edit profile to public, deposit $4000
    async with session_factory() as db:
        lead = await db.get(User, 600101)
        assert lead is not None
        lead.level = 6
        lead.xp = 300
        lead.balance = 5000
        await db.commit()

    ed = await client.patch(
        "/api/clans/profile",
        headers=h_lead,
        json={
            "name": "Открытая Ложа",
            "clan_type": "public",
            "invite_link": "@testclanchat",
            "game_timeout": 15,
        },
    )
    assert ed.status_code == 200
    assert ed.json()["clan"]["invite_link"] == "https://t.me/testclanchat"
    assert ed.json()["clan"]["game_timeout"] == 15

    assert (await client.post(f"/api/clans/{clan_id}/join", headers=h_mate)).status_code == 200
    assert (await client.post("/api/clans/donate", headers=h_lead, json={"amount": 4000})).status_code == 200

    # Buy addons + filter + district gating check
    assert (await client.post("/api/clans/addon/addon_location", headers=h_lead)).status_code == 200
    assert (await client.post("/api/clans/addon/addon_gameclub", headers=h_lead)).status_code == 200
    district_clans = (await client.get("/api/clans/?place=%D0%92%D0%BE%D0%BA%D0%B7%D0%B0%D0%BB%D1%8C%D0%BD%D0%B0%D1%8F&district_only=true")).json()
    assert any(c["clan_id"] == clan_id for c in district_clans)

    # Mail build (700) + upgrade L1->L2 (800) + sell mail (refund 750)
    assert (await client.post("/api/clans/buildings/mail", headers=h_lead)).status_code == 200
    up = await client.post("/api/clans/buildings/mail/upgrade", headers=h_lead)
    assert up.status_code == 200
    mail_b = next(b for b in up.json()["clan"]["buildings"] if b["key"] == "mail")
    assert mail_b["level"] == 2
    assert mail_b["sell_refund"] == 750
    bal_before_sell = up.json()["clan"]["balance"]
    sold_b = await client.delete("/api/clans/buildings/mail", headers=h_lead)
    assert sold_b.status_code == 200
    assert sold_b.json()["clan"]["balance"] == bal_before_sell + 750

    # Clan GameClub spin ($10 bet: +$5 clan, +$5 city treasury; jackpot pays 225..275 from treasury + achievements)
    monkeypatch.setattr("random.randint", lambda a, b: 250 if b == 275 else 64)
    before_p = sold_b.json()["player"]["balance"]
    before_c = sold_b.json()["clan"]["balance"]
    sp = await client.post("/api/clans/casino/spin", headers=h_lead)
    assert sp.status_code == 200
    assert sp.json()["spin"]["total_win"] == 250
    assert sp.json()["spin"]["jackpot"] is True
    assert sp.json()["player"]["balance"] == before_p - 10 + 250 + 50  # +50 from luck_achieve
    assert sp.json()["player"]["total_jackpots"] == 1
    assert sp.json()["clan"]["balance"] == before_c + 5

    # Clan photo URL redirect endpoint & settings game_timeout up to 300s
    c_photo = await client.patch(
        "/api/clans/profile",
        headers=h_lead,
        json={"game_timeout": 180, "photo_file_id": "https://example.com/clan.jpg"},
    )
    assert c_photo.status_code == 200
    assert c_photo.json()["clan"]["game_timeout"] == 180
    ph_res = await client.get(f"/api/clans/photo/{clan_id}")
    assert ph_res.status_code in (302, 307)
    assert ph_res.headers["location"] == "https://example.com/clan.jpg"

    # Filter toggle for newly added legacy filter 'dice'
    flt2 = await client.patch("/api/clans/filters", headers=h_lead, json={"filter_key": "dice", "enabled": True})
    assert flt2.status_code == 200
    assert flt2.json()["clan"]["filters"]["dice"] is True

    # Withdraw up to 50% + cooldown enforcement
    half = sp.json()["clan"]["balance"] // 2
    assert (await client.post("/api/clans/withdraw", headers=h_lead, json={"amount": half + 1})).status_code == 400
    assert (await client.post("/api/clans/withdraw", headers=h_lead, json={"amount": half})).status_code == 200
    assert (await client.post("/api/clans/withdraw", headers=h_lead, json={"amount": 1})).status_code == 400

    # Filter toggle, call members, sell addon, demolish HQ, disband clan
    flt = await client.patch("/api/clans/filters", headers=h_lead, json={"filter_key": "links", "enabled": True})
    assert flt.status_code == 200
    assert flt.json()["clan"]["filters"]["links"] is True

    called_ids: list[int] = []
    from backend.app.services import clan_service

    async def _fake_dm(uid: int, txt: str, **_kwargs):
        called_ids.append(uid)
        return True

    monkeypatch.setattr(clan_service, "notify_user_dm", _fake_dm)
    call_res = await client.post("/api/clans/call", headers=h_lead)
    assert call_res.status_code == 200
    assert 600102 in called_ids

    assert (await client.delete("/api/clans/addon/addon_location", headers=h_lead)).status_code == 200
    dem = await client.post("/api/clans/hq/demolish", headers=h_lead)
    assert dem.status_code == 200
    assert dem.json()["clan"]["hq_place"] is None

    disb = await client.delete("/api/clans/mine", headers=h_lead)
    assert disb.status_code == 200
    assert disb.json()["player"]["clan_id"] is None


@pytest.mark.asyncio
async def test_world_economy_tickets_bazaar_locations_and_account(
    life_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, session_factory = life_client
    h1 = {"X-Dev-User-Id": "600201"}
    h2 = {"X-Dev-User-Id": "600202"}

    await client.post("/api/auth/register", headers=h1, json={"nickname": "Путник", "race": "🐱"})
    await client.post("/api/auth/register", headers=h2, json={"nickname": "Скупщик", "race": "🦝"})

    ws = (await client.get("/api/world/state")).json()
    assert ws["market_sell_coef"] == 1.5
    assert ws["seasonal_mode"] in {"winter", "warm"}

    # Travel options include full route_stops on metro
    opts = (await client.get("/api/travel/options", headers=h1)).json()
    metro = next(m for m in opts["modes"] if m["mode"] == "metro")
    assert len(metro.get("route_stops", [])) >= 10

    # 50% ticket tax to world treasury
    treasury_before = ws["treasury"]
    async with session_factory() as db:
        u1 = await db.get(User, 600201)
        u2 = await db.get(User, 600202)
        assert u1 is not None and u2 is not None
        u1.balance = 500
        u2.balance = 500
        await add_inventory_item(db, 600201, "apple", 2)
        await db.commit()
    metro_cost = next(t["cost"] for t in opts["tickets"] if t["key"] == "metrotoken")
    t_res = await client.post("/api/travel/tickets/buy", headers=h1, json={"item_key": "metrotoken", "quantity": 2})
    assert t_res.status_code == 200
    ws_after = (await client.get("/api/world/state")).json()
    assert ws_after["treasury"] == treasury_before + (metro_cost * 2) // 2

    # Bazaar buy sends DM & 7-day cleanup notifies seller
    lst = await client.post("/api/economy/market/list", headers=h1, json={"item_key": "apple", "quantity": 1, "price": 25})
    assert lst.status_code == 200
    lot_id = lst.json()["id"]

    dm_log: list[tuple[int, str]] = []
    from backend.app.services import economy_service

    async def _rec_dm_player(target, msg: str):
        dm_log.append((target.telegram_id, msg))
        return True

    monkeypatch.setattr(economy_service, "notify_player_if_enabled", _rec_dm_player)

    buy = await client.post(f"/api/economy/market/{lot_id}/buy", headers=h2)
    assert buy.status_code == 200
    assert any(uid == 600201 for uid, _ in dm_log)

    # New location visits
    async with session_factory() as db:
        u1 = await db.get(User, 600201)
        assert u1 is not None
        u1.current_place = "Историческая"
        u1.health = 50
        await db.commit()
    assert (await client.post("/api/activities/visit/history_museum", headers=h1)).status_code == 200

    async with session_factory() as db:
        u1 = await db.get(User, 600201)
        assert u1 is not None
        u1.current_place = "Котайский Мединститут"
        await db.commit()
    med = await client.post("/api/activities/visit/med_institute", headers=h1)
    assert med.status_code == 200
    assert med.json()["player"]["health"] == 70

    # Visit exchange_center (no longer crashes with missing WorldState.crypto_price!)
    async with session_factory() as db:
        u1 = await db.get(User, 600201)
        assert u1 is not None
        u1.current_place = "Площадь Админов"
        await db.commit()
    exc_visit = await client.post("/api/activities/visit/exchange_center", headers=h1)
    assert exc_visit.status_code == 200
    assert "биржи" in exc_visit.json()["events"][0].lower()

    # Initial chronicle LifeEvent + Search endpoint + attack guard when target is in transit
    feed_h1 = (await client.get("/api/life/feed", headers=h1)).json()
    assert any("Вокзальной" in ev["text"] for ev in feed_h1["chronicle"])
    search_res = (await client.get("/api/social/search?q=Скуп", headers=h1)).json()
    assert any(hit["telegram_id"] == 600202 for hit in search_res)
    async with session_factory() as db:
        u2 = await db.get(User, 600202)
        assert u2 is not None
        await add_inventory_item(db, 600201, "gun", 1)
        u2.travel_destination = "Ботаническая"
        u2.travel_finishes_at = datetime.now(timezone.utc) + timedelta(minutes=2)
        await db.commit()
    atk_transit = await client.post("/api/social/attack", headers=h1, json={"target_id": 600202, "weapon_key": "gun"})
    assert atk_transit.status_code == 400
    assert "пути" in atk_transit.json()["detail"].lower()

    # Profile reset nick, clear bio, custom photo, nonick toggle, account deletion
    p1 = await client.patch(
        "/api/player/profile",
        headers=h1,
        json={"bio": "Тест", "photo_file_id": "https://example.com/a.jpg", "nonick_cmds": True},
    )
    assert p1.status_code == 200
    assert p1.json()["nonick_cmds"] is True
    assert p1.json()["photo_file_id"] == "https://example.com/a.jpg"

    p2 = await client.patch(
        "/api/player/profile",
        headers=h1,
        json={"reset_nickname": True, "clear_bio": True, "clear_photo": True},
    )
    assert p2.status_code == 200
    assert p2.json()["bio"] == "пусто"
    assert p2.json()["photo_file_id"] is None

    dl = await client.delete("/api/player/account", headers=h1)
    assert dl.status_code == 200
    assert (await client.get("/api/auth/me", headers=h1)).json()["registered"] is False


@pytest.mark.asyncio
async def test_bot_cheques_inline_slots_filters_and_nonick_triggers(
    life_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from backend.app.services.bot_ops_service import (
        bind_or_get_group_clan,
        buy_bot_inline_slot,
        cancel_bot_inline_slot,
        check_clan_message_filter,
        claim_bot_cheque,
        handle_chosen_inline_slot,
        handle_group_nonick_command,
        parse_cheque_query,
        parse_inline_slot_query,
        roll_group_gameclub_dice,
    )
    from backend.app.services.user_service import award_xp

    assert parse_cheque_query("$250") == 250
    assert parse_cheque_query("hello") is None
    assert parse_inline_slot_query("%0 -b") == (0, True)
    assert parse_inline_slot_query("%75") == (75, False)

    assert check_clan_message_filter({"links": True}, {"links": True}) == "links"
    assert check_clan_message_filter({"dice": True}, {"dice": True}) == "dice"
    assert check_clan_message_filter({"join": True}, {"join": True}) == "join"
    assert check_clan_message_filter({"sticker": True}, {"links": True}) is None

    client, session_factory = life_client
    r_m = await client.post("/api/auth/register", headers={"X-Dev-User-Id": "700101"}, json={"nickname": "Мастер", "race": "🦝"})
    assert r_m.status_code == 200
    r_g = await client.post("/api/auth/register", headers={"X-Dev-User-Id": "700102"}, json={"nickname": "Гость", "race": "🐱"})
    assert r_g.status_code == 200

    async with session_factory() as db:
        u1 = await db.get(User, 700101)
        u2 = await db.get(User, 700102)
        assert u1 is not None and u2 is not None
        u1.balance = 500
        u1.level = 5
        u1.xp = 30
        u1.nonick_cmds = False
        u2.balance = 150
        await add_inventory_item(db, 700101, "apple", 2)
        await db.commit()

        # Bind Telegram group clan + roll GameClub 777 dice ($10 bet -> +5 clan, treasury payout + jackpot ach)
        clan, created, _ = await bind_or_get_group_clan(db, -100999888, "Чат Тест", u1)
        assert created is True
        clan.addon_gameclub = True
        await db.commit()

        monkeypatch.setattr("random.randint", lambda a, b: 250 if b == 275 else a)
        handled, spin_txt = await roll_group_gameclub_dice(db, u1, -100999888, 64)
        assert handled is True and "250" in spin_txt
        await db.refresh(u1)
        await db.refresh(clan)
        assert clan.balance == 5
        assert u1.balance == 500 - 10 + 250 + 50  # +50 from luck_achieve
        assert u1.total_jackpots == 1

        # Claim cheque once, double-claim rejected
        ok1, _ = await claim_bot_cheque(db, u2, "chk_hash_1", 700101, 50)
        assert ok1 is True
        ok2, _ = await claim_bot_cheque(db, u2, "chk_hash_1", 700101, 50)
        assert ok2 is False
        await db.refresh(u2)
        assert u2.balance == 200

        # Escrowed inline slot WITHOUT -b auto-publishes MarketListing & cancels/cleans up cleanly
        esc_ok = await handle_chosen_inline_slot(db, u1, "slot_esc_1", "apple", 40, auto_list_bazaar=True)
        assert esc_ok is True
        mkt_items = (await client.get("/api/economy/market")).json()
        assert any(m["seller_id"] == 700101 and m["price"] == 40 for m in mkt_items)
        buy_esc, _ = await buy_bot_inline_slot(db, u2, "slot_esc_1", 700101, "apple", 40)
        assert buy_esc is True
        mkt_after = (await client.get("/api/economy/market")).json()
        assert not any(m["seller_id"] == 700101 and m["price"] == 40 for m in mkt_after)

        # Cancel escrowed slot restores item
        assert await handle_chosen_inline_slot(db, u1, "slot_esc_2", "apple", 0, auto_list_bazaar=False) is True
        assert (await cancel_bot_inline_slot(db, 700101, "slot_esc_2", 700101, "apple", 0))[0] is True

        # Prefixed 'живополис ...' works EVEN when nonick_cmds=False + fixed _OR_RE ('живополис А или Б')
        h_or, msg_or = await handle_group_nonick_command(db, u1, "живополис кофе или чай")
        assert h_or and ("кофе" in msg_or or "чай" in msg_or)
        h_pref_bal, msg_pref_bal = await handle_group_nonick_command(db, u1, "живополис мой баланс")
        assert h_pref_bal and "Баланс" in msg_pref_bal

        # Unprefixed triggers need nonick_cmds=True and block imprisoned players from trading
        u1.nonick_cmds = True
        await db.commit()
        h_ping, msg_ping = await handle_group_nonick_command(db, u1, "пинг")
        assert h_ping and "Аптайм" in msg_ping
        u1.prison_until = datetime.now(timezone.utc) + timedelta(minutes=5)
        await db.commit()
        h_tr_blocked, msg_tr_blocked = await handle_group_nonick_command(db, u1, "передать 25", reply_target_id=700102)
        assert h_tr_blocked and "тюрьме" in msg_tr_blocked.lower()

        # Level-up notification helper
        u2.xp = 0
        u2.level = 0
        await db.commit()
        leveled = await award_xp(db, u2, 20)
        assert leveled is True and u2.level >= 3

