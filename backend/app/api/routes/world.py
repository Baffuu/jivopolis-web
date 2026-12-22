import asyncio
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...db import get_db
from ...db.models import CryptoRate, User, WorldState
from ...game_data import (
    ACHIEVEMENTS,
    AUTOSTATIONS,
    CITY_STATIONS,
    EXPRESS_TRAIN_STATIONS,
    ITEMS,
    LEVEL_DESCRIPTIONS,
    LEVEL_THRESHOLDS,
    LOCATIONS,
    METRO_LINES,
    RACES,
    REGTRAIN_STATIONS,
    RESOURCES,
    TRAM_ROUTE,
    TRANSPORT_COSTS,
    TRANSPORT_INTERVALS,
    VILLAGE_BUS_STATIONS,
    WALK_LINKS,
)
from ...game_data.world import METRO_LINE_NAMES
from ...services.city_events_service import get_active_city_event, list_available_city_events
from ...services.radio_service import build_radio_broadcast, synthesize_radio_mp3
from ...services.user_service import ensure_world_initialized
from ...services.weather_service import WEATHER_LABELS, parse_weather
from ..deps import get_current_player

router = APIRouter(prefix="/world", tags=["world"])
_WARM_TASKS: set[asyncio.Task[None]] = set()


async def _warm_radio_audio(tts_script: str) -> None:
    """Silently pre-warm the default radio announcer MP3 in memory."""
    try:
        await synthesize_radio_mp3(tts_script, voice_key="dmitry")
    except Exception:
        pass


_WORLD_META_CACHE: tuple[bytes, str] | None = None


def _build_world_meta_cached() -> tuple[bytes, str]:
    global _WORLD_META_CACHE
    if _WORLD_META_CACHE is None:
        payload = {
            "races": [r.model_dump() for r in RACES.values()],
            "items": {k: v.model_dump() for k, v in ITEMS.items()},
            "resources": {k: v.model_dump() for k, v in RESOURCES.items()},
            "achievements": {k: v.model_dump() for k, v in ACHIEVEMENTS.items()},
            "locations": [loc.model_dump() for loc in LOCATIONS],
            "metro_lines": [
                {"index": i, "name": METRO_LINE_NAMES[i], "stations": line}
                for i, line in enumerate(METRO_LINES)
            ],
            "city_stations": CITY_STATIONS,
            "regtrain_stations": REGTRAIN_STATIONS,
            "village_bus_stations": VILLAGE_BUS_STATIONS,
            "autostations": AUTOSTATIONS,
            "express_train_stations": EXPRESS_TRAIN_STATIONS,
            "tram_route": TRAM_ROUTE,
            "walk_links": [w.model_dump() for w in WALK_LINKS],
            "transport_costs": TRANSPORT_COSTS,
            "transport_intervals": TRANSPORT_INTERVALS,
            "level_thresholds": LEVEL_THRESHOLDS,
            "level_descriptions": LEVEL_DESCRIPTIONS,
        }
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        etag = hashlib.sha1(raw).hexdigest()[:12]
        _WORLD_META_CACHE = (raw, etag)
    return _WORLD_META_CACHE


def get_world_meta_version() -> str:
    return _build_world_meta_cached()[1]


@router.get("/meta")
async def get_world_meta(request: Request) -> Response:
    """Static game registries for the Mini App client (pre-serialized + ETag cached)."""
    raw, etag = _build_world_meta_cached()
    quoted = f'"{etag}"'
    headers = {
        "ETag": quoted,
        "Cache-Control": "public, max-age=3600, stale-while-revalidate=86400",
    }
    if request.headers.get("if-none-match") == quoted:
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
    return Response(content=raw, media_type="application/json", headers=headers)


async def build_world_state(
    db: AsyncSession,
    *,
    preloaded_world: WorldState | None = None,
) -> dict:
    """Dynamic world state helper reusing a preloaded WorldState when available."""
    world: WorldState = preloaded_world if preloaded_world is not None else await ensure_world_initialized(db)
    rates = (await db.execute(select(CryptoRate))).scalars().all()
    now = datetime.now(timezone.utc)
    code = world.weather_code or "0000000"
    forecast = []
    for day in range(len(code)):
        w = parse_weather(code, day)
        emoji, label = WEATHER_LABELS[w]
        forecast.append({"day": day, "code": int(w), "emoji": emoji, "label": label})

    def _rem_until(dt: datetime | None, period: timedelta) -> int:
        if dt is None:
            return 0
        aware = dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
        target = aware + period
        return max(0, int((target - now).total_seconds()))

    return {
        "treasury": world.treasury,
        "weather_code": code,
        "weather_today": forecast[0] if forecast else {"emoji": "☀️", "label": "Ясно"},
        "weather_forecast": forecast,
        "market_sell_coef": 1.5,
        "seasonal_mode": "winter" if now.month in (12, 1, 2) else "warm",
        "limited_stock": world.limited_stock_json,
        "next_restock_seconds": _rem_until(world.last_market_refill_at, timedelta(hours=24)),
        "next_crypto_seconds": _rem_until(world.last_crypto_update_at, timedelta(hours=4)),
        "active_event": get_active_city_event(world, now),
        "available_events": list_available_city_events(),
        "crypto_rates": [
            {
                "crypto_key": r.crypto_key,
                "current_value": r.current_value,
                "prev_value": r.prev_value,
                "history": r.history_json,
            }
            for r in rates
        ],
    }


@router.get("/state")
async def get_world_state(db: AsyncSession = Depends(get_db)) -> dict:
    """Dynamic world state: treasury, weather, limited stock, crypto rates."""
    return await build_world_state(db)


@router.get("/radio")
async def get_radio_broadcast(
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Live script & headlines for 71.0 FM 'Голос Котая'."""
    payload = await build_radio_broadcast(db, player)
    if not os.environ.get("PYTEST_CURRENT_TEST") and payload.get("tts_script"):
        task = asyncio.create_task(_warm_radio_audio(payload["tts_script"]))
        _WARM_TASKS.add(task)
        task.add_done_callback(_WARM_TASKS.discard)
    return payload


@router.get("/radio/audio")
async def get_radio_audio(
    voice: Literal["dmitry", "svetlana"] = "dmitry",
    player: User = Depends(get_current_player),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Synthesize live human-like Russian radio announcer MP3 via Edge Neural TTS."""
    payload = await build_radio_broadcast(db, player)
    try:
        audio = await synthesize_radio_mp3(payload["tts_script"], voice_key=voice)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Радиовышка временно недоступна",
        ) from exc
    return Response(
        content=audio,
        media_type="audio/mpeg",
        headers={"Cache-Control": "private, max-age=120"},
    )
