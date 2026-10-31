"""Request controls: input validation, per-client rate limit, hard daily cap, log hygiene."""
from __future__ import annotations

import json
import re
import threading
import time
from collections import defaultdict, deque
from datetime import date
from pathlib import Path

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SECRET_LIKE = re.compile(r"(sk-[A-Za-z0-9_\-]{8,}|x-api-key\s*[:=]\s*\S+|ANTHROPIC_API_KEY\s*=\s*\S+)", re.I)


class InvalidQuestion(ValueError):
    pass


def validate_question(raw: object, max_chars: int) -> str:
    if not isinstance(raw, str):
        raise InvalidQuestion("Please type your question as text.")
    q = _CONTROL.sub(" ", raw).strip()
    q = re.sub(r"\s+", " ", q)
    if len(q) < 3:
        raise InvalidQuestion("Please enter a question (at least 3 characters).")
    if len(q) > max_chars:
        raise InvalidQuestion(f"That question is too long. Please keep it under {max_chars} characters.")
    return q


def redact(text: str) -> str:
    return _SECRET_LIKE.sub("[redacted]", text)


class RateLimiter:
    """Sliding-window limiter, in memory, one window per client key."""

    def __init__(self, per_minute: int, clock=time.monotonic):
        self.limit, self.clock = per_minute, clock
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = self.clock()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= self.limit:
                return False
            q.append(now)
            return True


class DailyCap:
    """Hard cap on total requests per calendar day, persisted so a restart does not reset it."""

    def __init__(self, cap: int, path: Path, today=date.today):
        self.cap, self.path, self.today = cap, Path(path), today
        self._lock = threading.Lock()

    def _load(self) -> dict:
        try:
            return json.loads(self.path.read_text())
        except (OSError, ValueError):
            return {}

    def try_consume(self) -> bool:
        with self._lock:
            d = self._load()
            key = self.today().isoformat()
            used = d.get("count", 0) if d.get("date") == key else 0
            if used >= self.cap:
                return False
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({"date": key, "count": used + 1}))
            return True

    def used_today(self) -> int:
        d = self._load()
        return d.get("count", 0) if d.get("date") == self.today().isoformat() else 0
