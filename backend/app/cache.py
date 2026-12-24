"""Thin Redis JSON cache with automatic in-memory fallback when Redis is absent."""

from __future__ import annotations

import json
import logging
from typing import Any

import redis

from backend.app.config import settings

logger = logging.getLogger(__name__)


class Cache:
    def __init__(self) -> None:
        self._mem: dict[str, Any] = {}
        self._client: redis.Redis | None = None
        if settings.redis_url:
            try:
                client = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=0.5, decode_responses=True)
                client.ping()
                self._client = client
            except Exception:
                logger.info("Redis unreachable at %s; using in-process cache", settings.redis_url)

    @property
    def backend_name(self) -> str:
        return "redis" if self._client is not None else "memory"

    def get(self, key: str) -> Any | None:
        if self._client is not None:
            try:
                raw = self._client.get(key)
                return json.loads(raw) if raw else None
            except Exception:
                pass
        return self._mem.get(key)

    def set(self, key: str, value: Any, ttl_sec: int = 3600) -> None:
        if self._client is not None:
            try:
                self._client.setex(key, ttl_sec, json.dumps(value))
                return
            except Exception:
                pass
        self._mem[key] = value


cache = Cache()
