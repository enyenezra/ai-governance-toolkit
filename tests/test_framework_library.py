import secrets

import pytest
from fastapi.testclient import TestClient

from aigovkit.framework_library import DOCUMENTS, summarise
from main import app


@pytest.fixture
def client(monkeypatch):
    key = secrets.token_urlsafe(32)
    monkeypatch.setenv("AIGOVKIT_API_KEY", key)
    monkeypatch.delenv("AIGOVKIT_TENANTS", raising=False)
    return TestClient(app, headers={"X-API-Key": key})


def test_requires_authentication(monkeypatch):
    monkeypatch.setenv("AIGOVKIT_API_KEY", secrets.token_urlsafe(32))
    monkeypatch.delenv("AIGOVKIT_TENANTS", raising=False)
    assert TestClient(app).get("/v1/framework-library").status_code == 401


def test_lists_curated_library(client):
    body = client.get("/v1/framework-library").json()
    assert body["count"] == len(body["documents"]) == 7
    assert body["disclaimer"]
    slugs = {document["slug"] for document in body["documents"]}
    assert {
        "eu-ai-act",
        "nist-ai-rmf",
        "nist-genai-profile",
        "owasp-llm-top-10",
        "iso-iec-42001",
        "us-eo-14110",
        "uk-ico-ai-guidance",
    } == slugs
    for document in body["documents"]:
        assert document["requirement_count"] >= 3
        assert document["checklist_count"] >= 4


def test_filters_narrow_results(client):
    assert [
        doc["slug"]
        for doc in client.get(
            "/v1/framework-library", params={"jurisdiction": "eu"}
        ).json()["documents"]
    ] == ["eu-ai-act"]
    assert [
        doc["slug"]
        for doc in client.get(
            "/v1/framework-library", params={"doc_type": "security_standard"}
        ).json()["documents"]
    ] == ["owasp-llm-top-10"]
    unacceptable = client.get(
        "/v1/framework-library", params={"risk_category": "unacceptable"}
    ).json()["documents"]
    assert {doc["slug"] for doc in unacceptable} == {
        "eu-ai-act",
        "nist-ai-rmf",
        "nist-genai-profile",
        "iso-iec-42001",
    }
    assert [
        doc["slug"]
        for doc in client.get("/v1/framework-library", params={"q": "owasp"}).json()[
            "documents"
        ]
    ] == ["owasp-llm-top-10"]


def test_library_content_is_internally_consistent():
    slugs = [doc.slug for doc in DOCUMENTS]
    assert len(slugs) == len(set(slugs))
    for doc in DOCUMENTS:
        requirement_ids = [requirement.id for requirement in doc.requirements]
        assert len(requirement_ids) == len(set(requirement_ids)), doc.slug
        checklist_ids = [item.id for item in doc.checklist]
        assert len(checklist_ids) == len(set(checklist_ids)), doc.slug
        for item in doc.checklist:
            if item.requirement_id is not None:
                assert item.requirement_id in requirement_ids, (doc.slug, item.id)
        summary = summarise(doc)
        assert summary.requirement_count == len(doc.requirements), doc.slug
        assert summary.checklist_count == len(doc.checklist), doc.slug


def test_rescinded_status_is_exposed(client):
    document = client.get("/v1/framework-library/us-eo-14110").json()["document"]
    assert document["status"] == "rescinded"
    assert document["note"]


def test_unknown_slug_returns_404(client):
    assert client.get("/v1/framework-library/unknown-doc").status_code == 404
