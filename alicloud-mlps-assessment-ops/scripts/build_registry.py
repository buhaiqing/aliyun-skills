#!/usr/bin/env python3
"""Build the versioned MLPS clause-registry index from the YAML sources.

Data layout under ``--data-dir``::

    clause-registry.yml      base clause entries
    families.yml             cross-level family defaults
    patches/*.yml             ordered deltas (later file wins per field)
    rules/evidence-map.yml    evidence specs joined onto controls
    rules/owner-rules.yml     owner resolution when a control omits `owner`
    rules/verdict-rules.yml   registered `judged_by` rule ids

``baseline_version`` is the first 12 hex characters of the SHA-256 over the
canonical JSON of every source document, so any semantic change to the
registry moves the version and the report's appendix E.

Usage::

    python3 build_registry.py --data-dir <dir> --out <index.json>
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import yaml

REQUIRED_FILES = (
    "clause-registry.yml",
    "families.yml",
    "rules/evidence-map.yml",
    "rules/owner-rules.yml",
    "rules/verdict-rules.yml",
)

FAMILY_DEFAULT_FIELDS = ("domain", "owner", "risk_class", "applicability")


class RegistryBuildError(ValueError):
    """Registry sources cannot be merged into an index (actionable one-liner)."""


def canonical_json(obj):
    """Stable serialization used for hashing: sorted keys, no spaces."""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _load_yaml(path):
    if not path.is_file():
        raise FileNotFoundError("registry source missing: %s" % path)
    with path.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def _load_patches(patches_dir):
    """Load patch documents as ``(filename, document)`` in lexical file order."""
    if not patches_dir.is_dir():
        return []
    return [
        (path.name, _load_yaml(path))
        for path in sorted(patches_dir.glob("*.yml"))
    ]


def _merge_controls(base_controls, patches):
    """Apply patches in load order; later patches win per field."""
    merged = {}
    for position, entry in enumerate(base_controls):
        control_id = entry.get("control_id") if isinstance(entry, dict) else None
        if not control_id:
            raise RegistryBuildError(
                "clause-registry.yml: controls[%d] is missing control_id" % position
            )
        merged[control_id] = dict(entry)
    for filename, doc in patches:
        if not isinstance(doc, dict):
            raise RegistryBuildError("%s: patch document must be a mapping" % filename)
        for position, entry in enumerate(doc.get("controls") or []):
            control_id = entry.get("control_id") if isinstance(entry, dict) else None
            if not control_id:
                raise RegistryBuildError(
                    "%s: controls[%d] is missing control_id" % (filename, position)
                )
            target = merged.setdefault(control_id, {"control_id": control_id})
            target.update(entry)
    return merged


def _apply_family_defaults(control, families):
    control_id = control["control_id"]
    family = families.get(control.get("family"))
    if family is None:
        raise ValueError(
            "%s: unknown family %r (declare it in families.yml)"
            % (control_id, control.get("family"))
        )
    for field in FAMILY_DEFAULT_FIELDS:
        if control.get(field) is not None:
            continue
        default = family.get("default_" + field)
        if isinstance(default, dict):
            default = dict(default)
        control[field] = default


def _resolve_owner(control, owner_rules):
    if control.get("owner"):
        return control["owner"]
    for rule in owner_rules:
        if rule.get("default"):
            return rule["owner"]
        domain = rule.get("match_domain")
        if domain and domain == control.get("domain"):
            return rule["owner"]
        keyword = rule.get("match_keyword")
        if keyword and keyword in (control.get("summary") or ""):
            return rule["owner"]
    raise ValueError(
        "%s: owner unresolved (declare owner or add an owner-rules match)"
        % control["control_id"]
    )


def build_index(data_dir):
    """Build the clause-registry index from ``data_dir``.

    Returns ``{"baseline_version": <12 hex>, "controls": [<control>, ...],
    "verdict_rules": {<rule id>: <rule>}}``. ``verdict_rules`` is an additive
    field: it lets ``validate_registry.validate_index`` resolve ``judged_by``
    targets from the index alone, because the runtime reads only ``index.json``.
    """
    data_dir = Path(data_dir)
    documents = {name: _load_yaml(data_dir / name) for name in REQUIRED_FILES}
    patches = _load_patches(data_dir / "patches")

    registry = documents["clause-registry.yml"]
    families = documents["families.yml"].get("families") or {}
    evidence_map = documents["rules/evidence-map.yml"].get("mappings") or {}
    owner_rules = documents["rules/owner-rules.yml"].get("rules") or []
    verdict_rules = documents["rules/verdict-rules.yml"].get("rules") or {}

    material = {
        "registry": registry,
        "families": documents["families.yml"],
        # Patch documents only: filenames must not move the baseline version.
        "patches": [doc for _, doc in patches],
        "evidence_map": documents["rules/evidence-map.yml"],
        "owner_rules": documents["rules/owner-rules.yml"],
        "verdict_rules": documents["rules/verdict-rules.yml"],
    }
    baseline_version = hashlib.sha256(
        canonical_json(material).encode("utf-8")
    ).hexdigest()[:12]

    controls = []
    for control_id, entry in _merge_controls(
        registry.get("controls") or [], patches
    ).items():
        control = dict(entry)
        _apply_family_defaults(control, families)
        control["owner"] = _resolve_owner(control, owner_rules)
        control["evidence_spec"] = list(control.get("evidence_spec") or []) + list(
            evidence_map.get(control_id) or []
        )
        control["control_id"] = control_id
        controls.append(control)

    controls.sort(key=lambda control: control["control_id"])
    return {
        "baseline_version": baseline_version,
        "controls": controls,
        # Additive contract: registered rule ids keep validate_index self-contained.
        "verdict_rules": verdict_rules,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Build the MLPS clause-registry index (deterministic)."
    )
    parser.add_argument("--data-dir", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)

    try:
        index = build_index(args.data_dir)
    except RegistryBuildError as exc:
        print("build_registry: %s" % exc, file=sys.stderr)
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(index, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
