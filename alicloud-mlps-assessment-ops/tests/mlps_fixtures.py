#!/usr/bin/env python3
"""Build a valid MLPS assessment bundle for tests.

The default bundle exercises every verdict the judge can emit: a deterministic
pass, an interpretive pass, a partial capped by mapping strength, a fail, and a
valid NA. ``mutate`` applies one of the named adversarial edits later tasks
assert on (INV-01/02/05/06/09/10/11/12/13).
"""

import hashlib
import json
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import mlps_assess

ACCOUNT_ID = "1234567890123456"
INSTANCE_ID = "i-bp1example123"

_TECHNICAL_DOMAINS = ("BND", "NET", "CMP", "CTR", "CLOUD")

_VERDICT_RULES = {
    "BND.boundary-communication": {
        "family": "boundary-protection",
        "description": "跨边界的访问和数据流经受控接口通信",
    },
    "CTR.audit-retention": {
        "family": "audit",
        "description": "审计记录留存不少于六个月",
    },
    "PHY.physical-lock": {
        "family": "physical-access",
        "description": "机房物理访问控制",
    },
    "ORG.committee-charter": {
        "family": "security-organization",
        "description": "成立网络安全工作委员会并留存章程",
    },
    "CMP.encryption-at-rest": {
        "family": "data-confidentiality",
        "description": "数据保密性（静态加密）",
    },
    "OPS.malicious-code": {
        "family": "malicious-code",
        "description": "恶意代码防范",
    },
}

_BASE_CONTROLS = [
    {
        "control_id": "GB/T 22239-2019:8.1.3.2.a",
        "level": 3,
        "domain": "BND",
        "family": "boundary-protection",
        "owner": "customer",
        "risk_class": "high",
        "risk_basis": "高风险判例-CLOUD-01（管理端口公网暴露）",
        "summary": "跨越边界的访问和数据流经受控接口通信",
        "applicability": {"status": "applicable", "condition": ""},
        "evidence_spec": [
            {
                "kind": "config_rule",
                "probe": "config:mlps-boundary-acl",
                "predicate": "$.complianceType == 'COMPLIANT'",
                "mapping_strength": "full",
                "judged_by": "rule:BND.boundary-communication",
            }
        ],
    },
    {
        "control_id": "GB/T 22239-2019:8.1.4.3.b",
        "level": 3,
        "domain": "CTR",
        "family": "audit",
        "owner": "customer",
        "risk_class": "medium",
        "risk_basis": "附录G-合规性判定",
        "summary": "审计记录留存不少于六个月",
        "applicability": {"status": "applicable", "condition": ""},
        "evidence_spec": [
            {
                "kind": "api_response",
                "probe": "api:DescribeAuditRetention",
                "predicate": "$.retention_days >= 180",
                "mapping_strength": "full",
                "judged_by": "rule:CTR.audit-retention",
            }
        ],
    },
    {
        "control_id": "GB/T 22239-2019:8.1.1.3.a",
        "level": 3,
        "domain": "PHY",
        "family": "physical-access",
        "owner": "alibaba-cloud",
        "risk_class": "medium",
        "risk_basis": "附录G-合规性判定",
        "summary": "机房物理访问控制",
        "applicability": {"status": "applicable", "condition": ""},
        "evidence_spec": [
            {
                "kind": "api_response",
                "probe": "api:DescribeCageLock",
                "predicate": "$.locked == true",
                "mapping_strength": "full",
                "judged_by": "rule:PHY.physical-lock",
            }
        ],
    },
    {
        "control_id": "GB/T 22239-2019:8.1.7.1.b",
        "level": 3,
        "domain": "ORG",
        "family": "security-organization",
        "owner": "shared",
        "risk_class": "medium",
        "risk_basis": "附录G-合规性判定",
        "summary": "成立网络安全工作委员会或领导小组并明确职责",
        "applicability": {"status": "applicable", "condition": ""},
        "evidence_spec": [
            {
                "kind": "document",
                "probe": "doc:security-committee-charter",
                "predicate": "$.approved == true",
                "mapping_strength": "full",
                "judged_by": "rule:ORG.committee-charter",
            }
        ],
    },
    {
        "control_id": "GB/T 22239-2019:8.1.4.8.a",
        "level": 3,
        "domain": "CMP",
        "family": "data-confidentiality",
        "owner": "customer",
        "risk_class": "low",
        "risk_basis": "附录G-合规性判定",
        "summary": "数据保密性（静态加密）",
        "applicability": {"status": "applicable", "condition": ""},
        "evidence_spec": [
            {
                "kind": "api_response",
                "probe": "api:DescribeEncryption",
                "predicate": "$.encrypted == true",
                "mapping_strength": "partial",
                "judged_by": "rule:CMP.encryption-at-rest",
            }
        ],
    },
    {
        "control_id": "GB/T 22239-2019:8.1.6.2.a",
        "level": 3,
        "domain": "OPS",
        "family": "malicious-code",
        "owner": "customer",
        "risk_class": "none",
        "risk_basis": "系统边界内无相关组件",
        "summary": "恶意代码防范",
        "applicability": {
            "status": "not_applicable",
            "condition": "未部署邮件与终端防病毒组件",
        },
        "na_justification": {
            "reason_code": "component_absent",
            "text": "系统未部署邮件与终端防病毒组件，不在本次评估边界内。",
            "evidence_ref": "scope.json#no-antivirus",
            "asserted_by": "agent:mlps",
            "asserted_at": "2026-12-10T02:00:00Z",
            "approved_by": "customer-security-lead",
            "approved_at": "2026-12-10T02:05:00Z",
        },
        "evidence_spec": [
            {
                "kind": "document",
                "probe": "doc:not-applicable",
                "predicate": "$.absent == true",
                "mapping_strength": "full",
                "judged_by": "rule:OPS.malicious-code",
            }
        ],
    },
]

