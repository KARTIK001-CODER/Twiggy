from pathlib import Path
from types import SimpleNamespace
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.catalog import Restaurant
from app.services.dataset_importer import import_dataset


def _ensure_dataset(db: Session) -> None:
    if (db.scalar(select(func.count()).select_from(Restaurant)) or 0) >= 120:
        return
    data_dir = Path(__file__).resolve().parents[2] / "twiggy_genie_v1"
    import_dataset(db=db, data_dir=data_dir, fmt="json")


def test_cookie_auth_profile_update_and_sse_stream(
    client: TestClient, db_session: Session, monkeypatch
) -> None:
    _ensure_dataset(db_session)
    import app.agent.nodes.planner as planner_mod

    class _StreamStubLLM:
        async def ainvoke(self, _msgs):
            return SimpleNamespace(
                tool_calls=[{"name": "search_restaurants", "args": {"city": "Bengaluru", "is_open": True}}],
                content="",
            )

    monkeypatch.setattr(planner_mod, "_build_groq_llm", lambda: _StreamStubLLM())

    email = f"cookie_{uuid.uuid4()}@example.com"
    reg = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123",
            "full_name": "Cookie User",
            "diet_preference": "veg",
            "allergens": ["peanut"],
            "default_city": "Bengaluru",
            "default_budget_inr": 600,
        },
    )
    assert reg.status_code == 201
    assert "twiggy_access_token" in reg.cookies

    # Cookie-authenticated /auth/me and PATCH /auth/me (no Authorization header)
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == email

    upd = client.patch(
        "/api/auth/me",
        json={"full_name": "Updated Name", "default_budget_inr": 800, "allergens": ["peanut", "soy"]},
    )
    assert upd.status_code == 200
    assert upd.json()["full_name"] == "Updated Name"
    assert upd.json()["profile"]["default_budget_inr"] == 800

    # SSE stream endpoint
    stream_res = client.post("/api/agent/stream", json={"message": "Find restaurants"})
    assert stream_res.status_code == 200
    assert "text/event-stream" in stream_res.headers["content-type"]
    body = stream_res.text
    assert "event: tool_started" in body
    assert "event: tool_completed" in body
    assert "event: message_delta" in body
    assert "event: done" in body

    # Sessions list & delete
    sessions_res = client.get("/api/agent/sessions")
    assert sessions_res.status_code == 200
    sessions = sessions_res.json()
    assert len(sessions) >= 1

    del_res = client.delete(f"/api/agent/sessions/{sessions[0]['id']}")
    assert del_res.status_code == 200
    assert del_res.json()["status"] == "deleted"

    # Logout clears cookie
    out = client.post("/api/auth/logout")
    assert out.status_code == 200
    assert client.get("/api/auth/me").status_code == 401
