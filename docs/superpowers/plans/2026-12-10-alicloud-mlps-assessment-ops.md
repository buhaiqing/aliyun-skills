# alicloud-mlps-assessment-ops Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build `alicloud-mlps-assessment-ops` — a read-only, evidence-backed MLPS 2.0 (GB/T 22239-2019) pre-assessment skill for L2/L3 Alibaba Cloud 定级对象, with a deterministic judge/score/validate/render core and LLM-only explanation/remediation under GCL.

**Architecture:** SKILL.md orchestrates intake → pre-flight → read-only evidence collection through product wrappers → deterministic judgment (`scripts/mlps_assess.py`) → LLM explanation under GCL → templated report. A versioned clause registry (`references/data/`) compiles to `index.json`; every verdict is evidence-bound and machine-recomputed.

**Tech Stack:** Python 3.10 (PyYAML + stdlib), pytest, bash wrappers over `aliyun >= 3.3.23`, Markdown runbooks.

**Spec:** `docs/superpowers/specs/2026-12-10-alicloud-mlps-assessment-ops-design.md` (executors read the spec alongside this plan; the plan argues from it).

## Global Constraints

- Read-only by default. No mutating Alibaba Cloud action without explicit current-session user confirmation recorded as `user_confirmation` in the trace (spec §8.1). `StartConfigRuleEvaluation` is a write.
- Never print credentials. `ALIBABA_CLOUD_ACCESS_KEY_SECRET` renders as `****`; payloads are redacted at collection (spec §6, §7).
- Wrapper-first: no naked `aliyun`. Baseline `aliyun >= 3.3.23`.
- Levels 2 and 3 only. Level is customer-declared, never inferred. L4 is rejected with an explicit explanation; no silent downgrade.
- Output is a pre-assessment/self-assessment, never an official 测评报告. Forbidden strings: `通过测评`, `达到 N 级要求`. Fixed tail: `本报告为预评估/自评估，不是等保测评报告。`
- Config rule `COMPLIANT` never equals a control verdict; `mapping_strength=partial` caps at `partial` unless semantic equivalence is justified and approved (INV-13).
- All artifacts under `.runtime/`; never commit `.runtime/`.
- Python 3.10 compatible (`python3 scripts/check_py310_compat.py` must pass).
- SKILL.md ≤ 300 lines (hard 400); frontmatter `description` < 1024 chars.
- Work in a dedicated worktree per the repo's `git-worktree` rule when executing.

## Knowledge Supply Decision

Applying the knowledge-compilation gate (Step 0): the reference corpus is small and structured (16 runbooks + the ~168-entry registry), runtime lookup is structured filtering over `index.json`, and no measured lookup-miss baseline exists. Conditions 2 and 3 fail, so do **not** build a RAG pipeline, vector index, summary tree, or dense retrieval leg. The two compilation disciplines that do pay are already in the design: provenance-bound typed registry entries (`baseline_version`) and claim–evidence verdict units (`evidence_id → payload_sha256 → control`). Re-evaluate only when the corpus becomes multi-standard or a measured lookup-miss baseline appears; the next cheap step would be a section-anchor index, not a vector DB.

## Review Focus

1. Stale evidence at the TTL boundary (config_rule 24h) still driving a deterministic `pass` → pinned by Task 3 (judge) and Task 5 (INV-05).
2. A multi-item control with one `null` sub-item must stay `unknown`, never `partial`/`fail` → Task 3.
3. An all-NA bundle must yield `insufficient_scope`, never 100% → Task 4.
4. One evidence file mapped to several controls with a mismatched spec must yield `EV_MISMATCH` → Task 5.
5. Public report/manifest leaking account IDs, instance IDs, AK/STS, or evidence paths → Task 6.

---

### Task 1: Skill scaffold, wrapper-first scripts, read-only policy

**Files:**
- Create: `alicloud-mlps-assessment-ops/SKILL.md`
- Create: `alicloud-mlps-assessment-ops/TODO.md`
- Create: `alicloud-mlps-assessment-ops/scripts/harness-lib.sh`
- Create: `alicloud-mlps-assessment-ops/scripts/mlps-harness-wrapper.sh`
- Create: `alicloud-mlps-assessment-ops/scripts/mlps-skillopt-wrapper.sh`
- Create: `alicloud-mlps-assessment-ops/assets/read-only-policy.json`
- Test: `alicloud-mlps-assessment-ops/tests/test_wrapper.sh`

**Interfaces:**
- Produces: `mlps_resolve_product(arg: str) -> str` (prints `config|sts`, exits 2 otherwise).
- Produces: wrapper CLI `./scripts/mlps-harness-wrapper.sh [product] <Subcommand> [params...]`; default product `config`. Accepted products `config` and `sts` only; every other product must be rejected so callers use the owning skill's wrapper (decision (a) in spec §8.2/#15.6).
- Produces: `assets/read-only-policy.json` — the P12 fact source (schema below).

- [ ] **Step 1: Write the failing test**

```bash
#!/bin/bash
# alicloud-mlps-assessment-ops/tests/test_wrapper.sh
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/harness-lib.sh
[[ "$(mlps_resolve_product config)" == "config" ]]
[[ "$(mlps_resolve_product sts)" == "sts" ]]
if ( mlps_resolve_product ecs ) >/dev/null 2>&1; then
  echo "FAIL: ecs must be rejected (use alicloud-ecs-ops wrapper)"; exit 1
fi
bash -n scripts/mlps-harness-wrapper.sh
bash -n scripts/mlps-skillopt-wrapper.sh
grep -q "EXECUTION MANDATORY RULE" SKILL.md
grep -q "harness-wrapper" SKILL.md
grep -q "skillopt-wrapper" SKILL.md
python3 - <<'PY'
import json
p = json.load(open('assets/read-only-policy.json'))
assert p['default'] == 'deny'
assert 'GetCallerIdentity' in p['services']['sts']
assert 'StartConfigRuleEvaluation' in p['write_actions']
PY
echo PASS
```

- [ ] **Step 2: Run it and confirm it fails**

Run: `bash alicloud-mlps-assessment-ops/tests/test_wrapper.sh`
Expected: FAIL — `scripts/harness-lib.sh: No such file or directory`.

- [ ] **Step 3: Implement `harness-lib.sh`**

Copy `alicloud-config-ops/scripts/harness-lib.sh` verbatim, then:
- Replace the skill identifiers: `SKILLOPT_LOG_LABEL="MLPS-SkillOpt"`, `SKILLOPT_SKILL_TAG="alicloud-mlps-assessment-ops"`, log file `mlps-skillopt-$(date +%Y%m%d).log`, runtime data `mlps-skillopt-runtime.json`.
- Append the pure function:

```bash
mlps_resolve_product() {
    case "${1:-}" in
        config|sts) printf '%s\n' "$1" ;;
        *) echo "[mlps] unsupported product '${1:-}' (use the owning product wrapper)" >&2; return 2 ;;
    esac
}
```

