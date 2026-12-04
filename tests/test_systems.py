import json
import os
import secrets
from typing import get_args

import psycopg
import pytest
from fastapi.testclient import TestClient

from aigovkit.api import get_inventory
from aigovkit.audit_exporter import export_filters
from aigovkit.guardrails import Deployment, ProposedRule
from aigovkit.policy_review import Decision
from aigovkit.storage import PostgresInventory
from aigovkit.tenancy import Session
from main import app

ANSWERS = {
    "system_name": "CV screening assistant",
    "system_kind": "third_party_saas",
    "domain": "hr",
    "domain_detail": "Ranks incoming applications for recruiters.",
    "autonomy": "semi_automated",
    "oversight": "none",
    "data_types": ["pii"],
    "affected_persons": "employees",
    "reach": "enterprise",
    "geography": "eu",
    "vendor_involved": True,
    "vendor_retention": "retains_data",
    "prohibited_indicators": [],
    "interacts_with_people": False,
    "generates_synthetic_content": False,
}

DETAILS = {
    "owner": "Talent Acquisition",
    "department": "People",
    "description": "Screens applications for the support team.",
    "vendor_model": "Acme Screener v2",
}

MINIMAL_ANSWERS = {
    **ANSWERS,
    "system_name": "Internal code helper",
    "system_kind": "internal_model",
    "domain": "software_engineering",
    "domain_detail": "",
    "autonomy": "advisory",
    "oversight": "full_review",
    "data_types": ["none"],
    "affected_persons": "employees",
    "reach": "pilot",
    "vendor_involved": False,
    "vendor_retention": "no_vendor_data",
    "interacts_with_people": False,
}

MINIMAL_DETAILS = {
    "owner": "Platform",
    "department": "Engineering",
    "description": "Suggests refactors.",
}


class FakeStore:
    def __init__(self):
        self.docs = {}
        self.audits = []

    def _record(self, action, kind, document_id):
        self.audits.append(
            {"action": action, "resource_type": kind, "resource_id": document_id}
        )

    def put_document(self, kind, document_id, body, *, replace=False, action=None):
        if not replace and (kind, document_id) in self.docs:
            raise AssertionError("duplicate document id")
        self.docs[kind, document_id] = body
        self._record(
            action or (f"{kind}.updated" if replace else f"{kind}.created"),
            kind,
            document_id,
        )

    def put_documents(self, entries):
        # Mirrors the transaction: every row lands or none does.
        for kind, document_id, _body, _action in entries:
            if (kind, document_id) in self.docs:
                raise AssertionError("duplicate document id")
        for kind, document_id, body, action in entries:
            self.docs[kind, document_id] = body
            self._record(action, kind, document_id)

    def update_document(
        self, kind, document_id, body, *, expected_updated_at, action=None
    ):
        # Compare-and-set, matching the single-statement conditional update.
        stored = self.docs.get((kind, document_id))
        if stored is None or stored.get("updated_at") != expected_updated_at:
            return False
        self.docs[kind, document_id] = body
        self._record(action or f"{kind}.updated", kind, document_id)
        return True

    def record_audit(self, action, resource_type, resource_id):
        self._record(action, resource_type, resource_id)

    def get_document(self, kind, document_id):
        return self.docs.get((kind, document_id))

    def documents(self, kind, offset, limit):
        bodies = [
            body for (stored_kind, _), body in self.docs.items() if stored_kind == kind
        ]
        return bodies[offset : offset + limit]


class BrokenTransactionStore(FakeStore):
    def put_documents(self, entries):
        raise psycopg.OperationalError("simulated transaction failure")


class LosingRaceStore(FakeStore):
    """Another writer commits between the read and the conditional update."""

    def update_document(
        self, kind, document_id, body, *, expected_updated_at, action=None
    ):
        return False


@pytest.fixture
def fake_store():
    return FakeStore()


@pytest.fixture
def client(monkeypatch, fake_store):
    key = secrets.token_urlsafe(32)
    monkeypatch.setenv("AIGOVKIT_API_KEY", key)
    monkeypatch.delenv("AIGOVKIT_TENANTS", raising=False)
    monkeypatch.setitem(app.dependency_overrides, get_inventory, lambda: fake_store)
    yield TestClient(app, headers={"X-API-Key": key})
    app.dependency_overrides.pop(get_inventory, None)