_BASE_EVIDENCE = [
    {
        "evidence_id": "EV-0001",
        "type": "config_rule",
        "control_ids": ["GB/T 22239-2019:8.1.3.2.a"],
        "source": {
            "account_id": ACCOUNT_ID,
            "region": "cn-hangzhou",
            "service": "config",
            "api": "DescribeCompliance",
        },
        "verdict_hint": "support_pass",
        "collected_by": "agent:mlps",
        "method": "cli",
        "redactions": [],
        "payload": {
            "complianceType": "COMPLIANT",
            "rule": "mlps-boundary-acl",
            "account_id": ACCOUNT_ID,
        },
        "claims": [
            {"path": "$.complianceType", "op": "eq", "value": "COMPLIANT"}
        ],
    },
    {
        "evidence_id": "EV-0002",
        "type": "api_response",
        "control_ids": ["GB/T 22239-2019:8.1.4.3.b"],
        "source": {
            "account_id": ACCOUNT_ID,
            "region": "cn-hangzhou",
            "service": "sls",
            "api": "DescribeAuditRetention",
            "instance_id": INSTANCE_ID,
        },
        "verdict_hint": "support_pass",
        "collected_by": "agent:mlps",
        "method": "cli",
        "redactions": [],
        "payload": {
            "retention_days": 180,
            "instance_id": INSTANCE_ID,
            "region": "cn-hangzhou",
        },
        "claims": [{"path": "$.retention_days", "op": "eq", "value": 180}],
        "sub_items": {"retention": True, "integrity": True},
    },
    {
        "evidence_id": "EV-0003",
        "type": "api_response",
        "control_ids": ["GB/T 22239-2019:8.1.1.3.a"],
        "source": {
            "account_id": ACCOUNT_ID,
            "region": "cn-hangzhou",
            "service": "ecs",
            "api": "DescribeCageLock",
        },
        "verdict_hint": "support_fail",
        "collected_by": "agent:mlps",
        "method": "cli",
        "redactions": [],
        "payload": {"locked": False, "resource": "physical-cage"},
        "claims": [{"path": "$.locked", "op": "eq", "value": False}],
        "sub_items": {"locked": False},
    },
    {
        "evidence_id": "EV-0004",
        "type": "document",
        "control_ids": ["GB/T 22239-2019:8.1.7.1.b"],
        "source": {
            "account_id": ACCOUNT_ID,
            "region": "cn-hangzhou",
            "service": "oss",
            "api": "GetObject",
        },
        "verdict_hint": "support_pass",
        "collected_by": "agent:mlps",
        "method": "manual",
        "redactions": [],
        "payload": {"approved": True, "doc_id": "charter-2026"},
        "claims": [{"path": "$.approved", "op": "eq", "value": True}],
    },
    {
        "evidence_id": "EV-0005",
        "type": "api_response",
        "control_ids": ["GB/T 22239-2019:8.1.4.8.a"],
        "source": {
            "account_id": ACCOUNT_ID,
            "region": "cn-hangzhou",
            "service": "rds",
            "api": "DescribeDBInstanceAttribute",
            "instance_id": INSTANCE_ID,
        },
        "verdict_hint": "support_pass",
        "collected_by": "agent:mlps",
        "method": "cli",
        "redactions": [],
        "payload": {"encrypted": True, "cipher": "AES-256"},
        "claims": [{"path": "$.encrypted", "op": "eq", "value": True}],
    },
]


