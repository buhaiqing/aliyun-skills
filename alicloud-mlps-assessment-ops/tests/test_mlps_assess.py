import json, re, shutil, subprocess, sys

import pytest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
REG_MIN = SKILL / "tests" / "fixtures" / "registry-min"

from build_registry import build_index
from validate_registry import validate_index
import mlps_assess
from mlps_assess import (
    cap_verdict, conclusion, judge_bundle, judge_control, main,
    render_report, score, validate_bundle, write_public_artifacts,
)
from mlps_fixtures import make_bundle

# Golden bundles (tests/fixtures/G1..G7) store a fixed as_of / collected_at.
# Pin the engine clock to that fixture instant so INV-05 freshness is a property
# of the fixture, not of the wall clock; fixture-relative helpers stay consistent
# because make_bundle derives its timestamps from NOW_UTC.
GOLDEN_NOW = "2026-12-10T02:15:03Z"
mlps_assess.NOW_UTC = GOLDEN_NOW

def test_build_index_is_deterministic():
    a = build_index(REG_MIN)
    assert a == build_index(REG_MIN)
    assert len(a["controls"]) == 2
    assert re.fullmatch(r"[0-9a-f]{12}", a["baseline_version"])

def test_control_id_must_be_canonical():
    index = build_index(REG_MIN)
    index["controls"][0]["control_id"] = "8.1.4.3"
    assert any("canonical" in e for e in validate_index(index))

def test_single_requirement_clause_id_has_no_letter():
    index = build_index(REG_MIN)
    index["controls"][0]["control_id"] = "GB/T 22239-2019:7.1.7.2"
    assert not any("canonical" in e for e in validate_index(index))
    index["controls"][0]["control_id"] = "GB/T 22239-2019:7.1.7.2.b.c"
    assert any("canonical" in e for e in validate_index(index))

def test_duplicate_control_id_rejected():
    index = build_index(REG_MIN)
    index["controls"][1]["control_id"] = index["controls"][0]["control_id"]
    assert any("duplicate" in e for e in validate_index(index))

def test_owner_and_mapping_strength_enums():
    index = build_index(REG_MIN)
    index["controls"][0]["owner"] = "vendor"
    index["controls"][0]["evidence_spec"][0]["mapping_strength"] = "strong"
    errors = validate_index(index)
    assert any("owner" in e for e in errors)
    assert any("mapping_strength" in e for e in errors)


def test_missing_domain_rejected():
    index = build_index(REG_MIN)
    index["controls"][0].pop("domain")
    assert any("domain" in e for e in validate_index(index))


def test_patch_overrides_base_field():
    index = build_index(REG_MIN)
    bnd = next(
        c for c in index["controls"]
        if c["control_id"] == "GB/T 22239-2019:8.1.3.2.a"
    )
    assert bnd["risk_class"] == "high"
    assert validate_index(index) == []


def test_summary_and_risk_basis_required():
    cid = "GB/T 22239-2019:8.1.3.2.a"
    for field in ("summary", "risk_basis"):
        index = build_index(REG_MIN)
        index["controls"][0].pop(field)
        errors = validate_index(index)
        assert any(cid in e and field in e for e in errors), errors

        index["controls"][0][field] = ""
        errors = validate_index(index)
        assert any(cid in e and field in e for e in errors), errors


def test_evidence_spec_fields_must_be_typed():
    cid = "GB/T 22239-2019:8.1.3.2.a"
    index = build_index(REG_MIN)
    spec = index["controls"][0]["evidence_spec"][0]

    spec["probe"] = ""
    spec["predicate"] = 123
    errors = validate_index(index)
    assert any(cid in e and ".probe" in e for e in errors), errors
    assert any(cid in e and ".predicate" in e for e in errors), errors

    del spec["predicate"]
    errors = validate_index(index)
    assert any(cid in e and ".predicate" in e for e in errors), errors

    del spec["kind"]
    errors = validate_index(index)
    assert any(cid in e and ".kind" in e for e in errors), errors


def test_build_index_carries_verdict_rules():
    index = build_index(REG_MIN)
    seeded = {"CTR.audit-retention", "BND.boundary-communication", "ORG.committee-charter"}
    assert seeded <= set(index["verdict_rules"])


