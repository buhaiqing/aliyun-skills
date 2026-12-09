#!/usr/bin/env python3
"""Deterministic MLPS assessment core.

The judge is a pure function over registry controls and evidence records: no
network, no cloud calls, no wall-clock assertions (``NOW_UTC`` is one module
constant so tests can monkeypatch it). Verdicts are capped by evidence mapping
strength (spec §7.4, INV-13): a ``config_rule`` probe that only proves one
component may never yield ``pass`` unless semantic equivalence is justified.

Usage::

    python3 mlps_assess.py judge --bundle <dir>   # writes controls.jsonl
"""

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path

VERDICT_RANK = {"unknown": 0, "fail": 1, "partial": 2, "pass": 3}

MACHINE_EVIDENCE_TYPES = frozenset({"api_response", "config_rule", "scan_report"})

# Evidence types that only attest a human observation; on their own they can
# never carry a ``pass`` (spec §7.4 rule 5).
WEAK_EVIDENCE_TYPES = frozenset({"screenshot", "interview"})

TTL_HOURS = {
    "api_response": 168,
    "config_rule": 24,
    "document": 4320,
    "interview": 2160,
    "scan_report": 168,
    "screenshot": 168,
    "log_sample": 168,
}

NA_REASON_CODES = frozenset(
    {
        "scope_excluded",
        "component_absent",
        "delegated_to_provider",
        "level_not_required",
    }
)

# Evidence references that need an explicit scope/platform pointer (spec §6.8).
NA_REFERENCES = frozenset({"scope_excluded", "delegated_to_provider"})


def _utcnow():
    return datetime.now(timezone.utc).replace(microsecond=0).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )


# Single fixed timestamp per process; tests monkeypatch this module attribute.
NOW_UTC = _utcnow()

_PREDICATE_RE = re.compile(
    r"^\s*(\$[A-Za-z0-9_.\[\]'\"-]*)\s*(==|!=|>=|<=|>|<)\s*(.+?)\s*$"
)

_ACTION_BY_VERDICT = {
    "partial": "补齐未满足的分项证据并整改",
    "fail": "按条款要求整改并重新取证",
    "unknown": "补充可复算证据后复判",
}


def cap_verdict(raw, mapping_strength, evidence_types, semantic_justified=False):
    """Cap ``raw`` by mapping strength and evidence type (spec §7.4, INV-13).

    ``full`` mapping can reach ``pass``; anything else caps at ``partial``.
    ``config_rule`` with a missing/unknown strength therefore caps at
    ``partial`` by default. Screenshot/interview-only evidence also caps at
    ``partial``. ``semantic_justified`` lifts the mapping cap only: it cannot
    turn a weak evidence type into a machine-verifiable proof.
    """
    if raw not in VERDICT_RANK:
        raise ValueError("unknown verdict %r" % (raw,))

    caps = []
    mapping_cap = "pass" if mapping_strength == "full" else "partial"
    if semantic_justified:
        mapping_cap = "pass"
    caps.append(mapping_cap)

    types = set(evidence_types or ())
    if types and types <= WEAK_EVIDENCE_TYPES:
        caps.append("partial")

    ceiling = min(caps, key=lambda verdict: VERDICT_RANK[verdict])
    if VERDICT_RANK[raw] <= VERDICT_RANK[ceiling]:
        return raw
    return ceiling


def _evidence_values(evidence):
    if not evidence:
        return []
    if isinstance(evidence, dict):
        return [record for record in evidence.values() if isinstance(record, dict)]
    return [record for record in evidence if isinstance(record, dict)]


def _semantic_lift_allowed(record):
    """Whether ``record`` may lift the mapping cap (spec §7.4, INV-13).

    A semantic-equivalence claim is only usable when it is both justified and
    approved: ``semantic_equivalence_justified is True`` **and** a non-empty
    ``approved_by`` on the same record. Justification alone never lifts a cap.
    """
    if record.get("semantic_equivalence_justified") is not True:
        return False
    return bool(str(record.get("approved_by") or "").strip())


def _claims(evidence_list):
    for record in evidence_list:
        for claim in record.get("claims") or []:
            if isinstance(claim, dict) and claim.get("path"):
                yield claim


