import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch
import json
import time

from bot import app, contexts, conversations

client = TestClient(app)

@pytest.fixture(autouse=True)
def run_around_tests():
    contexts.clear()
    conversations.clear()
    yield
    pass

def test_healthz():
    response = client.get("/v1/healthz")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "uptime_seconds" in data
    assert data["contexts_loaded"] == {"category": 0, "merchant": 0, "customer": 0, "trigger": 0}

def test_metadata():
    response = client.get("/v1/metadata")
    assert response.status_code == 200
    data = response.json()
    assert data["team_name"] == "Antigravity Vera"
    assert "submitted_at" in data

def test_push_context_success():
    payload = {
        "scope": "category",
        "context_id": "dentists",
        "version": 1,
        "payload": {"slug": "dentists"},
        "delivered_at": "2026-04-26T10:00:00Z"
    }
    response = client.post("/v1/context", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["accepted"] is True
    assert "ack_id" in data
    
    h_resp = client.get("/v1/healthz")
    assert h_resp.json()["contexts_loaded"]["category"] == 1

def test_push_context_stale_version():
    payload_v2 = {
        "scope": "category",
        "context_id": "dentists",
        "version": 2,
        "payload": {"slug": "dentists"},
        "delivered_at": "2026-04-26T10:00:00Z"
    }
    client.post("/v1/context", json=payload_v2)
    
    payload_v1 = {**payload_v2, "version": 1}
    response = client.post("/v1/context", json=payload_v1)
    assert response.status_code == 200
    data = response.json()
    assert data["accepted"] is False
    assert data["reason"] == "stale_version"
    assert data["current_version"] == 2

def test_push_context_overwrite_version():
    payload_v1 = {
        "scope": "category",
        "context_id": "dentists",
        "version": 1,
        "payload": {"slug": "dentists", "data": "old"},
        "delivered_at": "2026-04-26T10:00:00Z"
    }
    client.post("/v1/context", json=payload_v1)
    
    payload_v2 = {
        "scope": "category",
        "context_id": "dentists",
        "version": 2,
        "payload": {"slug": "dentists", "data": "new"},
        "delivered_at": "2026-04-26T10:05:00Z"
    }
    response = client.post("/v1/context", json=payload_v2)
    assert response.status_code == 200
    assert response.json()["accepted"] is True
    
    assert contexts[("category", "dentists")]["payload"]["data"] == "new"

def test_push_context_invalid_payload():
    payload = {
        "scope": "category",
        "context_id": "dentists",
        "payload": {},
        "delivered_at": "2026-04-26T10:00:00Z"
    }
    response = client.post("/v1/context", json=payload)
    assert response.status_code == 422 

@patch('bot.compose_message')
def test_tick_empty_triggers(mock_compose):
    response = client.post("/v1/tick", json={"now": "2026-04-26T10:00:00Z", "available_triggers": []})
    assert response.status_code == 200
    assert response.json()["actions"] == []
    mock_compose.assert_not_called()

@patch('bot.compose_message')
def test_tick_missing_merchant(mock_compose):
    client.post("/v1/context", json={
        "scope": "trigger", "context_id": "trg_1", "version": 1,
        "payload": {"merchant_id": "missing_merchant"}, "delivered_at": "2026-04-26T10:00:00Z"
    })
    
    response = client.post("/v1/tick", json={"now": "2026-04-26T10:00:00Z", "available_triggers": ["trg_1"]})
    assert response.status_code == 200
    assert response.json()["actions"] == []
    mock_compose.assert_not_called()

@patch('bot.compose_message')
def test_tick_valid_trigger_invokes_composer(mock_compose):
    mock_compose.return_value = {
        "body": "Mock body",
        "cta": "binary_yes_stop",
        "send_as": "vera",
        "rationale": "Mock rationale"
    }
    
    client.post("/v1/context", json={"scope": "category", "context_id": "dentists", "version": 1, "payload": {"slug": "dentists"}, "delivered_at": "2026-04-26T10:00:00Z"})
    client.post("/v1/context", json={"scope": "merchant", "context_id": "m1", "version": 1, "payload": {"category_slug": "dentists", "identity": {"name": "Test"}}, "delivered_at": "2026-04-26T10:00:00Z"})
    client.post("/v1/context", json={"scope": "trigger", "context_id": "trg_1", "version": 1, "payload": {"merchant_id": "m1", "suppression_key": "sk1"}, "delivered_at": "2026-04-26T10:00:00Z"})
    
    response = client.post("/v1/tick", json={"now": "2026-04-26T10:00:00Z", "available_triggers": ["trg_1"]})
    assert response.status_code == 200
    actions = response.json()["actions"]
    assert len(actions) == 1
    assert actions[0]["body"] == "Mock body"
    assert actions[0]["conversation_id"] == "conv_m1_trg_1"
    
    assert len(conversations["conv_m1_trg_1"]) == 1
    assert conversations["conv_m1_trg_1"][0]["role"] == "vera"

@patch('bot.generate_reply')
def test_reply_routing_and_history(mock_generate):
    mock_generate.return_value = {
        "action": "send",
        "body": "Next step.",
        "cta": "open_ended",
        "rationale": "test"
    }
    
    payload = {
        "conversation_id": "conv_1",
        "from_role": "merchant",
        "message": "Yes let's do it",
        "received_at": "2026-04-26T10:00:00Z",
        "turn_number": 2
    }
    
    response = client.post("/v1/reply", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["action"] == "send"
    
    history = conversations["conv_1"]
    assert len(history) == 2
    assert history[0]["role"] == "merchant"
    assert history[1]["role"] == "vera"
    assert history[1]["msg"] == "Next step."

@patch('bot.generate_reply')
def test_reply_exception_fallback(mock_generate):
    mock_generate.side_effect = Exception("LLM overloaded")
    
    payload = {
        "conversation_id": "conv_err",
        "from_role": "merchant",
        "message": "Hello",
        "received_at": "2026-04-26T10:00:00Z",
        "turn_number": 1
    }
    
    response = client.post("/v1/reply", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["action"] == "end"
