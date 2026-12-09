import json, re, sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
REG_MIN = SKILL / "tests" / "fixtures" / "registry-min"

from build_registry import build_index
from validate_registry import validate_index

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
