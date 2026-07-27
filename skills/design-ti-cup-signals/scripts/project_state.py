#!/usr/bin/env python3
"""Create, migrate, validate, and transact TI CUP V1.10 project state."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from state_model import (
    AUDIT_KEYS,
    AUDIT_READY,
    SCHEMA_VERSION,
    SKILL_VERSION,
    active_architecture,
    audit_fingerprint,
    bump_revision,
    deliverable_fingerprint,
    has_value,
    save_atomic,
    unique_ids,
)


REQUIRED_TOP_LEVEL = {
    "schema_version", "skill_version", "state_revision", "project",
    "contest_clock", "problem", "team", "resources", "evidence",
    "architectures", "active_architecture_id", "user_phase",
    "review_coverage", "architecture_revision_required",
    "candidate_tree_revision", "component_role_reviews", "system_domains",
    "diagrams",
    "confirmation_board", "signal_chain_audit", "power_tree",
    "interaction_state_machine", "function_audit", "software_resource_audit",
    "freeze_decision", "revision_events", "verification_matrix",
    "formal_work_authorized", "interfaces", "budgets", "software", "tasks",
    "risks", "decisions", "acceptance_records", "deliverables",
}
USER_PHASES = {
    "problem-review", "design", "conditional-freeze",
    "implementation", "acceptance",
}


def audit_shell() -> dict:
    return {
        "status": "MISSING",
        "architecture_id": None,
        "candidate_tree_revision": 0,
    }


def initial_state(year: str, problem: str) -> dict:
    state = {
        "schema_version": SCHEMA_VERSION,
        "skill_version": SKILL_VERSION,
        "state_revision": 0,
        "project": {"year": year, "problem": problem},
        "contest_clock": {},
        "problem": {
            "requirements": [], "ambiguities": [], "confirmed": False,
            "key_parameters": [], "key_difficulties": [],
            "analysis": "", "review_completed": False,
        },
        "team": {
            "members": [],
            "default_team_roles_user_accepted": False,
        },
        "resources": {"components": [], "instruments": [], "capabilities": []},
        "evidence": [],
        "architectures": [],
        "active_architecture_id": None,
        "user_phase": "problem-review",
        "review_coverage": {},
        "architecture_revision_required": False,
        "candidate_tree_revision": 0,
        "component_role_reviews": [],
        "system_domains": {},
        "diagrams": {},
        "confirmation_board": {
            "status": "MISSING",
            "displayed": False,
            "user_confirmed": False,
            "architecture_id": None,
            "candidate_tree_revision": 0,
            "audit_fingerprint": None,
        },
        "signal_chain_audit": {
            **audit_shell(), "nodes": [], "critical_calculations": [],
        },
        "power_tree": {
            **audit_shell(), "source_budget": {}, "rails": [],
            "operating_conditions": [],
        },
        "interaction_state_machine": {**audit_shell(), "states": []},
        "function_audit": {**audit_shell(), "items": []},
        "software_resource_audit": {**audit_shell(), "platforms": []},
        "freeze_decision": {
            "outcome": "NOT-EVALUATED",
            "user_confirmed": False,
            "accepted_risk_ids": [],
        },
        "revision_events": [],
        "verification_matrix": [],
        "formal_work_authorized": False,
        "interfaces": [],
        "budgets": [],
        "software": {},
        "tasks": [],
        "risks": [],
        "decisions": [],
        "acceptance_records": [],
        "deliverables": {},
    }
    return state


def validate(state: dict) -> list[str]:
    errors: list[str] = []
    missing = sorted(REQUIRED_TOP_LEVEL - set(state))
    if missing:
        errors.append("missing top-level fields: " + ", ".join(missing))
    if state.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"unsupported schema_version; expected {SCHEMA_VERSION}")
    if state.get("skill_version") != SKILL_VERSION:
        errors.append(f"unsupported skill_version; expected {SKILL_VERSION}")
    if not isinstance(state.get("state_revision"), int) or state.get("state_revision", -1) < 0:
        errors.append("state_revision must be a non-negative integer")
    if state.get("user_phase") not in USER_PHASES:
        errors.append("unsupported user_phase")
    if not isinstance(state.get("problem"), dict):
        errors.append("problem must be an object")
    team = state.get("team")
    if not isinstance(team, dict):
        errors.append("team must be an object")
    elif not isinstance(team.get("members"), list):
        errors.append("team.members must be an array")
    else:
        errors.extend(unique_ids(team["members"], "team.members"))
    list_fields = (
        "evidence", "architectures", "component_role_reviews", "revision_events",
        "interfaces", "budgets", "tasks", "risks", "decisions",
        "acceptance_records", "verification_matrix",
    )
    for key in list_fields:
        if key in state and not isinstance(state[key], list):
            errors.append(f"{key} must be an array")
        else:
            errors.extend(unique_ids(state.get(key), key))
    object_fields = (
        "confirmation_board", "signal_chain_audit", "power_tree",
        "interaction_state_machine", "function_audit",
        "software_resource_audit", "freeze_decision", "deliverables",
        "diagrams",
    )
    for key in object_fields:
        if key in state and not isinstance(state[key], dict):
            errors.append(f"{key} must be an object")
    architecture_ids = {
        item.get("id") for item in state.get("architectures", [])
        if isinstance(item, dict) and has_value(item.get("id"))
    }
    active_id = state.get("active_architecture_id")
    if active_id is not None and active_id not in architecture_ids:
        errors.append("active_architecture_id does not reference an architecture")
    return sorted(set(errors))


def _stale_for_migration(state: dict, previous_version: str) -> dict:
    state["schema_version"] = SCHEMA_VERSION
    state["skill_version"] = SKILL_VERSION
    state["state_revision"] = int(state.get("state_revision", 0)) + 1
    state.setdefault("user_phase", "problem-review")
    state.setdefault("review_coverage", {})
    state.setdefault("candidate_tree_revision", 0)
    state.setdefault("component_role_reviews", [])
    state.setdefault("system_domains", {})
    state.setdefault("diagrams", {})
    state.setdefault("verification_matrix", [])
    state.setdefault("interfaces", [])
    state.setdefault("budgets", [])
    state.setdefault("software", {})
    state.setdefault("tasks", [])
    state.setdefault("risks", [])
    team = state.setdefault("team", {})
    team.setdefault("members", [])
    team.setdefault("default_team_roles_user_accepted", False)
    diagram_defaults = {
        "main_signal_flow": ("signal-chain", "LR"),
        "control_flow": ("state-machine", "LR"),
        "power_tree_flow": ("power-tree", "LR"),
        "assembly_flow": ("assembly", "LR"),
    }
    for diagram_id, (diagram_type, direction) in diagram_defaults.items():
        diagram = state.get("diagrams", {}).get(diagram_id)
        if not isinstance(diagram, dict):
            continue
        diagram.setdefault("diagram_type", diagram_type)
        diagram.setdefault("direction", direction)
        diagram.setdefault("layout", "auto")
        diagram.setdefault("topology_kind", "linear")
        diagram.setdefault("branching_required", False)
        for node in diagram.get("nodes", []):
            if isinstance(node, dict):
                node.setdefault("node_style", "default")
        for edge in diagram.get("edges", []):
            if isinstance(edge, dict):
                edge.setdefault("edge_style", "signal")
    for risk in state["risks"]:
        if (
            isinstance(risk, dict)
            and str(risk.get("level", "")).upper() == "R3"
            and str(risk.get("status", "")).upper()
            not in {"CLOSED", "DONE", "VERIFIED", "ACCEPTED", "PASS"}
        ):
            risk.setdefault("collaboration_status", "UNASKED")
    state.setdefault("decisions", [])
    state.setdefault("acceptance_records", [])
    state.setdefault("deliverables", {})
    state["formal_work_authorized"] = False
    state["architecture_revision_required"] = bool(state.get("active_architecture_id"))
    if state.get("active_architecture_id"):
        problem = state.get("problem", {})
        if not problem.get("review_completed") or not problem.get("confirmed"):
            state["user_phase"] = "problem-review"
        else:
            state["user_phase"] = "conditional-freeze"
    for architecture in state.get("architectures", []):
        if architecture.get("id") == state.get("active_architecture_id"):
            architecture["status"] = "REVISION-REQUIRED"
    for key in AUDIT_KEYS:
        existing = state.get(key) if isinstance(state.get(key), dict) else {}
        existing["status"] = "STALE"
        existing["architecture_id"] = state.get("active_architecture_id")
        existing["candidate_tree_revision"] = state.get("candidate_tree_revision", 0)
        if key == "signal_chain_audit":
            existing.setdefault("nodes", [])
            existing.setdefault("critical_calculations", [])
        elif key == "power_tree":
            existing.setdefault("source_budget", {})
            existing.setdefault("rails", [])
            existing.setdefault("operating_conditions", [])
        elif key == "interaction_state_machine":
            existing.setdefault("states", [])
        elif key == "function_audit":
            existing.setdefault("items", [])
        elif key == "software_resource_audit":
            existing.setdefault("platforms", [])
        state[key] = existing
    state["confirmation_board"] = {
        "status": "STALE",
        "displayed": False,
        "user_confirmed": False,
        "architecture_id": state.get("active_architecture_id"),
        "candidate_tree_revision": state.get("candidate_tree_revision", 0),
        "audit_fingerprint": None,
    }
    state["freeze_decision"] = {
        "outcome": "NOT-EVALUATED",
        "user_confirmed": False,
        "accepted_risk_ids": [],
    }
    for deliverable in state["deliverables"].values():
        if isinstance(deliverable, dict) and deliverable.get("generated"):
            deliverable["stale"] = True
    events = state.setdefault("revision_events", [])
    events.append({
        "id": f"REV-{len(events) + 1:03d}",
        "source": "schema-migration",
        "reason": f"V{previous_version} state requires V{SCHEMA_VERSION} gate re-audit",
        "architecture_id": state.get("active_architecture_id"),
        "affected_domains": list(AUDIT_KEYS),
        "status": "OPEN",
    })
    return state


def migrate(state: dict) -> tuple[dict, bool]:
    version = str(state.get("schema_version", ""))
    if version == SCHEMA_VERSION:
        if state.get("skill_version") == SKILL_VERSION:
            return state, False
        state["skill_version"] = SKILL_VERSION
        state["state_revision"] = int(state.get("state_revision", 0)) + 1
        for deliverable in state.get("deliverables", {}).values():
            if isinstance(deliverable, dict) and deliverable.get("generated"):
                deliverable["stale"] = True
                deliverable["requires_rerender"] = True
        return state, True
    if version not in {
        "1.1.0", "1.2.0", "1.3.0", "1.4.0", "1.5.0", "1.6.0",
        "1.7.0", "1.8.0",
    }:
        raise ValueError(f"unsupported schema_version for migration: {version}")
    if version == "1.1.0":
        legacy_progress = state.pop("review_progress", {})
        state["review_coverage"] = {
            "legacy_completed_steps": legacy_progress.get("completed_steps", []),
            "migration_note": "Legacy linear steps retained as historical coverage.",
        }
        state.setdefault("candidate_tree_revision", 0)
        state.setdefault("component_role_reviews", [])
        state.setdefault("user_phase", "problem-review")
    if version == "1.8.0":
        problem = state.setdefault("problem", {})
        problem.setdefault("key_parameters", [])
        problem.setdefault("key_difficulties", [])
        problem.setdefault("analysis", "")
        problem.setdefault("review_completed", False)
        if not problem.get("confirmed") and state.get("user_phase") == "design":
            state["user_phase"] = "problem-review"
        diagrams = state.get("diagrams", {})
        if "risk_fallback_flow" in diagrams:
            diagrams.pop("risk_fallback_flow", None)
        if "test_connection_flow" in diagrams and "assembly_flow" not in diagrams:
            old = diagrams.pop("test_connection_flow")
            old["title"] = old.get("title", "整体装配框图")
            old["diagram_type"] = "assembly"
            diagrams["assembly_flow"] = old
    return _stale_for_migration(state, version), True


def reenter(state: dict, reason: str, source: str, domains: list[str]) -> dict:
    active_id = state.get("active_architecture_id")
    state["architecture_revision_required"] = True
    state["candidate_tree_revision"] = int(state.get("candidate_tree_revision", 0)) + 1
    state["user_phase"] = "conditional-freeze"
    state["formal_work_authorized"] = False
    affected = list(AUDIT_KEYS) if not domains or "all" in domains else domains
    unknown = sorted(set(affected) - set(AUDIT_KEYS))
    if unknown:
        raise ValueError("unknown audit domains: " + ",".join(unknown))
    for key in affected:
        audit = state.setdefault(key, {})
        audit["status"] = "STALE"
    board = state.setdefault("confirmation_board", {})
    board.update({
        "status": "STALE",
        "displayed": False,
        "user_confirmed": False,
        "audit_fingerprint": None,
    })
    state["freeze_decision"] = {
        "outcome": "NOT-EVALUATED",
        "user_confirmed": False,
        "accepted_risk_ids": [],
    }
    for architecture in state.get("architectures", []):
        if architecture.get("id") == active_id:
            architecture["status"] = "REVISION-REQUIRED"
    for deliverable in state.get("deliverables", {}).values():
        if isinstance(deliverable, dict) and deliverable.get("generated"):
            deliverable["stale"] = True
    events = state.setdefault("revision_events", [])
    events.append({
        "id": f"REV-{len(events) + 1:03d}",
        "source": source,
        "reason": reason,
        "architecture_id": active_id,
        "candidate_tree_revision": state["candidate_tree_revision"],
        "affected_domains": affected,
        "status": "OPEN",
    })
    bump_revision(state)
    return state


def confirm_problem(state: dict, user_confirmed: bool) -> None:
    if not user_confirmed:
        raise ValueError("problem confirmation requires explicit --user-confirmed")
    if not state.get("problem", {}).get("requirements"):
        raise ValueError("cannot confirm a problem with no structured requirements")
    if not state.get("problem", {}).get("review_completed"):
        raise ValueError("cannot confirm problem before review is completed")
    state["problem"]["confirmed"] = True
    for requirement in state["problem"]["requirements"]:
        if isinstance(requirement, dict):
            requirement["confirmed_by_user"] = True
    for record in state.get("deliverables", {}).values():
        if isinstance(record, dict) and record.get("generated"):
            record["stale"] = True
    board = state.setdefault("confirmation_board", {})
    if str(board.get("status", "")).upper() == "CONFIRMED":
        board.update({
            "status": "STALE", "displayed": False, "user_confirmed": False,
            "audit_fingerprint": None,
        })
    if state.get("user_phase") == "problem-review":
        state["user_phase"] = "design"
    bump_revision(state)
    state["problem"]["confirmed_state_revision"] = state["state_revision"]


def complete_review(state: dict, key_parameters: list, key_difficulties: list, analysis: str) -> None:
    problem = state.setdefault("problem", {})
    problem["key_parameters"] = key_parameters
    problem["key_difficulties"] = key_difficulties
    problem["analysis"] = analysis
    problem["review_completed"] = True
    for record in state.get("deliverables", {}).values():
        if isinstance(record, dict) and record.get("generated"):
            record["stale"] = True
    bump_revision(state)


def answer_risk(state: dict, risk_id: str, status: str, answer: str) -> None:
    risk = next(
        (item for item in state.get("risks", []) if item.get("id") == risk_id),
        None,
    )
    if not risk:
        raise ValueError(f"risk not found: {risk_id}")
    if risk.get("resolvable_by_short_answer") is not True:
        raise ValueError(f"risk is not marked short-answer resolvable: {risk_id}")
    risk["resolution_status"] = status
    risk["user_answer"] = answer
    for key in AUDIT_KEYS:
        state.setdefault(key, {})["status"] = "STALE"
    for record in state.get("deliverables", {}).values():
        if isinstance(record, dict) and record.get("generated"):
            record["stale"] = True
    board = state.setdefault("confirmation_board", {})
    board.update({
        "status": "STALE", "displayed": False, "user_confirmed": False,
        "audit_fingerprint": None,
    })
    bump_revision(state)
    risk["answer_state_revision"] = state["state_revision"]


def confirm_risk_control(
    state: dict, risk_id: str, response: str, note: str
) -> None:
    risk = next(
        (item for item in state.get("risks", []) if item.get("id") == risk_id),
        None,
    )
    if not risk:
        raise ValueError(f"risk not found: {risk_id}")
    if str(risk.get("level", "")).upper() != "R3":
        raise ValueError("risk collaboration is required only for R3")
    if str(risk.get("status", "")).upper() in {
        "CLOSED", "DONE", "VERIFIED", "ACCEPTED", "PASS",
    }:
        raise ValueError("closed risk does not require collaboration confirmation")
    response = response.upper()
    if response not in {"ACCEPT-CURRENT", "USER-METHOD", "REJECT"}:
        raise ValueError("unsupported risk-control response")
    if response == "USER-METHOD" and not has_value(note):
        raise ValueError("USER-METHOD requires a user mitigation note")
    risk["collaboration_status"] = {
        "ACCEPT-CURRENT": "ACCEPTED-CURRENT",
        "USER-METHOD": "USER-METHOD",
        "REJECT": "REJECTED",
    }[response]
    risk["user_accepts_current_mitigation"] = response == "ACCEPT-CURRENT"
    risk["user_mitigation_note"] = (
        note if has_value(note)
        else "用户接受当前控制方法与回退路线"
    )
    for record in state.get("deliverables", {}).values():
        if isinstance(record, dict) and record.get("generated"):
            record["stale"] = True
    board = state.setdefault("confirmation_board", {})
    board.update({
        "status": "STALE", "displayed": False, "user_confirmed": False,
        "audit_fingerprint": None,
    })
    bump_revision(state)
    risk["collaboration_state_revision"] = state["state_revision"]


def set_team(
    state: dict, member_specs: list[str], accept_default_roles: bool
) -> None:
    if member_specs and accept_default_roles:
        raise ValueError("provide members or accept default roles, not both")
    if accept_default_roles:
        members = [
            {"id": "A", "name": "队员 A", "expertise": "硬件与射频"},
            {"id": "B", "name": "队员 B", "expertise": "MCU/FPGA 与算法"},
            {"id": "C", "name": "队员 C", "expertise": "测试、文档与整机"},
        ]
    else:
        if len(member_specs) != 3:
            raise ValueError("exactly three --member entries are required")
        members = []
        for spec in member_specs:
            parts = [part.strip() for part in spec.split("|")]
            if len(parts) != 3 or not all(parts):
                raise ValueError(
                    "member format must be ID|name/alias|expertise"
                )
            members.append({
                "id": parts[0], "name": parts[1], "expertise": parts[2],
            })
        if len({item["id"] for item in members}) != 3:
            raise ValueError("team member IDs must be unique")
    state["team"] = {
        "members": members,
        "default_team_roles_user_accepted": bool(accept_default_roles),
    }
    for record in state.get("deliverables", {}).values():
        if isinstance(record, dict) and record.get("generated"):
            record["stale"] = True
    bump_revision(state)


def confirm_board(state: dict, architecture_id: str) -> None:
    if architecture_id != state.get("active_architecture_id"):
        raise ValueError("architecture-id does not match active architecture")
    board = state.get("confirmation_board", {})
    if not board.get("displayed") or str(board.get("status", "")).upper() != "READY":
        raise ValueError("final confirmation board must be displayed with status READY")
    revision = state.get("candidate_tree_revision")
    if board.get("architecture_id") != architecture_id or board.get(
        "candidate_tree_revision"
    ) != revision:
        raise ValueError("confirmation board is stale or bound to another candidate")
    for key in AUDIT_KEYS:
        item = state.get(key, {})
        if str(item.get("status", "")).upper() not in AUDIT_READY:
            raise ValueError(f"{key} is not ready for confirmation")
        if item.get("architecture_id") != architecture_id or item.get(
            "candidate_tree_revision"
        ) != revision:
            raise ValueError(f"{key} is not bound to the active candidate revision")
    unresolved_questions = [
        risk.get("id", "?")
        for risk in state.get("risks", [])
        if (
            (risk.get("global") is True or risk.get("architecture_id") == architecture_id)
            and str(risk.get("level", "")).upper() == "R3"
            and str(risk.get("status", "")).upper()
            not in {"CLOSED", "DONE", "VERIFIED", "ACCEPTED", "PASS"}
            and risk.get("resolvable_by_short_answer") is True
            and str(risk.get("resolution_status", "UNASKED")).upper()
            in {"UNASKED", "ASKED"}
        )
    ]
    if unresolved_questions:
        raise ValueError(
            "ask and record user answers before confirmation for R3: "
            + ",".join(unresolved_questions)
        )
    unresolved_collaboration = [
        risk.get("id", "?")
        for risk in state.get("risks", [])
        if (
            (risk.get("global") is True or risk.get("architecture_id") == architecture_id)
            and str(risk.get("level", "")).upper() == "R3"
            and str(risk.get("status", "")).upper()
            not in {"CLOSED", "DONE", "VERIFIED", "ACCEPTED", "PASS"}
            and str(risk.get("collaboration_status", "UNASKED")).upper()
            not in {"ACCEPTED-CURRENT", "USER-METHOD"}
        )
    ]
    if unresolved_collaboration:
        raise ValueError(
            "collect user risk-control collaboration before confirmation for R3: "
            + ",".join(unresolved_collaboration)
        )
    solution = state.get("deliverables", {}).get("signal-solution", {})
    if (
        not solution.get("generated")
        or solution.get("stale")
        or {str(value).lower() for value in solution.get("formats", [])}
        != {"md", "html"}
        or solution.get("candidate_tree_revision") != revision
        or solution.get("content_fingerprint")
        != deliverable_fingerprint(state, "signal-solution")
    ):
        raise ValueError(
            "render the current signal-solution MD/HTML decision pair before confirmation"
        )
    mandatory_diagrams = {
        "main_signal_flow", "control_flow",
        "power_tree_flow", "assembly_flow",
    }
    if set(solution.get("diagram_ids", [])) != mandatory_diagrams:
        raise ValueError("signal-solution decision pair lacks mandatory diagrams")
    paths = solution.get("paths", [])
    if len(paths) != 2 or any(not Path(value).is_file() for value in paths):
        raise ValueError("rendered signal-solution decision files are missing")
    board.update({
        "status": "CONFIRMED",
        "user_confirmed": True,
        "audit_fingerprint": audit_fingerprint(state),
    })
    bump_revision(state)
    board["confirmed_state_revision"] = state["state_revision"]


def _run_audit(state: dict, gate: str) -> list[str]:
    from audit_project_state import audit
    errors, _ = audit(state, gate)
    return errors


def freeze(
    state: dict, outcome: str, accepted_risk_ids: list[str], user_confirmed: bool
) -> None:
    if not user_confirmed:
        raise ValueError("freeze requires explicit --user-confirmed")
    if outcome not in {"PASS", "RISK-ACCEPTED"}:
        raise ValueError("unsupported freeze outcome")
    board = state.get("confirmation_board", {})
    if not board.get("user_confirmed"):
        raise ValueError("confirmation board must be confirmed first")
    if board.get("audit_fingerprint") != audit_fingerprint(state):
        raise ValueError("architecture/audit content changed after board confirmation")
    previous_revision_required = state.get("architecture_revision_required")
    state["architecture_revision_required"] = False
    state["freeze_decision"] = {
        "outcome": outcome,
        "user_confirmed": True,
        "accepted_risk_ids": accepted_risk_ids,
    }
    active = active_architecture(state)
    errors = _run_audit(state, "freeze")
    if errors:
        state["architecture_revision_required"] = previous_revision_required
        raise ValueError("freeze gate failed: " + "; ".join(errors))
    active["status"] = "FROZEN" if outcome == "PASS" else "RISK-FROZEN"
    state["user_phase"] = "conditional-freeze"
    for event in state.get("revision_events", []):
        if event.get("status") == "OPEN":
            event["status"] = "CLOSED"
            event["closed_by"] = "freeze"
    bump_revision(state)


def authorize(state: dict, user_confirmed: bool) -> None:
    if not user_confirmed:
        raise ValueError("authorization requires explicit --user-confirmed")
    errors = _run_audit(state, "freeze")
    if errors:
        raise ValueError("cannot authorize formal work: " + "; ".join(errors))
    state["formal_work_authorized"] = True
    state["user_phase"] = "implementation"
    bump_revision(state)


def load_valid(path: Path) -> dict:
    state = json.loads(path.read_text(encoding="utf-8"))
    errors = validate(state)
    if errors:
        raise ValueError("invalid state: " + "; ".join(errors))
    return state


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init")
    init.add_argument("--path", type=Path, required=True)
    init.add_argument("--year", required=True)
    init.add_argument("--problem", required=True)
    check = sub.add_parser("validate")
    check.add_argument("--path", type=Path, required=True)
    migration = sub.add_parser("migrate")
    migration.add_argument("--path", type=Path, required=True)
    problem_confirmation = sub.add_parser("confirm-problem")
    problem_confirmation.add_argument("--path", type=Path, required=True)
    problem_confirmation.add_argument("--user-confirmed", action="store_true")
    review = sub.add_parser("complete-review")
    review.add_argument("--path", type=Path, required=True)
    review.add_argument("--key-parameters", default="[]")
    review.add_argument("--key-difficulties", default="[]")
    review.add_argument("--analysis", default="")
    risk_answer = sub.add_parser("answer-risk")
    risk_answer.add_argument("--path", type=Path, required=True)
    risk_answer.add_argument("--risk-id", required=True)
    risk_answer.add_argument(
        "--status", choices=("ANSWERED", "UNKNOWN", "UNAVAILABLE"), required=True
    )
    risk_answer.add_argument("--answer", required=True)
    risk_control = sub.add_parser("confirm-risk-control")
    risk_control.add_argument("--path", type=Path, required=True)
    risk_control.add_argument("--risk-id", required=True)
    risk_control.add_argument(
        "--response",
        choices=("ACCEPT-CURRENT", "USER-METHOD", "REJECT"),
        required=True,
    )
    risk_control.add_argument("--note", default="")
    reentry = sub.add_parser("reenter")
    reentry.add_argument("--path", type=Path, required=True)
    reentry.add_argument("--reason", required=True)
    reentry.add_argument("--source", default="user-technical-objection")
    reentry.add_argument("--domain", action="append", default=[])
    confirmation = sub.add_parser("confirm-board")
    confirmation.add_argument("--path", type=Path, required=True)
    confirmation.add_argument("--architecture-id", required=True)
    freezing = sub.add_parser("freeze")
    freezing.add_argument("--path", type=Path, required=True)
    freezing.add_argument("--outcome", choices=("PASS", "RISK-ACCEPTED"), required=True)
    freezing.add_argument("--accepted-risk-id", action="append", default=[])
    freezing.add_argument("--user-confirmed", action="store_true")
    authorization = sub.add_parser("authorize")
    authorization.add_argument("--path", type=Path, required=True)
    authorization.add_argument("--user-confirmed", action="store_true")
    team_setup = sub.add_parser("set-team")
    team_setup.add_argument("--path", type=Path, required=True)
    team_setup.add_argument(
        "--member", action="append", default=[],
        help="repeat exactly three times: ID|name/alias|expertise",
    )
    team_setup.add_argument("--accept-default-roles", action="store_true")
    args = parser.parse_args()

    try:
        if args.command == "init":
            if args.path.exists():
                parser.error("refusing to overwrite existing state")
            save_atomic(args.path, initial_state(args.year, args.problem))
            result = {"initialized": True, "path": str(args.path)}
        elif args.command == "migrate":
            state = json.loads(args.path.read_text(encoding="utf-8"))
            state, changed = migrate(state)
            if changed:
                save_atomic(args.path, state)
            result = {
                "migrated": changed,
                "schema_version": state.get("schema_version"),
                "path": str(args.path),
            }
        else:
            state = load_valid(args.path)
            if args.command == "validate":
                result = {"valid": True, "path": str(args.path)}
            elif args.command == "confirm-problem":
                confirm_problem(state, args.user_confirmed)
                save_atomic(args.path, state)
                result = {
                    "problem_confirmed": True,
                    "state_revision": state["state_revision"],
                }
            elif args.command == "complete-review":
                complete_review(
                    state,
                    json.loads(args.key_parameters),
                    json.loads(args.key_difficulties),
                    args.analysis,
                )
                save_atomic(args.path, state)
                result = {
                    "review_completed": True,
                    "state_revision": state["state_revision"],
                }
            elif args.command == "answer-risk":
                answer_risk(state, args.risk_id, args.status, args.answer)
                save_atomic(args.path, state)
                result = {
                    "risk_id": args.risk_id,
                    "resolution_status": args.status,
                    "requires_rerender": True,
                }
            elif args.command == "confirm-risk-control":
                confirm_risk_control(
                    state, args.risk_id, args.response, args.note
                )
                save_atomic(args.path, state)
                result = {
                    "risk_id": args.risk_id,
                    "collaboration_status": next(
                        item["collaboration_status"]
                        for item in state["risks"]
                        if item.get("id") == args.risk_id
                    ),
                    "requires_rerender": True,
                }
            elif args.command == "reenter":
                reenter(state, args.reason, args.source, args.domain)
                save_atomic(args.path, state)
                result = {
                    "reentered": True,
                    "candidate_tree_revision": state["candidate_tree_revision"],
                    "revision_event": state["revision_events"][-1]["id"],
                }
            elif args.command == "confirm-board":
                confirm_board(state, args.architecture_id)
                save_atomic(args.path, state)
                result = {
                    "confirmed": True,
                    "audit_fingerprint": state["confirmation_board"]["audit_fingerprint"],
                }
            elif args.command == "freeze":
                freeze(state, args.outcome, args.accepted_risk_id, args.user_confirmed)
                save_atomic(args.path, state)
                result = {"frozen": True, "outcome": args.outcome}
            elif args.command == "set-team":
                set_team(state, args.member, args.accept_default_roles)
                save_atomic(args.path, state)
                result = {
                    "team_configured": True,
                    "members": state["team"]["members"],
                }
            else:
                authorize(state, args.user_confirmed)
                save_atomic(args.path, state)
                result = {"formal_work_authorized": True, "user_phase": "implementation"}
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
