"""Authenticated Server-Sent Events (SSE) stream for live duels, city events, and social updates."""

import asyncio
from collections.abc import AsyncGenerator

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from ...db.models import User
from ...services.realtime_service import broker, format_sse
from ..deps import get_current_player

router = APIRouter(prefix="/events", tags=["events"])


@router.get("/stream")
async def stream_events(
    request: Request,
    player: User = Depends(get_current_player),
) -> StreamingResponse:
    """Open a lightweight SSE stream authenticated via normal Mini App headers."""
    uid = player.telegram_id

    async def event_generator() -> AsyncGenerator[str, None]:
        queue = broker.subscribe(uid)
        try:
            yield format_sse({"type": "connected", "data": {"user_id": uid}})
            while True:
                if await request.is_disconnected():
                    break
                try:
                    payload = await asyncio.wait_for(queue.get(), timeout=20.0)
                    yield format_sse(payload)
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            broker.unsubscribe(uid, queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