@pytest.fixture
def tenant_clients(monkeypatch, fake_store):
    editor_key = secrets.token_urlsafe(32)
    reader_key = secrets.token_urlsafe(32)
    tenants = [
        {
            "id": f"test-{secrets.token_hex(8)}",
            "members": [
                {"id": "editor-1", "role": "editor", "key": editor_key},
                {"id": "reader-1", "role": "reader", "key": reader_key},
            ],
        }
    ]
    monkeypatch.setenv("AIGOVKIT_TENANTS", json.dumps(tenants))
    monkeypatch.setitem(app.dependency_overrides, get_inventory, lambda: fake_store)
    yield {
        "editor": TestClient(app, headers={"X-API-Key": editor_key}),
        "reader": TestClient(app, headers={"X-API-Key": reader_key}),
    }
    app.dependency_overrides.pop(get_inventory, None)


def create(client, answers=ANSWERS, details=DETAILS):
    response = client.post(
        "/v1/systems/assessments",
        json={"answers": answers, "details": details},
    )
    assert response.status_code == 201, response.text
    return response.json()


def approve(client, system_id, **extra):
    current = client.get(f"/v1/systems/{system_id}").json()
    return client.patch(
        f"/v1/systems/{system_id}",
        json={
            "status": "approved",
            "justification": "Residual risk accepted by the AI governance council.",
            "expected_updated_at": current["updated_at"],
            **extra,
        },
    )


def test_assessment_persists_system_and_result(client):
    body = create(client)
    system, assessment = body["system"], body["assessment"]
    assert system["risk_tier"] == "high"
    assert system["status"] == "action_required"
    assert system["data_sensitivity"] == "pii_phi"
    assert system["assessment_id"] == assessment["id"]
    assert assessment["ruleset_version"] == "1.0.0"
    assert assessment["result"]["eu_ai_act_tier"] == "high"
    assert assessment["linked_system_id"] == system["id"]
    assert assessment["result"]["score"] == system["risk_score"]

    detail = client.get(f"/v1/systems/{system['id']}").json()
    assert detail["name"] == "CV screening assistant"
    full = client.get(f"/v1/systems/{system['id']}/assessment").json()
    assert full["answers"]["domain"] == "hr"


def test_assessment_and_system_are_written_in_one_transaction(client, fake_store):
    body = create(client)
    assert ("ai_system", body["system"]["id"]) in fake_store.docs
    assert ("ai_assessment", body["assessment"]["id"]) in fake_store.docs
    assert [audit["action"] for audit in fake_store.audits] == [
        "ai_assessment.created",
        "ai_system.created",
    ]


def test_failed_transaction_leaves_no_orphan_assessment(monkeypatch):
    # Regression: the assessment used to be committed before the system, so a
    # failure produced orphaned PHI/HR data.
    key = secrets.token_urlsafe(32)
    monkeypatch.setenv("AIGOVKIT_API_KEY", key)
    monkeypatch.delenv("AIGOVKIT_TENANTS", raising=False)
    store = BrokenTransactionStore()
    monkeypatch.setitem(app.dependency_overrides, get_inventory, lambda: store)
    try:
        response = TestClient(app, headers={"X-API-Key": key}).post(
            "/v1/systems/assessments",
            json={"answers": ANSWERS, "details": DETAILS},
        )
    finally:
        app.dependency_overrides.pop(get_inventory, None)
    assert response.status_code == 503
    assert store.docs == {}


def test_registry_filters_and_pagination(client):
    high = create(client)["system"]
    low = create(client, MINIMAL_ANSWERS, MINIMAL_DETAILS)["system"]

    everything = client.get("/v1/systems").json()
    assert everything["count"] == 2

    assert [
        item["id"]
        for item in client.get("/v1/systems", params={"risk_tier": "high"}).json()[
            "systems"
        ]
    ] == [high["id"]]
    assert [
        item["id"]
        for item in client.get(
            "/v1/systems", params={"department": "engineering"}
        ).json()["systems"]
    ] == [low["id"]]
    assert [
        item["id"]
        for item in client.get("/v1/systems", params={"kind": "internal_model"}).json()[
            "systems"
        ]
    ] == [low["id"]]
    assert [
        item["id"]
        for item in client.get("/v1/systems", params={"q": "acme"}).json()["systems"]
    ] == [high["id"]]
    page = client.get("/v1/systems", params={"limit": 1, "offset": 1}).json()
    assert page["count"] == 2
    assert len(page["systems"]) == 1


