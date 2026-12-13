from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import Settings
from ..db.models import BetaAllowlist


async def get_db_beta_ids(db: AsyncSession) -> set[int]:
    rows = (await db.execute(select(BetaAllowlist.telegram_id))).scalars().all()
    return set(rows)


async def is_user_allowed_db(
    db: AsyncSession, settings: Settings, user_id: int
) -> bool:
    """Enforce combined .env BETA_USER_IDS + DB BetaAllowlist; open if both empty."""
    env_beta = settings.beta_user_ids
    db_beta = await get_db_beta_ids(db)
    if not env_beta and not db_beta:
        return True
    return user_id in (settings.admin_ids | env_beta | db_beta)


async def add_beta_user(
    db: AsyncSession, target_id: int, added_by: int | None = None, note: str | None = None
) -> bool:
    """Add user to DB beta allowlist; returns True if newly inserted."""
    existing = await db.get(BetaAllowlist, target_id)
    if existing is not None:
        if note and note != existing.note:
            existing.note = note[:128]
            await db.commit()
        return False
    db.add(BetaAllowlist(telegram_id=target_id, added_by=added_by, note=(note or "")[:128] or None))
    await db.commit()
    return True


async def remove_beta_user(db: AsyncSession, target_id: int) -> bool:
    """Remove user from DB beta allowlist; returns True if removed."""
    existing = await db.get(BetaAllowlist, target_id)
    if existing is None:
        return False
    await db.delete(existing)
    await db.commit()
    return True


async def list_beta_entries(
    db: AsyncSession, settings: Settings
) -> dict[str, object]:
    rows = (
        await db.execute(select(BetaAllowlist).order_by(BetaAllowlist.created_at.desc()))
    ).scalars().all()
    return {
        "env_ids": sorted(settings.beta_user_ids),
        "admin_ids": sorted(settings.admin_ids),
        "db_entries": [
            {"telegram_id": r.telegram_id, "note": r.note} for r in rows
        ],
    }