def test_cli_reports_bad_patch_entry(tmp_path):
    data = tmp_path / "data"
    shutil.copytree(REG_MIN, data)
    (data / "patches" / "L3-bad.yml").write_text(
        "controls:\n  - risk_class: high\n", encoding="utf-8"
    )
    result = subprocess.run(
        [
            sys.executable,
            str(SKILL / "scripts" / "build_registry.py"),
            "--data-dir",
            str(data),
            "--out",
            str(tmp_path / "index.json"),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1
    assert "L3-bad.yml" in result.stderr
    assert "[0]" in result.stderr
    assert "Traceback" not in result.stderr


def test_config_rule_partial_mapping_caps_pass():
    assert cap_verdict("pass", "partial", {"config_rule"}) == "partial"


def test_config_rule_full_mapping_can_pass():
    assert cap_verdict("pass", "full", {"config_rule"}) == "pass"


def test_screenshot_only_caps_at_partial():
    assert cap_verdict("pass", "full", {"screenshot"}) == "partial"


def test_semantic_justification_allows_full_cap():
    assert cap_verdict("pass", "partial", {"config_rule"}, semantic_justified=True) == "pass"


def test_no_evidence_is_unknown():
    r = judge_control({"control_id": "GB/T 22239-2019:8.1.3.2.a", "evidence_spec": []}, {}, {})
    assert (r["verdict"], r["coverage"]) == ("unknown", "unevidenced")


def test_null_sub_item_is_unknown_not_partial():
    control = {"control_id": "GB/T 22239-2019:8.1.4.3.b", "evidence_spec": [
        {"kind": "api_response", "predicate": "sub_items.all_satisfied", "mapping_strength": "full"}]}
    ev = {"EV-1": {"evidence_id": "EV-1", "type": "api_response", "claims": [
        {"path": "$.a", "op": "eq", "value": 1}], "sub_items": {"a": True, "b": None}}}
    assert judge_control(control, ev, {})["verdict"] == "unknown"


def test_conflicting_evidence_is_unknown():
    control = {"control_id": "GB/T 22239-2019:8.1.3.2.a", "evidence_spec": [
        {"kind": "api_response", "predicate": "x", "mapping_strength": "full"}]}
    ev = {"EV-1": {"evidence_id": "EV-1", "type": "api_response", "claims": [{"path": "$.x", "op": "eq", "value": True}]},
          "EV-2": {"evidence_id": "EV-2", "type": "api_response", "claims": [{"path": "$.x", "op": "eq", "value": False}]}}
    r = judge_control(control, ev, {})
    assert r["verdict"] == "unknown" and "证据冲突" in r["gap"]


def test_semantic_lift_requires_approver():
    control = {"control_id": "GB/T 22239-2019:8.1.3.2.a", "evidence_spec": [
        {"kind": "config_rule", "predicate": "$.ok == true", "mapping_strength": "partial"}]}
    ev = {"EV-1": {"evidence_id": "EV-1", "type": "config_rule",
                   "semantic_equivalence_justified": True,
                   "claims": [{"path": "$.ok", "op": "eq", "value": True}]}}
    assert judge_control(control, ev, {})["verdict"] == "partial"


def test_semantic_lift_with_approver_can_pass():
    control = {"control_id": "GB/T 22239-2019:8.1.3.2.a", "evidence_spec": [
        {"kind": "config_rule", "predicate": "$.ok == true", "mapping_strength": "partial"}]}
    ev = {"EV-1": {"evidence_id": "EV-1", "type": "config_rule",
                   "semantic_equivalence_justified": True,
                   "approved_by": "customer-security-lead",
                   "claims": [{"path": "$.ok", "op": "eq", "value": True}]}}
    assert judge_control(control, ev, {})["verdict"] == "pass"


def test_non_boolean_sub_item_is_unknown():
    control = {"control_id": "GB/T 22239-2019:8.1.4.3.b", "evidence_spec": [
        {"kind": "api_response", "predicate": "sub_items.all_satisfied", "mapping_strength": "full"}]}
    ev = {"EV-1": {"evidence_id": "EV-1", "type": "api_response",
                   "claims": [{"path": "$.a", "op": "eq", "value": 1}],
                   "sub_items": {"a": True, "b": 1}}}
    result = judge_control(control, ev, {})
    assert result["verdict"] == "unknown"
    assert "b" in result["gap"] and "int" in result["gap"]


def test_judged_at_accepts_explicit_clock():
    result = judge_control(
        {"control_id": "GB/T 22239-2019:8.1.3.2.a", "evidence_spec": []},
        {}, {}, now_utc="2020-01-01T00:00:00Z")
    assert result["judged_at"] == "2020-01-01T00:00:00Z"


def test_judged_at_defaults_to_module_constant():
    first = judge_control({"control_id": "GB/T 22239-2019:8.1.3.2.a", "evidence_spec": []}, {}, {})
    second = judge_control({"control_id": "GB/T 22239-2019:8.1.3.2.a", "evidence_spec": []}, {}, {})
    assert first["judged_at"] == mlps_assess.NOW_UTC
    assert second["judged_at"] == first["judged_at"]


def test_judge_bundle_threads_explicit_clock(tmp_path):
    bundle = make_bundle(tmp_path)
    results = judge_bundle(bundle, now_utc="2020-01-01T00:00:00Z")
    assert results
    assert all(item["judged_at"] == "2020-01-01T00:00:00Z" for item in results)


def test_missing_required_sub_item_is_unknown_not_pass():
    control = {
        "control_id": "GB/T 22239-2019:8.1.4.3.b",
        "required_sub_items": ["a", "b", "c"],
        "evidence_spec": [
            {"kind": "api_response", "predicate": "sub_items.all_satisfied",
             "mapping_strength": "full"}
        ],
    }
    ev = {"EV-1": {"evidence_id": "EV-1", "type": "api_response",
                   "claims": [{"path": "$.a", "op": "eq", "value": True}],
                   "sub_items": {"a": True, "b": True}}}
    result = judge_control(control, ev, {})
    assert result["verdict"] == "unknown"
    assert "c" in result["gap"]


def test_all_required_sub_items_present_can_pass():
    control = {
        "control_id": "GB/T 22239-2019:8.1.4.3.b",
        "required_sub_items": ["a", "b"],
        "evidence_spec": [
            {"kind": "api_response", "predicate": "sub_items.all_satisfied",
             "mapping_strength": "full", "judged_by": "rule:CTR.audit-retention"}
        ],
    }
    ev = {"EV-1": {"evidence_id": "EV-1", "type": "api_response",
                   "sub_items": {"a": True, "b": True}}}
    assert judge_control(control, ev, {})["verdict"] == "pass"


def test_sub_item_predicate_requires_declared_required_items():
    index = {
        "baseline_version": "0" * 12,
        "verdict_rules": {"CTR.audit-retention": {"family": "audit-retention"}},
        "controls": [{
            "control_id": "GB/T 22239-2019:8.1.4.3.b",
            "level": 3,
            "domain": "CTR",
            "family": "audit-retention",
            "summary": "审计记录保护",
            "owner": "customer",
            "risk_class": "high",
            "risk_basis": "附录 G",
            "applicability": {"status": "applicable"},
            "evidence_spec": [{"kind": "api_response",
                               "probe": "SLS",
                               "predicate": "sub_items.all_satisfied",
                               "mapping_strength": "full",
                               "judged_by": "rule:CTR.audit-retention"}],
        }],
    }
    errors = validate_index(index)
    assert any("required_sub_items" in e for e in errors)


def test_clause_level_control_accepts_empty_sub_items():
    """Single-requirement clauses have no letters: [] is valid without sub_items preds."""
    index = build_index(REG_MIN)
    control = index["controls"][0]
    control["control_id"] = "GB/T 22239-2019:7.1.7.2"
    control["required_sub_items"] = []
    control["evidence_spec"][0]["predicate"] = "$.attested == true"
    assert not any("required_sub_items" in e for e in validate_index(index))
    # The same empty list is invalid as soon as a predicate relies on sub_items.
    control["evidence_spec"][0]["predicate"] = "sub_items.all_satisfied"
    assert any("required_sub_items" in e for e in validate_index(index))


def test_judge_bundle_is_idempotent_and_covers_every_control(tmp_path):
    """Re-judging the same bundle yields identical bytes and the exact control set."""
    bundle = make_bundle(tmp_path)
    first = judge_bundle(bundle)
    second = judge_bundle(bundle)
    assert [r["control_id"] for r in first] == [r["control_id"] for r in second]
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
    baseline = json.loads((bundle / "baseline.json").read_text(encoding="utf-8"))
    expected = sorted(c["control_id"] for c in baseline["controls"])
    assert [r["control_id"] for r in first] == expected


# ---------------------------------------------------------------------------
# Task 4: scoring and conclusion order
# ---------------------------------------------------------------------------


def _c(v, cov="evidenced", risk="low", domain="CTR", conf=None):
    row = {"verdict": v, "coverage": cov, "risk_class": risk, "domain": domain}
    if conf:
        row["confidence"] = conf
    return row


def test_all_na_is_insufficient_scope():
    s = score([_c("na")], {"controls": []}, {})
    assert s["official_style_score"] is None
    assert s["conclusion"] == "insufficient_scope"


def test_deterministic_share_ignores_na_rows():
    controls = [_c("na", conf="deterministic")] * 5 + [_c("unknown", "unevidenced", conf="interpretive")]
    s = score(controls, {"controls": []}, {})
    assert s["deterministic_share"] == 0.0
    assert s["confidence_band"] == "low"


def test_confidence_band_high_requires_effective_deterministic_share():
    controls = [_c("pass", conf="deterministic") for _ in range(9)] + [
        _c("pass", conf="interpretive")
    ]
    s = score(controls, {"controls": []}, {})
    assert s["deterministic_share"] == 0.9
    assert s["confidence_band"] == "high"


def test_conclusion_boundaries_90_and_91():
    ninety = score([_c("pass")] * 90 + [_c("fail")] * 10, {"controls": []}, {})
    ninety_one = score([_c("pass")] * 91 + [_c("fail")] * 9, {"controls": []}, {})
    assert ninety["official_style_score"] == 90.0
    assert ninety["conclusion"] == "基本符合"
    assert ninety_one["official_style_score"] == 91.0
    assert ninety_one["conclusion"] == "符合"


def test_zero_coverage_is_insufficient_evidence():
    s = score([_c("unknown", "unevidenced")] * 3, {"controls": []}, {})
    assert s["evidence_coverage_ratio"] == 0.0
    assert s["conclusion"] == "证据不足，无法给出结论"


def test_high_risk_fail_vetoes_score():
    controls = [_c("pass") for _ in range(9)] + [_c("fail", risk="high")]
    s = score(controls, {"controls": []}, {})
    assert s["official_style_score"] == 90.0
    assert s["conclusion"] == "不符合"


def test_unknown_not_in_numerator():
    s = score([_c("pass"), _c("unknown", "unevidenced")], {"controls": []}, {})
    assert s["official_style_score"] == 50.0
    assert s["score_interval"] == [50.0, 100.0]


def test_extension_requirements_are_in_official_denominator():
    controls = [_c("pass", domain="CTR"), _c("unknown", "unevidenced", domain="CLOUD")]
    s = score(controls, {"controls": []}, {})
    assert s["official_style_score"] == 50.0
    assert s["technical_scope_score"] == 50.0


def test_management_unknown_only_dents_official_style():
    controls = [_c("pass", domain="CTR"), _c("unknown", "unevidenced", domain="ORG")]
    s = score(controls, {"controls": []}, {})
    assert s["official_style_score"] == 50.0
    assert s["technical_scope_score"] == 100.0


def test_conclusion_boundaries():
    assert conclusion(90.0, .9, [], 0, 10) == "基本符合"
    assert conclusion(59.9, .9, [], 0, 10) == "不符合"
    assert conclusion(95.0, .9, [], .10, 10) == "基本符合（暂定）"
    assert conclusion(95.0, .9, [], .01, 10) == "符合"
    assert conclusion(95.0, .9, ["C-高风险"], .01, 10) == "基本符合"


# ---------------------------------------------------------------------------
# Task 5: bundle invariants
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("mutate,expected_inv", [
    ("pass_without_evidence", "INV-01"),
    ("na_without_approved_by", "INV-02"),
    ("natural_language_pass", "INV-09"),
    ("edited_score", "INV-10"),
    ("missing_supersedes", "INV-12"),
    ("config_rule_pass_without_justification", "INV-13"),
    ("doc_pass_with_broken_span", "INV-14"),
    ("pass_without_required_sub_item", "INV-15"),
    ("weak_only_pass", "INV-16"),
    ("stale_interpretive_pass", "INV-05"),
    ("edited_score_conclusion", "INV-10"),
])
def test_adversarial_invariants(tmp_path, mutate, expected_inv):
    bundle = make_bundle(tmp_path, mutate=mutate)
    assert expected_inv in {v["inv"] for v in validate_bundle(bundle)}


def test_payload_tamper_is_inv07(tmp_path):
    bundle = make_bundle(tmp_path)
    (bundle / "evidence" / "EV-0001.payload.json").write_text('{"tampered": true}')
    assert "INV-07" in {v["inv"] for v in validate_bundle(bundle)}


def test_secret_in_payload_is_inv08(tmp_path):
    bundle = make_bundle(tmp_path, secret_in_payload="LTAI5tExampleExample")
    assert "INV-08" in {v["inv"] for v in validate_bundle(bundle)}


def test_stale_config_rule_is_inv05(tmp_path):
    bundle = make_bundle(tmp_path, evidence_age_hours=25)
    assert "INV-05" in {v["inv"] for v in validate_bundle(bundle)}


def test_orphan_evidence_is_inv06(tmp_path):
    bundle = make_bundle(tmp_path, orphan_control="GB/T 22239-2019:9.9.9.9.a")
    assert "INV-06" in {v["inv"] for v in validate_bundle(bundle)}


def test_physical_owner_mismatch_is_inv11(tmp_path):
    bundle = make_bundle(tmp_path, mutate="physical_to_customer")
    assert "INV-11" in {v["inv"] for v in validate_bundle(bundle)}


def test_clean_bundle_has_no_violations(tmp_path):
    assert validate_bundle(make_bundle(tmp_path)) == []


def _rewrite_evidence(bundle, edit):
    path = bundle / "evidence" / "index.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    for row in rows:
        edit(row)
    path.write_text("".join(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n" for row in rows))


def test_missing_score_json_is_inv10(tmp_path):
    bundle = make_bundle(tmp_path)
    (bundle / "score.json").unlink()
    assert "INV-10" in {v["inv"] for v in validate_bundle(bundle)}


def test_missing_collected_at_is_inv05(tmp_path):
    bundle = make_bundle(tmp_path)
    _rewrite_evidence(bundle, lambda row: row.pop("collected_at", None))
    assert "INV-05" in {v["inv"] for v in validate_bundle(bundle)}


def test_future_collected_at_is_inv05(tmp_path):
    bundle = make_bundle(tmp_path)
    _rewrite_evidence(bundle, lambda row: row.__setitem__("collected_at", "2099-01-01T00:00:00Z"))
    assert "INV-05" in {v["inv"] for v in validate_bundle(bundle)}


def test_public_redaction_hides_secrets_and_ids():
    from mlps_assess import redact_public

    text = (
        "sg-abcdef123456 LTAI4Gabcdefghijklmn sk-aaaaaaaaaaaaaaaaaaaaaaaa "
        "1234567890123456 vpc-abc12345 i-abc12345 access_key_secret=SECRET123 "
        "AKIAABCDEFGHIJKLMNOP"
    )
    redacted = redact_public(text)
    for leaked in ("sg-abcdef123456", "sk-aaaaaaaa", "access_key_secret", "AKIAABCDEFGHIJKLMNOP"):
        assert leaked not in redacted
    assert "[REDACTED]" in redacted


def test_mixed_config_specs_need_approval_for_pass(tmp_path):
    """One partial config spec is enough to require justification, even if another is full."""
    bundle = make_bundle(tmp_path)
    baseline = json.loads((bundle / "baseline.json").read_text())
    for control in baseline["controls"]:
        specs = control.get("evidence_spec") or []
        if specs:
            specs.append(dict(specs[0], kind="config_rule", mapping_strength="partial"))
    (bundle / "baseline.json").write_text(json.dumps(baseline, ensure_ascii=False))

    def edit(row):
        row["type"] = "config_rule"
        row.pop("semantic_equivalence_justified", None)
        row.pop("approved_by", None)

    _rewrite_evidence(bundle, edit)
    assert "INV-13" in {v["inv"] for v in validate_bundle(bundle)}


def test_self_declared_full_cannot_bypass_partial_spec(tmp_path):
    """A collector-written `mapping_strength: full` must not lift a partial spec."""
    bundle = make_bundle(tmp_path)
    baseline = json.loads((bundle / "baseline.json").read_text())
    for control in baseline["controls"]:
        for spec in control.get("evidence_spec") or []:
            spec["mapping_strength"] = "partial"
    (bundle / "baseline.json").write_text(json.dumps(baseline, ensure_ascii=False))

    def edit(row):
        row["type"] = "config_rule"
        row["mapping_strength"] = "full"
        row.pop("semantic_equivalence_justified", None)
        row.pop("approved_by", None)

    _rewrite_evidence(bundle, edit)
    assert "INV-13" in {v["inv"] for v in validate_bundle(bundle)}


# ---------------------------------------------------------------------------
# Task 6: rendering and redaction
# ---------------------------------------------------------------------------


def test_report_has_mandatory_disclaimers(tmp_path):
    report = render_report(make_bundle(tmp_path))
    for phrase in ["不构成 GB/T 22239-2019 符合性测评结论",
                   "规则\"合规\"仅指符合规则定义本身",
                   "不构成法律意见"]:
        assert phrase in report
    assert report.strip().endswith("本报告为预评估/自评估，不是等保测评报告。")


def test_report_never_claims_official(tmp_path):
    report = render_report(make_bundle(tmp_path))
    assert "通过测评" not in report
    assert "达到 3 级要求" not in report


def test_public_report_has_no_identifiers(tmp_path):
    bundle = make_bundle(tmp_path)
    write_public_artifacts(bundle)
    public = (bundle / "report.public.md").read_text()
    assert not re.search(r"LTAI[0-9A-Za-z]{12,}", public)
    assert not re.search(r"\bi-[a-z0-9]{8,}\b", public)
    assert not re.search(r"\b\d{16}\b", public)
    assert "evidence/" not in public


def test_analysis_json_refines_text_but_never_verdicts(tmp_path):
    """The GCL layer supplies wording only; verdict/score still come from the engine."""
    bundle = make_bundle(tmp_path)
    control_id = judge_bundle(bundle)[0]["control_id"]
    (bundle / "analysis.json").write_text(json.dumps({
        "gaps": [{"control_id": control_id, "gap": "ANALYSIS-GAP"}],
        "remediation": [{"control_id": control_id, "action": "ANALYSIS-ACTION"}],
        "summary": {"text": "ANALYSIS-SUMMARY", "cited_control_ids": [control_id]},
    }, ensure_ascii=False))
    report = render_report(bundle)
    assert "ANALYSIS-GAP" in report
    assert "ANALYSIS-ACTION" in report
    assert "ANALYSIS-SUMMARY" in report
    # Judgments are untouched by the analysis layer.
    assert judge_bundle(bundle)[0]["verdict"] == "pass"
    assert score(judge_bundle(bundle))["official_style_score"] == 100.0


def test_summary_counts_come_from_matrix(tmp_path):
    bundle = make_bundle(tmp_path)
    report = render_report(bundle)
    assert "适用条款" in report and "已覆盖" in report


# ---------------------------------------------------------------------------
# Task 7: offline bundle recompute CLI
# ---------------------------------------------------------------------------


def test_bundle_from_bundle_recomputes_without_credentials(tmp_path, monkeypatch):
    bundle = make_bundle(tmp_path)
    monkeypatch.delenv("ALIBABA_CLOUD_ACCESS_KEY_ID", raising=False)
    monkeypatch.delenv("ALIBABA_CLOUD_ACCESS_KEY_SECRET", raising=False)
    assert main(["bundle", "--from-bundle", str(bundle)]) == 0


def test_bundle_exits_1_on_edited_score(tmp_path):
    bundle = make_bundle(tmp_path, mutate="edited_score")
    assert main(["bundle", "--from-bundle", str(bundle)]) == 1


# ---------------------------------------------------------------------------
# Task 8: golden bundles G1-G7
# ---------------------------------------------------------------------------

GOLDEN = SKILL / "tests" / "fixtures"
CASES = ["G1-full-pass", "G2-level2-baseline", "G3-typical-gaps", "G4-no-evidence",
         "G5-all-na", "G6-high-risk-veto", "G7-extension-denominator"]

@pytest.mark.parametrize("case", CASES)
def test_golden_bundle(case):
    bundle = GOLDEN / case
    assert main(["bundle", "--from-bundle", str(bundle), "--no-render"]) == 0
    expected = json.loads((bundle / "expected" / "score.json").read_text())
    actual = json.loads((bundle / "score.json").read_text())
    assert actual["conclusion"] == expected["conclusion"]
    assert actual["official_style_score"] == expected["official_style_score"]
    assert validate_bundle(bundle) == []