def test_summary_counts_tiers_and_statuses(client):
    create(client)
    create(client, MINIMAL_ANSWERS, MINIMAL_DETAILS)
    summary = client.get("/v1/systems/summary").json()
    assert summary["total"] == 2
    assert summary["by_risk_tier"]["high"] == 1
    assert summary["by_risk_tier"]["minimal"] == 1
    assert summary["by_status"]["action_required"] == 1
    assert summary["by_status"]["in_review"] == 1
    assert summary["high_or_unacceptable"] == 1
    assert 0 < summary["average_risk_score"] < 100


def test_patch_updates_status_and_metadata(client, fake_store):
    system = create(client)["system"]
    response = approve(client, system["id"], owner="AI Governance")
    assert response.status_code == 200
    updated = response.json()
    assert updated["status"] == "approved"
    assert updated["owner"] == "AI Governance"
    assert updated["updated_at"] >= system["updated_at"]
    assert client.get(f"/v1/systems/{system['id']}").json()["status"] == "approved"
    assert fake_store.audits[-1] == {
        "action": "ai_system.status_changed",
        "resource_type": "ai_system",
        "resource_id": system["id"],
    }


def test_metadata_only_patch_is_audited_as_an_update(client, fake_store):
    system = create(client)["system"]
    response = client.patch(
        f"/v1/systems/{system['id']}", json={"department": "People Ops"}
    )
    assert response.status_code == 200
    assert response.json()["department"] == "People Ops"
    assert "status_history" not in response.json()
    assert fake_store.audits[-1]["action"] == "ai_system.updated"


def test_status_change_requires_a_justification(client):
    system = create(client)["system"]
    response = client.patch(
        f"/v1/systems/{system['id']}",
        json={
            "status": "approved",
            "expected_updated_at": system["updated_at"],
        },
    )
    assert response.status_code == 422
    assert (
        response.json()["detail"] == "A justification is required when changing status."
    )
    assert (
        client.get(f"/v1/systems/{system['id']}").json()["status"] == "action_required"
    )


def test_status_change_requires_expected_updated_at(client, fake_store):
    system = create(client)["system"]
    response = client.patch(
        f"/v1/systems/{system['id']}",
        json={
            "status": "in_review",
            "justification": "Review started by the model risk team.",
        },
    )
    assert response.status_code == 422
    assert "expected_updated_at" in response.json()["detail"]
    assert [audit["action"] for audit in fake_store.audits] == [
        "ai_assessment.created",
        "ai_system.created",
    ]


def test_concurrent_patches_from_the_same_version_allow_one_writer(client):
    system = create(client)["system"]
    payload = {
        "status": "in_review",
        "justification": "Review started by the model risk team.",
        "expected_updated_at": system["updated_at"],
    }
    first = client.patch(f"/v1/systems/{system['id']}", json=payload)
    assert first.status_code == 200
    second = client.patch(f"/v1/systems/{system['id']}", json=payload)
    assert second.status_code == 409
    assert second.json()["detail"] == "The system changed since it was loaded."
    assert client.get(f"/v1/systems/{system['id']}").json()["status"] == "in_review"


def test_lost_conditional_update_writes_nothing(monkeypatch):
    # The guard is evaluated against a read; if another writer commits first the
    # conditional update must refuse the stale body and leave no audit event.
    key = secrets.token_urlsafe(32)
    monkeypatch.setenv("AIGOVKIT_API_KEY", key)
    monkeypatch.delenv("AIGOVKIT_TENANTS", raising=False)
    store = LosingRaceStore()
    monkeypatch.setitem(app.dependency_overrides, get_inventory, lambda: store)
    try:
        client = TestClient(app, headers={"X-API-Key": key})
        system = create(client)["system"]
        response = client.patch(
            f"/v1/systems/{system['id']}",
            json={
                "status": "approved",
                "justification": "Residual risk accepted by the council.",
                "expected_updated_at": system["updated_at"],
            },
        )
    finally:
        app.dependency_overrides.pop(get_inventory, None)
    assert response.status_code == 409
    assert [audit["action"] for audit in store.audits] == [
        "ai_assessment.created",
        "ai_system.created",
    ]
    assert store.docs["ai_system", system["id"]]["status"] == "action_required"


