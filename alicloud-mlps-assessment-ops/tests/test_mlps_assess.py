import json, re, shutil, subprocess, sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
REG_MIN = SKILL / "tests" / "fixtures" / "registry-min"

from build_registry import build_index
from validate_registry import validate_index
import mlps_assess
from mlps_assess import cap_verdict, judge_bundle, judge_control
from mlps_fixtures import make_bundle

def test_build_index_is_deterministic():
    a = build_index(REG_MIN)
    assert a == build_index(REG_MIN)
    assert len(a["controls"]) == 2
    assert re.fullmatch(r"[0-9a-f]{12}", a["baseline_version"])

def test_control_id_must_be_canonical():
    index = build_index(REG_MIN)
    index["controls"][0]["control_id"] = "8.1.4.3"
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
