"""Sign-in endpoints refuse floods: password guessing and sign-up spam."""
import pytest

from core import rate_limit as rl

pytestmark = pytest.mark.asyncio(loop_scope="session")


async def test_wrong_passwords_lock_the_account_for_a_while(client):
    email = "ratelimit-owner@example.com"
    r = await client.post("/api/v1/auth/register", json={"email": email, "name": "Owner", "password": "CorrectHorse9!"})
    assert r.status_code == 201, r.text

    for _ in range(rl.LOGIN_FAILS_EMAIL.limit):
        r = await client.post("/api/v1/auth/login", json={"email": email, "password": "wrong-password-1"})
        assert r.status_code == 401

    # Even the right password waits now, so guessing can't continue
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": "CorrectHorse9!"})
    assert r.status_code == 429
    assert "Retry-After" in r.headers


async def test_a_good_login_clears_earlier_mistakes(client):
    email = "ratelimit-typo@example.com"
    await client.post("/api/v1/auth/register", json={"email": email, "name": "Typo", "password": "CorrectHorse9!"})
    for _ in range(rl.LOGIN_FAILS_EMAIL.limit - 1):
        await client.post("/api/v1/auth/login", json={"email": email, "password": "nope-nope-1"})
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": "CorrectHorse9!"})
    assert r.status_code == 200
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": "nope-nope-1"})
    assert r.status_code == 401  # counter was reset, not 429


async def test_signups_per_network_are_capped(client, monkeypatch):
    monkeypatch.setattr(rl.REGISTER_IP, "limit", 5)
    for i in range(rl.REGISTER_IP.limit):
        r = await client.post("/api/v1/auth/register",
                              json={"email": f"spam{i}@example.com", "name": "Spam", "password": "CorrectHorse9!"})
        assert r.status_code == 201, r.text
    r = await client.post("/api/v1/auth/register",
                          json={"email": "spam-extra@example.com", "name": "Spam", "password": "CorrectHorse9!"})
    assert r.status_code == 429


async def test_window_expires():
    w = rl.SlidingWindow(2, 60)
    assert w.hit("a") is None and w.hit("a") is None
    assert w.hit("a") is not None
    w._hits["a"] = type(w._hits["a"])([t - 61 for t in w._hits["a"]])
    assert w.hit("a") is None


async def test_llm_status_is_owner_only(client, monkeypatch):
    from core.config import settings
    monkeypatch.setattr(settings, "ADMIN_TOKEN", "")
    assert (await client.get("/api/v1/llm/status")).status_code == 404

    monkeypatch.setattr(settings, "ADMIN_TOKEN", "owner-secret")
    assert (await client.get("/api/v1/llm/status")).status_code == 404
    assert (await client.get("/api/v1/llm/status", headers={"Authorization": "Bearer nope"})).status_code == 404
    r = await client.get("/api/v1/llm/status", headers={"Authorization": "Bearer owner-secret"})
    assert r.status_code == 200 and "primary" in r.json()

    # Health no longer tells strangers which AI model is used
    h = (await client.get("/health")).json()
    assert h["status"] == "healthy" and "llm_model" not in h and "environment" not in h


async def test_admin_token_guessing_is_locked(client, monkeypatch):
    from core.config import settings
    monkeypatch.setattr(settings, "ADMIN_TOKEN", "owner-secret")
    for _ in range(rl.ADMIN_FAILS_IP.limit):
        await client.get("/api/v1/llm/status", headers={"Authorization": "Bearer guess"})
    r = await client.get("/api/v1/llm/status", headers={"Authorization": "Bearer owner-secret"})
    assert r.status_code == 429