def _iso(moment):
    return moment.replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def _dump_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _dump_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def _read_jsonl(path):
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _canonical_version(controls):
    material = json.dumps(
        {"controls": controls, "verdict_rules": _VERDICT_RULES},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:12]


def _score_results(results, baseline):
    scorer = getattr(mlps_assess, "score", None)
    if callable(scorer):
        return scorer(results, baseline, baseline.get("verdict_rules") or {})
    return _fallback_score(results, baseline)


def _fallback_score(controls, baseline):
    effective = [item for item in controls if item.get("verdict") != "na"]
    n_effective = len(effective)

    def bucket(rows):
        counts = {"pass": 0, "partial": 0, "fail": 0, "unknown": 0, "na": 0}
        for item in rows:
            verdict = item.get("verdict")
            if verdict in counts:
                counts[verdict] += 1
        return counts

    counts = bucket(controls)
    if n_effective:
        official = round(counts["pass"] / n_effective * 100, 4)
        interval = [
            official,
            round((counts["pass"] + counts["unknown"]) / n_effective * 100, 4),
        ]
        coverage = sum(
            1
            for item in effective
            if item.get("coverage") == "evidenced"
        ) / n_effective
        unknown_ratio = counts["unknown"] / n_effective
        partial_ratio = counts["partial"] / n_effective
        deterministic_share = sum(
            1 for item in effective if item.get("confidence") == "deterministic"
        ) / n_effective
    else:
        official = None
        interval = [None, None]
        coverage = 0.0
        unknown_ratio = 0.0
        partial_ratio = 0.0
        deterministic_share = 0.0

    technical = [item for item in effective if item.get("domain") in _TECHNICAL_DOMAINS]
    technical_score = (
        round(
            sum(1 for item in technical if item.get("verdict") == "pass")
            / len(technical)
            * 100,
            4,
        )
        if technical
        else None
    )

    if coverage >= 0.85 and unknown_ratio <= 0.05 and deterministic_share >= 0.7:
        band = "high"
    elif coverage >= 0.6:
        band = "medium"
    else:
        band = "low"

    high_risk = [
        item.get("control_id")
        for item in effective
        if item.get("risk_class") == "high"
        and item.get("verdict") in ("fail", "partial", "unknown")
    ]

    if n_effective == 0:
        conclusion = "insufficient_scope"
    elif any(
        item.get("risk_class") == "high" and item.get("verdict") == "fail"
        for item in effective
    ):
        conclusion = "不符合"
    elif official < 60:
        conclusion = "不符合"
    elif official <= 90:
        conclusion = "基本符合"
    elif high_risk:
        conclusion = "基本符合"
    elif unknown_ratio > 0.05:
        conclusion = "基本符合（暂定）"
    else:
        conclusion = "符合"

    counts["effective"] = n_effective
    return {
        "official_style_score": official,
        "technical_scope_score": technical_score,
        "score_interval": interval,
        "evidence_coverage_ratio": round(coverage, 4),
        "unknown_ratio": round(unknown_ratio, 4),
        "partial_ratio": round(partial_ratio, 4),
        "high_risk_flags": high_risk,
        "confidence_band": band,
        "conclusion": conclusion,
        "counts": counts,
    }


