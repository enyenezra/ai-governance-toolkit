from aigovkit.risk_engine import (
    RULESET_VERSION,
    UseCaseAnswers,
    assess_use_case,
)

BASE = {
    "system_name": "Test system",
    "system_kind": "use_case",
    "domain": "software_engineering",
    "domain_detail": "",
    "autonomy": "advisory",
    "oversight": "full_review",
    "data_types": ["none"],
    "affected_persons": "employees",
    "reach": "pilot",
    "geography": "eu",
    "vendor_involved": False,
    "vendor_retention": "no_vendor_data",
    "prohibited_indicators": [],
    "interacts_with_people": False,
    "generates_synthetic_content": False,
}


def assess(**changes):
    return assess_use_case(UseCaseAnswers(**(BASE | changes)))


def test_ruleset_version_is_pinned():
    assert RULESET_VERSION == "1.0.0"


def test_prohibited_practice_blocks_use():
    result = assess(prohibited_indicators=["social_scoring"])
    assert result.eu_ai_act_tier == "unacceptable"
    assert result.prohibited_practice is True
    assert result.recommended_status == "blocked"
    assert (result.impact, result.likelihood) == (5, 5)
    assert [action.id for action in result.required_actions][:2] == [
        "do_not_proceed",
        "legal_review",
    ]


def test_annex_iii_domain_is_high_risk_regardless_of_score():
    result = assess(domain="hr")
    assert result.eu_ai_act_tier == "high"
    assert result.recommended_status == "action_required"
    ids = {action.id for action in result.required_actions}
    assert {
        "conformity_assessment",
        "bias_testing",
        "eu_db_registration",
        "technical_documentation",
        "human_oversight_protocol",
    } <= ids
    assert 1 <= result.impact <= 5
    assert 1 <= result.likelihood <= 5


def test_clinical_phi_requires_dpia_and_validation():
    result = assess(
        domain="healthcare",
        data_types=["phi"],
        affected_persons="vulnerable",
        reach="departmental",
    )
    assert result.eu_ai_act_tier == "high"
    ids = {action.id for action in result.required_actions}
    assert {"dpia", "clinical_validation", "bias_testing"} <= ids


def test_automated_decisions_without_oversight_are_high_risk():
    result = assess(
        autonomy="fully_automated",
        oversight="post_hoc_review",
        reach="departmental",
    )
    assert result.eu_ai_act_tier == "high"
    ids = {action.id for action in result.required_actions}
    assert {"human_oversight_protocol", "approval_gate"} <= ids


def test_sensitive_data_at_scale_is_high_risk():
    result = assess(data_types=["biometric"], reach="enterprise")
    assert result.eu_ai_act_tier == "high"
    ids = {action.id for action in result.required_actions}
    assert {"dpia", "data_protection_review"} <= ids


def test_people_facing_system_is_limited_risk():
    result = assess(
        domain="customer_support",
        interacts_with_people=True,
    )
    assert result.eu_ai_act_tier == "limited"
    assert result.recommended_status == "in_review"
    assert "transparency_notice" in {a.id for a in result.required_actions}


def test_internal_tool_can_be_minimal_risk():
    result = assess(
        system_kind="internal_model",
        domain="software_engineering",
    )
    assert result.eu_ai_act_tier == "minimal"
    assert result.prohibited_practice is False
    assert result.score < 35


def test_personal_data_triggers_dpia_even_when_tier_is_low():
    result = assess(data_types=["pii"])
    assert result.eu_ai_act_tier == "minimal"
    assert "dpia" in {action.id for action in result.required_actions}


def test_vendor_retention_uncertainty_requests_evidence_and_legal_review():
    result = assess(vendor_involved=True, vendor_retention="unsure")
    ids = {action.id for action in result.required_actions}
    assert {"vendor_zero_retention", "legal_review"} <= ids
    assert "Vendor data-retention terms are unconfirmed." in result.assumptions


def test_score_matches_factor_breakdown_and_is_deterministic():
    answers = UseCaseAnswers(
        **(
            BASE
            | {
                "domain": "credit_lending",
                "autonomy": "semi_automated",
                "reach": "public",
                "data_types": ["pii", "financial"],
                "affected_persons": "consumers",
            }
        )
    )
    first = assess_use_case(answers)
    second = assess_use_case(answers)
    assert first == second
    assert first.score == round(sum(item.points for item in first.factor_breakdown))
    assert [item.factor for item in first.factor_breakdown] == [
        "domain",
        "autonomy",
        "oversight",
        "data",
        "affected",
        "reach",
        "vendor",
    ]


PEOPLE_FACING_HIGH_SCORE = {
    "domain": "marketing_content",
    "autonomy": "fully_automated",
    "oversight": "sampling_review",
    "data_types": ["pii"],
    "affected_persons": "minors",
    "reach": "public",
    "vendor_involved": True,
    "vendor_retention": "retains_data",
    "interacts_with_people": True,
}


def test_transparency_never_downgrades_a_high_score():
    # Regression: the transparency rule used to short-circuit ahead of the score
    # and report "limited" while still demanding executive sign-off.
    result = assess(**PEOPLE_FACING_HIGH_SCORE)
    assert result.score >= 65
    assert result.eu_ai_act_tier == "high"
    assert result.recommended_status == "action_required"
    assert "executive_signoff" in {action.id for action in result.required_actions}
    assert "transparency_notice" in {action.id for action in result.required_actions}


def test_removing_the_transparency_duty_does_not_change_the_tier():
    base = assess(**PEOPLE_FACING_HIGH_SCORE)
    without_duty = assess(
        **(PEOPLE_FACING_HIGH_SCORE | {"interacts_with_people": False})
    )
    assert base.score == without_duty.score
    assert base.eu_ai_act_tier == without_duty.eu_ai_act_tier == "high"
    assert without_duty.recommended_status == "action_required"
