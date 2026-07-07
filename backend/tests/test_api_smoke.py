"""End-to-end smoke test of the API wiring: health, register, login, me,
create strategy (exercises the engine DSL validation)."""

from __future__ import annotations


async def test_health(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


async def test_register_login_me(client):
    register = await client.post(
        "/api/v1/auth/register",
        json={"email": "trader@example.com", "password": "supersecret1", "full_name": "T"},
    )
    assert register.status_code == 201, register.text
    body = register.json()
    assert body["success"] is True
    assert body["data"]["email"] == "trader@example.com"

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "trader@example.com", "password": "supersecret1"},
    )
    assert login.status_code == 200, login.text
    tokens = login.json()["data"]
    assert tokens["access_token"] and tokens["refresh_token"]

    me = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["data"]["email"] == "trader@example.com"


async def test_create_strategy_validates_dsl(client):
    await client.post(
        "/api/v1/auth/register",
        json={"email": "s@example.com", "password": "supersecret1"},
    )
    login = await client.post(
        "/api/v1/auth/login", json={"email": "s@example.com", "password": "supersecret1"}
    )
    token = login.json()["data"]["access_token"]
    auth = {"Authorization": f"Bearer {token}"}

    # Valid RSI mean-reversion strategy (docs/04 §4.2).
    valid = {
        "name": "RSI Mean Reversion",
        "description": "buy oversold, sell overbought",
        "rules": {
            "direction": "long_only",
            "indicators": [{"id": "rsi", "instance": "rsi_14", "params": {"period": 14}}],
            "entry": {
                "op": "and",
                "conditions": [
                    {
                        "left": {"type": "indicator", "ref": "rsi_14.rsi"},
                        "op": "<",
                        "right": {"type": "value", "value": 30},
                    }
                ],
            },
            "exit": {
                "op": "or",
                "conditions": [
                    {
                        "left": {"type": "indicator", "ref": "rsi_14.rsi"},
                        "op": ">",
                        "right": {"type": "value", "value": 70},
                    }
                ],
            },
            "risk": {
                "position_sizing": {"type": "percent_equity", "value": 100},
                "stop_loss_pct": 5.0,
            },
        },
    }
    created = await client.post("/api/v1/strategies", json=valid, headers=auth)
    assert created.status_code == 201, created.text

    # Invalid: entry references an undeclared indicator instance -> 422 from engine.
    invalid = {
        "name": "Broken",
        "rules": {
            **valid["rules"],
            "entry": {
                "op": "and",
                "conditions": [
                    {
                        "left": {"type": "indicator", "ref": "ema_999.ema"},
                        "op": "<",
                        "right": {"type": "value", "value": 30},
                    }
                ],
            },
        },
    }
    rejected = await client.post("/api/v1/strategies", json=invalid, headers=auth)
    assert rejected.status_code == 422, rejected.text
