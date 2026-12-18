from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Create an isolated temporary SQLite database and TestClient for each test."""
    test_db_path = tmp_path / "test_support.db"
    monkeypatch.setattr(db, "DB_PATH", test_db_path)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    with TestClient(app) as test_client:
        yield test_client


def test_health_check(client: TestClient):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_knowledge_intent_returns_policy(client: TestClient):
    payload = {
        "session_id": "test-sess-1",
        "customer_email": "sara@example.com",
        "message": "What is your refund policy?",
    }
    response = client.post("/chat", json=payload)
    assert response.status_code == 200

    data = response.json()
    assert data["intent"] == "knowledge"
    assert data["agent_used"] == "knowledge_agent"
    assert data["requires_approval"] is False
    assert data["pending_approval"] is None
    assert "14 days" in data["reply"]


def test_action_upgrade_plan_human_in_the_loop_approve(client: TestClient):
    # 1. Request a sensitive action (plan upgrade)
    chat_payload = {
        "session_id": "test-sess-2",
        "customer_email": "sara@example.com",
        "message": "Please upgrade my plan to Pro",
    }
    chat_res = client.post("/chat", json=chat_payload)
    assert chat_res.status_code == 200

    chat_data = chat_res.json()
    assert chat_data["intent"] == "action"
    assert chat_data["agent_used"] == "action_agent"
    assert chat_data["requires_approval"] is True
    assert chat_data["pending_approval"] is not None

    approval_id = chat_data["pending_approval"]["approval_id"]
    assert chat_data["pending_approval"]["payload"]["new_plan"] == "Pro"

    # 2. Verify customer plan has NOT changed yet before human approval
    before_customer = client.get("/customers/sara@example.com").json()
    assert before_customer["plan_name"] == "Starter"

    # 3. Approve the pending action
    approve_res = client.post(
        "/approve",
        json={"approval_id": approval_id, "approved": True},
    )
    assert approve_res.status_code == 200
    approve_data = approve_res.json()
    assert approve_data["status"] == "approved"
    assert approve_data["updated_record"]["plan_name"] == "Pro"

    # 4. Verify customer plan is now updated in DB
    after_customer = client.get("/customers/sara@example.com").json()
    assert after_customer["plan_name"] == "Pro"

    # 5. Re-approving the same request should fail with 400
    duplicate_res = client.post(
        "/approve",
        json={"approval_id": approval_id, "approved": True},
    )
    assert duplicate_res.status_code == 400


def test_action_upgrade_plan_rejected(client: TestClient):
    chat_res = client.post(
        "/chat",
        json={
            "session_id": "test-sess-3",
            "customer_email": "sara@example.com",
            "message": "Upgrade my plan to Enterprise",
        },
    )
    approval_id = chat_res.json()["pending_approval"]["approval_id"]

    reject_res = client.post(
        "/approve",
        json={"approval_id": approval_id, "approved": False},
    )
    assert reject_res.status_code == 200
    assert reject_res.json()["status"] == "rejected"

    # Plan remains unchanged
    customer = client.get("/customers/sara@example.com").json()
    assert customer["plan_name"] == "Starter"


def test_escalation_creates_high_priority_ticket(client: TestClient):
    chat_res = client.post(
        "/chat",
        json={
            "session_id": "test-sess-4",
            "customer_email": "sara@example.com",
            "message": "This is ridiculous, I want a human agent immediately!",
        },
    )
    assert chat_res.status_code == 200
    data = chat_res.json()
    assert data["intent"] == "escalation"
    assert data["agent_used"] == "escalation_agent"

    tickets = client.get("/tickets").json()
    assert len(tickets) == 1
    assert tickets[0]["priority"] == "high"
    assert tickets[0]["customer_email"] == "sara@example.com"


def test_approve_nonexistent_id_returns_404(client: TestClient):
    res = client.post("/approve", json={"approval_id": 9999, "approved": True})
    assert res.status_code == 404