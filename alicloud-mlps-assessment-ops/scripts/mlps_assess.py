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
import os
import re
import sys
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
# MLPS_NOW_UTC pins it for deterministic CLI validation of dated fixtures.
NOW_UTC = os.environ.get("MLPS_NOW_UTC") or _utcnow()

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


# ---------------------------------------------------------------------------
# Scoring (spec §7.5)
# ---------------------------------------------------------------------------

TECHNICAL_DOMAINS = ("BND", "NET", "CMP", "CTR", "CLOUD")

HIGH_RISK_VERDICTS = ("fail", "partial", "unknown")

TAIL_SENTENCE = "本报告为预评估/自评估，不是等保测评报告。"

_SECRET_PATTERNS = (
    re.compile(r"LTAI[0-9A-Za-z]{12,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"(?i)access[_-]?key[_-]?secret\s*[:=]\s*\S+"),
)


def scan_secrets(text):
    """Every secret-looking token in ``text`` (order preserved, deduped)."""
    hits = []
    for pattern in _SECRET_PATTERNS:
        for match in pattern.finditer(text or ""):
            if match.group(0) not in hits:
                hits.append(match.group(0))
    return hits


def conclusion(
    official,
    coverage_ratio,
    high_risk,
    unknown_ratio,
    n_effective,
    high_risk_fails=None,
):
    """Conclusion in the exact order of spec §7.5; never optimistic."""
    if official is None or n_effective <= 0:
        return "insufficient_scope"
    if coverage_ratio == 0 and unknown_ratio >= 1:
        return "证据不足，无法给出结论"
    if high_risk_fails:
        return "不符合"
    if official < 60:
        return "不符合"
    if official <= 90:
        return "基本符合"
    if high_risk:
        return "基本符合"
    if unknown_ratio > 0.05:
        return "基本符合（暂定）"
    return "符合"


def _score_slice(controls):
    effective = [c for c in controls if c.get("verdict") != "na"]
    n_effective = len(effective)
    counts = {
        "pass": sum(1 for c in effective if c.get("verdict") == "pass"),
        "partial": sum(1 for c in effective if c.get("verdict") == "partial"),
        "fail": sum(1 for c in effective if c.get("verdict") == "fail"),
        "unknown": sum(1 for c in effective if c.get("verdict") == "unknown"),
        "na": sum(1 for c in controls if c.get("verdict") == "na"),
        "effective": n_effective,
    }
    if n_effective == 0:
        return None, counts, 0.0, 0.0
    official = counts["pass"] / n_effective * 100
    evidenced = sum(
        1
        for c in effective
        if c.get("coverage") == "evidenced"
    )
    return official, counts, evidenced / n_effective, counts["unknown"] / n_effective


def score(controls, baseline=None, rules=None):
    """Dual-scope score (spec §7.5); the technical slice is never a lone score."""
    controls = [c for c in controls if isinstance(c, dict)]
    official, counts, coverage, unknown_ratio = _score_slice(controls)

    technical = [c for c in controls if c.get("domain") in TECHNICAL_DOMAINS]
    technical_official, _, _, _ = _score_slice(technical)

    effective = counts["effective"]
    partial_ratio = counts["partial"] / effective if effective else 0.0
    deterministic = sum(
        1
        for c in controls
        if c.get("verdict") != "na" and c.get("confidence") == "deterministic"
    )
    deterministic_share = deterministic / effective if effective else 0.0

    high_risk_flags = [
        c.get("control_id")
        for c in controls
        if c.get("risk_class") == "high"
        and c.get("verdict") in HIGH_RISK_VERDICTS
    ]
    high_risk_fails = [
        c.get("control_id")
        for c in controls
        if c.get("risk_class") == "high" and c.get("verdict") == "fail"
    ]

    if coverage >= 0.85 and unknown_ratio <= 0.05 and deterministic_share >= 0.7:
        band = "high"
    elif coverage >= 0.6:
        band = "medium"
    else:
        band = "low"

    rounded = None if official is None else round(official, 4)
    interval = (
        None
        if official is None
        else [
            round(official, 4),
            round((counts["pass"] + counts["unknown"]) / effective * 100, 4),
        ]
    )
    return {
        "official_style_score": rounded,
        "technical_scope_score": (
            None if technical_official is None else round(technical_official, 4)
        ),
        "score_interval": interval,
        "evidence_coverage_ratio": round(coverage, 4),
        "unknown_ratio": round(unknown_ratio, 4),
        "partial_ratio": round(partial_ratio, 4),
        "deterministic_share": round(deterministic_share, 4),
        "high_risk_flags": high_risk_flags,
        "confidence_band": band,
        "conclusion": conclusion(
            rounded,
            coverage,
            high_risk_flags,
            unknown_ratio,
            effective,
            high_risk_fails=high_risk_fails,
        ),
        "counts": counts,
    }


# ---------------------------------------------------------------------------
# Bundle validation (spec §7.3, INV-01 … INV-15)
# ---------------------------------------------------------------------------

INV_VERDICTS_WITH_EVIDENCE = ("pass", "partial", "fail")
DOCUMENT_EVIDENCE_TYPES = frozenset({"document", "interview", "screenshot"})


def _parse_utc(text):
    try:
        return datetime.strptime(str(text), "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=timezone.utc
        )
    except (TypeError, ValueError):
        return None


def _load_results(bundle_dir):
    """``(raw_lines, latest_by_control)`` from controls.jsonl (append-only)."""
    path = Path(bundle_dir) / "controls.jsonl"
    raw = []
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                raw.append(json.loads(line))
    latest = {}
    for row in raw:
        if isinstance(row, dict) and row.get("control_id"):
            latest[row["control_id"]] = row
    return raw, latest


def _load_evidence_index(bundle_dir):
    bundle_dir = Path(bundle_dir)
    index = bundle_dir / "evidence" / "index.jsonl"
    if index.is_file():
        records = []
        for line in index.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                records.append(json.loads(line))
        return [r for r in records if isinstance(r, dict)]
    return _load_evidence(bundle_dir)


def _payload_bytes(bundle_dir, record):
    """Resolved payload path and bytes, or ``(None, None)`` when unsafe."""
    ref = record.get("payload_ref")
    if not isinstance(ref, str) or not ref:
        return None, None
    bundle = Path(bundle_dir).resolve()
    path = (bundle / ref).resolve()
    try:
        path.relative_to(bundle)
    except ValueError:
        return path, None
    if not path.is_file():
        return path, None
    return path, path.read_bytes()


def _sha256_bytes(blob):
    import hashlib

    return hashlib.sha256(blob).hexdigest()


def validate_bundle(bundle_dir):
    """Every INV in spec §7.3; ``[]`` means the bundle may render."""
    import hashlib

    bundle_dir = Path(bundle_dir)
    violations = []

    def add(inv, target, detail):
        violations.append({"inv": inv, "target": target, "detail": detail})

    baseline_path = bundle_dir / "baseline.json"
    if not baseline_path.is_file():
        baseline_path = bundle_dir / "index.json"
    if not baseline_path.is_file():
        add("INV-06", "baseline", "baseline.json/index.json missing")
        return violations
    baseline = _load_json(baseline_path)
    controls_by_id = {
        c.get("control_id"): c
        for c in baseline.get("controls") or []
        if isinstance(c, dict) and c.get("control_id")
    }

    raw_rows, results = _load_results(bundle_dir)
    if not results:
        add("INV-01", "controls.jsonl", "no judged controls to validate")
        return violations

    evidence = {r.get("evidence_id"): r for r in _load_evidence_index(bundle_dir) if r.get("evidence_id")}
    now = _parse_utc(NOW_UTC)
    assessment = {}
    if (bundle_dir / "assessment.json").is_file():
        assessment = _load_json(bundle_dir / "assessment.json")
    redactions = assessment.get("redactions") or []

    # INV-12 first: a superseding row must point at an earlier same-control row.
    earlier_controls = []
    for row in raw_rows:
        control_id = row.get("control_id")
        if row.get("supersedes"):
            if row["supersedes"] not in earlier_controls:
                add("INV-12", control_id, "supersedes an unknown/absent earlier record")
        earlier_controls.append(control_id)

    for control_id, result in sorted(results.items()):
        verdict = result.get("verdict")
        coverage = result.get("coverage")
        evidence_ids = result.get("evidence_ids") or []
        control = controls_by_id.get(control_id)

        # INV-01
        if verdict == "pass":
            if coverage != "evidenced":
                add("INV-01", control_id, "pass without evidenced coverage")
            if not evidence_ids:
                add("INV-01", control_id, "pass without evidence_ids")
            for evidence_id in evidence_ids:
                if evidence_id not in evidence:
                    add("INV-01", control_id, "evidence id %s does not exist" % evidence_id)

        # INV-02
        if verdict == "na":
            if control is None or not _na_valid(control, _applicability(control)):
                add("INV-02", control_id, "na without a valid justification/approval")

        # INV-03
        if coverage == "unevidenced" and verdict not in ("unknown", "na"):
            add("INV-03", control_id, "unevidenced verdict %r" % verdict)
        if verdict in INV_VERDICTS_WITH_EVIDENCE and not evidence_ids:
            add("INV-03", control_id, "verdict %r without evidence" % verdict)

        # INV-05: freshness applies to every evidence record that carries a
        # verdict, not only deterministic rows (a forged interpretive flag must
        # not excuse stale or undated evidence).
        from datetime import timedelta

        if verdict in INV_VERDICTS_WITH_EVIDENCE:
            for evidence_id in evidence_ids:
                record = evidence.get(evidence_id)
                if not record:
                    continue
                collected = _parse_utc(record.get("collected_at"))
                ttl = TTL_HOURS.get(record.get("type"))
                if collected is None:
                    add("INV-05", control_id, "evidence without a parseable collected_at")
                elif now and ttl is not None:
                    if collected - now > timedelta(minutes=5):
                        add("INV-05", control_id, "evidence collected_at is in the future")
                    elif now - collected > timedelta(hours=ttl):
                        add("INV-05", control_id, "stale %s evidence" % record.get("type"))
        if result.get("confidence") == "deterministic":
            judged_by = result.get("judged_by")
            if not isinstance(judged_by, str) or not judged_by.startswith("rule:"):
                add("INV-05", control_id, "deterministic without rule judged_by")
            for evidence_id in evidence_ids:
                record = evidence.get(evidence_id)
                if record and record.get("type") not in MACHINE_EVIDENCE_TYPES:
                    add("INV-05", control_id, "deterministic on %r evidence" % record.get("type"))

        # INV-11
        if verdict in ("partial", "fail"):
            remediation = result.get("remediation") or {}
            if not str(result.get("gap") or "").strip():
                add("INV-11", control_id, "verdict %r without a gap" % verdict)
            if not str(remediation.get("action") or "").strip():
                add("INV-11", control_id, "verdict %r without a remediation action" % verdict)
            expected_owner = (control or {}).get("owner")
            if expected_owner and result.get("owner") != expected_owner:
                add(
                    "INV-11",
                    control_id,
                    "owner %r != baseline owner %r" % (result.get("owner"), expected_owner),
                )

        # INV-13 / INV-14 / INV-15
        records = [evidence[i] for i in evidence_ids if i in evidence]
        if verdict == "pass":
            # Weak-only evidence (interview/screenshot) can never prove a pass,
            # mirroring the judge cap (spec R3 / cap_verdict).
            if records and {r.get("type") for r in records} <= WEAK_EVIDENCE_TYPES:
                add("INV-16", control_id, "pass with weak-only evidence")
            # The registry spec strength is authoritative; a collector cannot
            # self-declare "full" to bypass a partial mapping (spec §7.4, R5).
            config_specs = [
                spec
                for spec in (control or {}).get("evidence_spec") or []
                if isinstance(spec, dict) and spec.get("kind") == "config_rule"
            ]
            spec_full = bool(config_specs) and all(
                spec.get("mapping_strength") == "full" for spec in config_specs
            )
            for record in records:
                if record.get("type") != "config_rule":
                    continue
                if spec_full:
                    continue
                if not _semantic_lift_allowed(record):
                    add(
                        "INV-13",
                        control_id,
                        "config_rule partial mapping supports pass without justification/approval",
                    )
            for record in records:
                if record.get("type") in DOCUMENT_EVIDENCE_TYPES:
                    span = record.get("span_ref")
                    problem = _span_problem(bundle_dir, span, hashlib)
                    if problem:
                        add("INV-14", control_id, problem)
        required = _required_sub_items(control or {})
        if required and verdict in INV_VERDICTS_WITH_EVIDENCE:
            reported = {
                str(item.get("item"))
                for item in result.get("sub_items") or []
                if isinstance(item, dict)
            }
            missing = [item for item in required if item not in reported]
            if missing:
                add("INV-15", control_id, "verdict %r misses required sub-items %s" % (verdict, ",".join(missing)))

    # INV-06 / INV-07 / INV-08 / INV-09
    for evidence_id, record in sorted(evidence.items()):
        for control_id in record.get("control_ids") or []:
            if control_id not in controls_by_id:
                add("INV-06", evidence_id, "orphan control %s" % control_id)

        path, blob = _payload_bytes(bundle_dir, record)
        if record.get("payload_ref"):
            if blob is None:
                add("INV-07", evidence_id, "payload missing or outside the bundle")
            else:
                if record.get("payload_sha256") and _sha256_bytes(blob) != record["payload_sha256"]:
                    add("INV-07", evidence_id, "payload sha256 mismatch")
                text = blob.decode("utf-8", "replace")
                for secret in scan_secrets(text):
                    if not any(
                        isinstance(item, dict) and item.get("evidence_id") == evidence_id
                        for item in redactions
                    ):
                        add("INV-08", evidence_id, "unredacted secret %r" % secret[:8])

        if record.get("summary_only") is True:
            for control_id, result in results.items():
                if result.get("verdict") == "pass" and evidence_id in (result.get("evidence_ids") or []):
                    add("INV-09", control_id, "pass based on a summary-only record")

    # INV-04 / INV-10
    persisted_score = None
    if (bundle_dir / "score.json").is_file():
        persisted_score = _load_json(bundle_dir / "score.json")
    values = list(results.values())
    _official, counts, _coverage, _unknown = _score_slice(values)
    if counts["pass"] > counts["effective"]:
        add("INV-04", "score", "pass count exceeds the effective denominator")
    if persisted_score is None:
        add("INV-10", "score.json", "missing: the bundle cannot be recomputed or shared")
    else:
        theirs = persisted_score.get("counts") or {}
        recomputed = score(values)
        for key in (
            "official_style_score",
            "technical_scope_score",
            "evidence_coverage_ratio",
            "unknown_ratio",
            "partial_ratio",
        ):
            mine = recomputed.get(key)
            theirs_value = persisted_score.get(key)
            if mine is None and theirs_value is None:
                continue
            if mine is None or theirs_value is None or abs(mine - theirs_value) > 1e-6:
                add("INV-10", key, "recomputed %r != persisted %r" % (mine, theirs_value))
        for key in ("conclusion", "confidence_band"):
            if persisted_score.get(key) != recomputed.get(key):
                add("INV-10", key, "recomputed %r != persisted %r" % (recomputed.get(key), persisted_score.get(key)))
        if sorted(persisted_score.get("high_risk_flags") or []) != sorted(recomputed.get("high_risk_flags") or []):
            add("INV-10", "high_risk_flags", "persisted flags differ from recompute")
        if persisted_score.get("score_interval") != recomputed.get("score_interval"):
            add("INV-10", "score_interval", "persisted interval differs from recompute")
        for key in ("pass", "partial", "fail", "na", "unknown", "effective"):
            if theirs.get(key) != recomputed["counts"].get(key):
                add("INV-10", "counts.%s" % key, "persisted count differs from recompute")

    if (bundle_dir / "matrix.json").is_file() and persisted_score is not None:
        matrix = _load_json(bundle_dir / "matrix.json")
        matrix_counts = matrix.get("counts") or {}
        for key in ("pass", "partial", "fail", "na", "unknown"):
            if key in matrix_counts and matrix_counts[key] != counts[key]:
                add("INV-10", "matrix.%s" % key, "matrix count != score count")

    return violations


def _span_problem(bundle_dir, span, hashlib_module):
    if not isinstance(span, dict):
        return "document-class pass without span_ref"
    for key in ("source_id", "source_ref", "source_sha256", "excerpt", "excerpt_sha256"):
        if not str(span.get(key) or "").strip():
            return "span_ref missing %s" % key
    start, end = span.get("char_start"), span.get("char_end")
    if not isinstance(start, int) or not isinstance(end, int) or not 0 <= start < end:
        return "span_ref offsets are invalid"
    bundle = Path(bundle_dir).resolve()
    path = (bundle / span["source_ref"]).resolve()
    try:
        path.relative_to(bundle)
    except ValueError:
        return "span_ref source escapes the bundle"
    if not path.is_file():
        return "span_ref source does not exist"
    blob = path.read_bytes()
    if _sha256_bytes(blob) != span["source_sha256"]:
        return "span_ref source sha256 mismatch"
    text = blob.decode("utf-8", "replace")
    if end > len(text):
        return "span_ref end exceeds the source length"
    excerpt = text[start:end]
    if excerpt != span["excerpt"]:
        return "span_ref excerpt differs from the slice"
    if _sha256_bytes(excerpt.encode("utf-8")) != span["excerpt_sha256"]:
        return "span_ref excerpt sha256 mismatch"
    return None


# ---------------------------------------------------------------------------
# Rendering (spec §9.1, §9.4)
# ---------------------------------------------------------------------------

_DISCLAIMERS = (
    "D1 自动化只读预评估，不构成 GB/T 22239-2019 符合性测评结论；正式报告只能由有资质测评机构出具。",
    "D2 Config 等保预检包只覆盖部分条款，规则\"合规\"仅指符合规则定义本身；线下资产未纳入。",
    "D3 数据为 as_of 快照；Config 有 10 分钟采集窗口，不构成逐次变更取证。",
    "D4 责任方为技术建议，不构成法律意见，不替代合同/SLA；不适用需客户确认。",
    "D5 平台侧材料以公开合规页为准；未取得材料时标为未验证，不冒充不适用。",
)

_ID_PATTERNS = (
    re.compile(r"LTAI[0-9A-Za-z]{12,}"),
    re.compile(r"\bi-[a-z0-9]{8,}\b"),
    re.compile(r"\bvpc-[a-z0-9]{8,}\b"),
    re.compile(r"\bvsw-[a-z0-9]{8,}\b"),
    re.compile(r"\bsg-[a-z0-9]{6,}\b"),
    re.compile(r"\b\d{16}\b"),
)


def redact_public(text, bundle=None):
    """Replace account/resource identifiers and secrets with placeholders."""
    text = str(text or "")
    for pattern in _ID_PATTERNS + _SECRET_PATTERNS:
        text = pattern.sub("[REDACTED]", text)
    return text


def _matrix_counts(bundle_dir, results, scored):
    matrix_path = Path(bundle_dir) / "matrix.json"
    if matrix_path.is_file():
        matrix = _load_json(matrix_path)
        counts = matrix.get("counts") or {}
        if all(key in counts for key in ("pass", "partial", "fail", "na", "unknown", "effective")):
            return counts
    return scored["counts"]


def _analysis_summary_lines(analysis):
    summary = analysis.get("summary") or {}
    text = summary.get("text") if isinstance(summary, dict) else None
    if not text:
        return []
    return ["", "分析摘要（GCL 解释层，不改判定与分数）：%s" % str(text).replace("|", "\\|"), ""]


def _gap_table_lines(values, results, analysis_gaps, analysis_remediation):
    """Top gaps ordered by risk_class then control id (spec §9, section 5)."""
    order = {"high": 0, "medium": 1, "low": 2}
    rows = []
    for row in values:
        control_id = row.get("control_id")
        gap = analysis_gaps.get(control_id) or row.get("gap")
        if not gap:
            continue
        analyzed = analysis_remediation.get(control_id) or {}
        action = analyzed.get("action") or (row.get("remediation") or {}).get("action") or ""
        if not action:
            continue
        rows.append((order.get(row.get("risk_class"), 3), control_id, row, gap, action))
    if not rows:
        return []
    lines = ["| 优先级 | 条款号 | 差距 | 整改动作 | 责任方 |", "|---|---|---|---|---|"]
    for priority, control_id, row, gap, action in sorted(rows)[:20]:
        lines.append(
            "| %s | %s | %s | %s | %s |"
            % (
                row.get("risk_class") or "low",
                control_id,
                str(gap).replace("|", "\\|"),
                str(action).replace("|", "\\|"),
                row.get("owner"),
            )
        )
    lines.append("")
    return lines


def _load_analysis(bundle_dir):
    """Load the GCL Generator's ``analysis.json`` if present (spec §11).

    The analysis layer may only refine gap wording, remediation advice, and the
    executive summary; it never carries verdicts or scores. Missing file simply
    means the deterministic gap/remediation text is used unchanged.
    """
    path = Path(bundle_dir) / "analysis.json"
    if not path.is_file():
        return {}
    data = _load_json(path)
    return data if isinstance(data, dict) else {}


def _analysis_maps(analysis):
    gaps = {}
    for item in analysis.get("gaps") or []:
        if isinstance(item, dict) and item.get("control_id") and item.get("gap"):
            gaps[str(item["control_id"])] = str(item["gap"])
    remediation = {}
    for item in analysis.get("remediation") or []:
        if isinstance(item, dict) and item.get("control_id") and item.get("action"):
            remediation[str(item["control_id"])] = item
    return gaps, remediation


def render_report(bundle_dir, public=False):
    """Deterministic markdown; counts come from matrix.json, never hand-written."""
    bundle_dir = Path(bundle_dir)
    baseline_path = bundle_dir / "baseline.json"
    if not baseline_path.is_file():
        baseline_path = bundle_dir / "index.json"
    baseline = _load_json(baseline_path) if baseline_path.is_file() else {}
    _raw, results = _load_results(bundle_dir)
    values = list(results.values())
    scored = score(values)
    counts = _matrix_counts(bundle_dir, values, scored)
    assessment = {}
    if (bundle_dir / "assessment.json").is_file():
        assessment = _load_json(bundle_dir / "assessment.json")
    analysis = _load_analysis(bundle_dir)
    analysis_gaps, analysis_remediation = _analysis_maps(analysis)

    system = assessment.get("system_name") or "未命名系统"
    level = assessment.get("level") or baseline.get("level") or "?"
    as_of = assessment.get("as_of") or "?"
    official = scored.get("official_style_score")
    official_text = "N/A" if official is None else "%.2f%%" % official

    lines = [
        "# %s 等保（MLPS 2.0）预评估报告" % system,
        "",
        "> 生成时间 as_of: %s · 定级: 第%s级 · 基线: %s"
        % (as_of, level, baseline.get("baseline_version") or "?"),
        "",
        _DISCLAIMERS[0],
        "",
        "## 1. 执行摘要",
        "",
        "在 `%s` 与 `%s` 下，适用条款 %d 条，已覆盖 %d 条；"
        "其中符合 %d / 部分符合 %d / 不符合 %d / 未验证 %d。"
        % (
            assessment.get("scope_summary") or "声明边界",
            as_of,
            counts["effective"],
            round(scored["evidence_coverage_ratio"] * counts["effective"]),
            counts["pass"],
            counts["partial"],
            counts["fail"],
            counts["unknown"],
        ),
        "",
        "预评估意见：%s。符合率口径（含校准项）: %s；技术范围分: %s；"
        "置信度: %s。"
        % (
            scored["conclusion"],
            official_text,
            "N/A"
            if scored["technical_scope_score"] is None
            else "%.2f%%" % scored["technical_scope_score"],
            scored["confidence_band"],
        ),
        "",
    ] + _analysis_summary_lines(analysis) + [
        "## 2. 范围与方法",
        "",
        "%s" % (assessment.get("scope_method") or "只读证据采集 + 确定性判定 + GCL 解释层。"),
        "",
        "## 3. 覆盖总览",
        "",
        "| 判定 | 数量 |",
        "|---|---|",
        "| 符合 | %d |" % counts["pass"],
        "| 部分符合 | %d |" % counts["partial"],
        "| 不符合 | %d |" % counts["fail"],
        "| 不适用 | %d |" % counts["na"],
        "| 未验证 | %d |" % counts["unknown"],
        "",
        "## 4. 条款级矩阵",
        "",
        "| 条款号 | 判定 | 覆盖率 | 证据ID | 差距 | 整改建议 | 责任方 |",
        "|---|---|---|---|---|---|---|",
    ]
    for control_id in sorted(results):
        row = results[control_id]
        evidence_ids = ", ".join(row.get("evidence_ids") or []) or "-"
        gap = (analysis_gaps.get(control_id) or row.get("gap") or "").replace("|", "\\|")
        analyzed = analysis_remediation.get(control_id) or {}
        remediation = (
            analyzed.get("action")
            or (row.get("remediation") or {}).get("action")
            or ""
        ).replace("|", "\\|")
        lines.append(
            "| %s | %s | %s | %s | %s | %s | %s |"
            % (
                control_id,
                row.get("verdict"),
                row.get("coverage"),
                evidence_ids,
                gap,
                remediation,
                row.get("owner"),
            )
        )

    lines += [
        "",
        "## 5. 差距与整改建议",
        "",
        "按风险等级排序的完整整改清单见 `matrix.csv` / `remediation-plan.md`。",
        "",
    ] + _gap_table_lines(values, results, analysis_gaps, analysis_remediation) + [
        "## 6. 责任划分",
        "",
        "| 责任方 | 条款数 |",
        "|---|---|",
    ]
    owners = {}
    for row in values:
        owners[row.get("owner")] = owners.get(row.get("owner"), 0) + 1
    for owner in sorted(owners, key=str):
        lines.append("| %s | %d |" % (owner, owners[owner]))

    lines += [
        "",
        "## 7. 管理要求清单",
        "",
        "管理要求不计入技术范围分，按 `management-checklist.csv` 收集材料并标注"
        "（已提供-充分 / 已提供-不充分 / 未提供 / 不适用 / 未评估）。",
        "",
        "## 8. 附录",
        "",
        "### 免责声明",
        "",
    ]
    lines += list(_DISCLAIMERS)
    lines += ["", TAIL_SENTENCE, ""]

    report = "\n".join(lines)
    if public:
        report = redact_public(report)
    return report


def write_public_artifacts(bundle_dir):
    """Write ``report.public.md`` + ``manifest.public.json`` (no identifiers)."""
    bundle_dir = Path(bundle_dir)
    (bundle_dir / "report.public.md").write_text(
        render_report(bundle_dir, public=True), encoding="utf-8"
    )
    _raw, results = _load_results(bundle_dir)
    evidence = []
    for record in _load_evidence_index(bundle_dir):
        evidence.append(
            {
                "evidence_id": record.get("evidence_id"),
                "type": record.get("type"),
                "collected_at": record.get("collected_at"),
                "sha256": record.get("payload_sha256"),
                "control_ids": sorted(record.get("control_ids") or []),
            }
        )
    assessment = {}
    if (bundle_dir / "assessment.json").is_file():
        assessment = _load_json(bundle_dir / "assessment.json")
    baseline = {}
    for name in ("baseline.json", "index.json"):
        if (bundle_dir / name).is_file():
            baseline = _load_json(bundle_dir / name)
            break
    manifest = {
        "assessment_id": assessment.get("assessment_id"),
        "as_of": assessment.get("as_of"),
        "level": assessment.get("level"),
        "baseline_version": baseline.get("baseline_version"),
        "controls": [
            {"control_id": control_id, "verdict": row.get("verdict")}
            for control_id, row in sorted(results.items())
        ],
        "evidence": evidence,
    }
    (bundle_dir / "manifest.public.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


# ---------------------------------------------------------------------------
# Offline bundle contract (spec §5, Task 7)
# ---------------------------------------------------------------------------


def bundle_from_dir(bundle_dir, render=True):
    """Recompute judge+score from the bundle alone; no credentials, no network."""
    bundle_dir = Path(bundle_dir)
    results = judge_bundle(bundle_dir)
    recomputed = score(results)

    persisted = None
    if (bundle_dir / "score.json").is_file():
        persisted = _load_json(bundle_dir / "score.json")
    matched = persisted is not None
    if persisted is not None:
        for key in ("official_style_score", "technical_scope_score"):
            mine, theirs = recomputed.get(key), persisted.get(key)
            if mine is None and theirs is None:
                continue
            if mine is None or theirs is None or abs(mine - theirs) > 1e-6:
                matched = False

    violations = validate_bundle(bundle_dir)
    if render and not violations:
        (bundle_dir / "report.md").write_text(
            render_report(bundle_dir), encoding="utf-8"
        )
    return {
        "controls": len(results),
        "official_style_score": recomputed.get("official_style_score"),
        "recomputed": matched,
        "violations": violations,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Deterministic MLPS assessment entry point."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    judge_parser = subparsers.add_parser("judge", help="judge a bundle")
    judge_parser.add_argument("--bundle", required=True, type=Path)

    score_parser = subparsers.add_parser("score", help="score a judged bundle")
    score_parser.add_argument("--bundle", required=True, type=Path)

    validate_parser = subparsers.add_parser("validate", help="check every INV")
    validate_parser.add_argument("--bundle", required=True, type=Path)

    render_parser = subparsers.add_parser("render", help="render markdown")
    render_parser.add_argument("--bundle", required=True, type=Path)
    render_parser.add_argument(
        "--format", default="md", choices=("md", "public-md", "csv", "json")
    )

    bundle_parser = subparsers.add_parser("bundle", help="offline recompute")
    bundle_parser.add_argument("--from-bundle", required=True, type=Path)
    bundle_parser.add_argument("--no-render", action="store_true")

    args = parser.parse_args(argv)

    if args.command == "judge":
        _write_jsonl(Path(args.bundle) / "controls.jsonl", judge_bundle(args.bundle))
        return 0

    if args.command == "score":
        bundle = Path(args.bundle)
        _raw, results = _load_results(bundle)
        scored = score(list(results.values()))
        (bundle / "score.json").write_text(
            json.dumps(scored, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        return 0

    if args.command == "validate":
        violations = validate_bundle(Path(args.bundle))
        for violation in violations:
            print(
                "%s %s: %s"
                % (violation["inv"], violation["target"], violation["detail"]),
                file=sys.stderr,
            )
        return 0 if not violations else 1

    if args.command == "render":
        bundle = Path(args.bundle)
        report = render_report(bundle, public=args.format == "public-md")
        target = bundle / ("report.public.md" if args.format == "public-md" else "report.md")
        target.write_text(report, encoding="utf-8")
        if args.format == "public-md":
            write_public_artifacts(bundle)
        return 0

    if args.command == "bundle":
        outcome = bundle_from_dir(Path(args.from_bundle), render=not args.no_render)
        print(json.dumps(outcome, ensure_ascii=False, sort_keys=True))
        return 0 if outcome["recomputed"] and not outcome["violations"] else 1

    parser.error("unknown command %r" % (args.command,))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
