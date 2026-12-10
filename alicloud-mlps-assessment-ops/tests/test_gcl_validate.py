import copy
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))

from gcl_validate import (
    RUBRIC_IDS,
    _canonical_sha256,
    _report_body_sha256,
    validate_analysis,
    validate_critic_input,
    validate_critic_report,
)

CONTROL_ID = "GB/T 22239-2019:8.1.4.3.b"


def make_input():
    return {
        "rubric": list(RUBRIC_IDS),
        "evidence_manifest": [
            {"evidence_id": "EV-0001", "type": "api_response", "sha256": "a" * 64}
        ],
        "controls": [{"control_id": CONTROL_ID, "verdict": "partial", "owner": "customer"}],
        "score": {"official_style_score": 62.5},
        "report_draft": "# draft",
    }


def make_report(critic_input=None, overall="accept", **overrides):
    critic_input = critic_input or make_input()
    round_index = overrides.pop("round_index", 1)
    findings = [{"id": rule, "verdict": "pass", "evidence_refs": []} for rule in RUBRIC_IDS]
    by_rule = {finding["id"]: finding for finding in findings}
    for rule, verdict in overrides.items():
        by_rule[rule]["verdict"] = verdict
    return {
        "critic_input_sha256": _canonical_sha256(critic_input),
        "round_index": round_index,
        "rubric": findings,
        "overall": overall,
    }


def codes(errors):
    return {error["crit"] for error in errors}


def test_valid_input_and_report_pass():
    critic_input = make_input()
    assert validate_critic_input(critic_input) == []
    assert validate_critic_report(make_report(critic_input), critic_input) == []


def test_critic_input_rejects_request_and_reasoning():
    critic_input = make_input()
    critic_input["user_request"] = "帮我过等保三级"
    critic_input["report_draft"] = {"text": "draft", "generator_reasoning": "I assumed"}
    errors = validate_critic_input(critic_input)
    assert codes(errors) == {"CRIT-05"}


def test_critic_input_requires_manifest_fields():
    critic_input = make_input()
    del critic_input["evidence_manifest"][0]["sha256"]
    assert "CRIT-01" in codes(validate_critic_input(critic_input))


def test_blocker_fail_cannot_be_accepted():
    critic_input = make_input()
    report = make_report(critic_input, R1="fail")
    next(i for i in report["rubric"] if i["id"] == "R1")["evidence_refs"] = ["EV-0001"]
    assert "CRIT-03" in codes(validate_critic_report(report, critic_input))


def test_aborting_rule_requires_abort_overall():
    critic_input = make_input()
    report = make_report(critic_input, overall="revise", R8="fail")
    row = next(item for item in report["rubric"] if item["id"] == "R8")
    row["evidence_refs"] = ["EV-0001"]
    assert "CRIT-03" in codes(validate_critic_report(report, critic_input))

    report["overall"] = "abort"
    assert validate_critic_report(report, critic_input) == []


def test_fail_without_evidence_ref_is_rejected():
    critic_input = make_input()
    report = make_report(critic_input, overall="revise", R5="fail")
    assert "CRIT-02" in codes(validate_critic_report(report, critic_input))


def test_unknown_ref_is_rejected():
    critic_input = make_input()
    report = make_report(critic_input, overall="revise", R5="fail")
    next(i for i in report["rubric"] if i["id"] == "R5")["evidence_refs"] = ["EV-9999"]
    assert "CRIT-02" in codes(validate_critic_report(report, critic_input))


def test_blocker_abstain_is_fail_closed():
    critic_input = make_input()
    report = make_report(critic_input, R3="abstain")
    assert "CRIT-06" in codes(validate_critic_report(report, critic_input))


def test_report_must_be_bound_to_frozen_input():
    critic_input = make_input()
    report = make_report(critic_input)
    report["critic_input_sha256"] = "f" * 64
    assert "CRIT-04" in codes(validate_critic_report(report, critic_input))


def test_round_budget_and_duplicate_rounds():
    critic_input = make_input()
    report = make_report(critic_input, round_index=4)
    assert "CRIT-07" in codes(validate_critic_report(report, critic_input))

    report = make_report(critic_input)
    assert "CRIT-07" in codes(
        validate_critic_report(report, critic_input, history=["b" * 64, "b" * 64])
    )


