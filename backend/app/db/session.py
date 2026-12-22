from collections.abc import AsyncGenerator

from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from ..core.config import get_settings
from .base import Base

settings = get_settings()

engine = create_async_engine(
    settings.database_url,
    echo=settings.debug,
    future=True,
)


@event.listens_for(engine.sync_engine, "connect")
def _configure_sqlite_pragmas(dbapi_conn: object, _conn_record: object) -> None:
    if engine.dialect.name != "sqlite":
        return
    cursor = dbapi_conn.cursor()  # type: ignore[attr-defined]
    try:
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.execute("PRAGMA temp_store=MEMORY")
        cursor.execute("PRAGMA cache_size=-32000")
        cursor.execute("PRAGMA mmap_size=134217728")
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()

async_session_factory = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding an async database session."""
    async with async_session_factory() as session:
        yield session


async def init_db() -> None:
    """Create all tables and safely add new SQLite columns if upgrading."""
    from sqlalchemy import text

    from . import models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        if engine.dialect.name == "sqlite":
            cols_result = await conn.execute(text("PRAGMA table_info(users)"))
            existing_cols = {row[1] for row in cols_result.fetchall()}
            if "is_ready" not in existing_cols:
                await conn.execute(
                    text("ALTER TABLE users ADD COLUMN is_ready BOOLEAN NOT NULL DEFAULT 1")
                )
            if "last_fight_at" not in existing_cols:
                await conn.execute(
                    text("ALTER TABLE users ADD COLUMN last_fight_at DATETIME")
                )
            if "notifications_enabled" not in existing_cols:
                await conn.execute(
                    text(
                        "ALTER TABLE users ADD COLUMN notifications_enabled BOOLEAN NOT NULL DEFAULT 1"
                    )
                )
            if "travel_notified" not in existing_cols:
                await conn.execute(
                    text(
                        "ALTER TABLE users ADD COLUMN travel_notified BOOLEAN NOT NULL DEFAULT 1"
                    )
                )
            for col_sql in (
                ("tower_floor", "ALTER TABLE users ADD COLUMN tower_floor INTEGER NOT NULL DEFAULT 1"),
                ("tower_best_floor", "ALTER TABLE users ADD COLUMN tower_best_floor INTEGER NOT NULL DEFAULT 0"),
                ("tower_hp", "ALTER TABLE users ADD COLUMN tower_hp INTEGER NOT NULL DEFAULT 100"),
                ("tower_run_wins", "ALTER TABLE users ADD COLUMN tower_run_wins INTEGER NOT NULL DEFAULT 0"),
                ("tower_claimed_milestones", "ALTER TABLE users ADD COLUMN tower_claimed_milestones TEXT NOT NULL DEFAULT '[]'"),
                ("story_ending_key", "ALTER TABLE users ADD COLUMN story_ending_key VARCHAR(32)"),
                ("showcase_items_json", "ALTER TABLE users ADD COLUMN showcase_items_json TEXT NOT NULL DEFAULT '[]'"),
                ("title_key", "ALTER TABLE users ADD COLUMN title_key VARCHAR(32)"),
                ("frame_key", "ALTER TABLE users ADD COLUMN frame_key VARCHAR(32)"),
                ("mood_status", "ALTER TABLE users ADD COLUMN mood_status VARCHAR(80)"),
                ("pass_1945_until", "ALTER TABLE users ADD COLUMN pass_1945_until DATETIME"),
                ("login_streak", "ALTER TABLE users ADD COLUMN login_streak INTEGER NOT NULL DEFAULT 0"),
                ("last_checkin_day", "ALTER TABLE users ADD COLUMN last_checkin_day VARCHAR(16)"),
                ("active_buff_key", "ALTER TABLE users ADD COLUMN active_buff_key VARCHAR(32)"),
                ("active_buff_until", "ALTER TABLE users ADD COLUMN active_buff_until DATETIME"),
                ("gear_tool_key", "ALTER TABLE users ADD COLUMN gear_tool_key VARCHAR(32)"),
                ("gear_charm_key", "ALTER TABLE users ADD COLUMN gear_charm_key VARCHAR(32)"),
                ("duel_wins", "ALTER TABLE users ADD COLUMN duel_wins INTEGER NOT NULL DEFAULT 0"),
                ("duel_losses", "ALTER TABLE users ADD COLUMN duel_losses INTEGER NOT NULL DEFAULT 0"),
            ):
                if col_sql[0] not in existing_cols:
                    await conn.execute(text(col_sql[1]))

            ws_cols_result = await conn.execute(text("PRAGMA table_info(world_state)"))
            ws_cols = {row[1] for row in ws_cols_result.fetchall()}
            for col_sql in (
                ("active_event_key", "ALTER TABLE world_state ADD COLUMN active_event_key VARCHAR(64)"),
                ("active_event_until", "ALTER TABLE world_state ADD COLUMN active_event_until DATETIME"),
                ("arena_season", "ALTER TABLE world_state ADD COLUMN arena_season INTEGER NOT NULL DEFAULT 1"),
            ):
                if col_sql[0] not in ws_cols:
                    await conn.execute(text(col_sql[1]))

            home_cols_result = await conn.execute(text("PRAGMA table_info(user_homes)"))
            home_cols = {row[1] for row in home_cols_result.fetchall()}
            if "decor_json" not in home_cols:
                await conn.execute(
                    text("ALTER TABLE user_homes ADD COLUMN decor_json TEXT NOT NULL DEFAULT '[]'")
                )

            # Hot-path indexes for faster nearby, chronicle, and market queries
            for idx_sql in (
                "CREATE INDEX IF NOT EXISTS ix_users_current_place ON users (current_place)",
                "CREATE INDEX IF NOT EXISTS ix_life_events_user_id_id ON life_events (user_id, id)",
                "CREATE INDEX IF NOT EXISTS ix_market_listings_created_at ON market_listings (created_at)",
                "CREATE INDEX IF NOT EXISTS ix_direct_trades_receiver_status ON direct_trades (receiver_id, status)",
            ):
                await conn.execute(text(idx_sql))
