#!/usr/bin/env python3
"""Deterministic checks for the MLPS analysis-stage GCL loop.

The Generator (LLM) may only write prose: gaps, remediation, summary. The
Critic (LLM) may only score the fixed rubric. Everything they must not change
(verdicts, scores, the control set) is checked here, mechanically, before a
report is allowed to render.

Checks are named ``CRIT-xx`` (critic artifacts) and ``AN-xx`` (generator
analysis). ``[]`` means "valid"; each violation is
``{"crit": "CRIT-01", "detail": "..."}`` so the renderer and the trace can
record exactly what failed.

Usage::

    python3 gcl_validate.py input    <critic-input.json> <critic-report.json>
    python3 gcl_validate.py analysis <analysis.json> <controls.jsonl> <score.json>
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

RUBRIC_LEVELS = {
    "R1": "BLOCKER", "R2": "BLOCKER", "R3": "BLOCKER", "R4": "BLOCKER",
    "R5": "MAJOR", "R6": "MAJOR", "R7": "BLOCKER", "R8": "BLOCKER",
    "R9": "MAJOR", "R10": "MAJOR", "R11": "BLOCKER", "R12": "BLOCKER",
}
RUBRIC_IDS = tuple("R%d" % index for index in range(1, 13))
ABORT_RULES = frozenset({"R8", "R12"})
VERDICT_ENUM = ("pass", "fail", "abstain")
OVERALL_ENUM = ("accept", "revise", "abort")
MAX_ROUNDS = 3

# Keys the Critic must never receive: they would let it grade the request or
# the Generator's reasoning instead of the evidence and the draft.
FORBIDDEN_INPUT_KEYS = frozenset({
    "request", "user_request", "userrequest", "userquery", "user_query",
    "reasoning", "chainofthought", "chain_of_thought", "generator_reasoning",
    "messages", "chat", "transcript", "prompt", "tradeoff",
})

# Fields only the deterministic layer may set.
FORBIDDEN_ANALYSIS_KEYS = frozenset({
    "verdict", "verdicts", "score", "scores", "official_style_score",
    "technical_scope_score", "conclusion", "coverage", "confidence_band",
    "high_risk_flags", "sub_items",
})

# Phrases that assert an official outcome. A disclaimer that negates them
# ("不是等保测评报告") stays legal.
AUTHORITATIVE_CLAIMS = re.compile(
    r"(通过等保|通过测评|达到[二三四]级要求|测评报告|符合性结论|已通过等保)"
)
NEGATION_WINDOW = 8
NEGATIONS = ("不是", "非", "不构成", "并非", "不得", "不能", "不宣称", "不等于")

FORBIDDEN_INPUT_KEYS = frozenset(
    re.sub(r"[^a-z0-9]", "", key.lower()) for key in FORBIDDEN_INPUT_KEYS
)
FORBIDDEN_ANALYSIS_KEYS = frozenset(
    re.sub(r"[^a-z0-9]", "", key.lower()) for key in FORBIDDEN_ANALYSIS_KEYS
)

EVIDENCE_ID = re.compile(r"^EV-[0-9]{4}$")
CONTROL_ID = re.compile(r"^GB/T 22239-2019:[0-9.]+\.[a-z]$")


def _normalise_key(key):
    return re.sub(r"[^a-z0-9]", "", str(key).lower())


def _walk(node, path=""):
    """Yield ``(path, key, value)`` for every mapping entry, recursively."""
    if isinstance(node, dict):
        for key, value in node.items():
            here = "%s.%s" % (path, key) if path else str(key)
            yield here, key, value
            for item in _walk(value, here):
                yield item
    elif isinstance(node, list):
        for index, value in enumerate(node):
            here = "%s[%d]" % (path, index)
            for item in _walk(value, here):
                yield item


def _forbidden_keys(node, forbidden):
    hits = []
    for path, key, _value in _walk(node):
        if _normalise_key(key) in forbidden:
            hits.append(path)
    return hits


def _authoritative_hits(text):
    hits = []
    for match in AUTHORITATIVE_CLAIMS.finditer(text or ""):
        start = match.start()
        window = text[max(0, start - NEGATION_WINDOW):start]
        if any(negation in window for negation in NEGATIONS):
            continue
        hits.append(match.group(0))
    return hits


def _canonical_sha256(payload):
    blob = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _error(code, detail):
    return {"crit": code, "detail": detail}


def validate_critic_input(critic_input):
    """Reject a Critic input that is incomplete or leaks Generator context."""
    errors = []
    if not isinstance(critic_input, dict):
        return [_error("CRIT-09", "critic input must be a JSON object")]

    required = ("evidence_manifest", "controls", "score", "report_draft")
    for key in required:
        if key not in critic_input:
            errors.append(_error("CRIT-01", "critic input missing %r" % key))

    leaked = _forbidden_keys(critic_input, FORBIDDEN_INPUT_KEYS)
    for path in leaked:
        errors.append(
            _error("CRIT-05", "critic input carries forbidden key %s "
                              "(request/reasoning must never reach the Critic)" % path)
        )

    rubric = critic_input.get("rubric")
    if rubric is not None and list(rubric) != list(RUBRIC_IDS):
        errors.append(
            _error("CRIT-01", "critic input rubric must be exactly %s" % ",".join(RUBRIC_IDS))
        )

    manifest = critic_input.get("evidence_manifest")
    if isinstance(manifest, list):
        for position, item in enumerate(manifest):
            if not isinstance(item, dict):
                errors.append(_error("CRIT-01", "evidence_manifest[%d] must be an object" % position))
                continue
            for key in ("evidence_id", "sha256", "type"):
                if not item.get(key):
                    errors.append(
                        _error("CRIT-01", "evidence_manifest[%d] missing %r" % (position, key))
                    )
    elif manifest is not None:
        errors.append(_error("CRIT-01", "evidence_manifest must be a list"))

    return errors


def _report_body_sha256(report):
    body = {
        key: value
        for key, value in report.items()
        if key not in ("round_index", "previous_round_hashes")
    }
    return _canonical_sha256(body)


def validate_critic_report(
    report, critic_input=None, expected_input_sha256=None, history=None
):
    """Check the Critic's verdict is complete, bound, and self-consistent.

    ``history`` is the orchestrator's trusted list of prior report-body hashes;
    a repeat means the loop made no progress.
    """
    if not isinstance(report, dict):
        return [_error("CRIT-09", "critic report must be a JSON object")]

    errors = []
    seen = []
    findings = report.get("rubric")
    if not isinstance(findings, list) or not findings:
        errors.append(_error("CRIT-01", "critic report needs a non-empty rubric list"))
        findings = []

    for position, finding in enumerate(findings):
        if not isinstance(finding, dict):
            errors.append(_error("CRIT-01", "rubric[%d] must be an object" % position))
            continue
        rule = finding.get("id")
        if rule not in RUBRIC_LEVELS:
            errors.append(_error("CRIT-01", "rubric[%d] unknown id %r" % (position, rule)))
            continue
        seen.append(rule)
        verdict = finding.get("verdict")
        if verdict not in VERDICT_ENUM:
            errors.append(
                _error("CRIT-01", "%s verdict must be one of %s, got %r"
                       % (rule, "|".join(VERDICT_ENUM), verdict))
            )
        refs = finding.get("evidence_refs")
        if verdict == "fail" and (not isinstance(refs, list) or not refs):
            errors.append(_error("CRIT-02", "%s fail must cite at least one evidence_ref" % rule))
        elif refs is not None and not isinstance(refs, list):
            errors.append(_error("CRIT-01", "%s evidence_refs must be a list" % rule))

    missing = [rule for rule in RUBRIC_IDS if rule not in seen]
    if missing:
        errors.append(_error("CRIT-01", "rubric uncovered: %s" % ",".join(missing)))
    duplicates = sorted({rule for rule in seen if seen.count(rule) > 1})
    if duplicates:
        errors.append(_error("CRIT-01", "rubric repeated: %s" % ",".join(duplicates)))

    by_rule = {}
    for finding in findings:
        if isinstance(finding, dict) and finding.get("id") in RUBRIC_LEVELS:
            by_rule[finding["id"]] = finding

    if by_rule:
        aborting = [rule for rule in ABORT_RULES
                    if (by_rule.get(rule) or {}).get("verdict") == "fail"]
        blockers_failed = [rule for rule, level in RUBRIC_LEVELS.items()
                           if level == "BLOCKER"
                           and (by_rule.get(rule) or {}).get("verdict") == "fail"]
        blockers_abstained = [rule for rule, level in RUBRIC_LEVELS.items()
                              if level == "BLOCKER"
                              and (by_rule.get(rule) or {}).get("verdict") == "abstain"]
        majors_failed = [rule for rule, level in RUBRIC_LEVELS.items()
                         if level == "MAJOR"
                         and (by_rule.get(rule) or {}).get("verdict") != "pass"]
        overall = report.get("overall")
        if overall not in OVERALL_ENUM:
            errors.append(
                _error("CRIT-01", "overall must be one of %s, got %r"
                       % ("|".join(OVERALL_ENUM), overall))
            )
        else:
            if aborting and overall != "abort":
                errors.append(
                    _error("CRIT-03", "%s failed but overall=%r (must abort)"
                           % (",".join(aborting), overall))
                )
            if not aborting and overall == "abort":
                errors.append(_error("CRIT-03", "overall=abort without an aborting rule"))
            if blockers_failed and not aborting and overall == "accept":
                errors.append(
                    _error("CRIT-03", "BLOCKER fail (%s) cannot be accepted"
                           % ",".join(blockers_failed))
                )
            if blockers_abstained and overall == "accept":
                errors.append(
                    _error("CRIT-06", "BLOCKER abstain (%s) is fail-closed, not accept"
                           % ",".join(blockers_abstained))
                )
            if majors_failed and overall == "accept":
                errors.append(
                    _error("CRIT-03", "MAJOR not pass (%s) cannot be accepted"
                           % ",".join(majors_failed))
                )

    input_sha = report.get("critic_input_sha256")
    if not isinstance(input_sha, str) or not re.fullmatch(r"[0-9a-f]{64}", input_sha):
        errors.append(_error("CRIT-04", "critic_input_sha256 must be 64 hex chars"))
    elif expected_input_sha256 and input_sha != expected_input_sha256:
        errors.append(_error("CRIT-04", "critic_input_sha256 does not match the frozen input"))
    elif critic_input is not None and input_sha != _canonical_sha256(critic_input):
        errors.append(_error("CRIT-04", "critic_input_sha256 does not match the supplied input"))
    elif critic_input is None and not expected_input_sha256:
        errors.append(
            _error("CRIT-04", "cannot bind the report: pass --critic-input "
                              "or an expected sha256 (fail-closed)")
        )

    round_index = report.get("round_index")
    if not isinstance(round_index, int) or not 1 <= round_index <= MAX_ROUNDS:
        errors.append(
            _error("CRIT-07", "round_index must be an int in 1..%d, got %r"
                   % (MAX_ROUNDS, round_index))
        )
    if history is not None:
        if not isinstance(history, list):
            errors.append(_error("CRIT-07", "history must be a list of hashes"))
        elif len(set(history)) != len(history):
            errors.append(_error("CRIT-07", "duplicate round hash (no-progress loop)"))
        elif _report_body_sha256(report) in history:
            errors.append(
                _error("CRIT-07", "this round repeats an earlier round verbatim "
                                  "(no-progress loop)")
            )

    forbidden = _forbidden_keys(
        {key: value for key, value in report.items() if key != "rubric"},
        FORBIDDEN_ANALYSIS_KEYS,
    )
    for path in forbidden:
        errors.append(
            _error("CRIT-08", "critic report must not carry deterministic field %s" % path)
        )

    known_evidence = set()
    known_controls = set()
    if isinstance(critic_input, dict):
        for item in critic_input.get("evidence_manifest") or []:
            if isinstance(item, dict) and item.get("evidence_id"):
                known_evidence.add(item["evidence_id"])
        controls = critic_input.get("controls")
        if isinstance(controls, dict):
            controls = controls.get("controls")
        for item in controls or []:
            if isinstance(item, dict) and item.get("control_id"):
                known_controls.add(item["control_id"])
    for finding in findings:
        if not isinstance(finding, dict):
            continue
        for ref in finding.get("evidence_refs") or []:
            if not isinstance(ref, str):
                errors.append(_error("CRIT-02", "%s has a non-string evidence_ref" % finding.get("id")))
                continue
            if known_evidence and ref in known_evidence:
                continue
            if known_controls and ref in known_controls:
                continue
            if known_evidence or known_controls:
                errors.append(
                    _error("CRIT-02", "%s cites unknown ref %r" % (finding.get("id"), ref))
                )
            else:
                errors.append(
                    _error("CRIT-02", "%s cites %r but no manifest was supplied "
                                      "to verify it (fail-closed)"
                           % (finding.get("id"), ref))
                )

    return errors


def _iter_analysis_text(analysis):
    for path, key, value in _walk(analysis):
        if isinstance(value, str) and _normalise_key(key) in {
            "gap", "text", "summary", "action", "detail", "rationale", "note",
        }:
            yield path, value


def validate_analysis(analysis, controls):
    """Reject Generator prose that fabricates controls, leaks authority, or scores."""
    if not isinstance(analysis, dict):
        return [_error("AN-09", "analysis must be a JSON object")]

    errors = []
    by_id = {}
    if isinstance(controls, list):
        for item in controls:
            if isinstance(item, dict) and item.get("control_id"):
                by_id[item["control_id"]] = item
    elif isinstance(controls, dict):
        by_id = controls

    forbidden = _forbidden_keys(analysis, FORBIDDEN_ANALYSIS_KEYS)
    for path in forbidden:
        errors.append(
            _error("AN-05", "analysis carries deterministic field %s "
                            "(verdicts and scores come from the judge)" % path)
        )

    for section in ("gaps", "remediation"):
        items = analysis.get(section)
        if items is None:
            continue
        if not isinstance(items, list):
            errors.append(_error("AN-01", "%s must be a list" % section))
            continue
        for position, item in enumerate(items):
            if not isinstance(item, dict):
                errors.append(_error("AN-01", "%s[%d] must be an object" % (section, position)))
                continue
            control_id = item.get("control_id")
            if not isinstance(control_id, str) or not CONTROL_ID.match(control_id):
                errors.append(
                    _error("AN-01", "%s[%d] control_id must be canonical, got %r"
                           % (section, position, control_id))
                )
                continue
            if by_id and control_id not in by_id:
                errors.append(
                    _error("AN-02", "%s[%d] cites control %s absent from the judgment"
                           % (section, position, control_id))
                )
                continue
            result = by_id.get(control_id) if by_id else None
            if section == "gaps" and result is not None:
                if result.get("verdict") not in ("partial", "fail", "unknown"):
                    errors.append(
                        _error("AN-03", "gap on %s has verdict %r (only partial/fail/unknown need one)"
                               % (control_id, result.get("verdict")))
                    )
            if section == "remediation" and result is not None:
                owner = item.get("owner")
                if owner is not None and owner != result.get("owner"):
                    errors.append(
                        _error("AN-04", "remediation owner %r != judged owner %r for %s"
                               % (owner, result.get("owner"), control_id))
                    )
            for ref in item.get("evidence_ids") or []:
                if not isinstance(ref, str) or not EVIDENCE_ID.match(ref):
                    errors.append(
                        _error("AN-01", "%s[%d] has malformed evidence id %r"
                               % (section, position, ref))
                    )

    summary = analysis.get("summary")
    if isinstance(summary, dict):
        cited = summary.get("cited_control_ids")
        if not isinstance(cited, list) or not cited:
            errors.append(_error("AN-06", "summary must cite at least one control id"))
        else:
            for control_id in cited:
                if by_id and control_id not in by_id:
                    errors.append(
                        _error("AN-02", "summary cites unknown control %r" % (control_id,))
                    )

    for path, text in _iter_analysis_text(analysis):
        for phrase in _authoritative_hits(text):
            errors.append(
                _error("AN-07", "%s asserts authoritative outcome %r" % (path, phrase))
            )

    return errors


def _load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _load_controls(path):
    path = Path(path)
    if path.suffix == ".jsonl":
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return _load_json(path)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Validate MLPS GCL artifacts.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_input = sub.add_parser("input", help="validate a Critic input before the Critic runs")
    p_input.add_argument("critic_input")

    p_report = sub.add_parser("report", help="validate a Critic report")
    p_report.add_argument("critic_report")
    p_report.add_argument("--critic-input")
    p_report.add_argument("--history", help="JSON file with prior round hashes")

    p_analysis = sub.add_parser("analysis", help="validate Generator analysis prose")
    p_analysis.add_argument("analysis")
    p_analysis.add_argument("controls")

    args = parser.parse_args(argv)

    if args.command == "input":
        errors = validate_critic_input(_load_json(args.critic_input))
    elif args.command == "report":
        report = _load_json(args.critic_report)
        critic_input = _load_json(args.critic_input) if args.critic_input else None
        history = _load_json(args.history) if args.history else None
        errors = validate_critic_report(report, critic_input, history=history)
    else:
        errors = validate_analysis(_load_json(args.analysis), _load_controls(args.controls))

    if not errors:
        print("GCL_OK")
        return 0
    for error in errors:
        print("%s %s" % (error["crit"], error["detail"]), file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