def _has_conflict(evidence_list):
    """Two ``eq`` claims on the same path disagreeing on value."""
    seen = {}
    for claim in _claims(evidence_list):
        if claim.get("op") != "eq":
            continue
        path = claim.get("path")
        value = json.dumps(claim.get("value"), sort_keys=True, default=str)
        if path in seen and seen[path] != value:
            return True
        seen[path] = value
    return False


def _has_unknown_sub_item(evidence_list):
    for record in evidence_list:
        sub_items = record.get("sub_items")
        if isinstance(sub_items, dict) and any(
            value is None for value in sub_items.values()
        ):
            return True
    return False


def _invalid_sub_item(evidence_list):
    """First non-boolean, non-null sub-item ``(key, type)``, else ``None``."""
    for record in evidence_list:
        sub_items = record.get("sub_items")
        if not isinstance(sub_items, dict):
            continue
        for key in sorted(sub_items):
            value = sub_items[key]
            if value is not None and not isinstance(value, bool):
                return str(key), type(value).__name__
    return None


def _required_sub_items(control):
    """Declared required sub-item keys (registry contract); ``[]`` if absent."""
    raw = control.get("required_sub_items")
    if not isinstance(raw, list):
        return []
    return [str(item) for item in raw if isinstance(item, str) and item.strip()]


def _missing_required_sub_items(control, evidence_list):
    """Required sub-items for which no evidence reported a value, sorted."""
    required = _required_sub_items(control)
    if not required:
        return []
    reported = set()
    for record in evidence_list:
        sub_items = record.get("sub_items")
        if isinstance(sub_items, dict):
            reported.update(str(key) for key in sub_items)
    return [item for item in required if item not in reported]


def _literal(text):
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        return text[1:-1]
    lowered = text.lower()
    if lowered in ("true", "false", "null"):
        return {"true": True, "false": False, "null": None}[lowered]
    try:
        return json.loads(text)
    except ValueError:
        return text


def _compare(left, op, right):
    try:
        if op == "==":
            return left == right
        if op == "!=":
            return left != right
        if op == ">=":
            return left >= right
        if op == "<=":
            return left <= right
        if op == ">":
            return left > right
        if op == "<":
            return left < right
    except TypeError:
        return False
    return False


def _evaluate_spec(spec, evidence_list):
    """Return ``(outcome, matched_records)``; ``outcome`` is True/False/None."""
    matched = [
        record for record in evidence_list if record.get("type") == spec.get("kind")
    ]
    if not matched:
        return None, []

    predicate = spec.get("predicate")
    if not isinstance(predicate, str) or not predicate.strip():
        return None, matched

    if predicate.strip() in ("sub_items.all_satisfied", "sub_items_all_satisfied"):
        values = []
        for record in matched:
            sub_items = record.get("sub_items")
            if isinstance(sub_items, dict):
                values.extend(sub_items.values())
        if not values or any(value is None for value in values):
            return None, matched
        # Non-boolean sub-items are uncomputable, never coerced by truthiness.
        if any(not isinstance(value, bool) for value in values):
            return None, matched
        return all(values), matched

    parsed = _PREDICATE_RE.match(predicate)
    if not parsed:
        return None, matched

    path, op, literal = parsed.group(1), parsed.group(2), _literal(parsed.group(3))
    outcomes = []
    for record in matched:
        for claim in record.get("claims") or []:
            if not isinstance(claim, dict) or claim.get("path") != path:
                continue
            # Only equality claims can be recomputed against a predicate
            # literal; other operators stay unresolved (honest unknown).
            if claim.get("op") != "eq":
                continue
            outcomes.append(_compare(claim.get("value"), op, literal))

    if not outcomes:
        return None, matched
    if len(set(outcomes)) > 1:
        return None, matched
    return outcomes[0], matched


def _applicability(control):
    raw = control.get("applicability")
    if not isinstance(raw, dict):
        return {"status": "applicable", "basis": ""}
    return {
        "status": raw.get("status") or "applicable",
        "basis": raw.get("basis") or raw.get("condition") or "",
    }


def _na_valid(control, applicability):
    if applicability.get("status") not in ("not_applicable", "na"):
        return False
    justification = control.get("na_justification")
    if not isinstance(justification, dict):
        return False
    reason = justification.get("reason_code")
    if reason not in NA_REASON_CODES:
        return False
    if not str(justification.get("text") or "").strip():
        return False
    if not str(justification.get("approved_by") or "").strip():
        return False
    if reason in NA_REFERENCES and not str(
        justification.get("evidence_ref") or ""
    ).strip():
        return False
    if control.get("owner") == "alibaba-cloud":
        if justification.get("platform_attestation") != "attested":
            return False
        if not justification.get("platform_evidence_ref"):
            return False
    return True


