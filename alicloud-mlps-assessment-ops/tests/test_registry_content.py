"""Production registry content gates (PLAN Task 9).

The production registry is the runtime source of truth for control ids, owner,
risk and evidence specs. These tests build it from the YAML sources and assert
the content invariants a delivery cannot silently lose: canonical ids (with or
without a letter suffix, SPEC §6.2), L2/L3 coverage including single-sentence
clauses, platform ownership for physical controls, evidence wiring that passes
the registry validator, lineage (`extractor_version`), and the recorded
knowledge-compilation decisions.
"""

import re
import sys
from pathlib import Path

import yaml

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))

DATA = SKILL / "references" / "data"

from build_registry import build_index  # noqa: E402
from validate_registry import validate_index  # noqa: E402

CONTROL_ID = re.compile(r"^GB/T 22239-2019:(\d+\.)+\d+(\.[a-z])?$")


def _index():
    return build_index(DATA)


def _clause_letters(index, clause):
    prefix = "GB/T 22239-2019:%s." % clause
    return {
        control["control_id"].rsplit(".", 1)[1]
        for control in index["controls"]
        if control["control_id"].startswith(prefix)
    }


def test_production_registry_is_valid_and_complete():
    index = _index()
    assert validate_index(index) == []
    controls = index["controls"]
    assert len(controls) >= 422, len(controls)
    assert {control["level"] for control in controls} == {2, 3}
    ids = [control["control_id"] for control in controls]
    assert len(ids) == len(set(ids))
    assert all(CONTROL_ID.fullmatch(control_id) for control_id in ids)
    # Both baseline levels carry real content, not a single-level corpus.
    assert sum(1 for control in controls if control["level"] == 2) >= 130
    assert sum(1 for control in controls if control["level"] == 3) >= 200
    # Single-sentence clauses are controls too (item_id == clause_id).
    unlettered = [
        control for control in controls if not control["control_id"].rsplit(".", 1)[-1].isalpha()
    ]
    assert unlettered
    present = {control["control_id"] for control in controls}
    assert "GB/T 22239-2019:7.1.7.2" in present
    assert "GB/T 22239-2019:7.1.3.1" in present


def test_physical_controls_are_platform_owned():
    controls = _index()["controls"]
    physical = [control for control in controls if control["domain"] == "PHY"]
    assert physical
    assert all(control["owner"] == "alibaba-cloud" for control in physical)


def test_every_control_resolves_owner_risk_and_evidence():
    index = _index()
    registered = set(index["verdict_rules"])
    for control in index["controls"]:
        where = control["control_id"]
        assert control["owner"] in ("customer", "alibaba-cloud", "shared"), where
        assert control["risk_class"] in ("high", "medium", "low", "none"), where
        assert control["risk_basis"], where
        if control["risk_class"] == "high":
            # A high-risk judgment must cite a 附录G / 判例 basis, never a guess.
            assert "附录G" in control["risk_basis"] or "高风险判例" in control["risk_basis"], where
        specs = control["evidence_spec"]
        assert specs, where
        for spec in specs:
            assert spec["kind"] in ("api_response", "config_rule", "document"), where
            assert spec["probe"], where
            assert spec["predicate"], where
            assert spec["mapping_strength"] in ("full", "partial"), where
            rule_id = spec["judged_by"].split(":", 1)[1]
            assert rule_id in registered, (where, rule_id)
        assert control["family"], where


def test_every_control_has_extractor_version_and_sub_items():
    index = _index()
    for control in index["controls"]:
        where = control["control_id"]
        assert control["extractor_version"].startswith("manual@2019-clause-v1"), where
        for spec in control["evidence_spec"]:
            if spec["predicate"].startswith("sub_items."):
                clause = where.rsplit(".", 1)[0].split(":")[1]
                assert set(control["required_sub_items"]) == _clause_letters(
                    index, clause
                ), where


def test_compilation_decisions_are_recorded():
    decisions = yaml.safe_load(
        (DATA / "compilation-decisions.yml").read_text(encoding="utf-8")
    )["decisions"]
    kinds = {decision["decision"] for decision in decisions}
    assert {"compile", "no_dense_retrieval"} <= kinds
    for decision in decisions:
        assert decision["decision"] in ("compile", "no_dense_retrieval")
        assert decision["rationale"].strip()
        assert decision["re_evaluation_triggers"]
        amortization = decision["amortization"]
        assert amortization["Q"]
        assert amortization["p_h"]


def test_cloud_extension_controls_are_present_and_cloud_domain():
    index = _index()
    controls = index["controls"]
    cloud = [control for control in controls if control["domain"] == "CLOUD"]
    ids = {control["control_id"] for control in cloud}

    assert ids, "cloud extension requirements must be registered"
    assert any(control["level"] == 2 for control in cloud)
    assert any(control["level"] == 3 for control in cloud)
    assert any(i.startswith("GB/T 22239-2019:7.2.") for i in ids)
    assert any(i.startswith("GB/T 22239-2019:8.2.") for i in ids)
    # One control per verifiable item: L2 7.2 has 29 items, L3 8.2 has 46.
    assert len([i for i in ids if i.startswith("GB/T 22239-2019:7.2.")]) == 29
    assert len([i for i in ids if i.startswith("GB/T 22239-2019:8.2.")]) == 46

    for control in cloud:
        assert control["domain"] == "CLOUD", control["control_id"]
        assert control["level"] in (2, 3), control["control_id"]
        assert control["owner"] in ("shared", "customer", "alibaba-cloud")
        assert control["applicability"]["status"] == "conditional"
        assert "component_absent" in control["applicability"]["condition"]
        for spec in control["evidence_spec"]:
            assert spec["mapping_strength"] == "partial", control["control_id"]
            assert spec["kind"] == "document", control["control_id"]
            assert spec["judged_by"] == "rule:CLOUD.%s" % control["family"]


def test_cloud_sub_items_are_never_assumed():
    cloud = {
        control["control_id"]: control
        for control in _index()["controls"]
        if control["domain"] == "CLOUD"
    }
    for control_id, control in cloud.items():
        uses_sub_items = any(
            str(spec.get("predicate", "")).startswith(("sub_items.", "sub_items_"))
            for spec in control["evidence_spec"]
        )
        if uses_sub_items:
            assert control.get("required_sub_items"), control_id
    # Clause-level cloud controls (no letter) declare an explicit empty item set.
    singles = [cid for cid in cloud if not re.search(r"\.[a-z]$", cid)]
    assert len(singles) == 5, singles
    assert all(cloud[cid].get("required_sub_items") == [] for cid in singles)