def test_approval_appends_a_bounded_status_history(client):
    system = create(client)["system"]
    response = approve(client, system["id"])
    assert response.status_code == 200
    updated = response.json()
    assert "justification" not in updated
    assert len(updated["status_history"]) == 1
    entry = updated["status_history"][0]
    assert entry["from"] == "action_required"
    assert entry["to"] == "approved"
    assert entry["at"] == updated["updated_at"]
    assert entry["by"] is None
    assert entry["credential"] == "shared_key"
    assert entry["justification"].startswith("Residual risk")
    stored = client.get(f"/v1/systems/{system['id']}").json()
    assert stored["status_history"] == updated["status_history"]


def test_status_history_is_bounded(client):
    system = create(client)["system"]
    updated_at = system["updated_at"]
    response = None
    for index in range(60):
        status = "in_review" if index % 2 == 0 else "action_required"
        response = client.patch(
            f"/v1/systems/{system['id']}",
            json={
                "status": status,
                "justification": f"Status rotation {index}.",
                "expected_updated_at": updated_at,
            },
        )
        assert response.status_code == 200, response.text
        updated_at = response.json()["updated_at"]
    history = response.json()["status_history"]
    assert len(history) == 50
    assert history[-1]["to"] == "action_required"
    assert history[0]["justification"] == "Status rotation 10."


def test_blocked_or_unacceptable_system_cannot_be_approved(client):
    body = create(client, {**ANSWERS, "prohibited_indicators": ["social_scoring"]})
    system = body["system"]
    assert system["risk_tier"] == "unacceptable"
    assert system["status"] == "blocked"
    response = approve(client, system["id"])
    assert response.status_code == 409
    assert "cannot be approved" in response.json()["detail"]
    assert client.get(f"/v1/systems/{system['id']}").json()["status"] == "blocked"


def test_stale_expected_updated_at_is_rejected(client):
    system = create(client)["system"]
    first = client.patch(
        f"/v1/systems/{system['id']}",
        json={
            "status": "in_review",
            "justification": "Review started by the model risk team.",
            "expected_updated_at": system["updated_at"],
        },
    )
    assert first.status_code == 200
    stale = client.patch(
        f"/v1/systems/{system['id']}",
        json={"owner": "AI Governance", "expected_updated_at": system["updated_at"]},
    )
    assert stale.status_code == 409
    assert stale.json()["detail"] == "The system changed since it was loaded."
    assert (
        client.get(f"/v1/systems/{system['id']}").json()["owner"]
        == "Talent Acquisition"
    )


def test_patch_requires_a_change(client):
    system = create(client)["system"]
    assert client.patch(f"/v1/systems/{system['id']}", json={}).status_code == 422


def test_reader_can_list_but_cannot_write(tenant_clients, fake_store):
    editor, reader = tenant_clients["editor"], tenant_clients["reader"]
    created = create(editor)["system"]

    assert reader.get("/v1/systems").status_code == 200
    assert reader.get(f"/v1/systems/{created['id']}").status_code == 200

    attempted = reader.post(
        "/v1/systems/assessments", json={"answers": ANSWERS, "details": DETAILS}
    )
    assert attempted.status_code == 403
    assert (
        reader.patch(
            f"/v1/systems/{created['id']}", json={"owner": "Governance"}
        ).status_code
        == 403
    )
    assert approve(reader, created["id"]).status_code == 403

    assert len(fake_store.docs) == 2
    stored = reader.get(f"/v1/systems/{created['id']}").json()
    assert stored["status"] == "action_required"
    assert editor.get("/v1/systems").json()["count"] == 1


def test_unknown_system_returns_404(client):
    assert client.get("/v1/systems/missing").status_code == 404
    assert (
        client.patch("/v1/systems/missing", json={"status": "approved"}).status_code
        == 404
    )
    assert client.get("/v1/systems/missing/assessment").status_code == 404


def test_requires_authentication(monkeypatch):
    monkeypatch.setenv("AIGOVKIT_API_KEY", secrets.token_urlsafe(32))
    monkeypatch.delenv("AIGOVKIT_TENANTS", raising=False)
    assert TestClient(app).get("/v1/systems").status_code == 401


def test_v1_responses_disable_content_sniffing(client):
    response = client.get("/v1/systems")
    assert response.status_code == 200
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["Cache-Control"] == "no-store"


