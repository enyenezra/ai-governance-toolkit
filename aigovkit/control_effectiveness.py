"""Read-only control evidence aggregation."""

from aigovkit.templates import CONTROLS


def summarise_controls(rows, as_of: str, cutoff: str, freshness_days: int) -> dict:
    """Conservative evidence summary across the catalogue, including untested controls."""
    by_id = {row["control_id"]: row for row in rows}
    controls = []
    for control_id in sorted(CONTROLS):
        row = by_id.get(control_id, {})
        passed = row.get("passed", 0)
        failed = row.get("failed", 0)
        inconclusive = row.get("inconclusive", 0)
        last_checked = row.get("last_checked")
        future_dated = row.get("future_dated", 0)
        total = passed + failed + inconclusive
        if failed:
            status = "failure_observed"
        elif inconclusive:
            status = "inconclusive"
        elif passed:
            status = "pass_observed"
        elif last_checked:
            status = "stale"
        else:
            status = "no_evidence"
        controls.append({
            "control_id": control_id,
            "description": CONTROLS[control_id],
            "status": status,
            "passed": passed,
            "failed": failed,
            "inconclusive": inconclusive,
            "pass_rate_percent": round(100 * passed / total, 2) if total else None,
            "last_checked": last_checked,
            "future_dated": future_dated,
        })
    return {
        "schema": "aigovkit.control-effectiveness.v1",
        "as_of": as_of,
        "window_start": cutoff,
        "freshness_days": freshness_days,
        "coverage": "submitted_evidence_only",
        "catalogue_controls": len(controls),
        "controls_with_current_evidence": sum(
            bool(c["passed"] + c["failed"] + c["inconclusive"]) for c in controls
        ),
        "controls": controls,
        "limitations": (
            "Outcomes are submitted reviewer judgements, not independently verified "
            "tests or compliance certification. Applicability is not assessed."
        ),
    }

