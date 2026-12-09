#!/usr/bin/env python3
"""
gcl_smart_alarm_cms_setup.py — Phase 7: Smart Alert Loop CMS alarm setup

Creates CMS alarm rules for the smart alarm engine's pattern detection output.
Unlike traditional threshold-based alarms (Phase 3-B/4), these alarms monitor
for pattern-based risk indicators from gcl_smart_alarm_engine.py.

This is a companion to gcl_cms_alarm_setup.py — while that script handles
phantom-op and pass-rate alarms, this script handles smart pattern alarms.

USAGE
-----
    # Create/update smart pattern alarms
    python3 gcl_smart_alarm_cms_setup.py \
      --contact-group gcl-oncall \
      --region cn-hangzhou

    # Dry-run mode
    python3 gcl_smart_alarm_cms_setup.py --dry-run

EXIT CODES
----------
    0  CLEAN     — all alarms in desired state
    1  CREATED   — at least one alarm created
    2  UPDATED   — at least one alarm updated
    3  DELETED   — at least one alarm deleted
    4  ERROR     — API call failed
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import textwrap
from typing import Any

#: Smart pattern alarm definitions
#: These alarms monitor custom metrics pushed by gcl_smart_alarm_engine.py
SMART_ALARMS: list[dict[str, Any]] = [
    {
        "name": "GCL-Smart-Resource-Degraded",
        "metric_name": "gcl_smart_resource_degraded_count",
        "namespace": "acs_custom_gcl",
        "description": "Resources automatically downgraded due to repeated Safety/Hallucination failures",
        "threshold": 0,
        "comparison_operator": ">",
        "evaluation_count": 1,
        "severity": "P1",
        "period": 300,  # 5 minutes
    },
    {
        "name": "GCL-Smart-Region-Hotspot",
        "metric_name": "gcl_smart_region_hotspot_count",
        "namespace": "acs_custom_gcl",
        "description": "Region-level failure burst detected (possible regional outage)",
        "threshold": 0,
        "comparison_operator": ">",
        "evaluation_count": 1,
        "severity": "P0",
        "period": 60,  # 1 minute for fast region-level detection
    },
    {
        "name": "GCL-Smart-Skill-Wide-Failure",
        "metric_name": "gcl_smart_skill_failure_count",
        "namespace": "acs_custom_gcl",
        "description": "Skill-wide failure pattern detected (possible API change or skill bug)",
        "threshold": 0,
        "comparison_operator": ">",
        "evaluation_count": 1,
        "severity": "P0",
        "period": 300,
    },
    {
        "name": "GCL-Smart-Pattern-Detected",
        "metric_name": "gcl_smart_pattern_detected_count",
        "namespace": "acs_custom_gcl",
        "description": "Any risk pattern detected by smart alarm engine (rollup metric)",
        "threshold": 0,
        "comparison_operator": ">",
        "evaluation_count": 2,  # Require 2 consecutive evaluations to reduce noise
        "severity": "P2",
        "period": 300,
    },
    {
        "name": "GCL-Smart-Engine-Not-Running",
        "metric_name": "gcl_smart_engine_heartbeat",
        "namespace": "acs_custom_gcl",
        "description": "Smart alarm engine has not reported heartbeat (engine may be down)",
        "threshold": 1,
        "comparison_operator": "<",
        "evaluation_count": 3,
        "severity": "P1",
        "period": 300,
    },
]

EXIT_CLEAN = 0
EXIT_CREATED = 1
EXIT_UPDATED = 2
EXIT_DELETED = 3
EXIT_ERROR = 4


#: CMS escalation level used unless a rule config overrides it.
DEFAULT_ESCALATION_LEVEL = "Warn"

#: Human-readable operators → CMS comparison enums.
_COMPARISON_OPERATORS: dict[str, str] = {
    ">": "GreaterThanThreshold",
    ">=": "GreaterThanOrEqualToThreshold",
    "<": "LessThanThreshold",
    "<=": "LessThanOrEqualToThreshold",
    "==": "EqualToThreshold",
    "!=": "NotEqualToThreshold",
}


def _cms_operator(operator: str) -> str:
    """Translate ``>`` / ``<`` style operators into CMS comparison enums."""
    return _COMPARISON_OPERATORS.get(operator, operator)


def _extract_rule_threshold(rule: dict[str, Any]) -> float:
    """Read a rule's threshold from ``Escalations.<Level>.Threshold``."""
    escalations = rule.get("Escalations") or {}
    for level in ("Critical", "Warn", "Info"):
        level_config = escalations.get(level) or {}
        if "Threshold" in level_config:
            try:
                return float(level_config["Threshold"])
            except (TypeError, ValueError):
                return -1
    return -1