- Do not change the shared-core sourcing block (`skillopt-paths.sh`, `skillopt-core-lib.sh`).

- [ ] **Step 4: Implement both wrappers**

`mlps-harness-wrapper.sh` mirrors `alicloud-config-ops/scripts/config-harness-wrapper.sh`:

```bash
#!/bin/bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/harness-lib.sh"
PRODUCT="config"
if [[ ${#} -gt 0 && ( "$1" == "config" || "$1" == "sts" ) ]]; then
    PRODUCT="$(mlps_resolve_product "$1")"; shift
fi
if [[ ${#} -lt 1 ]]; then
    echo "Usage: $0 [config|sts] <subcommand> [params]" >&2
    exit 1
fi
SUBCMD="$1"; shift
echo "[Wrapper] alicloud-mlps-assessment-ops/scripts/mlps-harness-wrapper.sh ${PRODUCT} ${SUBCMD}" >&2
skillopt_wrap "$PRODUCT" "$SUBCMD" "$@"
```

`mlps-skillopt-wrapper.sh` is the legacy shim, identical to `alicloud-config-ops/scripts/config-skillopt-wrapper.sh` with the canonical target `mlps-harness-wrapper.sh`.

- [ ] **Step 5: Write `SKILL.md` skeleton**

Frontmatter exactly as spec §10.2 (name, description, license, compatibility, metadata including `standard: "GB/T 22239-2019"`, `assessment_levels: ["2","3"]`, `disclosure: "self-assessment only; not an official 测评报告"`). Body for now: title, one-paragraph scope, and the mandatory block:

```markdown
> **EXECUTION MANDATORY RULE**: every CLI step in this skill **MUST** run
> through the canonical wrapper `./scripts/mlps-harness-wrapper.sh`.
> `./scripts/mlps-skillopt-wrapper.sh` is the legacy compatibility shim; it
> `exec`s the canonical harness wrapper.
> Cross-product reads MUST use the owning product's
> `alicloud-<product>-ops/scripts/<product>-harness-wrapper.sh`.
> Use native `aliyun ...` **only** when the wrapper is missing or broken;
> state the fallback reason in the task output.
> Tests may set `_SKILLOPT_SKIP_WRAPPER_CHECK=1`.
```

- [ ] **Step 6: Write `assets/read-only-policy.json`**

```json
{
  "version": 1,
  "default": "deny",
  "services": {
    "config": ["ListConfigRules", "DescribeConfigRule", "DescribeComplianceSummary",
      "DescribeEvaluationResults", "GetDiscoveredResourceCounts",
      "GetDiscoveredResourceSummary", "ListDiscoveredResources",
      "DescribeDiscoveredResource", "DescribeConfigurationRecorder",
      "GetSupportedResourceTypes", "GetResourceComplianceTimeline"],
    "sts": ["GetCallerIdentity"],
    "sas": ["DescribeCheckWarningSummary", "DescribeCheckWarnings",
      "DescribeCloudCenterInstances", "DescribeVulList", "GetSecurityScoreRule"],
    "actiontrail": ["DescribeTrails", "LookupEvents"],
    "resourcemanager": ["ListAccounts"]
  },
  "write_actions": ["StartConfigRuleEvaluation", "StartConfigurationRecorder",
    "StopConfigRules", "DeleteConfigRules"],
  "write_action_policy": "explicit_confirmation"
}
```

- [ ] **Step 7: Run the test and the wrapper-first gate**

Run: `bash alicloud-mlps-assessment-ops/tests/test_wrapper.sh` → `PASS`
Run: `bash scripts/validate-wrapper-first-docs.sh` → this skill's line is `PASS`.

- [ ] **Step 8: Commit**

```bash
git add alicloud-mlps-assessment-ops docs/superpowers/plans/2026-12-10-alicloud-mlps-assessment-ops.md
git commit -m "feat(mlps): scaffold wrapper-first assessment skill"
```

---

### Task 2: Clause registry contract, builder, and validator

