"""Lightweight in-memory Server-Sent Events (SSE) pub/sub broker for realtime updates."""

import asyncio
import json
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any


class RealtimeBroker:
    """Broadcasts JSON events to subscribed user queues and global listeners."""

    def __init__(self) -> None:
        self._user_queues: dict[int, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)
        self._global_queues: set[asyncio.Queue[dict[str, Any]]] = set()

    def subscribe(self, user_id: int) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=64)
        self._user_queues[user_id].add(q)
        self._global_queues.add(q)
        return q

    def unsubscribe(self, user_id: int, q: asyncio.Queue[dict[str, Any]]) -> None:
        if user_id in self._user_queues:
            self._user_queues[user_id].discard(q)
            if not self._user_queues[user_id]:
                del self._user_queues[user_id]
        self._global_queues.discard(q)

    def _enqueue(self, q: asyncio.Queue[dict[str, Any]], payload: dict[str, Any]) -> None:
        if q.full():
            try:
                q.get_nowait()
            except asyncio.QueueEmpty:
                pass
        try:
            q.put_nowait(payload)
        except asyncio.QueueFull:
            pass

    def publish_user(self, user_id: int, event_type: str, data: dict[str, Any] | None = None) -> None:
        payload = {
            "type": event_type,
            "data": data or {},
            "ts": datetime.now(timezone.utc).isoformat(),
        }
        for q in list(self._user_queues.get(user_id, ())):
            self._enqueue(q, payload)

    def publish_users(
        self, user_ids: list[int], event_type: str, data: dict[str, Any] | None = None
    ) -> None:
        for uid in set(user_ids):
            self.publish_user(uid, event_type, data)

    def publish_global(self, event_type: str, data: dict[str, Any] | None = None) -> None:
        payload = {
            "type": event_type,
            "data": data or {},
            "ts": datetime.now(timezone.utc).isoformat(),
        }
        for q in list(self._global_queues):
            self._enqueue(q, payload)


broker = RealtimeBroker()


def format_sse(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
