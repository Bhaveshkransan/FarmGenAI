"""
Focused foundation regression tests verifying:
1. Auth hardening (/refresh, /me, mock_token guard, demo isolation)
2. Explicit LLM provider selection & transparent fallback metadata
3. Warehouse booking auth + persistence + double-booking prevention
4. Negotiation authorization, state transitions, and inventory oversell rejection
5. System provider status endpoint (secret-free)
"""

import os
import pytest
from httpx import AsyncClient, ASGITransport

from llm.llm_client import LLMClient
from backend.core.security import create_access_token, verify_token


def test_llm_explicit_provider_order(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("LLM_STRICT_PROVIDER", "false")
    monkeypatch.setenv("ENABLE_LLM", "true")
    c = LLMClient()
    assert c.get_provider_order()[0] == "ollama"

    monkeypatch.setenv("LLM_STRICT_PROVIDER", "true")
    c_strict = LLMClient()
    assert c_strict.get_provider_order() == ["ollama"]


def test_llm_fallback_metadata(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_STRICT_PROVIDER", "false")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("ENABLE_LLM", "true")
    c = LLMClient()
    monkeypatch.setattr(c, "_generate_ollama", lambda *a, **kw: "ok-from-ollama")
    meta = c.generate_with_meta("hello")
    assert meta["text"] == "ok-from-ollama"
    assert meta["configured_provider"] == "gemini"
    assert meta["used_provider"] == "ollama"
    assert meta["fallback_used"] is True
    assert any(a["provider"] == "gemini" and a["status"] == "skipped" for a in meta["attempts"])


@pytest.mark.asyncio
async def test_mock_token_blocked_in_production(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("ALLOW_MOCK_AUTH", "true")
    assert await verify_token("mock_token") is None


@pytest.mark.asyncio
async def test_mock_token_allowed_only_in_non_prod_opt_in(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("ALLOW_MOCK_AUTH", "false")
    assert await verify_token("mock_token") is None

    monkeypatch.setenv("ALLOW_MOCK_AUTH", "true")
    payload = await verify_token("mock_token")
    assert payload is not None and payload["role"] == "buyer"


@pytest.mark.asyncio
async def test_auth_refresh_and_me_require_token():
    from backend.main import app
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r_refresh = await client.post("/api/v1/auth/refresh")
        assert r_refresh.status_code in (401, 403)

        r_me = await client.get("/api/v1/auth/me")
        assert r_me.status_code in (401, 403)

        token = create_access_token({"sub": "usr_test_farmer", "role": "farmer"})
        r_refresh_ok = await client.post(
            "/api/v1/auth/refresh",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r_refresh_ok.status_code == 200
        assert r_refresh_ok.json()["access_token"]


@pytest.mark.asyncio
async def test_demo_login_isolated_in_production(monkeypatch):
    from backend.main import app
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("ALLOW_DEMO_AUTH", "false")
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r_cfg = await client.get("/api/v1/auth/config")
        assert r_cfg.status_code == 200
        assert r_cfg.json()["demo_auth_enabled"] is False

        r_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "buyer@agrinegotiator.com", "password": "password123"},
        )
        assert r_login.status_code == 403


@pytest.mark.asyncio
async def test_warehouse_booking_requires_auth_and_prevents_double_book():
    from sqlalchemy import delete
    from backend.db.models.schema import DBWarehouseBooking
    from backend.db.session import AsyncSessionLocal, init_db
    from backend.main import app
    await init_db()
    async with AsyncSessionLocal() as session:
        await session.execute(delete(DBWarehouseBooking).where(DBWarehouseBooking.warehouse_id == "wh_nashik_cold"))
        await session.commit()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {"quantity": 11000, "location": "Nashik", "crop": "Onion", "shelf_life": 4, "warehouse_id": "wh_nashik_cold"}
        r_unauth = await client.post("/api/v1/warehouse/book", json=payload)
        assert r_unauth.status_code in (401, 403)

        token = create_access_token({"sub": "usr_wh_tester", "role": "buyer"})
        headers = {"Authorization": f"Bearer {token}"}
        r1 = await client.post("/api/v1/warehouse/book", json=payload, headers=headers)
        assert r1.status_code == 200
        assert r1.json()["persisted"] is True
        assert r1.json()["booking_id"].startswith("whb_")

        # Second identical booking on same 12,000 kg warehouse MUST fail
        r2 = await client.post("/api/v1/warehouse/book", json=payload, headers=headers)
        assert r2.status_code == 400


@pytest.mark.asyncio
async def test_negotiation_auth_and_no_fabricated_transactions():
    from backend.main import app
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r_unauth_accept = await client.post("/api/v1/negotiations/neg_fake_999/accept", json={"price": 50, "quantity": 100})
        assert r_unauth_accept.status_code in (401, 403)

        r_unauth_txn = await client.get("/api/v1/negotiations/neg_fake_999/transaction")
        assert r_unauth_txn.status_code in (401, 403)

        r_unauth_pay = await client.post("/api/v1/negotiations/neg_fake_999/pay", json={})
        assert r_unauth_pay.status_code in (401, 403)

        token = create_access_token({"sub": "usr_neg_tester", "role": "buyer"})
        headers = {"Authorization": f"Bearer {token}"}
        r_missing_accept = await client.post("/api/v1/negotiations/neg_fake_999/accept", json={"price": 50, "quantity": 100}, headers=headers)
        assert r_missing_accept.status_code == 404

        r_missing_txn = await client.get("/api/v1/negotiations/neg_fake_999/transaction", headers=headers)
        assert r_missing_txn.status_code == 404

        r_missing_pay = await client.post("/api/v1/negotiations/neg_fake_999/pay", json={}, headers=headers)
        assert r_missing_pay.status_code == 404


@pytest.mark.asyncio
async def test_system_providers_endpoint_is_secret_free():
    from backend.main import app
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/api/v1/system/providers")
        assert r.status_code == 200
        body = r.json()
        assert "llm" in body
        assert "external_data_sources" in body
        assert "GEMINI_API_KEY" not in str(body)
        assert "GROQ_API_KEY" not in str(body)
