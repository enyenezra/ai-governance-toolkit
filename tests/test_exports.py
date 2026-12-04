import secrets

import pytest
from fastapi.testclient import TestClient

from aigovkit.api import get_inventory
from main import app

MODEL_CARD = {
    "system_name": "Ticket Helper",
    "version": "1.2.0",
    "provider": "Support Platform",
    "purpose": "Summarise support tickets for agents.",
    "intended_users": "Support agents working on customer cases.",
    "out_of_scope": "Making final decisions on refunds.\nDiagnosing medical issues.",
    "data_handling": "Ticket text is processed in-region and retained 30 days.",
    "evaluation_summary": "92% summary accuracy on a 2,000-ticket evaluation.",
    "limitations": "Struggles with non-English tickets.\nMay omit nuanced sentiment.",
    "oversight": "Agents review every summary before replying.",
    "transparency_statement": "Customers are told AI assists with case handling.",
}


class FakeStore:
    def __init__(self):
        self.audits = []

    def record_audit(self, action, resource_type, resource_id):
        self.audits.append(
            {
                "action": action,
                "resource_type": resource_type,
                "resource_id": resource_id,
            }
        )


@pytest.fixture
def store():
    return FakeStore()


@pytest.fixture
def client(monkeypatch, store):
    key = secrets.token_urlsafe(32)
    monkeypatch.setenv("AIGOVKIT_API_KEY", key)
    monkeypatch.delenv("AIGOVKIT_TENANTS", raising=False)
    monkeypatch.setitem(app.dependency_overrides, get_inventory, lambda: store)
    yield TestClient(app, headers={"X-API-Key": key})
    app.dependency_overrides.pop(get_inventory, None)


def test_lists_templates(client):
    body = client.get("/v1/export-templates").json()
    assert body["count"] == len(body["templates"]) == 3
    ids = {template["id"] for template in body["templates"]}
    assert ids == {"acceptable-use-policy", "vendor-questionnaire", "model-card"}


def test_generates_model_card_markdown(client, store):
    response = client.post("/v1/exports/model-card", json={"values": MODEL_CARD})
    assert response.status_code == 200
    body = response.json()
    assert body["filename"] == "model-card-transparency-notice.md"
    assert body["format"] == "markdown"
    assert "Ticket Helper" in body["markdown"]
    assert "- Struggles with non-English tickets." in body["markdown"]
    assert "AI Governance Toolkit" in body["markdown"]
    assert store.audits == [
        {
            "action": "export.generated",
            "resource_type": "export_template",
            "resource_id": "model-card",
        }
    ]


def test_escape_html_so_pasted_markup_cannot_reach_a_renderer(client):
    values = MODEL_CARD | {
        "system_name": "<script>alert(1)</script>",
        "purpose": "Summarise <b>tickets</b> & attachments.",
        "limitations": "<img src=x onerror=alert(1)>\nPlain limitation.",
    }
    response = client.post("/v1/exports/model-card", json={"values": values})
    assert response.status_code == 200
    markdown = response.json()["markdown"]
    assert "<script>" not in markdown
    assert "<b>" not in markdown
    assert "<img" not in markdown
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in markdown
    assert "&lt;b&gt;tickets&lt;/b&gt; &amp; attachments." in markdown
    assert "- &lt;img src=x onerror=alert(1)&gt;" in markdown


def test_missing_required_fields_are_listed(client, store):
    values = {key: value for key, value in MODEL_CARD.items() if key != "oversight"}
    response = client.post("/v1/exports/model-card", json={"values": values})
    assert response.status_code == 422
    assert response.json()["detail"]["missing"] == ["oversight"]
    assert store.audits == []


def test_unknown_field_is_rejected(client, store):
    response = client.post(
        "/v1/exports/model-card", json={"values": MODEL_CARD | {"typo": "x"}}
    )
    assert response.status_code == 422
    assert response.json()["detail"]["unknown"] == ["typo"]
    assert store.audits == []


def test_unknown_template_returns_404(client, store):
    assert (
        client.post(
            "/v1/exports/not-a-template", json={"values": {"a": "b"}}
        ).status_code
        == 404
    )
    assert store.audits == []


def test_requires_authentication(monkeypatch):
    monkeypatch.setenv("AIGOVKIT_API_KEY", secrets.token_urlsafe(32))
    monkeypatch.delenv("AIGOVKIT_TENANTS", raising=False)
    assert TestClient(app).get("/v1/export-templates").status_code == 401