**Files:**
- Create: `alicloud-mlps-assessment-ops/scripts/build_registry.py`
- Create: `alicloud-mlps-assessment-ops/scripts/validate_registry.py`
- Create: `alicloud-mlps-assessment-ops/references/data/clause-registry.yml` (seed)
- Create: `alicloud-mlps-assessment-ops/references/data/families.yml` (seed)
- Create: `alicloud-mlps-assessment-ops/references/data/patches/L3-general.yml`, `patches/L3-cloud.yml` (seed)
- Create: `alicloud-mlps-assessment-ops/references/data/rules/owner-rules.yml`, `rules/evidence-map.yml`, `rules/verdict-rules.yml` (seed)
- Create: `alicloud-mlps-assessment-ops/references/data/index.json` (build output, committed)
- Create: `alicloud-mlps-assessment-ops/tests/fixtures/registry-min/` (2-control fixture: one technical, one management)
- Test: `alicloud-mlps-assessment-ops/tests/test_mlps_assess.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `build_index(data_dir: Path) -> dict` with `{"baseline_version": "<12 hex>", "controls": [Control...]}`; `validate_index(index: dict) -> list[str]` (`[]` = valid).
- Produces: CLI `build_registry.py --data-dir <dir> --out <file>` and `validate_registry.py <index.json>` (exit 0/1).
- Control fields (consumed by every later task): `control_id` (`GB/T 22239-2019:<clause>.<item>`), `level` (int min level), `domain`, `family`, `summary`, `owner` (`customer|alibaba-cloud|shared`), `risk_class` (`high|medium|low|none`), `risk_basis`, `applicability` (`{status: applicable|conditional, condition}`), `evidence_spec` (`[{kind, probe, predicate, mapping_strength}]`).

- [ ] **Step 1: Write the failing tests**

```python
# alicloud-mlps-assessment-ops/tests/test_mlps_assess.py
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
```

- [ ] **Step 2: Run and confirm failure**

Run: `python3 -m pytest alicloud-mlps-assessment-ops/tests/test_mlps_assess.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'build_registry'`.

- [ ] **Step 3: Implement the builder**

`build_registry.py`:
- Load `clause-registry.yml` (base entries), `families.yml` (family defaults), then apply `patches/*.yml` in lexical order (later patch wins per field), then join `rules/evidence-map.yml` and `rules/owner-rules.yml`.
- `baseline_version = sha256(canonical_json(registry + families + patches + evidence_map + owner_rules + verdict_rules))[:12]`; canonical JSON = `json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))`.
- Write `index.json` with `json.dump(..., ensure_ascii=False, indent=2, sort_keys=True)` + trailing newline.

- [ ] **Step 4: Implement the validator**

`validate_index` returns one error string per violation, prefixed with the control id. Rules: canonical id regex `^GB/T 22239-2019:(\d+\.)+\d+\.[a-z]$`; unique ids; `owner` enum; `risk_class` enum; `mapping_strength ∈ {full, partial}`; `evidence_spec` non-empty; every `judged_by` target exists in `verdict-rules.yml` (Task 11 fills it; seed has `CTR.audit-retention`).

- [ ] **Step 5: Seed the fixture and the data files**

`tests/fixtures/registry-min/`: one BND control (`GB/T 22239-2019:8.1.3.2.a`, owner `customer`, config_rule evidence, `mapping_strength: partial`) and one ORG control (`GB/T 22239-2019:8.1.7.1.b`, owner `shared`, document evidence, `full`). Seed `references/data/` with the same two controls so `index.json` is buildable from day one.

- [ ] **Step 6: Run tests**

Run: `python3 -m pytest alicloud-mlps-assessment-ops/tests/test_mlps_assess.py -q` → 4 passed.
Run: `python3 alicloud-mlps-assessment-ops/scripts/build_registry.py --data-dir alicloud-mlps-assessment-ops/references/data --out alicloud-mlps-assessment-ops/references/data/index.json && python3 alicloud-mlps-assessment-ops/scripts/validate_registry.py alicloud-mlps-assessment-ops/references/data/index.json` → exit 0.

- [ ] **Step 7: Commit**

```bash
git add alicloud-mlps-assessment-ops
git commit -m "feat(mlps): add clause registry contract and validators"
```

---

### Task 3: Deterministic judge with verdict caps

**Files:**
- Create: `alicloud-mlps-assessment-ops/scripts/mlps_assess.py`
- Create: `alicloud-mlps-assessment-ops/tests/mlps_fixtures.py`
- Modify: `alicloud-mlps-assessment-ops/tests/test_mlps_assess.py`

**Interfaces:**
- Consumes: Control fields from Task 2.
- Produces: `VERDICT_RANK = {"unknown": 0, "fail": 1, "partial": 2, "pass": 3}`, `MACHINE_EVIDENCE_TYPES = frozenset({"api_response", "config_rule", "scan_report"})`, `TTL_HOURS` (`api_response` 168, `config_rule` 24, `document` 4320, `interview` 2160, `scan_report` 168, `screenshot` 168, `log_sample` 168).
- Produces: `cap_verdict(raw: str, mapping_strength: str, evidence_types: set[str], semantic_justified: bool = False) -> str`.
- Produces: `judge_control(control: dict, evidence: dict[str, dict], rules: dict, now_utc: str | None = None) -> dict` (fields `control_id, level, applicability, owner, coverage, verdict, evidence_ids, gap, remediation, confidence, sub_items, judged_by, judged_at`). `now_utc=None` uses the module constant `NOW_UTC`.
- Produces: sub-item denominator gate (spec §6.9/§7.4 step 5c): when a control declares `required_sub_items` and any required key is absent from all matched evidence `sub_items`, the verdict is `unknown` with a gap naming the missing keys — the declared clause items are the denominator, never the reported ones.
- Produces: document-class span gate (spec §7.1/§7.4 step 5b): when the `pass` basis includes `document|interview|screenshot` evidence whose `span_ref` is missing or structurally invalid (`source_id/source_ref/source_sha256` empty, `char_start >= char_end`, non-int offsets), that evidence cannot support `pass` — cap the verdict at `partial` with a gap naming the evidence. The judge checks structure only; content hashing is INV-14 in Task 5.
- Produces: `judge_bundle(bundle_dir: Path, now_utc: str | None = None) -> list[dict]`; CLI `mlps_assess.py judge --bundle <dir>` writes `controls.jsonl`.
- Produces: fixture helper `make_bundle(tmp_path, controls=None, evidence=None, score=None, mutate=None, evidence_age_hours=None, orphan_control=None, secret_in_payload=None) -> Path` (writes a valid bundle; `mutate` applies the named adversarial mutation; account id `1234567890123456`, instance id `i-bp1example123`).

- [ ] **Step 1: Write the failing tests**

```python
from mlps_assess import cap_verdict, judge_control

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
```

- [ ] **Step 2: Run and confirm failure**

Run: `python3 -m pytest alicloud-mlps-assessment-ops/tests/test_mlps_assess.py -q`
Expected: FAIL — `ImportError: cannot import name 'cap_verdict'`.

- [ ] **Step 3: Implement the judge**

Implement the exact tree from spec §7.4 in this order: NA-valid → `na`; no evidence → `unknown`/`unevidenced`; conflicting claims → `unknown` with gap `证据映射不唯一，需人工裁决`; evaluate `evidence_spec` predicates; if any required sub-item is `null` → `unknown`; all true and all evidence machine types → `pass` deterministic; all true with document/interview/screenshot → `pass` interpretive; some true and no null → `partial`; else `fail`. Then apply `cap_verdict` with the maximum `mapping_strength` among matched specs and the union of evidence types. `config_rule` defaults to `partial` when the mapping strength is missing (INV-13 defense). `judged_by` is `rule:<family>.<rule>` from the matched spec.

- [ ] **Step 4: Run tests**

Run: `python3 -m pytest alicloud-mlps-assessment-ops/tests/test_mlps_assess.py -q` → all pass.

- [ ] **Step 5: Commit**

```bash
git add alicloud-mlps-assessment-ops
git commit -m "feat(mlps): deterministic judge with mapping-strength caps"
```

---

### Task 4: Composite scoring and conclusion order

**Files:**
- Modify: `alicloud-mlps-assessment-ops/scripts/mlps_assess.py`
- Modify: `alicloud-mlps-assessment-ops/tests/test_mlps_assess.py`

**Interfaces:**
- Consumes: control results from Task 3.
- Produces: `TECHNICAL_DOMAINS = ("BND", "NET", "CMP", "CTR", "CLOUD")`.
- Produces: `score(controls: list[dict], baseline: dict, rules: dict) -> dict` with keys `official_style_score, technical_scope_score, score_interval, evidence_coverage_ratio, unknown_ratio, partial_ratio, high_risk_flags, confidence_band, conclusion, counts`.
- Produces: `conclusion(official: float | None, coverage_ratio: float, high_risk: list[str], unknown_ratio: float, n_effective: int) -> str`.
- Produces: CLI `mlps_assess.py score --bundle <dir>` writes `score.json`.

- [ ] **Step 1: Write the failing tests**

```python
from mlps_assess import score, conclusion

def _c(v, cov="evidenced", risk="low", domain="CTR"):
    return {"verdict": v, "coverage": cov, "risk_class": risk, "domain": domain}

def test_all_na_is_insufficient_scope():
    s = score([_c("na")], {"controls": []}, {})
    assert s["official_style_score"] is None
    assert s["conclusion"] == "insufficient_scope"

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
```

- [ ] **Step 2: Run and confirm failure**

Run: `python3 -m pytest alicloud-mlps-assessment-ops/tests/test_mlps_assess.py -q`
Expected: FAIL — `ImportError: cannot import name 'score'`.

- [ ] **Step 3: Implement**

Implement spec §7.5 exactly:
- `N_A = non-na count`; `P/Pc/F/U` counts; `C_ev = count(coverage == "evidenced" and verdict != "na")`.
- `official_style_score = P / N_A * 100` (round 4), `None` when `N_A == 0`.
- `score_interval = [official, (P+U)/N_A*100]`; `evidence_coverage_ratio = C_ev/N_A`; `unknown_ratio = U/N_A`; `partial_ratio = Pc/N_A`.
- `technical_scope_score` = same formula restricted to `domain in TECHNICAL_DOMAINS`.
- `confidence_band`: `high` iff coverage ≥ 0.85 and unknown ≤ 0.05 and deterministic_share ≥ 0.7; `medium` iff coverage ≥ 0.6; else `low`.
- `conclusion` in the exact order: `insufficient_scope` → high-risk `fail` → `<60` 不符合 → `60..90` 基本符合 → `>90` with flags 基本符合 → `>90` with unknown > 5% 基本符合（暂定） → 符合.

- [ ] **Step 4: Run tests**

Run: `python3 -m pytest alicloud-mlps-assessment-ops/tests/test_mlps_assess.py -q` → all pass.

- [ ] **Step 5: Commit**

```bash
git add alicloud-mlps-assessment-ops
git commit -m "feat(mlps): dual-scope scoring with conservative conclusions"
```

---

### Task 5: Bundle validation (INV-01 … INV-15)

**Files:**
- Create: `alicloud-mlps-assessment-ops/scripts/validate-assessment-bundle.py`
- Modify: `alicloud-mlps-assessment-ops/scripts/mlps_assess.py`
- Modify: `alicloud-mlps-assessment-ops/tests/test_mlps_assess.py`

**Interfaces:**
- Consumes: `judge_bundle`, `score`, evidence/score contracts.
- Produces: `validate_bundle(bundle_dir: Path) -> list[dict]` (`{"inv", "target", "detail"}`).
- Produces: `scan_secrets(text: str) -> list[str]` (patterns: `LTAI[0-9A-Za-z]{12,}`, `AKIA[0-9A-Z]{16}`, `sk-[A-Za-z0-9]{20,}`, `(?i)access[_-]?key[_-]?secret\s*[:=]\s*\S+`).
- Produces: CLI `validate-assessment-bundle.py <bundle>` exits 1 and prints one `INV-xx target: detail` line per violation.

- [ ] **Step 1: Write the failing tests**

```python
import pytest
from mlps_assess import validate_bundle
from mlps_fixtures import make_bundle

@pytest.mark.parametrize("mutate,expected_inv", [
    ("pass_without_evidence", "INV-01"),
    ("na_without_approved_by", "INV-02"),
    ("natural_language_pass", "INV-09"),
    ("edited_score", "INV-10"),
    ("missing_supersedes", "INV-12"),
    ("config_rule_pass_without_justification", "INV-13"),
    ("doc_pass_with_broken_span", "INV-14"),
    ("pass_without_required_sub_item", "INV-15"),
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
```

- [ ] **Step 2: Run and confirm failure**

Run: `python3 -m pytest alicloud-mlps-assessment-ops/tests/test_mlps_assess.py -q`
Expected: FAIL — `ImportError: cannot import name 'validate_bundle'`.

- [ ] **Step 3: Implement the 13 invariants**

Implement each exactly as spec §7.3:
- INV-01: pass ⇒ `coverage == "evidenced"`, `evidence_ids` non-empty, every id exists.
- INV-02: na ⇒ reason enum, text non-empty (warn when < 10 chars, do not fail), `approved_by` non-empty, platform fields when `owner == "alibaba-cloud"`.
- INV-03: `unevidenced` ⇒ verdict in `{unknown, na}`; pass/partial/fail ⇒ evidence non-empty.
- INV-04: score numerator equals pass count; unknown stays in the denominator.
- INV-05: deterministic pass ⇒ all evidence types in `MACHINE_EVIDENCE_TYPES`, none stale, `judged_by` starts with `rule:`.
- INV-06: every `evidence.control_ids` entry exists in the baseline.
- INV-07: payload sha256 matches; resolved payload path is inside the bundle (`Path.resolve().is_relative_to(bundle.resolve())`).
- INV-08: every secret hit is listed in `redactions`; any unlisted hit fails.
- INV-09: pass basis must have non-empty `claims` and no `summary_only: true`.
- INV-10: recomputed score equals `score.json` within 1e-6 and `N_A` matches; when `matrix.json` exists, its counts equal the summary counts.
- INV-11: partial/fail ⇒ gap, remediation action, owner non-empty; result owner equals the baseline owner (physical-environment controls are `alibaba-cloud`).
- INV-12: a superseding record's `supersedes` points to an earlier line with the same control id.
- INV-13: config_rule evidence with `mapping_strength=partial` ⇒ verdict rank ≤ partial; pass requires `semantic_equivalence_justified: true` and `approved_by`.
- INV-14: a `pass` whose basis includes `document|interview|screenshot` evidence ⇒ that evidence has a complete `span_ref` (`source_id`, `source_ref`, `source_sha256`, `char_start`, `char_end`, `excerpt`, `excerpt_sha256`), the source file resolves inside the bundle, `char_start < char_end <= len(source)`, `sha256(source[char_start:char_end]) == excerpt_sha256`, and `excerpt` equals the slice verbatim. Mirror the `sha256`/path-containment helpers INV-07 already uses; do not re-declare them.
- INV-15: a control that declares `required_sub_items` may only carry `pass|partial|fail` when the result's `sub_items` cover every required key; otherwise only `unknown|na`. Recomputed from the baseline control, not from the result's own list (otherwise the check is tautological).

- [ ] **Step 4: Run tests**

Run: `python3 -m pytest alicloud-mlps-assessment-ops/tests/test_mlps_assess.py -q` → all pass.

- [ ] **Step 5: Commit**

```bash
git add alicloud-mlps-assessment-ops
git commit -m "feat(mlps): enforce 13 bundle invariants"
```

---

### Task 6: Report rendering, public redaction, and manifest

**Files:**
- Create: `alicloud-mlps-assessment-ops/scripts/render_report.py`
- Create: `alicloud-mlps-assessment-ops/assets/templates/assessment-report.md`
- Create: `alicloud-mlps-assessment-ops/assets/templates/evidence-index.csv`
- Create: `alicloud-mlps-assessment-ops/assets/templates/remediation-plan.md`
- Modify: `alicloud-mlps-assessment-ops/scripts/mlps_assess.py`
- Modify: `alicloud-mlps-assessment-ops/tests/test_mlps_assess.py`

**Interfaces:**
- Consumes: bundle artifacts from Tasks 3–5.
- Produces: `render_report(bundle_dir: Path, public: bool = False) -> str`.
- Produces: `redact_public(text: str, bundle: dict) -> str` (replaces account ids, instance ids, VPC/region resource ids, evidence paths with stable placeholders).
- Produces: `write_public_artifacts(bundle_dir: Path) -> None` (writes `report.public.md`, `manifest.public.json`).
- Produces: CLI `mlps_assess.py render --bundle <dir> --format md|public-md|csv|json` and `render_report.py <bundle>`.

- [ ] **Step 1: Write the failing tests**

```python
import re
from mlps_assess import render_report, write_public_artifacts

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

def test_summary_counts_come_from_matrix(tmp_path):
    bundle = make_bundle(tmp_path)
    report = render_report(bundle)
    assert "适用条款" in report and "已覆盖" in report
```

- [ ] **Step 2: Run and confirm failure**

Run: `python3 -m pytest alicloud-mlps-assessment-ops/tests/test_mlps_assess.py -q`
Expected: FAIL — `ImportError: cannot import name 'render_report'`.

- [ ] **Step 3: Implement**

- Templates render sections 0–8 from spec §9.1; the summary counts are aggregated from `matrix.json` (never hand-written).
- Disclaimers D1–D5 verbatim from spec §9.4; D1 on the cover and footer; fixed tail sentence.
- `public=True` drops evidence ids/paths, raw resource ids, account ids; keeps verdicts, clause ids, gap/action text after `redact_public`.
- `manifest.public.json`: `{assessment_id, as_of, level, baseline_version, controls: [{control_id, verdict}], evidence: [{evidence_id, type, collected_at, sha256, control_ids}]}`.
- `matrix.json`: `{rows: [...], counts: {pass, partial, fail, na, unknown, effective, coverage: {evidenced, partial, unevidenced}}}`.

- [ ] **Step 4: Run tests**

Run: `python3 -m pytest alicloud-mlps-assessment-ops/tests/test_mlps_assess.py -q` → all pass.

- [ ] **Step 5: Commit**

```bash
git add alicloud-mlps-assessment-ops
git commit -m "feat(mlps): render internal/public reports with redaction"
```

---

### Task 6b: GCL critic and generator contracts (spec §7.6, §11)

**Files:**
- Create: `alicloud-mlps-assessment-ops/scripts/gcl_validate.py`
- Create: `alicloud-mlps-assessment-ops/tests/test_gcl_validate.py`

**Interfaces:**
- Produces: `validate_critic_input(payload) -> list[dict]` (`{"crit","detail"}`; empty list = pass). Rejects forbidden keys recursively (`request|user_request|reasoning|chain_of_thought|messages|prompt|transcript`) and requires `rubric == [R1..R12]`, `evidence_manifest[{evidence_id,type,sha256}]`, `controls`, `score`, `report_draft`.
- Produces: `validate_critic_report(report, critic_input=None, expected_input_sha256=None, history=None) -> list[dict]`. `CRIT-01` rubric exactly covers R1..R12; `CRIT-02` every `fail` cites an existing `EV-*`/control, and an unverifiable ref fails closed; `CRIT-03` BLOCKER fail ⇒ overall ≠ accept, `R8|R12` fail ⇒ abort; `CRIT-04` `critic_input_sha256` equals `_canonical_sha256(critic_input)` (or the expected sha), and no binding source is an error; `CRIT-06` BLOCKER `abstain` ⇒ overall ≠ accept; `CRIT-07` `round_index ∈ 1..3` and the orchestrator-supplied `history` contains no repeated report-body hash; `CRIT-08` report carries no deterministic fields outside rubric rows.
- Produces: `validate_analysis(analysis, controls) -> list[dict]`. `AN-01` evidence ids exist; `AN-02` control ids exist; `AN-03` gaps only on `partial|fail|unknown`; `AN-04` remediation owner equals result owner; `AN-05` no `verdict|score|official_style_score|conclusion|coverage` keys; `AN-06` summary cites ≥1 control; `AN-07` authoritative phrasing blocked unless negated.
- Produces: CLI `gcl_validate.py input|report|analysis <json...>` — exit 0 clean, 1 with `CRIT-xx`/`AN-xx` lines on stderr.

**Steps:**

- [ ] **Step 1: Write the failing tests**

Cover spec §12 A16–A27 one test each; assert exact codes (`CRIT-03`, `AN-07`, ...). Include the negative-disclaimer case: `本报告为预评估，不是等保测评报告` must pass `AN-07`.

- [ ] **Step 2: Run and confirm failure**

Run: `python3 -m pytest alicloud-mlps-assessment-ops/tests/test_gcl_validate.py -q`
Expected: FAIL — `ModuleNotFoundError: gcl_validate`.

- [ ] **Step 3: Implement**

- Pure functions, stdlib only, Python 3.10.
- Keep `RUBRIC_LEVELS` (R1–R12 → BLOCKER/MAJOR) and `ABORT_RULES = {"R8","R12"}` as module constants; `RUBRIC_IDS` is numeric order (`R1`…`R12`), never sorted lexicographically.
- `_canonical_sha256` = sha256 of `json.dumps(..., sort_keys=True, ensure_ascii=False, separators=(",",":"))`.
- Authority check skips a match immediately preceded by a negation (`不|非|不是|并非|不构成`) within 6 chars.

- [ ] **Step 4: Run tests**

Run: `python3 -m pytest alicloud-mlps-assessment-ops/tests/test_gcl_validate.py -q` → all pass.

- [ ] **Step 5: Commit**

```bash
git add alicloud-mlps-assessment-ops/scripts/gcl_validate.py alicloud-mlps-assessment-ops/tests/test_gcl_validate.py
git commit -m "feat(mlps): machine-enforce the GCL critic and generator contracts"
```

---

### Task 7: Offline bundle recompute and CLI contract

**Files:**
- Modify: `alicloud-mlps-assessment-ops/scripts/mlps_assess.py`
- Modify: `alicloud-mlps-assessment-ops/tests/test_mlps_assess.py`

**Interfaces:**
- Produces: `bundle_from_dir(bundle_dir: Path) -> dict` (`{"controls": int, "official_style_score": float, "recomputed": bool, "violations": [...]}`).
- Produces: CLI `mlps_assess.py bundle --from-bundle <dir> [--no-render]`; exit 0 when recompute matches and no violations, exit 1 otherwise.
- Produces: `main(argv: list[str]) -> int`.

- [ ] **Step 1: Write the failing test**

```python
from mlps_assess import main

def test_bundle_from_bundle_recomputes_without_credentials(tmp_path, monkeypatch):
    bundle = make_bundle(tmp_path)
    monkeypatch.delenv("ALIBABA_CLOUD_ACCESS_KEY_ID", raising=False)
    monkeypatch.delenv("ALIBABA_CLOUD_ACCESS_KEY_SECRET", raising=False)
    assert main(["bundle", "--from-bundle", str(bundle)]) == 0

def test_bundle_exits_1_on_edited_score(tmp_path):
    bundle = make_bundle(tmp_path, mutate="edited_score")
    assert main(["bundle", "--from-bundle", str(bundle)]) == 1
```

- [ ] **Step 2: Run and confirm failure**

Run: `python3 -m pytest alicloud-mlps-assessment-ops/tests/test_mlps_assess.py -q -k bundle_from_bundle`
Expected: FAIL — `AttributeError: module 'mlps_assess' has no attribute 'main'`.

- [ ] **Step 3: Implement**

`bundle` loads the bundle, re-runs `judge_bundle` and `score`, compares with the persisted `score.json` (1e-6), runs `validate_bundle`, and renders when not `--no-render`. It must not read credentials or call the network. `main` dispatches `judge|score|validate|render|bundle` and returns the exit code.

- [ ] **Step 4: Run tests**

Run: `python3 -m pytest alicloud-mlps-assessment-ops/tests/test_mlps_assess.py -q` → all pass.

- [ ] **Step 5: Commit**

```bash
git add alicloud-mlps-assessment-ops
git commit -m "feat(mlps): offline bundle recompute CLI"
```

---

### Task 8: Golden fixtures G1–G7 and adversarial matrix

**Files:**
- Create: `alicloud-mlps-assessment-ops/tests/fixtures/G1-full-pass/` … `G7-extension-denominator/` (each: `intake.yaml`, `assessment.json`, `scope.json`, `baseline.json`, `evidence/`, `expected/control-results.jsonl`, `expected/score.json`, `expected/violations.txt`)
- Modify: `alicloud-mlps-assessment-ops/tests/test_mlps_assess.py`

**Interfaces:**
- Consumes: `main(["bundle", "--from-bundle", ...])` from Task 7.
- Produces: golden directory layout consumed by Track 1 commands in spec §10.6.

- [ ] **Step 1: Write the failing parameterized golden test**

```python
GOLDEN = SKILL / "tests" / "fixtures"
CASES = ["G1-full-pass", "G2-level2-baseline", "G3-typical-gaps", "G4-no-evidence",
         "G5-all-na", "G6-high-risk-veto", "G7-extension-denominator"]

@pytest.mark.parametrize("case", CASES)
def test_golden_bundle(case):
    bundle = GOLDEN / case
    assert main(["bundle", "--from-bundle", str(bundle)]) == 0
    expected = json.loads((bundle / "expected" / "score.json").read_text())
    actual = json.loads((bundle / "score.json").read_text())
    assert actual["conclusion"] == expected["conclusion"]
    assert actual["official_style_score"] == expected["official_style_score"]
```

- [ ] **Step 2: Run and confirm failure**

Run: `python3 -m pytest alicloud-mlps-assessment-ops/tests/test_mlps_assess.py -q -k golden`
Expected: FAIL — fixture directory missing.

- [ ] **Step 3: Build the seven golden bundles**

| Case | Shape | Expected |
|---|---|---|
| G1-full-pass | 3 L3 controls, all machine evidence, full mapping | conclusion `符合`, score 100.0 |
| G2-level2-baseline | L2 registry subset | all applicable, no L3-only controls |
| G3-typical-gaps | 1 pass, 1 partial, 1 fail with remediation | gaps present, INV-11 clean |
| G4-no-evidence | no evidence files | all `unknown`, score 0.0, never pass |
| G5-all-na | every control na with justification | `insufficient_scope`, score `null` |
| G6-high-risk-veto | 9 pass + 1 high-risk fail | score 90.0, conclusion `不符合` |
| G7-extension-denominator | 1 pass technical + 1 unknown CLOUD | score 50.0 |

Expected files are generated by running the implementation once and reviewed by hand; every value must be justified from the spec formula, not copied blindly.

- [ ] **Step 4: Run the full suite**

Run: `python3 -m pytest alicloud-mlps-assessment-ops/tests/test_mlps_assess.py -q` → all pass.

- [ ] **Step 5: Commit**

```bash
git add alicloud-mlps-assessment-ops
git commit -m "test(mlps): add golden bundles G1-G7"
```

---

### Task 9: Full L2/L3 clause registry content

**Files:**
- Modify: `alicloud-mlps-assessment-ops/references/data/clause-registry.yml`
- Modify: `alicloud-mlps-assessment-ops/references/data/families.yml`
- Modify: `alicloud-mlps-assessment-ops/references/data/patches/L3-general.yml`, `patches/L3-cloud.yml`
- Modify: `alicloud-mlps-assessment-ops/references/data/rules/owner-rules.yml`, `rules/evidence-map.yml`, `rules/verdict-rules.yml`
- Modify: `alicloud-mlps-assessment-ops/references/data/index.json` (rebuild)
- Create: `alicloud-mlps-assessment-ops/references/data/compilation-decisions.yml`
- Modify: `alicloud-mlps-assessment-ops/scripts/validate_registry.py`
- Modify: `alicloud-mlps-assessment-ops/tests/test_mlps_assess.py`

**Interfaces:**
- Consumes: the Task 2 schema.
- Produces: the production `index.json` used by every L2/L3 run.
- Produces: `extractor_version` on every control (spec §6.9), `required_sub_items` on every control whose `evidence_spec` uses a `sub_items.*` predicate (spec §6.9: the clause's sub-item denominator, transcribed from GB/T, never derived from evidence), and `compilation-decisions.yml` (spec §6.9: `decision_id`, decision, rationale, amortization assumption `Q`/`p_h`, re-evaluation triggers). `validate_index` must require non-empty `extractor_version` and, for `sub_items` predicates, a non-empty duplicate-free `required_sub_items`; `compilation-decisions.yml` stays out of `baseline_version`.

- [ ] **Step 1: Write the failing registry tests**

```python
from build_registry import build_index
from validate_registry import validate_index
DATA = SKILL / "references" / "data"

def test_production_registry_is_valid_and_complete():
    index = build_index(DATA)
    assert validate_index(index) == []
    assert len(index["controls"]) >= 168
    ids = {c["control_id"] for c in index["controls"]}
    for cid in ["GB/T 22239-2019:7.1.7.1.b", "GB/T 22239-2019:7.1.7.2.a",
                "GB/T 22239-2019:8.1.7.2.b", "GB/T 22239-2019:8.1.4.3.b",
                "GB/T 22239-2019:8.1.5.4.a"]:
        assert cid in ids

def test_physical_environment_owner_is_alibaba_cloud():
    index = build_index(DATA)
    phys = [c for c in index["controls"] if c["domain"] == "PHY"]
    assert phys and all(c["owner"] == "alibaba-cloud" for c in phys)

def test_every_control_has_owner_evidence_and_risk():
    index = build_index(DATA)
    assert all(c["owner"] and c["evidence_spec"] and c["risk_class"] for c in index["controls"])

def test_every_control_has_extractor_version():
    index = build_index(DATA)
    assert all(str(c.get("extractor_version") or "").strip() for c in index["controls"])

def test_compilation_decisions_recorded():
    doc = yaml.safe_load((DATA / "compilation-decisions.yml").read_text(encoding="utf-8"))
    decisions = doc["decisions"]
    assert decisions and all(d.get("decision_id") and d.get("decision") and d.get("rationale") for d in decisions)
    assert {"compile", "no_dense_retrieval"} <= {d["decision"] for d in decisions}
```

- [ ] **Step 2: Run and confirm failure**

Run: `python3 -m pytest alicloud-mlps-assessment-ops/tests/test_mlps_assess.py -q -k production_registry`
Expected: FAIL — `assert len(...) >= 168` (seed has 2).

- [ ] **Step 3: Populate the registry, family by family**

Guidance for the implementer:
- Extract L2 clauses from §7.1.x and L3 additions from §8.1.x of GB/T 22239-2019; store the L3 delta as patches over the L2 base so L2/L3 share one base.
- One control per lettered item (`a`, `b`, …); `summary` ≤ 60 chars, never the clause's full text.
- Domains per spec §6.6: `PHY/NET/BND/CMP/CTR/POL/ORG/PER/BLD/OPS/CLOUD`.
- Owner: physical environment and cloud-infrastructure responsibilities → `alibaba-cloud`; customer configurable surfaces → `customer`; joint → `shared`.
- `evidence-map.yml`: map every Config MLPS precheck rule (L2 package 38 rules, L3 package 85 rules per the official pages) to at least one control with `mapping_strength: partial` unless semantic equivalence is justified; map SAS/ActionTrail/RAM probes to CMP/CTR controls.
- `risk_class`: `high` for the high-risk judgment guide cases (e.g. authentication bypass, audit off, public exposure of management ports); record `risk_basis`.
- Mark uncertain mappings in TODO.md rather than guessing silently.

- [ ] **Step 4: Rebuild and validate**

Run: `python3 alicloud-mlps-assessment-ops/scripts/build_registry.py --data-dir alicloud-mlps-assessment-ops/references/data --out alicloud-mlps-assessment-ops/references/data/index.json`
Run: `python3 alicloud-mlps-assessment-ops/scripts/validate_registry.py alicloud-mlps-assessment-ops/references/data/index.json` → exit 0.
Run: `python3 -m pytest alicloud-mlps-assessment-ops/tests/test_mlps_assess.py -q` → all pass.

- [ ] **Step 5: Commit**

```bash
git add alicloud-mlps-assessment-ops
git commit -m "feat(mlps): populate L2/L3 clause registry and evidence map"
```

---

### Task 10: Runbook docs I — control model, evidence mapping, scoring, workflow

**Files:**
- Create: `alicloud-mlps-assessment-ops/references/core-concepts.md`
- Create: `alicloud-mlps-assessment-ops/references/mlps-control-model.md`
- Create: `alicloud-mlps-assessment-ops/references/evidence-mapping.md`
- Create: `alicloud-mlps-assessment-ops/references/coverage-scoring.md`
- Create: `alicloud-mlps-assessment-ops/references/assessment-workflow.md`

**Interfaces:**
- Consumes: implementation behavior from Tasks 2–9.
- Produces: the five-stage workflow the SKILL.md links to.

- [ ] **Step 1: Write the docs**

- `core-concepts.md` content: 定级对象/边界/级别声明/控制项/证据/覆盖/判定/差距/整改/责任方 glossary with the fixed EN terms; what the skill is and is not (N1–N7).
- `mlps-control-model.md`: requirement sets, L2/L3 domains, family table, NA rules (4 reasons), owner model, platform attestation.
- `evidence-mapping.md`: evidence schema, TTL table, mapping_strength rules, Config rule ≠ verdict, EV_MISMATCH, document-class `span_ref` provenance (verbatim excerpt + offsets + `excerpt_sha256`, INV-14) and `extractor_version`.
- `coverage-scoring.md`: three orthogonal dimensions, the two score scopes, formula block, conclusion order, confidence band, worked boundary examples (60/90, all-NA).
- `assessment-workflow.md`: the five stages with pre-flight P1–P13, intake Q1–Q12, boundary resolution, evidence collection via owning wrappers, judgment, GCL analysis, report. Each stage: preconditions → execute → validate → recover.

- [ ] **Step 2: Verify docs gates**

Run: `grep -nE '\{\{[^}]*$' alicloud-mlps-assessment-ops/references/*.md` → no matches.
Run: `python3 scripts/audit-fence-parity.py alicloud-mlps-assessment-ops/references` → exit 0.
Run: `python3 -m pytest scripts/skill_docs_test.py -q` → all pass.

- [ ] **Step 3: Commit**

```bash
git add alicloud-mlps-assessment-ops
git commit -m "docs(mlps): control model, evidence mapping, scoring, workflow"
```

---

### Task 11: Runbook docs II — management, report, prompts, rubric, troubleshooting

**Files:**
- Create: `alicloud-mlps-assessment-ops/references/management-requirements-checklist.md`
- Create: `alicloud-mlps-assessment-ops/references/report-templates.md`
- Create: `alicloud-mlps-assessment-ops/references/prompt-examples.md`
- Create: `alicloud-mlps-assessment-ops/references/rubric.md`
- Create: `alicloud-mlps-assessment-ops/references/prompt-templates.md`
- Create: `alicloud-mlps-assessment-ops/references/troubleshooting.md`
- Create: `alicloud-mlps-assessment-ops/references/cli-usage.md`
- Create: `alicloud-mlps-assessment-ops/references/api-sdk-usage.md`
- Create: `alicloud-mlps-assessment-ops/references/integration.md`
- Create: `alicloud-mlps-assessment-ops/references/well-architected-assessment.md`

**Interfaces:**
- Consumes: Task 10 docs and the implementation.
- Produces: the remaining reference surface linked from SKILL.md.

- [ ] **Step 1: Write the docs**

- `management-requirements-checklist.md`: columns and fixed wording from spec §9.5 (已提供-充分 / 已提供-不充分 / 未提供 / 不适用 / 未评估; never 符合), the L2 vs L3 staffing example (`7.1.7.1 b`/`7.1.7.2` vs `8.1.7.2 b`), and the doc-generation flow (customer chooses format → template → 材料初审意见).
- `report-templates.md`: sections 0–8, D1–D5 verbatim, summary sentence template, matrix column mapping, sharing classification (report.public.md external; report.md/matrix/evidence/internal).
- `prompt-examples.md`: ≥ 6 copy-paste user prompts (L3 pre-assessment, L2 gap analysis, evidence pack, management checklist, report format conversion, negative example) and the delegation rule to peer skills.
- `rubric.md`: the 12 GCL criteria from spec §7.6 with pass/fail anchors **and a 机器 column** marking which rows `gcl_validate.py` decides (R1/R2/R4/R5/R7/R8/R12) vs which stay semantic (R3/R9/R10), plus the tie-break rule "machine fail OR critic fail = fail".
- `prompt-templates.md`: Generator/Critic/Orchestrator templates with variables and the **exact JSON schemas** from spec §11 — critic input (`rubric`, `evidence_manifest`, `controls`, `score`, `report_draft`, no forbidden keys), critic report (`critic_input_sha256`, `round_index`, `rubric[{id,verdict,evidence_refs}]`, `overall`), generator analysis (`gaps[{control_id,gap,evidence_ids}]`, `remediation[{control_id,action,owner}]`, `summary{text,cited_control_ids}`). Every template ends with "run `gcl_validate.py <gate> <file>`; non-zero = do not proceed".
- `troubleshooting.md`: ≥ 10 error codes (e.g. `InvalidAccessKeyId.NotFound`, `Forbidden.RAM`, `Throttling.User`, `ConfigNotEnabled`, `NotApplicable`, `EV_MISMATCH`, `INV-01`, `INV-08`, `INV-13`, `INV-14`, conversion tool missing) with cause/next action, HALT vs DEGRADED vs retry.
- `cli-usage.md`: wrapper commands and the JSON path block at the top; `api-sdk-usage.md`: operation map for config/sas/actiontrail/resourcemanager/sts; `integration.md`: env vars, `.runtime/` layout, trace fields; `well-architected-assessment.md`: the six pillars applied to this skill.

- [ ] **Step 2: Verify docs gates**

Run: same three gates as Task 10 (placeholder, fence parity, skill docs test) plus `grep -c "^| " references/troubleshooting.md` to confirm ≥ 10 error rows.

- [ ] **Step 3: Commit**

```bash
git add alicloud-mlps-assessment-ops
git commit -m "docs(mlps): management checklist, report, GCL, troubleshooting references"
```

---

### Task 12: Final SKILL.md, assets, matrix row, and full gates

**Files:**
- Modify: `alicloud-mlps-assessment-ops/SKILL.md`
- Create: `alicloud-mlps-assessment-ops/assets/eval_queries.json`
- Create: `alicloud-mlps-assessment-ops/assets/example-config.yaml`
- Modify: `alicloud-mlps-assessment-ops/TODO.md`
- Modify: `SKILL-MATRIX.md`

**Interfaces:**
- Consumes: every artifact above.
- Produces: the shippable skill.

- [ ] **Step 1: Finish SKILL.md**

Fill the body to ≤ 300 lines: triggers and boundaries (SHOULD/SHOULD NOT), delegation rules, Runtime Rules table, variables (`{{user.*}}` ask once, `{{env.*}}` never ask, `{{output.*}}` parse), five-stage overview, five core standards, level matrix (L2/L3 supported, L4 explicit rejection), links to every reference. Keep the mandatory block from Task 1 verbatim.

- [ ] **Step 2: Write assets**

- `eval_queries.json`: 10 positive queries (`等保三级预检`, `等保2.0 差距分析`, `MLPS evidence pack`, …) all expecting this skill; 10 negative near-misses expecting other skills (CMS 告警 → cms-ops, WAF 规则 → waf-ops, redis 故障 → redis-ops, 账单 → billing-ops, skill 生成 → skill-generator, …).
- `example-config.yaml`: anchors `&vars`, `&assessment_defaults`, `&report_defaults`; credentials only as `${ALIBABA_CLOUD_ACCESS_KEY_ID}` etc.; `safety:` section listing read-only defaults and `write_action_policy: explicit_confirmation`.

- [ ] **Step 3: Update the matrix and TODO**

Run: `python3 scripts/gen_skill_matrix.py generate` and merge this skill's row into `SKILL-MATRIX.md` (mark 安全合规 ✅, notes from the description).
Write `TODO.md`: done items plus open items (U3–U6 calibration, platform material source, 4-level extension, fee details).

- [ ] **Step 4: Run every gate**

```bash
python3 scripts/validate_all_skills.py
python3 -m pytest scripts/skill_docs_test.py -q
python3 scripts/audit-fence-parity.py .
python3 -m pytest scripts/test_fence_tools.py -q
grep -rnE '\{\{[^}]*$' alicloud-*/SKILL.md alicloud-*/references/*.md || echo CLEAN
python3 scripts/gen_skill_matrix.py check
bash scripts/validate-wrapper-first-docs.sh
npx markdownlint-cli2 "alicloud-mlps-assessment-ops/SKILL.md"
python3 scripts/check_py310_compat.py
python3 -m pytest alicloud-mlps-assessment-ops/tests/test_mlps_assess.py -q
python3 -m pytest alicloud-mlps-assessment-ops/tests/test_gcl_validate.py -q
python3 alicloud-mlps-assessment-ops/scripts/mlps_assess.py bundle --from-bundle alicloud-mlps-assessment-ops/tests/fixtures/G1-full-pass
```

All must pass; `grep` must print `CLEAN`.

- [ ] **Step 5: Commit**

```bash
git add alicloud-mlps-assessment-ops SKILL-MATRIX.md
git commit -m "feat(mlps): complete skill docs, assets, and matrix entry"
```

---

## Self-Review Notes

- Spec coverage: every §10.1 file is created by a task; every §7.3 invariant (INV-01…INV-15) has a Task 5 test; every §7.5 output has a Task 4 test; §9.4 disclaimers are Task 6; §10.6 gates are Task 12; §11 CRIT-01…08/AN-01…07 are Task 6b tests and §12 A16–A27 are Task 6b cases.
- Knowledge compilation (spec §6.9/§7.1): `compilation-decisions.yml` is created by Task 9; `extractor_version` is enforced by Task 9's registry test; document-class `span_ref` is enforced structurally by Task 3 and by content in Task 5 (INV-14); `evidence-mapping.md` (Task 10) documents it, `troubleshooting.md` (Task 11) carries the INV-14 failure code.
- Type consistency: `cap_verdict(raw, mapping_strength, evidence_types, semantic_justified)` is used unchanged by judge and INV-13; `validate_bundle` returns `{"inv","target","detail"}` everywhere; `judge_control`/`judge_bundle` take `now_utc=None`.
- Review Focus lines 1–5 map to Task 3/5 (TTL), Task 3 (null sub-item), Task 4 (all-NA), Task 5 (EV_MISMATCH), Task 6 (public redaction).
- Deliberate non-goals: no L4, no write actions, no official score reproduction, no memory/reflexion workflows (platform-owned).
