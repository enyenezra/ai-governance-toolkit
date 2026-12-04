"""AI system register with deterministic use-case risk assessment."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import StringConstraints

from aigovkit.api import Store
from aigovkit.foundation import Actor, Limit, Offset, database_call
from aigovkit.models import Identifier, StrictModel
from aigovkit.risk_engine import (
    RULESET_VERSION,
    RiskTier,
    Sensitivity,
    SystemKind,
    SystemStatus,
    UseCaseAnswers,
    assess_use_case,
)
from aigovkit.tenancy import authenticate

router = APIRouter(prefix="/v1", dependencies=[Depends(authenticate)])

Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]
SYSTEM_KIND = "ai_system"
ASSESSMENT_KIND = "ai_assessment"
PAGE = 100


class SystemDetails(StrictModel):
    owner: Text
    department: Text
    description: Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=1000)
    ] = ""
    vendor_model: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)] | None
    ) = None
    data_sensitivity: Sensitivity | None = None


class SystemAssessmentRequest(StrictModel):
    answers: UseCaseAnswers
    details: SystemDetails


class SystemPatch(StrictModel):
    status: SystemStatus | None = None
    owner: (
        Annotated[
            str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
        ]
        | None
    ) = None
    department: (
        Annotated[
            str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
        ]
        | None
    ) = None
    description: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None
    ) = None
    vendor_model: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)] | None
    ) = None
    justification: (
        Annotated[
            str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)
        ]
        | None
    ) = None
    expected_updated_at: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=64)] | None
    ) = None


def derived_sensitivity(answers: UseCaseAnswers) -> Sensitivity:
    types = set(answers.data_types)
    if types & {"pii", "phi", "biometric", "children"}:
        return "pii_phi"
    if types & {"confidential_ip", "financial"}:
        return "confidential"
    if not types or types == {"none"}:
        return "internal"
    return "internal"


def all_documents(store: Store, kind: str) -> list[dict]:
    items: list[dict] = []
    offset = 0
    while True:
        batch = database_call(store.documents, kind, offset, PAGE)
        items.extend(batch)
        if len(batch) < PAGE:
            return items
        offset += PAGE
        if offset >= 10_000:
            return items


def newest_first(items: list[dict]) -> list[dict]:
    return sorted(
        items,
        key=lambda item: (item.get("created_at", ""), item.get("id", "")),
        reverse=True,
    )


def get_system(store: Store, system_id: str) -> dict:
    system = database_call(store.get_document, SYSTEM_KIND, system_id)
    if system is None:
        raise HTTPException(404, "AI system not found.")
    return system


@router.post("/systems/assessments", status_code=201)
def assess_system(request: SystemAssessmentRequest, store: Store, actor: Actor) -> dict:
    result = assess_use_case(request.answers)
    now = datetime.now(UTC).isoformat()
    assessment_id = uuid4().hex
    system_id = uuid4().hex
    system = {
        "id": system_id,
        "schema_version": 1,
        "name": request.answers.system_name,
        "kind": request.answers.system_kind,
        "description": request.details.description,
        "owner": request.details.owner,
        "department": request.details.department,
        "vendor_model": request.details.vendor_model,
        "data_sensitivity": request.details.data_sensitivity
        or derived_sensitivity(request.answers),
        "risk_tier": result.eu_ai_act_tier,
        "risk_score": result.score,
        "status": result.recommended_status,
        "assessment_id": assessment_id,
        "created_at": now,
        "updated_at": now,
    }
    assessment = {
        "id": assessment_id,
        "schema_version": 1,
        "ruleset_version": RULESET_VERSION,
        "answers": request.answers.model_dump(mode="json"),
        "result": result.model_dump(mode="json"),
        "linked_system_id": system_id,
        "created_at": now,
        **({"created_by": actor.member} if actor.member else {}),
    }
    database_call(
        store.put_documents,
        [
            (
                ASSESSMENT_KIND,
                assessment_id,
                assessment,
                "ai_assessment.created",
            ),
            (SYSTEM_KIND, system_id, system, "ai_system.created"),
        ],
    )
    return {"system": system, "assessment": assessment}


@router.get("/systems/summary")
def summary(store: Store) -> dict:
    systems = all_documents(store, SYSTEM_KIND)
    tiers = {tier: 0 for tier in ("unacceptable", "high", "limited", "minimal")}
    statuses = {
        status: 0 for status in ("approved", "in_review", "action_required", "blocked")
    }
    for system in systems:
        tiers[system.get("risk_tier", "minimal")] = (
            tiers.get(system.get("risk_tier", "minimal"), 0) + 1
        )
        statuses[system.get("status", "in_review")] = (
            statuses.get(system.get("status", "in_review"), 0) + 1
        )
    return {
        "total": len(systems),
        "by_risk_tier": tiers,
        "by_status": statuses,
        "average_risk_score": (
            round(sum(int(s.get("risk_score", 0)) for s in systems) / len(systems))
            if systems
            else 0
        ),
        "high_or_unacceptable": tiers.get("high", 0) + tiers.get("unacceptable", 0),
    }


@router.get("/systems")
def systems(
    store: Store,
    status: SystemStatus | None = None,
    risk_tier: RiskTier | None = None,
    kind: SystemKind | None = None,
    department: Annotated[str | None, StringConstraints(max_length=120)] = None,
    q: Annotated[str | None, StringConstraints(max_length=120)] = None,
    offset: Offset = 0,
    limit: Limit = 50,
) -> dict:
    items = newest_first(all_documents(store, SYSTEM_KIND))
    if status is not None:
        items = [item for item in items if item.get("status") == status]
    if risk_tier is not None:
        items = [item for item in items if item.get("risk_tier") == risk_tier]
    if kind is not None:
        items = [item for item in items if item.get("kind") == kind]
    if department is not None:
        needle = department.casefold()
        items = [
            item
            for item in items
            if str(item.get("department", "")).casefold() == needle
        ]
    if q is not None and q.strip():
        needle = q.casefold()
        items = [
            item
            for item in items
            if needle
            in " ".join(
                str(item.get(key, ""))
                for key in (
                    "name",
                    "owner",
                    "department",
                    "vendor_model",
                    "description",
                )
            ).casefold()
        ]
    return {
        "count": len(items),
        "offset": offset,
        "limit": limit,
        "systems": items[offset : offset + limit],
    }


@router.get("/systems/{system_id}")
def system_detail(system_id: Identifier, store: Store) -> dict:
    return get_system(store, system_id)


@router.get("/systems/{system_id}/assessment")
def system_assessment(system_id: Identifier, store: Store) -> dict:
    system = get_system(store, system_id)
    assessment_id = system.get("assessment_id")
    assessment = (
        database_call(store.get_document, ASSESSMENT_KIND, assessment_id)
        if assessment_id
        else None
    )
    if assessment is None:
        raise HTTPException(404, "Assessment not found for this system.")
    return assessment


# Capped to keep the document bounded; older transitions are dropped from the
# endpoint and the audit log records the change without its from/to values.
STATUS_HISTORY_LIMIT = 50


@router.patch("/systems/{system_id}")
def update_system(
    system_id: Identifier, patch: SystemPatch, store: Store, actor: Actor
) -> dict:
    changes = patch.model_dump(exclude_none=True)
    justification = changes.pop("justification", None)
    expected_updated_at = changes.pop("expected_updated_at", None)
    if not changes:
        raise HTTPException(422, "Supply at least one field to update.")
    system = get_system(store, system_id)

    current_status = system.get("status")
    status_changed = "status" in changes and changes["status"] != current_status
    if status_changed and expected_updated_at is None:
        raise HTTPException(
            422, "An expected_updated_at value is required when changing status."
        )
    if expected_updated_at is not None and expected_updated_at != system.get(
        "updated_at"
    ):
        raise HTTPException(409, "The system changed since it was loaded.")
    if status_changed and justification is None:
        raise HTTPException(422, "A justification is required when changing status.")
    if (
        status_changed
        and changes["status"] == "approved"
        and (current_status == "blocked" or system.get("risk_tier") == "unacceptable")
    ):
        raise HTTPException(
            409,
            "Blocked or unacceptable systems cannot be approved; reassess the use "
            "case or stop it.",
        )

    now = datetime.now(UTC).isoformat()
    updated = {**system, **changes, "updated_at": now}
    if status_changed:
        history = [
            entry
            for entry in system.get("status_history", [])
            if isinstance(entry, dict)
        ]
        history.append(
            {
                "from": current_status,
                "to": changes["status"],
                "at": now,
                "by": actor.member,
                "credential": actor.credential if actor.member else "shared_key",
                "justification": justification,
            }
        )
        updated["status_history"] = history[-STATUS_HISTORY_LIMIT:]

    action = "ai_system.status_changed" if status_changed else "ai_system.updated"
    written = database_call(
        store.update_document,
        SYSTEM_KIND,
        system_id,
        updated,
        expected_updated_at=expected_updated_at or system.get("updated_at") or "",
        action=action,
    )
    if not written:
        # Another writer committed between the read and this compare-and-set; the
        # conditional update recorded no audit event for the discarded body.
        raise HTTPException(409, "The system changed since it was loaded.")
    return updated