def test_audit_exporter_covers_known_action_literals():
    patterns = export_filters()
    assert all(pattern.endswith("%") for pattern in patterns)
    prefixes = [pattern.removesuffix("%") for pattern in patterns]
    operations = get_args(Deployment.model_fields["operation"].annotation)
    decisions = get_args(ProposedRule.model_fields["decision"].annotation)
    review_actions = get_args(Decision.model_fields["action"].annotation)
    actions = {
        # AI system register and assessment storage.
        "ai_system.created",
        "ai_system.status_changed",
        "ai_system.updated",
        "ai_assessment.created",
        # Guardrails: rule proposals, deployment operations and gate decisions.
        "guardrail_rule.created",
        "guardrail.verified",
        *(f"guardrail.{operation}" for operation in operations),
        *(f"guardrail.{decision}" for decision in decisions),
        # Risk reports (storage.save_report) and the organisation profile.
        "risk_report.created",
        "profile.updated",
        # Policy revision, review and publication.
        "policy.revised",
        "policy.published",
        "policy.submitted",
        *(f"policy.{action}" for action in review_actions),
        # Exporter batches.
        "export.generated",
    }
    missing = sorted(
        action
        for action in actions
        if not any(action.startswith(prefix) for prefix in prefixes)
    )
    assert missing == []


def test_audit_failure_rolls_back_documents_and_audit_entries(monkeypatch):
    # Only a real transaction proves the boundary: the second audit event fails
    # after both documents and the first audit event have been written.
    dsn = os.getenv("AIGOVKIT_TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("A disposable PostgreSQL database is required.")
    store = PostgresInventory(
        dsn, f"test_{secrets.token_hex(8)}", actor=Session(None, "editor")
    )
    store.initialize()
    calls = {"count": 0}
    original = PostgresInventory.audit

    def failing_audit(self, executor, action, resource_type, resource_id, version=None):
        calls["count"] += 1
        if calls["count"] == 2:
            raise RuntimeError("simulated audit failure")
        return original(self, executor, action, resource_type, resource_id, version)

    monkeypatch.setattr(PostgresInventory, "audit", failing_audit)
    identifiers = ["rollback-assessment", "rollback-system"]
    with pytest.raises(RuntimeError):
        store.put_documents(
            [
                (
                    "ai_assessment",
                    identifiers[0],
                    {"id": identifiers[0]},
                    "ai_assessment.created",
                ),
                (
                    "ai_system",
                    identifiers[1],
                    {"id": identifiers[1]},
                    "ai_system.created",
                ),
            ]
        )
    assert calls["count"] == 2
    with store.connect() as conn:
        documents = conn.execute(
            "SELECT count(*) FROM foundation_documents WHERE id = ANY(%s)",
            (identifiers,),
        ).fetchone()[0]
        audits = conn.execute(
            "SELECT count(*) FROM governance_audit WHERE resource_id = ANY(%s)",
            (identifiers,),
        ).fetchone()[0]
    assert (documents, audits) == (0, 0)


def test_update_document_compare_and_set_rejects_a_stale_token():
    # Exercises the production SQL, including the body->>'updated_at' predicate.
    dsn = os.getenv("AIGOVKIT_TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("A disposable PostgreSQL database is required.")
    store = PostgresInventory(
        dsn, f"test_{secrets.token_hex(8)}", actor=Session(None, "editor")
    )
    store.initialize()
    document_id = "cas-system"
    store.put_document(
        "ai_system", document_id, {"id": document_id, "updated_at": "v1"}
    )

    stale_body = {"id": document_id, "status": "approved", "updated_at": "v2"}
    assert (
        store.update_document(
            "ai_system",
            document_id,
            stale_body,
            expected_updated_at="v0",
            action="ai_system.status_changed",
        )
        is False
    )
    assert store.get_document("ai_system", document_id)["updated_at"] == "v1"
    with store.connect() as conn:
        actions = [
            row[0]
            for row in conn.execute(
                "SELECT action FROM governance_audit WHERE resource_id = %s ORDER BY event_id",
                (document_id,),
            )
        ]
    assert actions == ["ai_system.created"]

    fresh_body = {"id": document_id, "status": "in_review", "updated_at": "v3"}
    assert (
        store.update_document(
            "ai_system",
            document_id,
            fresh_body,
            expected_updated_at="v1",
            action="ai_system.status_changed",
        )
        is True
    )
    assert store.get_document("ai_system", document_id)["updated_at"] == "v3"
    with store.connect() as conn:
        actions = [
            row[0]
            for row in conn.execute(
                "SELECT action FROM governance_audit WHERE resource_id = %s ORDER BY event_id",
                (document_id,),
            )
        ]
    assert actions == ["ai_system.created", "ai_system.status_changed"]
