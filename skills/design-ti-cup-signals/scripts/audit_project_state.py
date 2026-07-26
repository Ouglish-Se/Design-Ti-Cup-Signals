#!/usr/bin/env python3
"""Audit TI CUP V1.9 project gates and emit machine-readable findings."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from state_model import (
    AUDIT_KEYS,
    AUDIT_READY,
    SCHEMA_VERSION,
    active_architecture,
    audit_fingerprint,
    deliverable_fingerprint,
    has_value,
    quantity,
    scoped_risks,
)


TASK_STATES = {
    "NOT-STARTED", "READY", "IN-PROGRESS", "BLOCKED",
    "VERIFYING", "DONE", "ABANDONED",
}
USER_PHASES = {"design", "conditional-freeze", "implementation", "acceptance"}
ACTIVE_TASK_STATES = {"READY", "IN-PROGRESS", "VERIFYING"}
MEASUREMENT_KINDS = {"test", "measurement", "experiment", "实测", "测试", "实验"}
ROLE_PASS = {"MATCH", "MATCH-WITH-CONDITION"}
FROZEN_STATES = {"FROZEN", "RISK-FROZEN"}
REQUIRED_DOMAINS = {
    "signal_chain", "frequency_plan", "gain_noise_dynamic_range", "clock_tree",
    "power_tree", "grounding_partition", "startup_sequence",
    "control_and_display", "software_resources", "standalone_operation",
    "fallback", "verification_matrix",
}
EVIDENCE_TYPES = {
    "datasheet-guaranteed", "datasheet-typical", "vendor-tool",
    "calculated-from-guaranteed", "calculated-from-typical/proxy",
    "allocated", "measurement", "experiment", "user-provided",
}
PROXY_TYPES = {
    "datasheet-typical", "calculated-from-typical/proxy", "allocated",
}
TRACE_FIELDS = {
    "function", "hardware", "software", "evidence", "budget",
    "risk", "acceptance_task",
}
BOARD_FIELDS = {
    "architecture_id", "candidate_tree_revision", "main_signal_chain",
    "clock_tree", "power_tree", "control_data_chain", "output_chain",
    "critical_budgets", "open_risks", "unresolved_items", "fallback_routes",
    "confirmation_questions", "one_line_conclusion", "basic_closure",
    "advanced_strategy", "key_calculation_ids",
    "early_verification_task_ids", "risk_confirmation_statement",
}
SIGNAL_NODE_FIELDS = {
    "id", "requirement_ids", "input_range", "input_impedance",
    "transfer_relation", "output_range", "output_frequency", "output_impedance",
    "downstream_requirement", "drive_margin", "noise_or_threshold",
    "dynamic_range", "evidence_type", "evidence_ids", "status", "stage_role",
    "input_level", "transfer", "direct_output", "downstream_target",
    "gain_gap", "basic_function_critical", "weak_signal",
}
ROLE_REVIEW_FIELDS = {
    "component_id", "intended_role", "can_do", "cannot_do",
    "role_boundary", "match_assessment", "evidence_ids",
}
OPERATING_CONDITION_IDS = {
    "cold-start", "scan", "locked-demodulation", "max-audio-output",
}
OPERATING_CONDITION_FIELDS = {
    "id", "name", "input_current", "rail_loads", "ripple_target",
    "startup_sequence", "evidence_type", "status",
}
CALCULATION_FIELDS = {
    "id", "title", "kind", "steps", "evidence_type", "freeze_impact",
    "status",
}
SOURCE_BUDGET_FIELDS = {
    "input_voltage", "current_limit", "estimated_peak_current", "power_margin",
    "evidence_type", "evidence_ids", "status",
}
RAIL_FIELDS = {
    "id", "name", "source", "topology", "target_voltage", "loads",
    "steady_current", "peak_current", "current_limit", "efficiency",
    "voltage_margin", "ripple_target", "filtering", "startup_order",
    "ground_return", "thermal", "acceptance", "fallback", "evidence_ids",
    "status",
}
INTERACTION_STATE_FIELDS = {
    "id", "input", "output", "display", "allowed_actions", "timeout", "fallback",
}
FUNCTION_AUDIT_FIELDS = {
    "requirement_id", "function_loop", "hardware", "software", "budget",
    "acceptance", "status",
}
PLATFORM_FIELDS = {
    "id", "role", "part_number", "resource_budget", "adc", "timers", "dma",
    "memory", "compute_margin", "interfaces", "pin_conflicts", "evidence_ids",
    "status",
}
ACCEPTANCE_FIELDS = {
    "instrument", "wiring", "load", "environment", "input_conditions",
    "raw_results", "acceptance_limit", "result", "date", "executor",
}
MANDATORY_DIAGRAMS = {
    "main_signal_flow", "control_flow", "risk_fallback_flow",
    "power_tree_flow", "test_connection_flow",
}
DIAGRAM_TYPES = {
    "signal-chain", "state-machine", "decision-tree", "power-tree",
    "test-wiring",
}
DIAGRAM_TOPOLOGIES = {"linear", "branched", "cyclic", "tree", "wiring"}
DIAGRAM_LAYOUTS = {"auto", "layered", "radial"}
COLLABORATION_READY = {"ACCEPTED-CURRENT", "USER-METHOD"}


def missing_fields(item: dict, fields: set[str]) -> list[str]:
    return sorted(field for field in fields if not has_value(item.get(field)))


def is_closed(item: dict) -> bool:
    return str(item.get("status", "")).upper() in {
        "CLOSED", "DONE", "VERIFIED", "ACCEPTED", "PASS",
    }


def is_basic(requirement: dict) -> bool:
    return requirement.get("is_basic") is True


def ids(items: list[dict]) -> set[str]:
    return {item.get("id") for item in items if isinstance(item, dict) and item.get("id")}


def trace_missing(requirement: dict) -> list[str]:
    trace = requirement.get("trace", {})
    aliases = {
        "function": ("function", "function_id"),
        "hardware": ("hardware", "module", "module_id", "hardware_ids"),
        "software": ("software", "software_id", "software_ids"),
        "evidence": ("evidence", "evidence_id", "evidence_ids"),
        "budget": ("budget", "budget_id", "budget_ids"),
        "risk": ("risk", "risk_id", "risk_ids"),
        "acceptance_task": ("acceptance_task", "acceptance_task_id"),
    }
    return [
        field for field in TRACE_FIELDS
        if not any(
            has_value(trace.get(key)) or has_value(requirement.get(key))
            for key in aliases[field]
        )
    ]


def check_quantity(
    item: dict, field: str, dimension: str, label: str, errors: list[str]
) -> float | None:
    try:
        value, _ = quantity(item.get(field), dimension)
        return value
    except ValueError as exc:
        errors.append(f"invalid quantity {label}.{field}: {exc}")
        return None


def nested_quantity(
    item: dict, path: tuple[str, ...], dimension: str, label: str,
    errors: list[str],
) -> float | None:
    value: object = item
    for part in path:
        if not isinstance(value, dict):
            value = None
            break
        value = value.get(part)
    try:
        result, _ = quantity(value, dimension)
        return result
    except ValueError as exc:
        errors.append(f"invalid quantity {label}.{'.'.join(path)}: {exc}")
        return None


def conditional_link(
    item: dict, label: str, risk_ids: set[str], errors: list[str]
) -> None:
    if str(item.get("status", "")).upper() != "CONDITIONAL":
        return
    risk_id = item.get("risk_id")
    task_id = item.get("verification_task_id") or item.get("freeze_critical_task_id")
    phase = str(item.get("verification_phase", "")).upper()
    if not risk_id or not task_id or phase not in {"PRE-FREEZE", "IMPLEMENTATION-EARLY"}:
        errors.append(
            f"conditional {label} lacks risk, verification task, or valid phase"
        )
    if phase == "PRE-FREEZE" and not item.get("freeze_critical_task_id"):
        errors.append(f"pre-freeze verification lacks freeze_critical_task_id: {label}")
    if risk_id:
        risk_ids.add(risk_id)


def bound_audit(
    state: dict, key: str, active_id: str, revision: int, errors: list[str]
) -> dict:
    item = state.get(key, {})
    if str(item.get("status", "")).upper() not in AUDIT_READY:
        errors.append(f"{key} is not PASS/CONDITIONAL/NOT-APPLICABLE")
    if item.get("architecture_id") != active_id:
        errors.append(f"{key} is bound to another architecture")
    if item.get("candidate_tree_revision") != revision:
        errors.append(f"{key} is stale for candidate revision {revision}")
    if str(item.get("status", "")).upper() == "NOT-APPLICABLE" and not has_value(
        item.get("not_applicable_reason")
    ):
        errors.append(f"{key} uses NOT-APPLICABLE without a reason")
    return item


def domain_ready(
    value: object, active_id: str, revision: int, name: str, errors: list[str]
) -> None:
    if not isinstance(value, dict):
        errors.append(f"mandatory system domain is not structured: {name}")
        return
    status = str(value.get("status", "")).upper()
    if status not in AUDIT_READY:
        errors.append(f"mandatory system domain not ready: {name}")
    if value.get("architecture_id") != active_id:
        errors.append(f"system domain bound to another architecture: {name}")
    if value.get("candidate_tree_revision") != revision:
        errors.append(f"system domain stale for candidate revision: {name}")
    if status == "NOT-APPLICABLE":
        if not has_value(value.get("not_applicable_reason")):
            errors.append(f"system domain N/A lacks reason: {name}")
    elif not has_value(value.get("checks")):
        errors.append(f"system domain has no checks: {name}")


def validate_references(state: dict, errors: list[str]) -> None:
    evidence_ids = ids(state.get("evidence", []))
    requirement_ids = ids(state.get("problem", {}).get("requirements", []))
    task_ids = ids(state.get("tasks", []))
    risk_ids = ids(state.get("risks", []))
    budget_ids = ids(state.get("budgets", []))
    for evidence in state.get("evidence", []):
        kind = evidence.get("type")
        if kind not in EVIDENCE_TYPES:
            errors.append(f"invalid evidence type: {evidence.get('id', '?')}={kind}")
    for collection_name, collection in (
        ("signal node", state.get("signal_chain_audit", {}).get("nodes", [])),
        ("power rail", state.get("power_tree", {}).get("rails", [])),
        ("software platform", state.get("software_resource_audit", {}).get("platforms", [])),
    ):
        for item in collection:
            for evidence_id in item.get("evidence_ids", []):
                if evidence_id not in evidence_ids:
                    errors.append(
                        f"{collection_name} {item.get('id', '?')} references missing evidence {evidence_id}"
                    )
    for requirement in state.get("problem", {}).get("requirements", []):
        trace = requirement.get("trace", {})
        for key, valid_ids in (
            ("evidence_ids", evidence_ids),
            ("budget_ids", budget_ids),
            ("risk_ids", risk_ids),
        ):
            for identifier in trace.get(key, []):
                if identifier not in valid_ids:
                    errors.append(
                        f"requirement {requirement.get('id', '?')} references missing {key}: {identifier}"
                    )
        acceptance = trace.get("acceptance_task_id")
        if acceptance and acceptance not in task_ids:
            errors.append(
                f"requirement {requirement.get('id', '?')} references missing task {acceptance}"
            )
    for item in state.get("function_audit", {}).get("items", []):
        if item.get("requirement_id") not in requirement_ids:
            errors.append(
                f"function audit references missing requirement: {item.get('requirement_id')}"
            )


def short_answer_questions(state: dict) -> list[dict]:
    questions: list[dict] = []
    if state.get("problem", {}).get("confirmed") is not True:
        questions.append({
            "id": "PROBLEM-CONFIRM",
            "question": "请确认题面要求、数字、图表和测试条件的抽取是否正确。",
            "decision_impact": "未确认前不能生成最终冻结结论。",
            "answer_format": "确认 / 指出需要修正的条目",
        })
    for risk in scoped_risks(state):
        if (
            str(risk.get("level", "")).upper() == "R3"
            and not is_closed(risk)
            and risk.get("resolvable_by_short_answer") is True
            and str(risk.get("resolution_status", "UNASKED")).upper()
            in {"UNASKED", "ASKED"}
        ):
            questions.append({
                "id": risk.get("id", "?"),
                "question": risk.get("resolution_question")
                or "请补充可消除此风险的资源信息。",
                "decision_impact": risk.get("decision_impact")
                or risk.get("impact")
                or "决定该 R3 是否可关闭或降级。",
                "answer_format": risk.get("answer_format") or "型号 / 不知道",
            })
    return questions


def risk_collaboration_questions(state: dict) -> list[dict]:
    questions: list[dict] = []
    for risk in scoped_risks(state):
        if (
            str(risk.get("level", "")).upper() == "R3"
            and not is_closed(risk)
            and str(risk.get("collaboration_status", "UNASKED")).upper()
            not in COLLABORATION_READY
        ):
            questions.append({
                "id": risk.get("id", "?"),
                "type": "R3_COLLABORATION_CONFIRM",
                "risk": risk.get("description") or risk.get("text")
                or risk.get("impact") or "该风险可能影响基本功能或主路线。",
                "impact": risk.get("impact") or "可能影响基本功能或主路线。",
                "current_control": risk.get("mitigation")
                or risk.get("verification_method")
                or "尚未形成控制方法",
                "fallback": risk.get("fallback") or "尚未形成回退路线",
                "question": (
                    risk.get("collaboration_question")
                    or "你们是否已有解决方法？若没有，是否接受当前控制方法与回退路线？"
                ),
                "answer_format": (
                    "接受当前控制 / 已有方案：… / 不接受并说明原因"
                ),
            })
    return questions


def preflight(state: dict) -> dict:
    """Separate easy user confirmations from engineering blockers."""
    errors, warnings = audit(state, "freeze")
    confirmation_terms = (
        "confirmation board", "freeze_decision", "user confirmation",
        "formal work", "problem extraction", "render the current",
        "solution diagram", "diagram-complete", "deliverable",
        "risk-control collaboration",
    )
    process_items = [
        error for error in errors
        if any(term in error.lower() for term in confirmation_terms)
    ]
    technical = [error for error in errors if error not in process_items]
    questions = short_answer_questions(state)
    collaboration = risk_collaboration_questions(state)
    return {
        "ready_for_final_board": not technical and not questions and not collaboration,
        "short_answer_questions": questions,
        "risk_collaboration_questions": collaboration,
        "technical_blockers": technical,
        "process_requirements": process_items,
        "warnings": warnings,
    }


def audit(state: dict, gate: str) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if state.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"state schema must be migrated to {SCHEMA_VERSION}")

    user_phase = state.get("user_phase")
    formal = bool(state.get("formal_work_authorized"))
    if user_phase not in USER_PHASES:
        errors.append(f"invalid user_phase: {user_phase}")
    if formal != (user_phase in {"implementation", "acceptance"}):
        errors.append("formal-work authorization conflicts with user_phase")

    validate_references(state, errors)
    for task in state.get("tasks", []):
        status = str(task.get("status", "")).upper()
        if status not in TASK_STATES:
            errors.append(f"invalid task status: {task.get('id', '?')}={status}")
        kind = str(task.get("kind", task.get("type", ""))).lower()
        if (
            user_phase in {"design", "conditional-freeze"}
            and kind in MEASUREMENT_KINDS
            and (status in ACTIVE_TASK_STATES or task.get("execute_now") is True)
        ):
            missing = missing_fields(
                task,
                {
                    "freeze_critical", "evidence_exhausted",
                    "architecture_decisive", "outcome_routes",
                },
            )
            if missing:
                errors.append(
                    f"pre-freeze measurement lacks justification: {task.get('id', '?')} "
                    f"missing {','.join(missing)}"
                )

    problem = state.get("problem", {})
    requirements = problem.get("requirements", [])
    basic = [item for item in requirements if is_basic(item)]
    basic_ids = ids(basic)
    if gate in {"freeze", "formal-work", "solution", "final"}:
        if problem.get("confirmed") is not True:
            errors.append("problem extraction has not been confirmed by the user")
        if not requirements:
            errors.append("problem has no structured requirements")
        if not basic:
            errors.append("problem has no explicitly marked basic requirement")
        if problem.get("confirmed") is True and any(
            item.get("confirmed_by_user") is not True for item in requirements
        ):
            errors.append(
                "problem confirmation conflicts with unconfirmed requirement items"
            )
    for requirement in basic:
        missing = trace_missing(requirement)
        if missing:
            errors.append(
                f"incomplete basic requirement trace: {requirement.get('id', '?')} "
                f"missing {','.join(missing)}"
            )

    active = active_architecture(state)
    active_id = state.get("active_architecture_id")
    architecture_frozen = str(active.get("status", "")).upper() in FROZEN_STATES
    freeze_gate = architecture_frozen or gate in {
        "freeze", "formal-work", "solution", "final",
    }
    if formal and not architecture_frozen:
        errors.append("formal work requires a frozen active architecture")

    scoped = scoped_risks(state)
    risk_by_id = {item.get("id"): item for item in scoped if item.get("id")}
    if freeze_gate:
        for question in short_answer_questions(state):
            if question["id"] != "PROBLEM-CONFIRM":
                errors.append(
                    f"R3 can still be resolved by a short user answer: {question['id']}"
                )
        for risk in scoped:
            level = str(risk.get("level", "")).upper()
            if level == "R4" and not is_closed(risk):
                errors.append(f"open R4 risk: {risk.get('id', '?')}")
            if level == "R3" and not is_closed(risk):
                missing = missing_fields(
                    risk, {"owner", "deadline", "verification_method", "fallback"}
                )
                if missing:
                    errors.append(
                        f"R3 lacks controls: {risk.get('id', '?')} missing {','.join(missing)}"
                    )
                collaboration = str(
                    risk.get("collaboration_status", "UNASKED")
                ).upper()
                if collaboration not in COLLABORATION_READY:
                    errors.append(
                        f"R3 lacks user risk-control collaboration: "
                        f"{risk.get('id', '?')}"
                    )

    for budget in state.get("budgets", []):
        if budget.get("evidence_type") in PROXY_TYPES and str(
            budget.get("status", "")
        ).upper() == "PASS":
            errors.append(f"proxy/typical budget cannot PASS: {budget.get('id', '?')}")

    if freeze_gate:
        if not active:
            errors.append("freeze requires an active architecture")
            return sorted(set(errors)), sorted(set(warnings))
        revision = state.get("candidate_tree_revision")
        if state.get("architecture_revision_required"):
            errors.append("architecture revision is required before freeze")
        if len(state.get("architectures", [])) < 2 and not active.get(
            "single_route_justification"
        ):
            errors.append("freeze requires alternatives or a single-route justification")

        diagrams = state.get("diagrams", {})
        if not isinstance(diagrams, dict):
            errors.append("mandatory solution diagrams are not structured")
        else:
            for diagram_id in sorted(MANDATORY_DIAGRAMS):
                diagram = diagrams.get(diagram_id)
                if not isinstance(diagram, dict):
                    errors.append(f"mandatory solution diagram missing: {diagram_id}")
                    continue
                nodes = diagram.get("nodes", [])
                edges = diagram.get("edges", [])
                node_ids = {
                    node.get("id") for node in nodes
                    if isinstance(node, dict) and node.get("id")
                }
                if len(nodes) < 2 or len(node_ids) != len(nodes):
                    errors.append(f"solution diagram has invalid nodes: {diagram_id}")
                if not edges:
                    errors.append(f"solution diagram has no edges: {diagram_id}")
                for edge in edges:
                    if edge.get("from") not in node_ids or edge.get("to") not in node_ids:
                        errors.append(
                            f"solution diagram edge references unknown node: {diagram_id}"
                        )
                if diagram.get("diagram_type") not in DIAGRAM_TYPES:
                    errors.append(
                        f"solution diagram lacks valid diagram_type: {diagram_id}"
                    )
                if diagram.get("direction") not in {"LR", "TB"}:
                    errors.append(
                        f"solution diagram lacks valid direction: {diagram_id}"
                    )
                if diagram.get("layout") not in DIAGRAM_LAYOUTS:
                    errors.append(
                        f"solution diagram lacks valid layout: {diagram_id}"
                    )
                topology_kind = diagram.get("topology_kind")
                if topology_kind not in DIAGRAM_TOPOLOGIES:
                    errors.append(
                        f"solution diagram lacks valid topology_kind: {diagram_id}"
                    )
                if not isinstance(diagram.get("branching_required"), bool):
                    errors.append(
                        f"solution diagram branching_required is not boolean: "
                        f"{diagram_id}"
                    )
                incoming = {identifier: 0 for identifier in node_ids}
                outgoing = {identifier: 0 for identifier in node_ids}
                for node in nodes:
                    if not has_value(node.get("node_style")):
                        errors.append(
                            f"solution diagram node lacks node_style: {diagram_id}"
                        )
                for edge in edges:
                    if not has_value(edge.get("edge_style")):
                        errors.append(
                            f"solution diagram edge lacks edge_style: {diagram_id}"
                        )
                    if not has_value(edge.get("label")):
                        errors.append(
                            f"solution diagram edge lacks engineering label: "
                            f"{diagram_id}"
                        )
                    source, target = edge.get("from"), edge.get("to")
                    if source in outgoing and target in incoming and source != target:
                        outgoing[source] += 1
                        incoming[target] += 1
                has_branch = any(value > 1 for value in incoming.values()) or any(
                    value > 1 for value in outgoing.values()
                )
                if diagram.get("branching_required") is True and not has_branch:
                    errors.append(
                        f"solution diagram declares a branch but is flattened: "
                        f"{diagram_id}"
                    )
                if has_branch:
                    if topology_kind not in {"branched", "tree", "wiring"}:
                        errors.append(
                            f"branched solution diagram has wrong topology_kind: "
                            f"{diagram_id}"
                        )
                    if not has_value(diagram.get("branch_reason")):
                        errors.append(
                            f"branched solution diagram lacks branch_reason: "
                            f"{diagram_id}"
                        )

        board = state.get("confirmation_board", {})
        if missing := sorted(
            field for field in BOARD_FIELDS
            if field not in board or board.get(field) is None
        ):
            errors.append("incomplete confirmation board: missing " + ",".join(missing))
        if board.get("architecture_id") != active_id:
            errors.append("confirmation board does not match active architecture")
        if board.get("candidate_tree_revision") != revision:
            errors.append("confirmation board is stale")
        if not board.get("displayed") or not board.get("user_confirmed"):
            errors.append("final confirmation board lacks display/user confirmation")
        if str(board.get("status", "")).upper() != "CONFIRMED":
            errors.append("final confirmation board is not CONFIRMED")
        if board.get("audit_fingerprint") != audit_fingerprint(state):
            errors.append("confirmation board fingerprint no longer matches the audits")
        solution_record = state.get("deliverables", {}).get("signal-solution", {})
        if (
            not solution_record.get("generated")
            or solution_record.get("stale")
            or set(solution_record.get("diagram_ids", [])) != MANDATORY_DIAGRAMS
            or solution_record.get("content_fingerprint")
            != deliverable_fingerprint(state, "signal-solution")
        ):
            errors.append(
                "render the current diagram-complete signal-solution pair before freeze"
            )

        role_reviews = {
            item.get("component_id"): item
            for item in state.get("component_role_reviews", [])
            if item.get("component_id")
        }
        for component_id in active.get("critical_component_ids", []):
            review = role_reviews.get(component_id)
            if not review:
                errors.append(f"critical component lacks role review: {component_id}")
            else:
                if missing := missing_fields(review, ROLE_REVIEW_FIELDS):
                    errors.append(
                        f"incomplete critical component role review: {component_id} "
                        f"missing {','.join(missing)}"
                    )
                if str(review.get("match_assessment", "")).upper() not in ROLE_PASS:
                    errors.append(f"critical component role mismatch: {component_id}")

        conditional_risk_ids: set[str] = set()
        signal = bound_audit(state, "signal_chain_audit", active_id, revision, errors)
        if str(signal.get("status", "")).upper() != "NOT-APPLICABLE":
            nodes = signal.get("nodes", [])
            expected = set(active.get("signal_node_ids", []))
            actual = ids(nodes)
            if expected != actual:
                errors.append(
                    "signal node coverage mismatch: missing="
                    + ",".join(sorted(expected - actual))
                    + " extra=" + ",".join(sorted(actual - expected))
                )
            for node in nodes:
                label = f"signal node {node.get('id', '?')}"
                if missing := missing_fields(node, SIGNAL_NODE_FIELDS):
                    errors.append(f"incomplete {label}: missing {','.join(missing)}")
                input_level = node.get("input_level", {})
                nested_quantity(
                    node, ("input_level", "voltage_rms"), "voltage", label, errors
                )
                nested_quantity(
                    node, ("input_level", "impedance"), "impedance", label, errors
                )
                nested_quantity(
                    node, ("input_level", "frequency"), "frequency", label, errors
                )
                if node.get("weak_signal") is True:
                    nested_quantity(
                        node, ("input_level", "power_dbm"), "power_dbm", label,
                        errors,
                    )
                direct = nested_quantity(
                    node, ("direct_output", "voltage_rms"), "voltage", label,
                    errors,
                )
                target = nested_quantity(
                    node, ("downstream_target", "voltage_rms"), "voltage", label,
                    errors,
                )
                nested_quantity(
                    node, ("downstream_target", "impedance"), "impedance", label,
                    errors,
                )
                nested_quantity(
                    node, ("downstream_target", "bandwidth"), "frequency", label,
                    errors,
                )
                gap = nested_quantity(
                    node, ("gain_gap", "value"), "ratio_db", label, errors
                )
                if isinstance(node.get("direct_output"), dict) and str(
                    node["direct_output"].get("origin", "")
                ).lower() in {"allocated", "requirement", "downstream-target"}:
                    errors.append(
                        f"{label} confuses chip direct output with downstream target"
                    )
                if direct and target and gap is not None:
                    expected_gap = max(0.0, 20 * math.log10(target / direct))
                    if abs(gap - expected_gap) > 0.5:
                        errors.append(
                            f"{label} gain gap is inconsistent: recorded {gap:.2f} dB, "
                            f"expected {expected_gap:.2f} dB"
                        )
                    assigned = node.get("gain_gap", {}).get("assigned_stage_id")
                    if expected_gap > 0.5 and (
                        not assigned or str(assigned).upper() == "UNASSIGNED"
                    ):
                        severity = (
                            "R4 basic-function blocker"
                            if node.get("basic_function_critical") is True
                            or set(node.get("requirement_ids", [])) & basic_ids
                            else "unassigned gain"
                        )
                        errors.append(
                            f"{label} has {expected_gap:.2f} dB unassigned gain gap: "
                            f"{severity}"
                        )
                if not isinstance(input_level, dict):
                    errors.append(f"{label} input_level must be structured")
                margin = check_quantity(node, "drive_margin", "ratio_db", label, errors)
                if margin is not None and margin < 0:
                    errors.append(f"{label} cannot drive downstream stage: {margin} dB")
                status = str(node.get("status", "")).upper()
                if status not in {"PASS", "CONDITIONAL"}:
                    errors.append(f"{label} not freezeable: {status}")
                if node.get("evidence_type") in PROXY_TYPES and status == "PASS":
                    errors.append(f"{label} uses typical/proxy evidence but claims PASS")
                conditional_link(node, label, conditional_risk_ids, errors)
            calculations = signal.get("critical_calculations", [])
            if any(node.get("weak_signal") is True for node in nodes):
                weak_calculations = [
                    item for item in calculations
                    if str(item.get("kind", "")).lower() == "weak-signal-chain"
                ]
                if not weak_calculations:
                    errors.append(
                        "weak-signal chain lacks a traceable critical calculation"
                    )
            for calculation in calculations:
                label = f"critical calculation {calculation.get('id', '?')}"
                if missing := missing_fields(calculation, CALCULATION_FIELDS):
                    errors.append(f"incomplete {label}: missing {','.join(missing)}")
                if not isinstance(calculation.get("steps"), list) or not all(
                    isinstance(step, dict)
                    and all(has_value(step.get(key)) for key in (
                        "label", "expression", "result", "evidence_type",
                    ))
                    for step in calculation.get("steps", [])
                ):
                    errors.append(f"{label} lacks traceable calculation steps")

        power = bound_audit(state, "power_tree", active_id, revision, errors)
        if str(power.get("status", "")).upper() != "NOT-APPLICABLE":
            conditional_link(power, "power tree", conditional_risk_ids, errors)
            source = power.get("source_budget", {})
            if missing := missing_fields(source, SOURCE_BUDGET_FIELDS):
                errors.append("incomplete power source budget: " + ",".join(missing))
            source_limit = check_quantity(
                source, "current_limit", "current", "power source", errors
            )
            source_peak = check_quantity(
                source, "estimated_peak_current", "current", "power source", errors
            )
            source_margin = check_quantity(
                source, "power_margin", "percent", "power source", errors
            )
            if source_limit is not None and source_peak is not None and source_peak > source_limit:
                errors.append("power source estimated peak current exceeds current limit")
            if source_margin is not None and source_margin < 0:
                errors.append("power source margin is negative")
            source_status = str(source.get("status", "")).upper()
            if source_status not in {"PASS", "CONDITIONAL"}:
                errors.append(f"power source budget not freezeable: {source_status}")
            if source.get("evidence_type") in PROXY_TYPES and source_status == "PASS":
                errors.append("power source uses typical/proxy evidence but claims PASS")
            conditional_link(
                source, "power source budget", conditional_risk_ids, errors
            )
            rails = power.get("rails", [])
            expected = set(active.get("power_rail_ids", []))
            actual = ids(rails)
            if expected != actual:
                errors.append(
                    "power rail coverage mismatch: missing="
                    + ",".join(sorted(expected - actual))
                    + " extra=" + ",".join(sorted(actual - expected))
                )
            for rail in rails:
                label = f"power rail {rail.get('id', '?')}"
                if missing := missing_fields(rail, RAIL_FIELDS):
                    errors.append(f"incomplete {label}: missing {','.join(missing)}")
                peak = check_quantity(rail, "peak_current", "current", label, errors)
                limit = check_quantity(rail, "current_limit", "current", label, errors)
                voltage_margin = check_quantity(
                    rail, "voltage_margin", "percent", label, errors
                )
                if peak is not None and limit is not None and peak > limit:
                    errors.append(f"{label} peak current exceeds current limit")
                if voltage_margin is not None and voltage_margin < 0:
                    errors.append(f"{label} voltage margin is negative")
                rail_status = str(rail.get("status", "")).upper()
                if rail_status not in {"PASS", "CONDITIONAL"}:
                    errors.append(f"{label} not freezeable: {rail_status}")
                conditional_link(rail, label, conditional_risk_ids, errors)
                if str(rail.get("topology", "")).lower() in {
                    "boost", "inverting", "buck-boost", "charge-pump",
                }:
                    check_quantity(rail, "input_current", "current", label, errors)
                    if not has_value(rail.get("noise_impact")):
                        errors.append(
                            f"{label} converted rail lacks input-current/noise back-check"
                        )
            conditions = power.get("operating_conditions", [])
            actual_conditions = ids(conditions)
            if actual_conditions != OPERATING_CONDITION_IDS:
                errors.append(
                    "power operating-condition coverage mismatch: missing="
                    + ",".join(sorted(OPERATING_CONDITION_IDS - actual_conditions))
                    + " extra="
                    + ",".join(sorted(actual_conditions - OPERATING_CONDITION_IDS))
                )
            for condition in conditions:
                label = f"power condition {condition.get('id', '?')}"
                if missing := missing_fields(condition, OPERATING_CONDITION_FIELDS):
                    errors.append(f"incomplete {label}: missing {','.join(missing)}")
                current = check_quantity(
                    condition, "input_current", "current", label, errors
                )
                if (
                    current is not None and source_limit is not None
                    and current > source_limit
                ):
                    errors.append(f"{label} exceeds source current limit")

        interaction = bound_audit(
            state, "interaction_state_machine", active_id, revision, errors
        )
        if str(interaction.get("status", "")).upper() != "NOT-APPLICABLE":
            conditional_link(
                interaction, "interaction state machine", conditional_risk_ids, errors
            )
            states = interaction.get("states", [])
            if not states:
                errors.append("interaction_state_machine has no states")
            state_ids = ids(states)
            for item in states:
                if missing := missing_fields(item, INTERACTION_STATE_FIELDS):
                    errors.append(
                        f"incomplete interaction state {item.get('id', '?')}: "
                        + ",".join(missing)
                    )
            for required_id in interaction.get("required_state_ids", []):
                if required_id not in state_ids:
                    errors.append(f"required interaction state missing: {required_id}")

        functions = bound_audit(state, "function_audit", active_id, revision, errors)
        if str(functions.get("status", "")).upper() != "NOT-APPLICABLE":
            conditional_link(functions, "function audit", conditional_risk_ids, errors)
            by_requirement = {
                item.get("requirement_id"): item
                for item in functions.get("items", [])
                if item.get("requirement_id")
            }
            for item in functions.get("items", []):
                if missing := missing_fields(item, FUNCTION_AUDIT_FIELDS):
                    errors.append(
                        f"incomplete function audit {item.get('requirement_id', '?')}: "
                        + ",".join(missing)
                    )
                conditional_link(
                    item,
                    f"function {item.get('requirement_id', '?')}",
                    conditional_risk_ids,
                    errors,
                )
                if str(item.get("status", "")).upper() not in {"PASS", "CONDITIONAL"}:
                    errors.append(
                        f"function {item.get('requirement_id', '?')} not freezeable"
                    )
            for requirement_id in basic_ids:
                if requirement_id not in by_requirement:
                    errors.append(
                        f"basic requirement absent from function audit: {requirement_id}"
                    )

        software = bound_audit(
            state, "software_resource_audit", active_id, revision, errors
        )
        if str(software.get("status", "")).upper() != "NOT-APPLICABLE":
            conditional_link(
                software, "software resource audit", conditional_risk_ids, errors
            )
            platforms = software.get("platforms", [])
            expected = set(active.get("software_platform_ids", []))
            actual = ids(platforms)
            if expected != actual:
                errors.append(
                    "software platform coverage mismatch: missing="
                    + ",".join(sorted(expected - actual))
                    + " extra=" + ",".join(sorted(actual - expected))
                )
            for platform in platforms:
                label = f"software platform {platform.get('id', '?')}"
                if missing := missing_fields(platform, PLATFORM_FIELDS):
                    errors.append(f"incomplete {label}: missing {','.join(missing)}")
                compute_margin = check_quantity(
                    platform, "compute_margin", "percent", label, errors
                )
                if compute_margin is not None and compute_margin < 0:
                    errors.append(f"{label} compute margin is negative")
                platform_status = str(platform.get("status", "")).upper()
                if platform_status not in {"PASS", "CONDITIONAL"}:
                    errors.append(f"{label} not freezeable: {platform_status}")
                for resource in ("adc", "timers", "dma", "memory", "interfaces"):
                    details = platform.get(resource)
                    if not isinstance(details, dict) or not has_value(details.get("checks")):
                        errors.append(f"{label} lacks structured {resource} checks")
                conditional_link(platform, label, conditional_risk_ids, errors)

        domains = state.get("system_domains", {})
        for name in sorted(REQUIRED_DOMAINS):
            if name == "power_tree":
                value = state.get("power_tree")
            elif name == "verification_matrix":
                value = domains.get(name)
            else:
                value = domains.get(name)
            domain_ready(value, active_id, revision, name, errors)
        if not state.get("verification_matrix"):
            errors.append("verification_matrix is empty")

        decision = state.get("freeze_decision", {})
        outcome = str(decision.get("outcome", "")).upper()
        accepted = set(decision.get("accepted_risk_ids", []))
        if outcome not in {"PASS", "RISK-ACCEPTED"}:
            errors.append("freeze_decision must be PASS or RISK-ACCEPTED")
        if decision.get("user_confirmed") is not True:
            errors.append("freeze_decision lacks explicit user confirmation")
        if outcome == "PASS" and conditional_risk_ids:
            errors.append("conditional audits require RISK-ACCEPTED freeze")
        if outcome == "RISK-ACCEPTED":
            missing_acceptance = conditional_risk_ids - accepted
            if missing_acceptance:
                errors.append(
                    "conditional risks not accepted: "
                    + ",".join(sorted(missing_acceptance))
                )
            for risk_id in accepted:
                risk = risk_by_id.get(risk_id)
                if not risk or str(risk.get("level", "")).upper() != "R3":
                    errors.append(
                        f"accepted freeze risk must be an active/global controlled R3: {risk_id}"
                    )

    if gate in {"formal-work", "final"} and not formal:
        errors.append("formal work has not been authorized")
    if gate in {"formal-work", "final"}:
        team = state.get("team", {})
        members = team.get("members", []) if isinstance(team, dict) else []
        default_accepted = (
            team.get("default_team_roles_user_accepted") is True
            if isinstance(team, dict) else False
        )
        if len(members) != 3:
            errors.append(
                "three-person assignment is required before action-guide generation"
            )
        elif not default_accepted and any(
            not has_value(item.get("name")) or not has_value(item.get("expertise"))
            for item in members if isinstance(item, dict)
        ):
            errors.append("team members require recognizable name/alias and expertise")

    deliverables = state.get("deliverables", {})
    for name, item in deliverables.items():
        if not isinstance(item, dict) or not item.get("generated"):
            continue
        if {str(value).lower() for value in item.get("formats", [])} != {"md", "html"}:
            errors.append(f"deliverable must contain MD and HTML: {name}")
        if item.get("candidate_tree_revision") != state.get("candidate_tree_revision"):
            errors.append(f"deliverable is from another candidate revision: {name}")
        if item.get("stale"):
            errors.append(f"deliverable is stale: {name}")
        try:
            expected_fingerprint = deliverable_fingerprint(state, name)
        except ValueError:
            errors.append(f"unknown deliverable kind: {name}")
        else:
            if item.get("content_fingerprint") != expected_fingerprint:
                errors.append(f"deliverable content is stale for current state: {name}")
    if deliverables.get("action-guide", {}).get("generated") and not formal:
        errors.append("action guide generated before formal-work authorization")

    if gate == "final":
        records = state.get("acceptance_records", [])
        if not records:
            errors.append("final gate requires acceptance records")
        accepted_requirements: set[str] = set()
        for record in records:
            if missing := missing_fields(record, ACCEPTANCE_FIELDS):
                errors.append(
                    f"incomplete acceptance record {record.get('id', '?')}: "
                    + ",".join(missing)
                )
            if str(record.get("result", "")).upper() == "PASS":
                accepted_requirements.update(record.get("requirement_ids", []))
        for requirement_id in basic_ids - accepted_requirements:
            errors.append(f"basic requirement lacks passing acceptance: {requirement_id}")

    return sorted(set(errors)), sorted(set(warnings))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument(
        "--gate",
        choices=("state", "preflight", "freeze", "formal-work", "solution", "final"),
        default="state",
    )
    args = parser.parse_args()
    state = json.loads(args.path.read_text(encoding="utf-8"))
    if args.gate == "preflight":
        result = {"gate": "preflight", **preflight(state)}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if result["technical_blockers"]:
            raise SystemExit(1)
        return
    errors, warnings = audit(state, args.gate)
    result = {
        "gate": args.gate,
        "pass": not errors,
        "errors": errors,
        "warnings": warnings,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
