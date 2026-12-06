from aigovkit.control_effectiveness import summarise_controls
from aigovkit.templates import CONTROLS


def report(rows):
    return summarise_controls(rows, "2026-12-06", "2026-11-07", 30)


def test_empty_catalogue_has_no_false_assurance():
    result = report([])
    assert result["catalogue_controls"] == len(CONTROLS)
    assert result["controls_with_current_evidence"] == 0
    assert all(
        item["status"] == "no_evidence" and item["pass_rate_percent"] is None
        for item in result["controls"]
    )


def test_mixed_evidence_and_freshness():
    result = report([
        {"control_id": "CTRL-ACCESS", "passed": 2, "failed": 1,
         "inconclusive": 1, "last_checked": "2026-12-06"},
        {"control_id": "CTRL-DATA", "last_checked": "2026-10-01"},
        {"control_id": "CTRL-TEST", "inconclusive": 1},
        {"control_id": "CTRL-APPROVAL", "passed": 1},
        {"control_id": "CTRL-EVIDENCE", "future_dated": 1},
    ])
    controls = {item["control_id"]: item for item in result["controls"]}
    assert controls["CTRL-ACCESS"]["status"] == "failure_observed"
    assert controls["CTRL-ACCESS"]["pass_rate_percent"] == 50
    assert controls["CTRL-DATA"]["status"] == "stale"
    assert controls["CTRL-TEST"]["status"] == "inconclusive"
    assert controls["CTRL-APPROVAL"]["status"] == "pass_observed"
    assert controls["CTRL-EVIDENCE"]["status"] == "no_evidence"
    assert controls["CTRL-EVIDENCE"]["future_dated"] == 1
    assert result["controls_with_current_evidence"] == 3
