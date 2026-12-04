import json
import os
import re
import secrets
import sys
from typing import ClassVar

import pytest

from aigovkit import bootstrap
from aigovkit.bootstrap import targets
from aigovkit.seed_systems import SAMPLE_SYSTEMS, seed_ai_systems
from aigovkit.storage import PostgresInventory
from aigovkit.tenancy import Session, schema_for

IDENTIFIER = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
SYSTEM_FIELDS = {
    "id",
    "schema_version",
    "sample",
    "created_by",
    "name",
    "kind",
    "description",
    "owner",
    "department",
    "vendor_model",
    "data_sensitivity",
    "risk_tier",
    "risk_score",
    "status",
    "assessment_id",
    "created_at",
    "updated_at",
}
ASSESSMENT_FIELDS = {
    "id",
    "schema_version",
    "sample",
    "created_by",
    "ruleset_version",
    "answers",
    "result",
    "linked_system_id",
    "created_at",
}


class MemoryStore:
    """In-memory stand-in for the document store; no PostgreSQL required."""

    def __init__(self):
        self.docs = {}
        self.writes = []
        self.put_documents_calls = 0

    def get_document(self, kind, document_id):
        return self.docs.get((kind, document_id))

    def put_documents(self, entries):
        self.put_documents_calls += 1
        entries = list(entries)
        # Mirrors the transaction: every row lands or none does.
        for kind, document_id, _body, _action in entries:
            assert (kind, document_id) not in self.docs, "duplicate document id"
        for kind, document_id, body, action in entries:
            self.docs[kind, document_id] = body
            self.writes.append((action, kind, document_id))


def seeded():
    store = MemoryStore()
    assert seed_ai_systems(store) == 3
    return store


def test_first_run_inserts_three_pairs_then_writes_nothing():
    store = seeded()
    assert len(store.docs) == 6
    assert store.put_documents_calls == 3
    assert len(store.writes) == 6
    assert sorted(action for action, _, _ in store.writes) == [
        "ai_assessment.created",
        "ai_assessment.created",
        "ai_assessment.created",
        "ai_system.created",
        "ai_system.created",
        "ai_system.created",
    ]
    second = MemoryStore()
    for (kind, document_id), body in store.docs.items():
        second.docs[kind, document_id] = body
    assert seed_ai_systems(second) == 0
    assert len(second.docs) == 6
    assert second.writes == []


def test_documents_match_the_system_register_shape():
    store = seeded()
    systems = [body for (kind, _), body in store.docs.items() if kind == "ai_system"]
    assert len(systems) == 3
    for system in systems:
        assert set(system) == SYSTEM_FIELDS
        assert system["schema_version"] == 1
        assert system["sample"] is True
        assert system["created_by"] == "sample-seed"
        assert system["risk_tier"] in {"minimal", "limited", "high"}
        assert system["status"] == (
            "action_required" if system["risk_tier"] == "high" else "in_review"
        )
        assert system["created_at"] == system["updated_at"]
        assert isinstance(system["risk_score"], int)
        assessment = store.docs["ai_assessment", system["assessment_id"]]
        assert set(assessment) == ASSESSMENT_FIELDS
        assert assessment["schema_version"] == 1
        assert assessment["sample"] is True
        assert assessment["created_by"] == "sample-seed"
        assert assessment["linked_system_id"] == system["id"]
        assert assessment["answers"]["system_name"] == system["name"]
        assert assessment["result"]["eu_ai_act_tier"] == system["risk_tier"]
        assert assessment["result"]["score"] == system["risk_score"]


def test_tiers_span_minimal_limited_and_high():
    store = seeded()
    tiers = {
        body["risk_tier"]
        for (kind, _), body in store.docs.items()
        if kind == "ai_system"
    }
    assert tiers == {"minimal", "limited", "high"}


def test_identifiers_are_fixed_and_valid():
    assert [sample.system_id for sample in SAMPLE_SYSTEMS] == [
        "sample-code-helper",
        "sample-support-triage",
        "sample-cv-screening",
    ]
    for sample in SAMPLE_SYSTEMS:
        assert IDENTIFIER.match(sample.system_id)
        assert IDENTIFIER.match(sample.assessment_id)
        assert sample.assessment_id != sample.system_id


def test_skips_a_pair_when_either_document_exists():
    store = MemoryStore()
    store.docs["ai_system", "sample-code-helper"] = {"id": "sample-code-helper"}
    store.docs["ai_assessment", "sample-support-triage-assessment"] = {
        "id": "sample-support-triage-assessment"
    }
    assert seed_ai_systems(store) == 1
    assert ("ai_assessment", "sample-code-helper-assessment") not in store.docs
    assert ("ai_system", "sample-support-triage") not in store.docs
    assert ("ai_system", "sample-cv-screening") in store.docs
    assert store.put_documents_calls == 1


TENANTS = json.dumps([{"id": "acme", "editor_key": "e" * 40}])


class FakePostgresInventory:
    """Records construction and schema setup; never connects to a database."""

    instances: ClassVar[list["FakePostgresInventory"]] = []

    def __init__(self, dsn, schema=None, actor=None):
        self.dsn = dsn
        self.schema = schema
        self.actor = actor
        self.initialized = False
        self.imported = None
        FakePostgresInventory.instances.append(self)

    def initialize(self):
        self.initialized = True

    def put(self, records):
        self.imported = list(records)


def run_bootstrap(monkeypatch, argv):
    FakePostgresInventory.instances = []
    seeded = []
    monkeypatch.setenv("AIGOVKIT_DATABASE_URL", "postgresql:///unused")
    monkeypatch.setattr(bootstrap, "PostgresInventory", FakePostgresInventory)
    monkeypatch.setattr(
        bootstrap, "seed_ai_systems", lambda store: seeded.append(store) or 3
    )
    monkeypatch.setattr(sys, "argv", ["bootstrap", *argv])
    bootstrap.main()
    return FakePostgresInventory.instances, seeded