def call_describe_alarm_list(name: str, region: str) -> list[dict[str, Any]]:
    """Call `aliyun cms DescribeMetricRuleList` for a specific alarm name.

    ``region`` is passed through the CLI's global ``--region`` flag; the
    metric-rule APIs themselves take no RegionId argument.
    """
    proc = subprocess.run(
        [
            "aliyun", "cms", "DescribeMetricRuleList",
            "--RuleName", name,
            "--Page", "1",
            "--PageSize", "100",
            "--region", region,
        ],
        capture_output=True, text=True, timeout=30, check=False,
    )
    if proc.returncode != 0:
        return []
    try:
        data = json.loads(proc.stdout or "{}")
    except (json.JSONDecodeError, TypeError):
        return []
    alarms = (data.get("Alarms") or {}).get("Alarm") or []
    if isinstance(alarms, dict):
        alarms = [alarms]
    return [a for a in alarms if isinstance(a, dict) and a.get("RuleName", name) == name]


def call_put_metric_alarm(config: dict[str, Any], region: str) -> int:
    """Call `aliyun cms PutResourceMetricRule` with the given config.

    The escalation level defaults to Warn; set ``escalation_level`` in the
    config to use Critical/Info instead. Dimension JSON, when present under
    ``dimensions`` or ``resources``, is passed via ``--Resources``.

    ``region`` is passed through the CLI's global ``--region`` flag; the
    metric-rule APIs themselves take no RegionId argument.
    """
    level = config.get("escalation_level", DEFAULT_ESCALATION_LEVEL)
    rule_id = config.get("rule_id") or config["name"]

    args = [
        "aliyun", "cms", "PutResourceMetricRule",
        "--RuleId", rule_id,
        "--RuleName", config["name"],
        "--Namespace", config["namespace"],
        "--MetricName", config["metric_name"],
        "--ContactGroups", config["contact_group"],
        "--Period", str(config.get("period", 300)),
        f"--Escalations.{level}.Threshold", str(config["threshold"]),
        f"--Escalations.{level}.ComparisonOperator", _cms_operator(config["comparison_operator"]),
        f"--Escalations.{level}.Statistics", config.get("statistics", "Average"),
        f"--Escalations.{level}.Times", str(config["evaluation_count"]),
        "--region", region,
    ]
    if config.get("webhook"):
        args.extend(["--Webhook", config["webhook"]])
    dimensions = config.get("dimensions") or config.get("resources")
    if dimensions is not None:
        args.extend([
            "--Resources",
            dimensions if isinstance(dimensions, str) else json.dumps(dimensions),
        ])

    proc = subprocess.run(args, capture_output=True, text=True, timeout=30, check=False)
    if proc.returncode != 0:
        print(f"[ERROR] PutResourceMetricRule failed for {config['name']}: {proc.stderr[:200]}")
    return proc.returncode


def call_delete_metric_alarm(
    name: str, region: str, rule_id: str | None = None
) -> int:
    """Delete a CMS alarm rule via `aliyun cms DeleteMetricRules`.

    The rule id is resolved from ``DescribeMetricRuleList`` when ``rule_id``
    is not supplied.
    """
    if rule_id is None:
        rule_ids = [r["RuleId"] for r in call_describe_alarm_list(name, region) if r.get("RuleId")]
    else:
        rule_ids = [rule_id]

    if not rule_ids:
        # Nothing to delete — treat as success so reconcile stays idempotent.
        return 0

    args = ["aliyun", "cms", "DeleteMetricRules", "--region", region]
    for index, rid in enumerate(rule_ids, start=1):
        args.extend([f"--Id.{index}", rid])

    proc = subprocess.run(args, capture_output=True, text=True, timeout=30, check=False)
    return proc.returncode