def _first_judged_by(specs, rules, family):
    for spec in specs:
        judged_by = spec.get("judged_by")
        if isinstance(judged_by, str) and judged_by.startswith("rule:"):
            return judged_by
    if family and isinstance(rules, dict):
        for rule_id in sorted(rules):
            meta = rules.get(rule_id)
            if isinstance(meta, dict) and meta.get("family") == family:
                return "rule:" + rule_id
    return None


def _sub_items(evidence_list):
    merged = {}
    for record in evidence_list:
        evidence_id = record.get("evidence_id")
        sub_items = record.get("sub_items")
        if not isinstance(sub_items, dict):
            continue
        for key in sorted(sub_items):
            entry = merged.setdefault(
                str(key), {"item": str(key), "satisfied": sub_items[key], "evidence_ids": []}
            )
            if sub_items[key] is None:
                entry["satisfied"] = None
            if evidence_id and evidence_id not in entry["evidence_ids"]:
                entry["evidence_ids"].append(evidence_id)
                entry["evidence_ids"].sort()
    return [merged[key] for key in sorted(merged)]


def _remediation(control, verdict):
    return {
        "action": _ACTION_BY_VERDICT.get(verdict, "补充证据后复判"),
        "owner": control.get("owner") or "customer",
        "effort": "low",
        "references": [],
    }


def judge_control(control, evidence, rules, now_utc=None):
    """Judge one control from its evidence (spec §7.4), deterministically.

    ``now_utc`` is the injection seam for ``judged_at``; ``None`` uses the
    module constant ``NOW_UTC`` (tests monkeypatch it).
    """
    now_utc = NOW_UTC if now_utc is None else now_utc
    specs = [spec for spec in (control.get("evidence_spec") or []) if isinstance(spec, dict)]
    evidence_list = _evidence_values(evidence)
    evidence_ids = sorted(
        record.get("evidence_id")
        for record in evidence_list
        if record.get("evidence_id")
    )
    applicability = _applicability(control)
    family = control.get("family")

    result = {
        "control_id": control.get("control_id"),
        "level": control.get("level"),
        "domain": control.get("domain"),
        "risk_class": control.get("risk_class"),
        "applicability": applicability,
        "owner": control.get("owner"),
        "coverage": "unevidenced",
        "verdict": "unknown",
        "evidence_ids": [],
        "gap": "",
        "remediation": None,
        "confidence": "interpretive",
        "sub_items": [],
        "judged_by": _first_judged_by(specs, rules, family),
        "judged_at": now_utc,
    }

    # 1. Valid NA short-circuits everything else.
    if _na_valid(control, applicability):
        result["verdict"] = "na"
        result["coverage"] = "na"
        result["confidence"] = "deterministic"
        return result

    # 2. No evidence at all.
    if not evidence_list:
        result["gap"] = "无证据支撑判定"
        result["remediation"] = _remediation(control, "unknown")
        return result

    result["coverage"] = "evidenced"
    result["evidence_ids"] = evidence_ids
    result["sub_items"] = _sub_items(evidence_list)

    # 3. Contradictory claims need a human tie-break.
    if _has_conflict(evidence_list):
        result["gap"] = "证据映射不唯一，需人工裁决（证据冲突）"
        result["remediation"] = _remediation(control, "unknown")
        return result

    # 4. A null sub-item is unknown, never partial/fail.
    if _has_unknown_sub_item(evidence_list):
        result["gap"] = "存在未验证的分项（null），需补充证据后复判"
        result["remediation"] = _remediation(control, "unknown")
        return result

    # 4b. Non-boolean sub-items are uncomputable; never coerce truthiness.
    invalid = _invalid_sub_item(evidence_list)
    if invalid is not None:
        result["gap"] = "分项 %s 取值类型非法（%s），需布尔值证据后复判" % invalid
        result["remediation"] = _remediation(control, "unknown")
        return result

    # 4c. The clause's declared sub-items are the denominator: a required
    # sub-item nobody reported is unknown, never silently dropped from a pass.
    missing = _missing_required_sub_items(control, evidence_list)
    if missing:
        result["gap"] = "缺少分项 %s 的证据，无法判定" % "、".join(missing)
        result["remediation"] = _remediation(control, "unknown")
        return result

    if not specs:
        result["gap"] = "条款未定义可复算的 evidence_spec"
        result["remediation"] = _remediation(control, "unknown")
        return result

    # 5. Recompute every spec against the claims.
    outcomes = []
    matched_specs = []
    matched_evidence = []
    any_match = False
    for spec in specs:
        outcome, matched = _evaluate_spec(spec, evidence_list)
        if matched:
            any_match = True
            matched_evidence.extend(matched)
        if outcome is None:
            continue
        outcomes.append(outcome)
        matched_specs.append(spec)

    if len(outcomes) != len(specs):
        if not any_match:
            result["gap"] = "证据类型与条款 evidence_spec 不匹配（EV_MISMATCH）"
        else:
            result["gap"] = "谓词无法对证据 claims 复算，需人工裁决"
        result["remediation"] = _remediation(control, "unknown")
        return result

    if all(outcomes):
        raw = "pass"
    elif any(outcomes):
        raw = "partial"
    else:
        raw = "fail"

    strengths = [spec.get("mapping_strength") for spec in matched_specs]
    mapping_strength = "full" if "full" in strengths else "partial"
    evidence_types = {
        record.get("type") for record in matched_evidence if record.get("type")
    }
    semantic = any(_semantic_lift_allowed(record) for record in matched_evidence)
    verdict = cap_verdict(raw, mapping_strength, evidence_types, semantic_justified=semantic)

    result["verdict"] = verdict
    result["judged_by"] = _first_judged_by(
        matched_specs or specs, rules, family
    )
    if verdict == "partial":
        result["coverage"] = "partial"
    if verdict == "pass":
        result["gap"] = ""
    elif verdict == "partial":
        result["gap"] = "部分分项/证据未满足条款要求"
        result["remediation"] = _remediation(control, verdict)
    else:
        result["gap"] = "证据表明不满足条款要求"
        result["remediation"] = _remediation(control, verdict)

    if (
        evidence_types
        and evidence_types <= MACHINE_EVIDENCE_TYPES
        and isinstance(result["judged_by"], str)
        and result["judged_by"].startswith("rule:")
    ):
        result["confidence"] = "deterministic"
    return result


