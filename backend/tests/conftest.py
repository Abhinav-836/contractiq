"""
Test setup: a throwaway SQLite database per test session, built through the
real migrations (not create_all), and the mock LLM so nothing calls out.
Set before any app module is imported, because settings are read at import.
"""
import os
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="contractiq-tests-")
# Default: a fresh SQLite file. Set TEST_DATABASE_URL to an EMPTY Postgres database
# to run the same tests against Postgres.
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite+aiosqlite:///{_tmp}/test.db"
os.environ["LLM_PROVIDER"] = "mock"
os.environ["APP_ENV"] = "development"
os.environ["SEED_DEV_USER"] = "false"
# Seal signed PDFs, but don't call the public timestamp service from tests.
os.environ["PDF_TIMESTAMP_URL"] = ""
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx  # noqa: E402
import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402

from apps.api.main import app  # noqa: E402
from db.session import AsyncSessionLocal, engine, init_db  # noqa: E402


@pytest_asyncio.fixture(scope="session", loop_scope="session", autouse=True)
async def database():
    await init_db()
    yield
    await engine.dispose()


@pytest.fixture(autouse=True)
def _reset_rate_limits(monkeypatch):
    """
    All tests share one client IP and create many users, so per-IP limits are
    lifted here; tests/test_rate_limits.py turns them back on.
    """
    from core import rate_limit as rl
    rl.reset_all()
    for bucket in (rl.LOGIN_IP, rl.REGISTER_IP, rl.FORGOT_IP, rl.RESET_IP, rl.GOOGLE_IP):
        monkeypatch.setattr(bucket, "limit", 1_000_000)
    yield


@pytest_asyncio.fixture(loop_scope="session")
async def client():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest_asyncio.fixture(loop_scope="session")
async def db():
    async with AsyncSessionLocal() as session:
        yield session


_counter = {"n": 0}


class User:
    """A registered user with helpers that send their token (and optional workspace)."""

    def __init__(self, client: httpx.AsyncClient, user_id: str, token: str, name: str):
        self.client, self.id, self.token, self.name = client, user_id, token, name

    def headers(self, workspace_id: str | None = None) -> dict:
        h = {"Authorization": f"Bearer {self.token}"}
        if workspace_id:
            h["X-Workspace-Id"] = workspace_id
        return h

    async def get(self, url, ws=None, **kw):
        return await self.client.get(url, headers=self.headers(ws), **kw)

    async def post(self, url, ws=None, **kw):
        return await self.client.post(url, headers=self.headers(ws), **kw)

    async def patch(self, url, ws=None, **kw):
        return await self.client.patch(url, headers=self.headers(ws), **kw)

    async def delete(self, url, ws=None, **kw):
        return await self.client.delete(url, headers=self.headers(ws), **kw)

    async def personal_workspace_id(self) -> str:
        r = await self.get("/api/v1/workspaces")
        return next(w["id"] for w in r.json() if w["is_personal"])


@pytest.fixture
def make_user(client):
    async def _make(name: str = "User", verified: bool = True) -> User:
        _counter["n"] += 1
        email = f"{name.lower()}{_counter['n']}@example.com"
        r = await client.post(
            "/api/v1/auth/register", json={"email": email, "name": name, "password": "password123"}
        )
        assert r.status_code == 201, r.text
        body = r.json()
        if verified:  # most tests aren't about email confirmation
            from datetime import datetime, timezone
            from sqlalchemy import update
            from modules.users.models import User as UserRow
            async with AsyncSessionLocal() as db:
                await db.execute(update(UserRow).where(UserRow.id == body["user"]["id"])
                                 .values(email_verified_at=datetime.now(timezone.utc)))
                await db.commit()
            # …and drop the confirmation email signup sent, so outbox counts stay about the test
            from modules.notifications import mailer
            mailer.OUTBOX[:] = [m for m in mailer.OUTBOX
                                if not (m["to"] == email and m["subject"].startswith("Confirm your email"))]
        return User(client, body["user"]["id"], body["access_token"], name)

    return _make
