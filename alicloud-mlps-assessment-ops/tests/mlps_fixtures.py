"""Bundle fixtures for the deterministic engine tests.

``make_bundle(root)`` writes a minimal bundle that satisfies every invariant in
spec §7.3. Mutations then break exactly one thing, so a test can assert that
the corresponding ``INV-xx`` fires without relying on incidental breakage.
"""

import json
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))

import mlps_assess  # noqa: E402

CONTROL_ID = "GB/T 22239-2019:8.1.4.3.b"
EVIDENCE_ID = "EV-0001"


def _dump(path, payload, indent=2):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
        return
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=indent, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(
            json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows
        ),
        encoding="utf-8",
    )


def make_bundle(
    root,
    mutate=None,
    secret_in_payload=None,
    evidence_age_hours=None,
    orphan_control=None,
):
    bundle = Path(root) / "bundle"
    bundle.mkdir(parents=True, exist_ok=True)
    now = mlps_assess.NOW_UTC

    collected = now
    evidence_type = "api_response"
    if evidence_age_hours is not None:
        from datetime import datetime, timedelta, timezone

        stamp = datetime.strptime(now, "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=timezone.utc
        ) - timedelta(hours=evidence_age_hours)
        collected = stamp.strftime("%Y-%m-%dT%H:%M:%SZ")
        evidence_type = "config_rule"

    control = {
        "control_id": CONTROL_ID,
        "level": 3,
        "domain": "CTR",
        "family": "audit-retention",
        "summary": "审计记录保护",
        "owner": "customer",
        "risk_class": "high",
        "applicability": {"status": "applicable"},
        "required_sub_items": ["a", "b"],
        "evidence_spec": [
            {
                "kind": evidence_type,
                "probe": "SLS",
                "predicate": "sub_items.all_satisfied",
                "mapping_strength": "full",
                "judged_by": "rule:CTR.audit-retention",
            }
        ],
    }
    baseline = {
        "baseline_version": "aaaaaaaaaaaa",
        "level": 3,
        "controls": [control],
        "verdict_rules": {
            "CTR.audit-retention": {"id": "CTR.audit-retention", "family": "audit-retention"}
        },
    }
    _dump(bundle / "baseline.json", baseline)

    payload = '{"ok": true}'
    if secret_in_payload:
        payload += '\n{"access_key_secret": "%s"}' % secret_in_payload
    payload_path = bundle / "evidence" / (EVIDENCE_ID + ".payload.json")
    _dump(payload_path, payload)
    payload_sha = mlps_assess._sha256_bytes(payload_path.read_bytes())

    record = {
        "evidence_id": EVIDENCE_ID,
        "type": evidence_type,
        "control_ids": [CONTROL_ID],
        "collected_at": collected,
        "payload_ref": "evidence/%s.payload.json" % EVIDENCE_ID,
        "payload_sha256": payload_sha,
        "claims": [{"path": "$.ok", "op": "eq", "value": True}],
        "sub_items": {"a": True, "b": True},
        "mapping_strength": "full",
        "judged_by": "rule:CTR.audit-retention",
    }
    if orphan_control:
        record["control_ids"].append(orphan_control)
    _jsonl(bundle / "evidence" / "index.jsonl", [record])

    _dump(
        bundle / "assessment.json",
        {
            "assessment_id": "mlps-demo-001",
            "system_name": "演示系统",
            "level": 3,
            "as_of": now,
            "redactions": [],
        },
    )

    results = mlps_assess.judge_bundle(bundle)
    _jsonl(bundle / "controls.jsonl", results)
    scored = mlps_assess.score(results)
    _dump(bundle / "score.json", scored)
    _dump(
        bundle / "matrix.json",
        {
            "rows": [
                {"control_id": r["control_id"], "verdict": r["verdict"]} for r in results
            ],
            "counts": scored["counts"],
        },
    )

    if mutate == "pass_without_evidence":
        results[0].update(verdict="pass", coverage="unevidenced", evidence_ids=[])
        _jsonl(bundle / "controls.jsonl", results)
    elif mutate == "na_without_approved_by":
        control["applicability"] = {"status": "not_applicable"}
        control.pop("required_sub_items", None)
        baseline["controls"] = [control]
        _dump(bundle / "baseline.json", baseline)
        results[0].update(verdict="na", coverage="na", evidence_ids=[])
        _jsonl(bundle / "controls.jsonl", results)
    elif mutate == "natural_language_pass":
        record["claims"] = []
        record["summary_only"] = True
        _jsonl(bundle / "evidence" / "index.jsonl", [record])
    elif mutate == "edited_score":
        scored["official_style_score"] = (scored["official_style_score"] or 0) + 5
        _dump(bundle / "score.json", scored)
    elif mutate == "weak_only_pass":
        record.update(type="interview", collected_at=mlps_assess.NOW_UTC)
        _jsonl(bundle / "evidence" / "index.jsonl", [record])
        results[0].update(verdict="pass", coverage="evidenced", evidence_ids=[EVIDENCE_ID], confidence="interpretive")
        _jsonl(bundle / "controls.jsonl", results)
    elif mutate == "stale_interpretive_pass":
        record.update(type="api_response", collected_at="2000-01-01T00:00:00Z")
        _jsonl(bundle / "evidence" / "index.jsonl", [record])
        results[0].update(verdict="pass", coverage="evidenced", evidence_ids=[EVIDENCE_ID], confidence="interpretive")
        _jsonl(bundle / "controls.jsonl", results)
    elif mutate == "edited_score_conclusion":
        score_path = bundle / "score.json"
        score = json.loads(score_path.read_text())
        score["conclusion"] = "不符合"
        score_path.write_text(json.dumps(score, ensure_ascii=False))
    elif mutate == "missing_supersedes":
        extra = dict(results[0])
        extra["supersedes"] = "2026-01-01T00:00:00Z"
        _jsonl(bundle / "controls.jsonl", results + [extra])
    elif mutate == "config_rule_pass_without_justification":
        # Partial registry mapping is the authoritative cap; a collector cannot
        # lift it without a justified and approved semantic-equivalence claim.
        baseline = json.loads((bundle / "baseline.json").read_text())
        for control in baseline["controls"]:
            for spec in control.get("evidence_spec") or []:
                spec["mapping_strength"] = "partial"
        (bundle / "baseline.json").write_text(json.dumps(baseline, ensure_ascii=False))
        record.update(type="config_rule", mapping_strength="partial")
        _jsonl(bundle / "evidence" / "index.jsonl", [record])
        results[0].update(verdict="pass", coverage="evidenced", evidence_ids=[EVIDENCE_ID])
        _jsonl(bundle / "controls.jsonl", results)
    elif mutate == "doc_pass_with_broken_span":
        record.update(type="document", span_ref={"char_start": 0, "char_end": 1})
        _jsonl(bundle / "evidence" / "index.jsonl", [record])
        results[0].update(
            verdict="pass",
            coverage="evidenced",
            evidence_ids=[EVIDENCE_ID],
            confidence="interpretive",
        )
        _jsonl(bundle / "controls.jsonl", results)
    elif mutate == "pass_without_required_sub_item":
        results[0].update(
            verdict="pass",
            coverage="evidenced",
            evidence_ids=[EVIDENCE_ID],
            sub_items=[{"item": "a", "satisfied": True, "evidence_ids": [EVIDENCE_ID]}],
        )
        _jsonl(bundle / "controls.jsonl", results)
    elif mutate == "physical_to_customer":
        control["domain"] = "PHY"
        control["owner"] = "alibaba-cloud"
        baseline["controls"] = [control]
        _dump(bundle / "baseline.json", baseline)
        results[0].update(
            verdict="fail",
            coverage="evidenced",
            evidence_ids=[EVIDENCE_ID],
            owner="customer",
            gap="不满足",
            remediation={"action": "整改", "owner": "customer"},
        )
        _jsonl(bundle / "controls.jsonl", results)

    return bundle