def test_import_and_seed_audit_rows_record_the_bootstrap_credential(
    monkeypatch, tmp_path
):
    dsn = os.getenv("AIGOVKIT_TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("A disposable PostgreSQL database is required.")
    tenant = f"test-{secrets.token_hex(8)}"
    source = tmp_path / "inventory.json"
    source.write_text(
        json.dumps(
            [
                {
                    "kind": "asset",
                    "id": "imported-asset",
                    "name": "Imported asset",
                    "classification": "internal",
                }
            ]
        )
    )
    monkeypatch.setenv("AIGOVKIT_DATABASE_URL", dsn)
    monkeypatch.setenv(
        "AIGOVKIT_TENANTS",
        json.dumps([{"id": tenant, "editor_key": secrets.token_urlsafe(32)}]),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "bootstrap",
            "--tenant",
            tenant,
            "--import-json",
            str(source),
            "--seed-ai-systems",
        ],
    )
    bootstrap.main()

    events = PostgresInventory(dsn, schema_for(tenant)).audit_events(None, 20)
    assert len(events) == 7
    assert {event["credential"] for event in events} == {"bootstrap"}
    assert {event["actor_id"] for event in events} == {"json-import", "sample-seed"}
    assert {event["action"] for event in events} == {
        "inventory.upserted",
        "ai_system.created",
        "ai_assessment.created",
    }


def test_bootstrap_targets_default_schema_or_selected_tenant():
    assert targets(None, {}) == [(None, None)]
    assert targets(None, {"acme": "tenant_acme"}) == [("acme", "tenant_acme")]
    assert targets("acme", {"acme": "tenant_acme"}) == [("acme", "tenant_acme")]


def test_json_import_carries_an_audit_actor(monkeypatch, tmp_path):
    monkeypatch.delenv("AIGOVKIT_TENANTS", raising=False)
    source = tmp_path / "inventory.json"
    source.write_text(
        json.dumps(
            [
                {
                    "kind": "asset",
                    "id": "imported-asset",
                    "name": "Imported asset",
                    "classification": "internal",
                }
            ]
        )
    )
    (store,), _ = run_bootstrap(monkeypatch, ["--import-json", str(source)])
    assert store.actor == Session(
        None, "editor", member=bootstrap.IMPORT_MEMBER, credential="bootstrap"
    )
    assert [(record.kind, record.id) for record in store.imported] == [
        ("asset", "imported-asset")
    ]

    monkeypatch.setenv("AIGOVKIT_TENANTS", TENANTS)
    (tenant_store,), _ = run_bootstrap(
        monkeypatch, ["--tenant", "acme", "--import-json", str(source)]
    )
    assert tenant_store.actor == Session(
        "acme", "editor", member=bootstrap.IMPORT_MEMBER, credential="bootstrap"
    )


def test_single_organisation_seed_writes_with_the_sample_actor(monkeypatch):
    monkeypatch.delenv("AIGOVKIT_TENANTS", raising=False)
    (plain, seed_store), seeded = run_bootstrap(monkeypatch, ["--seed-ai-systems"])
    # The schema is prepared once; only the seed writes carry an actor.
    assert plain.initialized and plain.actor is None
    assert seed_store.schema is None
    assert seed_store.actor == Session(
        None, "editor", member="sample-seed", credential="bootstrap"
    )
    assert seeded == [seed_store]


def test_tenant_seed_is_scoped_and_attributed_to_the_selected_tenant(monkeypatch):
    monkeypatch.setenv("AIGOVKIT_TENANTS", TENANTS)
    (plain, seed_store), seeded = run_bootstrap(
        monkeypatch, ["--tenant", "acme", "--seed-ai-systems"]
    )
    assert plain.schema == schema_for("acme")
    assert seed_store.schema == schema_for("acme")
    assert seed_store.actor == Session(
        "acme", "editor", member="sample-seed", credential="bootstrap"
    )
    assert seeded == [seed_store]


def test_tenant_mode_requires_a_selected_tenant_before_seeding(monkeypatch, capsys):
    FakePostgresInventory.instances = []
    monkeypatch.setenv("AIGOVKIT_TENANTS", TENANTS)
    monkeypatch.delenv("AIGOVKIT_DATABASE_URL", raising=False)
    monkeypatch.setattr(bootstrap, "PostgresInventory", FakePostgresInventory)
    monkeypatch.setattr(sys, "argv", ["bootstrap", "--seed-ai-systems"])
    with pytest.raises(SystemExit) as exit_info:
        bootstrap.main()
    assert exit_info.value.code == 2
    assert "Specify --tenant before seeding" in capsys.readouterr().err
    assert FakePostgresInventory.instances == []


def test_missing_database_url_is_a_clean_parser_error(monkeypatch, capsys):
    FakePostgresInventory.instances = []
    monkeypatch.delenv("AIGOVKIT_TENANTS", raising=False)
    monkeypatch.delenv("AIGOVKIT_DATABASE_URL", raising=False)
    monkeypatch.setattr(bootstrap, "PostgresInventory", FakePostgresInventory)
    monkeypatch.setattr(sys, "argv", ["bootstrap", "--seed-ai-systems"])
    with pytest.raises(SystemExit) as exit_info:
        bootstrap.main()
    assert exit_info.value.code == 2
    assert "Set AIGOVKIT_DATABASE_URL" in capsys.readouterr().err
    assert FakePostgresInventory.instances == []
