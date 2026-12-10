#!/usr/bin/env python3
"""Validate a built MLPS clause-registry index.

``validate_index(index)`` returns one error string per violation; ``[]`` means
the index is valid. Every message is prefixed with the offending control id.

Usage::

    python3 validate_registry.py <index.json>   # exit 0 valid, 1 invalid
"""

import argparse
import json
import re
import sys
from pathlib import Path

CANONICAL_ID = re.compile(r"^GB/T 22239-2019:(\d+\.)+\d+(\.[a-z])?$")
BASELINE_VERSION = re.compile(r"^[0-9a-f]{12}$")

DOMAINS = (
    "PHY", "NET", "BND", "CMP", "CTR",  # technical
    "POL", "ORG", "PER", "BLD", "OPS",  # management
    "CLOUD",  # cloud extension
)
LEVELS = (2, 3)
OWNERS = ("customer", "alibaba-cloud", "shared")
RISK_CLASSES = ("high", "medium", "low", "none")
MAPPING_STRENGTHS = ("full", "partial")
APPLICABILITY_STATUSES = ("applicable", "conditional")

RULE_PREFIX = "rule:"

SUB_ITEM_PREDICATES = ("sub_items.all_satisfied", "sub_items_all_satisfied")


def _is_choice(value, choices):
    return isinstance(value, str) and value in choices


def _registered_rule_ids(index):
    verdict_rules = index.get("verdict_rules")
    if isinstance(verdict_rules, dict):
        return set(verdict_rules)
    if isinstance(verdict_rules, list):
        return {rule for rule in verdict_rules if isinstance(rule, str)}
    return set()


