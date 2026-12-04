import base64
import binascii
import re
import secrets
import zlib

import pytest
from fastapi.testclient import TestClient

from aigovkit.api import get_inventory
from aigovkit.exports import _pdf_elements, _pdf_text, render_pdf
from aigovkit.pdf_limits import PDF_MAX_CHARS, PDF_MAX_LINES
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

TEMPLATE_VALUES = {
    "acceptable-use-policy": {
        "organisation": "Acme Ltd",
        "effective_date": "1 March 2027",
        "owner": "Head of Risk",
        "approved_tools": "Copilot\nChatGPT Enterprise",
        "prohibited_uses": "Entering customer records",
        "data_rules": "Classify data before sharing",
    },
    "vendor-questionnaire": {
        "organisation": "Acme Ltd",
        "vendor_name": "Acme Vendor",
        "service_description": "Ticket triage",
        "data_categories": "Support tickets",
        "hosting_locations": "EU",
        "training_use": "No training",
        "subprocessors": "Acme Hosting",
        "security_certifications": "ISO 27001",
        "incident_notice": "24 hours",
    },
    "model-card": MODEL_CARD,
}


def _inflated_streams(payload: bytes) -> bytes:
    """Decode ReportLab's content streams so the PDF text can be asserted.

    ReportLab compresses page content with ASCII85 plus Flate; a plain Flate
    stream is accepted as a fallback in case the encoder changes.
    """
    chunks = []
    for match in re.finditer(rb"stream\r?\n", payload):
        start = match.end()
        raw = payload[start : payload.find(b"endstream", start)].strip()
        try:
            chunks.append(zlib.decompress(base64.a85decode(raw.removesuffix(b"~>"))))
        except (binascii.Error, ValueError, zlib.error):
            try:
                chunks.append(zlib.decompress(raw))
            except zlib.error:
                continue
    return b"\n".join(chunks)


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
    # The Markdown contract is unchanged by the PDF format.
    assert set(body) == {"template_id", "format", "filename", "markdown"}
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


def test_generates_model_card_pdf(client, store):
    response = client.post(
        "/v1/exports/model-card", json={"values": MODEL_CARD, "format": "pdf"}
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF-")
    assert response.headers["content-disposition"] == (
        'attachment; filename="model-card-transparency-notice.pdf"'
    )
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "no-store"
    assert store.audits == [
        {
            "action": "export.generated",
            "resource_type": "export_template",
            "resource_id": "model-card",
        }
    ]


def test_unknown_export_format_is_rejected(client, store):
    response = client.post(
        "/v1/exports/model-card", json={"values": MODEL_CARD, "format": "docx"}
    )
    assert response.status_code == 422
    assert store.audits == []


def test_pdf_rejects_unknown_and_missing_fields(client, store):
    unknown = client.post(
        "/v1/exports/model-card",
        json={"values": MODEL_CARD | {"typo": "x"}, "format": "pdf"},
    )
    assert unknown.status_code == 422
    assert unknown.json()["detail"]["unknown"] == ["typo"]
    values = {key: value for key, value in MODEL_CARD.items() if key != "oversight"}
    missing = client.post(
        "/v1/exports/model-card", json={"values": values, "format": "pdf"}
    )
    assert missing.status_code == 422
    assert missing.json()["detail"]["missing"] == ["oversight"]
    assert store.audits == []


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


@pytest.mark.parametrize(
    ("template_id", "known"),
    [
        ("acceptable-use-policy", b"Acme Ltd"),
        ("vendor-questionnaire", b"Acme Vendor"),
        ("model-card", b"Ticket Helper"),
    ],
)
def test_each_template_renders_a_pdf_with_title_metadata(
    client, store, template_id, known
):
    response = client.post(
        f"/v1/exports/{template_id}",
        json={"values": TEMPLATE_VALUES[template_id], "format": "pdf"},
    )
    assert response.status_code == 200
    assert response.content.startswith(b"%PDF-")
    assert b"/Title (AI Governance Toolkit export)" in response.content
    assert known in _inflated_streams(response.content)
    assert store.audits == [
        {
            "action": "export.generated",
            "resource_type": "export_template",
            "resource_id": template_id,
        }
    ]


def test_inline_markup_keeps_submitted_text_escaped():
    assert _pdf_text("A & B") == "A &amp; B"
    assert _pdf_text("**bold**") == "<b>bold</b>"
    assert _pdf_text("*italic*") == "<i>italic</i>"
    assert _pdf_text("**Version:** 1.2.0") == "<b>Version:</b> 1.2.0"
    assert _pdf_text("_Not specified._") == "<i>Not specified.</i>"
    assert (
        _pdf_text("*Generated by AI Governance Toolkit.*")
        == "<i>Generated by AI Governance Toolkit.</i>"
    )
    # A submitted entity is unescaped once and escaped again, so it stays text.
    assert _pdf_text("&lt;b&gt;") == "&lt;b&gt;"
    assert _pdf_text("&lt;b&gt;bold&lt;/b&gt;") == "&lt;b&gt;bold&lt;/b&gt;"
    assert _pdf_text("2 * 3") == "2 * 3"


def test_horizontal_rule_line_renders_as_a_rule():
    elements = _pdf_elements("---")
    assert [type(element).__name__ for element in elements] == ["HRFlowable"]


def test_pdf_renderer_rejects_documents_over_the_size_limits():
    with pytest.raises(ValueError, match="character limit"):
        render_pdf("a" * (PDF_MAX_CHARS + 1))
    with pytest.raises(ValueError, match="line limit"):
        render_pdf("\n".join(["line"] * (PDF_MAX_LINES + 1)))


def test_oversized_pdf_is_rejected_without_an_audit_row(client, store, monkeypatch):
    def oversized(markdown):
        raise ValueError("document is too large")

    monkeypatch.setattr("aigovkit.exports.render_pdf", oversized)
    response = client.post(
        "/v1/exports/model-card", json={"values": MODEL_CARD, "format": "pdf"}
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "Export is too large to render as PDF."
    assert store.audits == []


def test_oversized_markdown_is_rejected_without_an_audit_row(
    client, store, monkeypatch
):
    def reject(_text):
        raise ValueError("too large")

    monkeypatch.setattr("aigovkit.exports.enforce_export_limits", reject)
    response = client.post("/v1/exports/model-card", json={"values": MODEL_CARD})
    assert response.status_code == 422
    assert response.json()["detail"] == "Export is too large."
    assert store.audits == []


def test_failed_pdf_render_records_no_audit(client, store, monkeypatch):
    def broken(markdown):
        raise RuntimeError("renderer failed")

    monkeypatch.setattr("aigovkit.exports.render_pdf", broken)
    with pytest.raises(RuntimeError):
        client.post(
            "/v1/exports/model-card", json={"values": MODEL_CARD, "format": "pdf"}
        )
    assert store.audits == []
