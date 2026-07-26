#!/usr/bin/env python3
"""Validate paired TI CUP deliverables against names, offline rules, and state."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from state_model import deliverable_fingerprint


KINDS = ("signal-solution", "action-guide", "software-design-guide", "operation-manual")
MANDATORY_DIAGRAMS = {
    "main_signal_flow", "control_flow", "risk_fallback_flow",
    "power_tree_flow", "test_connection_flow",
}
REMOTE_RE = re.compile(
    r"""(?:src|href)\s*=\s*["'](?:https?:)?//|@import\s+url|url\(\s*["']?(?:https?:)?//|"""
    r"""\b(?:fetch|XMLHttpRequest|WebSocket)\s*\(""",
    re.IGNORECASE,
)
PLACEHOLDER_RE = re.compile(r"\{\{[^}]+\}\}|\b(?:TODO|TBD|PLACEHOLDER)\b", re.IGNORECASE)
VISUAL_MARKERS = (
    'class="hero"', 'class="metric-strip"', 'class="page-shell"',
    'class="toc"', 'class="doc-section"',
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--year", required=True)
    parser.add_argument("--problem", required=True)
    parser.add_argument("--state", type=Path)
    parser.add_argument("--require-all", action="store_true")
    parser.add_argument(
        "--final-package",
        action="store_true",
        help="reject every file outside the eight fixed deliverables",
    )
    args = parser.parse_args()

    escaped_year = re.escape(args.year)
    escaped_problem = re.escape(args.problem)
    prefix_re = re.compile(
        rf"^ti-cup-{escaped_year}-{escaped_problem}-(?P<tail>.+)$", re.IGNORECASE
    )
    deliverable_re = re.compile(
        rf"^ti-cup-{escaped_year}-{escaped_problem}-"
        rf"(?P<kind>{'|'.join(map(re.escape, KINDS))})(?P<ext>\.md|\.html)$",
        re.IGNORECASE,
    )
    files = [path for path in args.directory.iterdir() if path.is_file()]
    matched: dict[tuple[str, str], Path] = {}
    errors: list[str] = []
    warnings: list[str] = []
    for path in files:
        match = deliverable_re.fullmatch(path.name)
        if match:
            key = (match.group("kind").lower(), match.group("ext").lower())
            if key in matched:
                errors.append(
                    f"duplicate deliverable differing only by case: {matched[key].name}, {path.name}"
                )
            matched[key] = path
        elif prefix_re.match(path.name):
            errors.append(f"unexpected TI CUP deliverable name: {path.name}")
        elif args.final_package:
            errors.append(f"unexpected file in final package: {path.name}")

    state = None
    if args.state:
        state = json.loads(args.state.read_text(encoding="utf-8"))
        expected_candidate = str(state.get("candidate_tree_revision"))
    for kind in KINDS:
        extensions = {ext for candidate, ext in matched if candidate == kind}
        if extensions and extensions != {".md", ".html"}:
            errors.append(f"incomplete MD/HTML pair for {kind}")
        if args.require_all and extensions != {".md", ".html"}:
            errors.append(f"missing final pair for {kind}")
        if state and extensions:
            record = state.get("deliverables", {}).get(kind, {})
            if not record.get("generated") or record.get("stale"):
                errors.append(f"state does not mark {kind} as current")
            expected_fingerprint = deliverable_fingerprint(state, kind)
            if record.get("content_fingerprint") != expected_fingerprint:
                errors.append(f"content fingerprint mismatch for {kind}")

    for (kind, extension), path in matched.items():
        text = path.read_text(encoding="utf-8")
        if PLACEHOLDER_RE.search(text):
            errors.append(f"{path.name}: unresolved placeholder")
        unknown_count = text.count("未知（需说明影响）")
        if kind == "signal-solution" and unknown_count:
            errors.append(
                f"{path.name}: {unknown_count} unexplained key fields remain unknown"
            )
        elif unknown_count > 5:
            warnings.append(
                f"{path.name}: {unknown_count} fields remain unknown; explain their impact"
            )
        if extension == ".html":
            if REMOTE_RE.search(text):
                errors.append(f"{path.name}: remote runtime dependency")
            if "<meta charset=" not in text.lower():
                errors.append(f"{path.name}: missing charset")
            if "<style" not in text.lower():
                errors.append(f"{path.name}: missing embedded style")
            for marker in VISUAL_MARKERS:
                if marker not in text:
                    errors.append(f"{path.name}: missing visual-system marker {marker}")
            if state:
                record = state.get("deliverables", {}).get(kind, {})
                record_revision = str(record.get("state_revision"))
                fingerprint = record.get("content_fingerprint")
                if f'name="ti-cup-state-revision" content="{record_revision}"' not in text:
                    errors.append(f"{path.name}: state revision metadata mismatch")
                if f'name="ti-cup-candidate-revision" content="{expected_candidate}"' not in text:
                    errors.append(f"{path.name}: candidate revision metadata mismatch")
                if f'name="ti-cup-content-fingerprint" content="{fingerprint}"' not in text:
                    errors.append(f"{path.name}: content fingerprint metadata mismatch")
            if kind == "signal-solution":
                if not all(
                    marker in text for marker in (
                        "一句话结论", "主路线", "基础项闭环",
                        "发挥项策略", "关键计算", "必须早期验证",
                        "风险和回退", "用户确认语",
                    )
                ):
                    errors.append(f"{path.name}: missing fixed eight-part confirmation board")
                if "状态与编号说明" not in text:
                    errors.append(f"{path.name}: missing user-facing status glossary")
                if 'class="flow-edges"' in text:
                    errors.append(f"{path.name}: legacy card-and-edge-list diagram remains")
                for raw_status in ("OPEN", "CONDITIONAL", "NOT-STARTED"):
                    if f">{raw_status}<" in text:
                        errors.append(
                            f"{path.name}: raw machine status is user-visible: {raw_status}"
                        )
                for diagram_id in MANDATORY_DIAGRAMS:
                    if f'data-diagram-id="{diagram_id}"' not in text:
                        errors.append(f"{path.name}: missing diagram {diagram_id}")
                if state:
                    required_branches = sum(
                        diagram.get("branching_required") is True
                        for diagram in state.get("diagrams", {}).values()
                        if isinstance(diagram, dict)
                    )
                    if text.count('data-layout="layered-branch"') < required_branches:
                        errors.append(
                            f"{path.name}: a required branch was not rendered as "
                            "a layered branch graph"
                        )
                if text.count("<svg") < len(MANDATORY_DIAGRAMS):
                    errors.append(f"{path.name}: mandatory diagrams are not SVG-connected")
                if text.count("marker-end=") < len(MANDATORY_DIAGRAMS):
                    errors.append(f"{path.name}: diagram arrows are missing")
            if kind == "action-guide" and state:
                active_id = state.get("active_architecture_id")
                for risk in state.get("risks", []):
                    if (
                        risk.get("global") is not True
                        and risk.get("architecture_id") != active_id
                    ):
                        description = (
                            risk.get("description") or risk.get("text")
                            or risk.get("impact")
                        )
                        if description and str(description) in text:
                            errors.append(
                                f"{path.name}: inactive-architecture risk leaked into action guide"
                            )
        elif state:
            record = state.get("deliverables", {}).get(kind, {})
            marker = (
                f"state-revision:{record.get('state_revision')} "
                f"candidate-revision:{expected_candidate} "
                f"content-fingerprint:{record.get('content_fingerprint')}"
            )
            if marker not in text:
                errors.append(f"{path.name}: state metadata mismatch")
            if kind == "signal-solution":
                if not all(
                    f"## {title}" in text
                    for title in (
                        "一句话结论", "主路线", "基础项闭环", "发挥项策略",
                        "关键计算", "必须早期验证", "风险和回退", "用户确认语",
                    )
                ):
                    errors.append(f"{path.name}: missing fixed eight-part confirmation board")
                for diagram_id in MANDATORY_DIAGRAMS:
                    if f"<!-- diagram:{diagram_id} -->" not in text:
                        errors.append(f"{path.name}: missing Mermaid diagram {diagram_id}")

    if errors:
        for error in sorted(set(errors)):
            print(f"ERROR: {error}")
        raise SystemExit(1)
    for warning in sorted(set(warnings)):
        print(f"WARNING: {warning}")
    print(f"OK: {len(matched)} deliverable files validated")


if __name__ == "__main__":
    main()