def _load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _load_evidence(bundle_dir):
    index = bundle_dir / "evidence" / "index.jsonl"
    records = []
    if index.is_file():
        for line in index.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                records.append(json.loads(line))
        return records

    evidence_dir = bundle_dir / "evidence"
    if evidence_dir.is_dir():
        for path in sorted(evidence_dir.glob("EV-*.json")):
            if ".payload." in path.name or ".params." in path.name:
                continue
            records.append(_load_json(path))
    return records


def judge_bundle(bundle_dir, now_utc=None):
    """Judge every control in ``bundle_dir`` (sorted by control id).

    ``now_utc`` is forwarded to ``judge_control``; see its docstring.
    """
    bundle_dir = Path(bundle_dir)
    baseline_path = bundle_dir / "baseline.json"
    if not baseline_path.is_file():
        baseline_path = bundle_dir / "index.json"
    baseline = _load_json(baseline_path)
    rules = baseline.get("verdict_rules") or {}

    evidence_by_control = {}
    for record in _load_evidence(bundle_dir):
        evidence_id = record.get("evidence_id")
        for control_id in record.get("control_ids") or []:
            evidence_by_control.setdefault(control_id, {})[evidence_id] = record

    results = []
    for control in sorted(
        baseline.get("controls") or [], key=lambda item: str(item.get("control_id"))
    ):
        results.append(
            judge_control(
                control,
                evidence_by_control.get(control.get("control_id"), {}),
                rules,
                now_utc=now_utc,
            )
        )
    return results


def _write_jsonl(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Deterministic MLPS assessment entry point."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    judge_parser = subparsers.add_parser("judge", help="judge a bundle")
    judge_parser.add_argument("--bundle", required=True, type=Path)
    args = parser.parse_args(argv)

    if args.command == "judge":
        bundle = Path(args.bundle)
        _write_jsonl(bundle / "controls.jsonl", judge_bundle(bundle))
        return 0

    parser.error("unknown command %r" % (args.command,))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
