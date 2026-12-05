"""
Per-IP (and per-email) limits on the sign-in endpoints.

Why: /login had no limit, so a script could guess passwords forever, and
/register sends a Brevo email on every sign-up, so fake accounts could burn
the daily email quota and stop real signing emails from going out.

In-memory sliding windows are enough for one Render instance. If the API ever
runs on several instances, move the buckets to Redis.
"""
import time
from collections import deque
from threading import Lock
from typing import Deque, Dict, Optional

from fastapi import HTTPException, Request

from modules.signatures.service import client_info


class SlidingWindow:
    def __init__(self, limit: int, window_seconds: int):
        self.limit = limit
        self.window = window_seconds
        self._hits: Dict[str, Deque[float]] = {}
        self._lock = Lock()

    def _recent(self, key: str, now: float) -> Deque[float]:
        q = self._hits.get(key)
        if q is None:
            q = self._hits[key] = deque()
        while q and now - q[0] >= self.window:
            q.popleft()
        return q

    def retry_after(self, key: str) -> Optional[int]:
        """Seconds to wait if the key is over its limit, else None."""
        now = time.monotonic()
        with self._lock:
            q = self._recent(key, now)
            if len(q) >= self.limit:
                return max(1, int(self.window - (now - q[0])) + 1)
            return None

    def hit(self, key: str) -> Optional[int]:
        """Count one request; returns seconds to wait if this one is over the limit."""
        now = time.monotonic()
        with self._lock:
            q = self._recent(key, now)
            if len(q) >= self.limit:
                return max(1, int(self.window - (now - q[0])) + 1)
            q.append(now)
            if len(self._hits) > 50_000:  # drop idle keys so memory stays bounded
                for k in [k for k, v in self._hits.items() if not v][:10_000]:
                    del self._hits[k]
            return None

    def reset(self, key: Optional[str] = None) -> None:
        with self._lock:
            if key is None:
                self._hits.clear()
            else:
                self._hits.pop(key, None)


def _too_many(seconds: int, message: str) -> HTTPException:
    minutes = max(1, round(seconds / 60))
    return HTTPException(
        status_code=429,
        detail=f"{message} Try again in about {minutes} minute{'s' if minutes != 1 else ''}.",
        headers={"Retry-After": str(seconds)},
    )


def ip_of(request: Request) -> str:
    ip, _ = client_info(request)
    return ip or "unknown"


# Requests per IP
LOGIN_IP = SlidingWindow(30, 15 * 60)
REGISTER_IP = SlidingWindow(5, 60 * 60)
FORGOT_IP = SlidingWindow(10, 60 * 60)
RESET_IP = SlidingWindow(15, 15 * 60)
GOOGLE_IP = SlidingWindow(30, 15 * 60)
# Wrong admin tokens per IP (owner-only endpoints)
ADMIN_FAILS_IP = SlidingWindow(10, 60 * 60)
# Failed passwords per account, so guessing one account from many IPs is slow too
LOGIN_FAILS_EMAIL = SlidingWindow(10, 15 * 60)

ALL = (LOGIN_IP, REGISTER_IP, FORGOT_IP, RESET_IP, GOOGLE_IP, LOGIN_FAILS_EMAIL, ADMIN_FAILS_IP)


def limit(bucket: SlidingWindow, message: str):
    """FastAPI dependency: count this request against the caller's IP."""
    async def dependency(request: Request) -> None:
        wait = bucket.hit(ip_of(request))
        if wait:
            raise _too_many(wait, message)
    return dependency


def check_login_email(email: str) -> None:
    wait = LOGIN_FAILS_EMAIL.retry_after(email.strip().lower())
    if wait:
        raise _too_many(wait, "Too many wrong passwords for this account.")


def record_login_failure(email: str) -> None:
    LOGIN_FAILS_EMAIL.hit(email.strip().lower())


def clear_login_failures(email: str) -> None:
    LOGIN_FAILS_EMAIL.reset(email.strip().lower())


def reset_all() -> None:
    for bucket in ALL:
        bucket.reset()


async def require_admin(request: Request) -> None:
    """
    FastAPI dependency for owner-only endpoints. Without ADMIN_TOKEN set they
    answer 404, as if they didn't exist. 10 wrong tokens per IP per hour, then 429.
    """
    import hmac
    from core.config import settings

    expected = settings.ADMIN_TOKEN
    if not expected:
        raise HTTPException(status_code=404, detail="Not Found")
    ip = ip_of(request)
    wait = ADMIN_FAILS_IP.retry_after(ip)
    if wait:
        raise _too_many(wait, "Too many wrong admin tokens.")
    given = (request.headers.get("authorization") or "").removeprefix("Bearer ").strip()
    if not hmac.compare_digest(given.encode(), expected.encode()):
        ADMIN_FAILS_IP.hit(ip)
        raise HTTPException(status_code=404, detail="Not Found")