def test_repeated_round_is_a_no_progress_loop():
    critic_input = make_input()
    report = make_report(critic_input)
    first = _report_body_sha256(report)
    judge = make_report(critic_input)
    assert "CRIT-07" in codes(
        validate_critic_report(judge, critic_input, history=[first])
    )


def test_report_without_frozen_input_is_unbound():
    report = make_report(make_input())
    assert "CRIT-04" in codes(validate_critic_report(report))


def test_unverifiable_refs_fail_closed_without_manifest():
    report = make_report(make_input(), R1="fail")
    next(item for item in report["rubric"] if item["id"] == "R1")["evidence_refs"] = ["EV-0001"]
    assert "CRIT-02" in codes(validate_critic_report(report, None, "f" * 64))


def test_generator_reasoning_key_is_rejected():
    critic_input = make_input()
    critic_input["generator_reasoning"] = "the model thought..."
    assert "CRIT-05" in codes(validate_critic_input(critic_input))


def test_critic_cannot_assert_verdicts():
    critic_input = make_input()
    report = make_report(critic_input)
    next(i for i in report["rubric"] if i["id"] == "R1")["verdict"] = "partial"
    assert "CRIT-01" in codes(validate_critic_report(report, critic_input))

    report = make_report(critic_input)
    report["verdict"] = "pass"
    assert "CRIT-08" in codes(validate_critic_report(report, critic_input))


def test_missing_rubric_row_is_rejected():
    critic_input = make_input()
    report = make_report(critic_input)
    report["rubric"] = report["rubric"][:-1]
    assert "CRIT-01" in codes(validate_critic_report(report, critic_input))


def make_analysis():
    return {
        "gaps": [{"control_id": CONTROL_ID, "gap": "审计记录未覆盖 180 天",
                  "evidence_ids": ["EV-0001"]}],
        "remediation": [{"control_id": CONTROL_ID, "action": "调整 SLS 保留期",
                         "owner": "customer"}],
        "summary": {"text": "预评估显示部分条款仍需整改。",
                    "cited_control_ids": [CONTROL_ID]},
    }


def make_controls(verdict="partial", owner="customer"):
    return [{"control_id": CONTROL_ID, "verdict": verdict, "owner": owner}]


def test_valid_analysis_passes():
    assert validate_analysis(make_analysis(), make_controls()) == []


def test_analysis_cannot_fabricate_controls():
    analysis = make_analysis()
    analysis["gaps"][0]["control_id"] = "GB/T 22239-2019:9.9.9.9.a"
    assert "AN-02" in codes(validate_analysis(analysis, make_controls()))


def test_analysis_cannot_carry_scores_or_verdicts():
    analysis = copy.deepcopy(make_analysis())
    analysis["summary"]["score"] = 95.0
    assert "AN-05" in codes(validate_analysis(analysis, make_controls()))

    analysis = copy.deepcopy(make_analysis())
    analysis["gaps"][0]["verdict"] = "pass"
    assert "AN-05" in codes(validate_analysis(analysis, make_controls()))


def test_gap_on_passing_control_is_rejected():
    assert "AN-03" in codes(
        validate_analysis(make_analysis(), make_controls(verdict="pass"))
    )


def test_remediation_owner_must_match_judgment():
    analysis = make_analysis()
    analysis["remediation"][0]["owner"] = "alibaba-cloud"
    assert "AN-04" in codes(validate_analysis(analysis, make_controls()))


def test_summary_must_cite_controls():
    analysis = make_analysis()
    analysis["summary"] = {"text": "总体尚可。"}
    assert "AN-06" in codes(validate_analysis(analysis, make_controls()))


def test_authoritative_claims_are_blocked_but_disclaimers_pass():
    analysis = make_analysis()
    analysis["summary"]["text"] = "本系统已通过等保三级。"
    assert "AN-07" in codes(validate_analysis(analysis, make_controls()))

    analysis["summary"]["text"] = "本报告为预评估，不是等保测评报告。"
    assert validate_analysis(analysis, make_controls()) == []


def test_malformed_evidence_id_is_rejected():
    analysis = make_analysis()
    analysis["gaps"][0]["evidence_ids"] = ["EV-1"]
    assert "AN-01" in codes(validate_analysis(analysis, make_controls()))