def validate_index(index):
    """Return the list of schema/contract violations in ``index``."""
    if not isinstance(index, dict):
        return ["index: must be a JSON object"]

    errors = []

    baseline_version = index.get("baseline_version")
    if not isinstance(baseline_version, str) or not BASELINE_VERSION.fullmatch(
        baseline_version
    ):
        errors.append(
            "baseline_version: must be 12 lowercase hex characters, got %r"
            % (baseline_version,)
        )

    controls = index.get("controls")
    if not isinstance(controls, list) or not controls:
        errors.append("controls: must be a non-empty list")
        return errors

    rule_ids = _registered_rule_ids(index)
    seen = set()

    for control in controls:
        if not isinstance(control, dict):
            errors.append("%r: control must be an object" % (control,))
            continue

        control_id = control.get("control_id")
        label = control_id if isinstance(control_id, str) else repr(control_id)

        if not isinstance(control_id, str) or not CANONICAL_ID.fullmatch(control_id):
            errors.append(
                "%s: control_id must be canonical "
                "(GB/T 22239-2019:<clause>.<item>), e.g. "
                "GB/T 22239-2019:8.1.3.2.a" % label
            )

        if label in seen:
            errors.append("%s: duplicate control_id" % label)
        else:
            seen.add(label)

        level = control.get("level")
        if isinstance(level, bool) or not isinstance(level, int) or level not in LEVELS:
            errors.append(
                "%s: level must be one of %s (int), got %r"
                % (label, "|".join(str(value) for value in LEVELS), level)
            )

        domain = control.get("domain")
        if not _is_choice(domain, DOMAINS):
            errors.append(
                "%s: domain must be one of %s, got %r"
                % (label, "|".join(DOMAINS), domain)
            )

        family = control.get("family")
        if not isinstance(family, str) or not family:
            errors.append("%s: family must be a non-empty string" % label)

        summary = control.get("summary")
        if not isinstance(summary, str) or not summary.strip():
            errors.append("%s: summary must be a non-empty string" % label)

        risk_basis = control.get("risk_basis")
        if not isinstance(risk_basis, str) or not risk_basis.strip():
            errors.append("%s: risk_basis must be a non-empty string" % label)

        owner = control.get("owner")
        if not _is_choice(owner, OWNERS):
            errors.append(
                "%s: owner must be one of %s, got %r"
                % (label, "|".join(OWNERS), owner)
            )

        risk_class = control.get("risk_class")
        if not _is_choice(risk_class, RISK_CLASSES):
            errors.append(
                "%s: risk_class must be one of %s, got %r"
                % (label, "|".join(RISK_CLASSES), risk_class)
            )

        applicability = control.get("applicability")
        if not isinstance(applicability, dict) or not _is_choice(
            applicability.get("status"), APPLICABILITY_STATUSES
        ):
            errors.append(
                "%s: applicability.status must be one of %s"
                % (label, "|".join(APPLICABILITY_STATUSES))
            )

        evidence_spec = control.get("evidence_spec")
        if not isinstance(evidence_spec, list) or not evidence_spec:
            errors.append("%s: evidence_spec must be a non-empty list" % label)
            continue

        required_items = control.get("required_sub_items")
        uses_sub_items = any(
            isinstance(spec, dict)
            and spec.get("predicate") in SUB_ITEM_PREDICATES
            for spec in evidence_spec
        )
        if required_items is None:
            if uses_sub_items:
                errors.append(
                    "%s: required_sub_items is mandatory when a predicate uses "
                    "sub_items.all_satisfied" % label
                )
        elif required_items == [] and not uses_sub_items:
            # Clause-level control (single requirement, no letter items): an
            # explicit empty list is correct and must not be rejected.
            pass
        elif not isinstance(required_items, list) or not required_items:
            errors.append("%s: required_sub_items must be a non-empty list" % label)
        else:
            seen_items = set()
            for position, item in enumerate(required_items):
                if not isinstance(item, str) or not item.strip():
                    errors.append(
                        "%s: required_sub_items[%d] must be a non-empty string, got %r"
                        % (label, position, item)
                    )
                    continue
                if item in seen_items:
                    errors.append(
                        "%s: required_sub_items[%d] duplicates %r"
                        % (label, position, item)
                    )
                seen_items.add(item)

        for position, spec in enumerate(evidence_spec):
            where = "%s: evidence_spec[%d]" % (label, position)
            if not isinstance(spec, dict):
                errors.append("%s: must be an object" % where)
                continue
            kind = spec.get("kind")
            if not isinstance(kind, str) or not kind.strip():
                errors.append(
                    "%s.kind: must be a non-empty evidence type, got %r"
                    % (where, kind)
                )
            probe = spec.get("probe")
            if not isinstance(probe, str) or not probe.strip():
                errors.append(
                    "%s.probe: must be a non-empty string, got %r" % (where, probe)
                )
            predicate = spec.get("predicate")
            if not isinstance(predicate, str) or not predicate.strip():
                errors.append(
                    "%s.predicate: must be a non-empty string, got %r"
                    % (where, predicate)
                )
            if not _is_choice(spec.get("mapping_strength"), MAPPING_STRENGTHS):
                errors.append(
                    "%s.mapping_strength: must be one of %s, got %r"
                    % (where, "|".join(MAPPING_STRENGTHS), spec.get("mapping_strength"))
                )
            judged_by = spec.get("judged_by")
            if not isinstance(judged_by, str) or not judged_by.startswith(RULE_PREFIX):
                errors.append("%s.judged_by: must be rule:<id>" % where)
            elif judged_by[len(RULE_PREFIX):] not in rule_ids:
                errors.append(
                    "%s.judged_by: %s is not registered in verdict-rules.yml"
                    % (where, judged_by)
                )

    return errors


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Validate a built MLPS clause-registry index."
    )
    parser.add_argument("index", type=Path)
    args = parser.parse_args(argv)

    try:
        index = json.loads(args.index.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print("index: cannot read %s (%s)" % (args.index, exc), file=sys.stderr)
        return 1

    errors = validate_index(index)
    if not errors:
        return 0
    for error in errors:
        print(error, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
