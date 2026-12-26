from __future__ import annotations

import json
from typing import Any, Optional

import redis

from app.core.config import get_settings


settings = get_settings()


class RedisCache:
    """Optional Redis cache wrapper that fails open and reports real connectivity."""

    def __init__(self, url: str) -> None:
        self.url = url
        self._client: Optional[redis.Redis] = None

    def _get_client(self) -> redis.Redis:
        if self._client is None:
            self._client = redis.from_url(
                self.url,
                decode_responses=True,
                socket_connect_timeout=1.0,
                socket_timeout=1.0,
            )
        return self._client

    def health(self) -> dict[str, Any]:
        try:
            client = self._get_client()
            pong = client.ping()
            return {"status": "connected" if pong else "disconnected", "url": self.url, "detail": "PING OK"}
        except Exception as exc:
            return {"status": "disconnected", "url": self.url, "detail": str(exc)}

    def get_json(self, key: str) -> Optional[Any]:
        try:
            raw = self._get_client().get(key)
            return json.loads(raw) if raw else None
        except Exception:
            return None

    def set_json(self, key: str, value: Any, ttl_seconds: int = 30) -> bool:
        try:
            self._get_client().setex(key, ttl_seconds, json.dumps(value, default=str))
            return True
        except Exception:
            return False

    def delete(self, key: str) -> None:
        try:
            self._get_client().delete(key)
        except Exception:
            pass


redis_cache = RedisCache(settings.REDIS_URL)