def reconcile(
    contact_group: str,
    region: str,
    webhook: str | None = None,
    dry_run: bool = False,
) -> int:
    """
    Reconcile the desired smart alarm state against existing CMS alarms.

    Unlike Phase 3-B phantom alarms, smart alarms are always desired (not
    conditional on report findings). They monitor the smart engine's output
    metrics continuously.
    """
    global_exit = EXIT_CLEAN

    for alarm in SMART_ALARMS:
        name = alarm["name"]
        existing = call_describe_alarm_list(name, region)
        exists = len(existing) > 0

        action = None
        if not exists:
            action = "create"
        elif exists:
            # Check if config changed
            current = existing[0]
            current_threshold = _extract_rule_threshold(current)
            if current_threshold != alarm["threshold"]:
                action = "update"

        if action is None:
            print(f"[OK] {name}: already exists with correct configuration")
            continue

        if dry_run:
            print(f"[DRY-RUN] {name}: action={action}")
            if action == "create":
                print(f"  Create: threshold={alarm['threshold']} severity={alarm['severity']}")
            elif action == "update":
                print(f"  Update: threshold={alarm['threshold']} (was {current_threshold})")
            continue

        alarm_config = dict(alarm)
        alarm_config["contact_group"] = contact_group
        alarm_config["webhook"] = webhook
        if action == "update" and existing[0].get("RuleId"):
            # Reuse the existing rule id so the update replaces, not duplicates.
            alarm_config["rule_id"] = existing[0]["RuleId"]

        if action == "create":
            ec = call_put_metric_alarm(alarm_config, region)
            if ec == 0:
                print(f"[CREATED] {name}: threshold={alarm['threshold']} severity={alarm['severity']}")
                global_exit = max(global_exit, EXIT_CREATED)
            else:
                print(f"[ERROR] {name}: PutResourceMetricRule exit={ec}")
                global_exit = max(global_exit, EXIT_ERROR)
        elif action == "update":
            ec = call_put_metric_alarm(alarm_config, region)
            if ec == 0:
                print(f"[UPDATED] {name}: threshold={alarm['threshold']}")
                global_exit = max(global_exit, EXIT_UPDATED)
            else:
                print(f"[ERROR] {name}: PutResourceMetricRule update exit={ec}")
                global_exit = max(global_exit, EXIT_ERROR)

    return global_exit


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="gcl_smart_alarm_cms_setup.py",
        description="Phase 7: Create/update CMS alarm rules for GCL smart alert loop",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent(
            """\
            Examples:
              # Create/update smart pattern alarms
              python3 gcl_smart_alarm_cms_setup.py \
                --contact-group gcl-oncall \
                --region cn-hangzhou

              # Dry-run (show intended actions)
              python3 gcl_smart_alarm_cms_setup.py --dry-run
            """
        ),
    )
    p.add_argument(
        "--contact-group",
        default="gcl-oncall",
        help="CMS contact group for alarm notifications (default: gcl-oncall)",
    )
    p.add_argument(
        "--region",
        default="cn-hangzhou",
        help="Alarm region (default: cn-hangzhou)",
    )
    p.add_argument(
        "--webhook",
        default=None,
        help="Webhook URL for alarm notifications",
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="Show intended actions without calling CMS API",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)

    print("=" * 70)
    print("GCL Smart Alert Loop — CMS Alarm Setup (Phase 7)")
    print("=" * 70)
    print(f"Region: {args.region}")
    print(f"Contact Group: {args.contact_group}")
    print("")

    exit_code = reconcile(
        contact_group=args.contact_group,
        region=args.region,
        webhook=args.webhook,
        dry_run=args.dry_run,
    )

    print("")
    if exit_code == EXIT_CLEAN:
        print("✅ All smart alarms are in the desired state.")
    elif exit_code == EXIT_CREATED:
        print("✅ Smart alarms created successfully.")
    elif exit_code == EXIT_UPDATED:
        print("✅ Smart alarms updated successfully.")
    elif exit_code == EXIT_ERROR:
        print("❌ Errors occurred during alarm setup.")

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
