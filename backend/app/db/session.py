from collections.abc import AsyncGenerator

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