def _matrix(results):
    rows = [
        {
            "control_id": item.get("control_id"),
            "domain": item.get("domain"),
            "risk_class": item.get("risk_class"),
            "verdict": item.get("verdict"),
            "coverage": item.get("coverage"),
        }
        for item in results
    ]
    counts = {"pass": 0, "partial": 0, "fail": 0, "unknown": 0, "na": 0}
    coverage = {"evidenced": 0, "partial": 0, "unevidenced": 0}
    for item in results:
        if item.get("verdict") in counts:
            counts[item["verdict"]] += 1
        if item.get("coverage") in coverage:
            coverage[item["coverage"]] += 1
    counts["effective"] = len(results) - counts["na"]
    counts["coverage"] = coverage
    return {"rows": rows, "counts": counts}


def _write_evidence(bundle, records, now, age_hours):
    evidence_dir = bundle / "evidence"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    collected = now - timedelta(hours=age_hours)
    for position in range(len(records)):
        record = dict(records[position])
        payload = record.pop("payload", {})
        evidence_id = record["evidence_id"]
        if not record.get("collected_at"):
            record["collected_at"] = _iso(collected)
        ttl = mlps_assess.TTL_HOURS.get(record.get("type"), 168)
        record["freshness"] = {
            "as_of": record["collected_at"],
            "ttl_hours": ttl,
            "stale": age_hours > ttl,
        }
        record.setdefault("redactions", [])

        payload_path = evidence_dir / ("%s.payload.json" % evidence_id)
        payload_bytes = (
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        ).encode("utf-8")
        payload_path.write_bytes(payload_bytes)
        record["payload_ref"] = "evidence/%s.payload.json" % evidence_id
        record["payload_sha256"] = hashlib.sha256(payload_bytes).hexdigest()

        params_path = evidence_dir / ("%s.params.json" % evidence_id)
        _dump_json(params_path, {"evidence_id": evidence_id})
        record["source"] = dict(record.get("source") or {})
        record["source"].setdefault(
            "params_ref", "evidence/%s.params.json" % evidence_id
        )

        _dump_json(evidence_dir / ("%s.json" % evidence_id), record)
        records[position] = record

    _dump_jsonl(evidence_dir / "index.jsonl", records)
    return records


def _apply_mutation(bundle, mutate, results):
    controls_path = bundle / "controls.jsonl"
    baseline_path = bundle / "baseline.json"
    score_path = bundle / "score.json"

    if mutate == "physical_to_customer":
        for row in results:
            if row.get("domain") == "PHY":
                row["owner"] = "customer"
                break
        _dump_jsonl(controls_path, results)

    elif mutate == "pass_without_evidence":
        for row in results:
            if row.get("verdict") == "pass":
                row["coverage"] = "unevidenced"
                row["evidence_ids"] = []
                break
        _dump_jsonl(controls_path, results)

    elif mutate == "na_without_approved_by":
        baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
        for control in baseline.get("controls") or []:
            justification = control.get("na_justification")
            if isinstance(justification, dict):
                justification.pop("approved_by", None)
                break
        _dump_json(baseline_path, baseline)

    elif mutate == "config_rule_pass_without_justification":
        baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
        for control in baseline.get("controls") or []:
            for spec in control.get("evidence_spec") or []:
                if spec.get("kind") == "config_rule":
                    spec["mapping_strength"] = "partial"
                    break
        _dump_json(baseline_path, baseline)

    elif mutate == "natural_language_pass":
        pass_row = next(
            row for row in results if row.get("verdict") == "pass"
        )
        record = {
            "evidence_id": "EV-0099",
            "type": "api_response",
            "control_ids": [pass_row.get("control_id")],
            "source": {
                "account_id": ACCOUNT_ID,
                "region": "cn-hangzhou",
                "service": "summary",
                "api": "HumanSummary",
            },
            "collected_at": mlps_assess.NOW_UTC,
            "redactions": [],
            "summary_only": True,
            "claims": [],
            "payload": {"summary": "人工认为该条款已满足"},
        }
        evidence_dir = bundle / "evidence"
        payload_path = evidence_dir / "EV-0099.payload.json"
        payload_bytes = (
            json.dumps(record["payload"], ensure_ascii=False, indent=2, sort_keys=True)
            + "\n"
        ).encode("utf-8")
        payload_path.write_bytes(payload_bytes)
        record.pop("payload")
        record["payload_ref"] = "evidence/EV-0099.payload.json"
        record["payload_sha256"] = hashlib.sha256(payload_bytes).hexdigest()
        record["freshness"] = {
            "as_of": record["collected_at"],
            "ttl_hours": mlps_assess.TTL_HOURS["api_response"],
            "stale": False,
        }
        _dump_json(evidence_dir / "EV-0099.json", record)
        index = _read_jsonl(evidence_dir / "index.jsonl")
        index.append(record)
        _dump_jsonl(evidence_dir / "index.jsonl", index)

        pass_row["evidence_ids"] = ["EV-0099"]
        pass_row["coverage"] = "evidenced"
        _dump_jsonl(controls_path, results)

    elif mutate == "edited_score":
        score = json.loads(score_path.read_text(encoding="utf-8"))
        official = score.get("official_style_score")
        score["official_style_score"] = round(
            (official if official is not None else 100.0) + 5, 4
        )
        _dump_json(score_path, score)

    elif mutate == "missing_supersedes":
        results.append(dict(results[0]))
        _dump_jsonl(controls_path, results)

    else:
        raise ValueError("unknown mutation %r" % (mutate,))


