import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from backend.app.db.base import Base
from backend.app.db.models import (
    CryptoRate,
    InventoryItem,
    User,
    UserAchievement,
    WorldState,
)
from backend.app.game_data import (
    ACHIEVEMENTS,
    CLAN_BUILDINGS,
    ITEMS,
    LOCATIONS,
    METRO_LINES,
    RACES,
    RESOURCES,
    WALK_LINKS,
)


def test_game_registries_loaded() -> None:
    assert len(ITEMS) == 101
    assert len(RESOURCES) == 6
    assert len(ACHIEVEMENTS) == 19
    assert len(CLAN_BUILDINGS) == 4
    assert len(RACES) == 5
    assert len(METRO_LINES) == 4
    assert len(LOCATIONS) == 45
    assert len(WALK_LINKS) == 38

    # Every achievement special_reward must exist in ITEMS
    for ach in ACHIEVEMENTS.values():
        if ach.special_reward is not None:
            assert ach.special_reward in ITEMS


@pytest.mark.asyncio
async def test_database_schema_and_crud() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async with session_factory() as session:
        user = User(telegram_id=123456, nickname="TestHero", balance=500)
        session.add(user)
        session.add(InventoryItem(user_id=123456, item_key="pill", quantity=3))
        session.add(
            UserAchievement(
                user_id=123456, achievement_key="mask_achieve", unlocked=True
            )
        )
        session.add(WorldState(id=1, treasury=1000))
        session.add(CryptoRate(crypto_key="fyCoin", current_value=42))
        await session.commit()

        fetched_user = (
            await session.execute(select(User).where(User.telegram_id == 123456))
        ).scalar_one()
        assert fetched_user.nickname == "TestHero"
        assert fetched_user.balance == 500
        assert fetched_user.current_place == "Вокзальная"

        inv = (
            await session.execute(
                select(InventoryItem).where(InventoryItem.user_id == 123456)
            )
        ).scalar_one()
        assert inv.item_key == "pill"
        assert inv.quantity == 3

    await engine.dispose()