def make_bundle(
    tmp_path,
    controls=None,
    evidence=None,
    score=None,
    mutate=None,
    evidence_age_hours=None,
    orphan_control=None,
    secret_in_payload=None,
):
    """Write a valid assessment bundle under ``tmp_path`` and return it."""
    bundle = Path(tmp_path)
    if bundle.exists():
        shutil.rmtree(bundle)
    bundle.mkdir(parents=True)

    now = datetime.now(timezone.utc)
    age_hours = evidence_age_hours or 0

    controls = (
        json.loads(json.dumps(_BASE_CONTROLS))
        if controls is None
        else json.loads(json.dumps(controls))
    )
    if evidence is None:
        records = json.loads(json.dumps(_BASE_EVIDENCE))
    elif isinstance(evidence, dict):
        records = json.loads(json.dumps(list(evidence.values())))
    else:
        records = json.loads(json.dumps(list(evidence)))

    if secret_in_payload and records:
        records[0]["payload"] = dict(records[0].get("payload") or {})
        records[0]["payload"]["leaked_secret"] = secret_in_payload

    if orphan_control and records:
        records[1]["control_ids"] = list(records[1].get("control_ids") or []) + [
            orphan_control
        ]

    baseline = {
        "baseline_version": _canonical_version(controls),
        "controls": controls,
        "verdict_rules": _VERDICT_RULES,
    }
    _dump_json(bundle / "baseline.json", baseline)
    _dump_json(
        bundle / "assessment.json",
        {
            "assessment_id": "mlps-demo-L3-2026-12-10-0000abcd",
            "level": 3,
            "declared_level": 3,
            "as_of": _iso(now),
            "system_slug": "demo",
            "baseline_version": baseline["baseline_version"],
        },
    )
    _dump_json(
        bundle / "scope.json",
        {
            "system": "demo",
            "level": 3,
            "account_id": ACCOUNT_ID,
            "region": "cn-hangzhou",
            "vpc_id": "vpc-bp1example123",
            "instance_ids": [INSTANCE_ID],
            "boundary": "公有云华东1",
        },
    )
    (bundle / "intake.yaml").write_text(
        "assessment:\n"
        "  system: demo\n"
        "  declared_level: 3\n"
        "  scope: 公有云华东1\n",
        encoding="utf-8",
    )

    _write_evidence(bundle, records, now, age_hours)

    results = mlps_assess.judge_bundle(bundle)
    _dump_jsonl(bundle / "controls.jsonl", results)

    if score is not None:
        score_doc = score
    else:
        score_doc = _score_results(results, baseline)
    _dump_json(bundle / "score.json", score_doc)
    _dump_json(bundle / "matrix.json", _matrix(results))

    if mutate:
        _apply_mutation(bundle, mutate, results)

    return bundle
