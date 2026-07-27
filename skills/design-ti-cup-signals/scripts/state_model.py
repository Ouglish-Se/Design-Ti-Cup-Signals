#!/usr/bin/env python3
"""Shared V1.10 state helpers for the TI CUP signal-design skill."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


SCHEMA_VERSION = "1.9.0"
SKILL_VERSION = "1.10.0"
AUDIT_KEYS = (
    "signal_chain_audit",
    "power_tree",
    "interaction_state_machine",
    "function_audit",
    "software_resource_audit",
)
AUDIT_READY = {"PASS", "CONDITIONAL", "NOT-APPLICABLE"}

UNIT_FACTORS = {
    "A": ("current", 1.0),
    "mA": ("current", 1e-3),
    "uA": ("current", 1e-6),
    "V": ("voltage", 1.0),
    "mV": ("voltage", 1e-3),
    "uV": ("voltage", 1e-6),
    "W": ("power", 1.0),
    "mW": ("power", 1e-3),
    "Hz": ("frequency", 1.0),
    "kHz": ("frequency", 1e3),
    "MHz": ("frequency", 1e6),
    "GHz": ("frequency", 1e9),
    "ohm": ("impedance", 1.0),
    "kohm": ("impedance", 1e3),
    "Mohm": ("impedance", 1e6),
    "dB": ("ratio_db", 1.0),
    "dBm": ("power_dbm", 1.0),
    "%": ("percent", 1.0),
}


def has_value(value: object) -> bool:
    return value is not None and value != "" and value != [] and value != {}


def quantity(value: object, dimension: str | None = None) -> tuple[float, str]:
    """Return an SI-scaled value and dimension; reject unstructured quantities."""
    if not isinstance(value, dict):
        raise ValueError("must be {value, unit, condition}")
    if not isinstance(value.get("value"), (int, float)) or isinstance(value.get("value"), bool):
        raise ValueError("value must be numeric")
    unit = value.get("unit")
    if unit not in UNIT_FACTORS:
        raise ValueError(f"unsupported unit: {unit}")
    if not has_value(value.get("condition")):
        raise ValueError("condition is required")
    actual_dimension, factor = UNIT_FACTORS[unit]
    if dimension and actual_dimension != dimension:
        raise ValueError(f"expected {dimension}, got {actual_dimension}")
    return float(value["value"]) * factor, actual_dimension


def active_architecture(state: dict) -> dict:
    active_id = state.get("active_architecture_id")
    return next(
        (item for item in state.get("architectures", []) if item.get("id") == active_id),
        {},
    )


def scoped_risks(state: dict) -> list[dict]:
    active_id = state.get("active_architecture_id")
    return [
        risk for risk in state.get("risks", [])
        if risk.get("global") is True or risk.get("architecture_id") == active_id
    ]


def audit_fingerprint(state: dict) -> str:
    """Bind user confirmation to the exact architecture and audit content."""
    architecture = dict(active_architecture(state))
    # Freeze changes only lifecycle status; that must not invalidate the design content.
    architecture.pop("status", None)
    payload = {
        "active_architecture_id": state.get("active_architecture_id"),
        "candidate_tree_revision": state.get("candidate_tree_revision"),
        "problem": state.get("problem"),
        "architecture": architecture,
        "audits": {key: state.get(key) for key in AUDIT_KEYS},
        "risks": scoped_risks(state),
    }
    encoded = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def deliverable_fingerprint(state: dict, kind: str) -> str:
    """Fingerprint only the canonical inputs rendered by one deliverable kind."""
    common = {
        "project": state.get("project"),
        "problem": state.get("problem"),
        "user_phase": state.get("user_phase"),
        "active_architecture_id": state.get("active_architecture_id"),
        "candidate_tree_revision": state.get("candidate_tree_revision"),
    }
    keys = {
        "signal-solution": (
            "architectures", "signal_chain_audit", "power_tree",
            "software_resource_audit", "confirmation_board", "diagrams",
            "risks", "evidence", "budgets",
        ),
        "action-guide": (
            "contest_clock", "team", "tasks", "risks", "decisions",
            "verification_matrix",
        ),
        "software-design-guide": (
            "software", "software_resource_audit", "function_audit",
            "interaction_state_machine", "interfaces",
        ),
        "operation-manual": (
            "interaction_state_machine", "acceptance_records",
            "verification_matrix",
        ),
    }
    if kind not in keys:
        raise ValueError(f"unsupported deliverable kind: {kind}")
    payload = {**common, **{key: state.get(key) for key in keys[kind]}}
    if kind in {"signal-solution", "action-guide"}:
        payload["risks"] = scoped_risks(state)
    if kind == "signal-solution":
        board = dict(payload.get("confirmation_board") or {})
        for transient in (
            "status", "displayed", "user_confirmed", "audit_fingerprint",
            "confirmed_state_revision",
        ):
            board.pop(transient, None)
        payload["confirmation_board"] = board
    encoded = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def save_atomic(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    temporary.replace(path)


def bump_revision(state: dict) -> int:
    state["state_revision"] = int(state.get("state_revision", 0)) + 1
    return state["state_revision"]


def unique_ids(items: Any, label: str) -> list[str]:
    if not isinstance(items, list):
        return []
    seen: set[str] = set()
    errors: list[str] = []
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            errors.append(f"{label}[{index}] must be an object")
            continue
        identifier = item.get("id")
        if not has_value(identifier):
            errors.append(f"{label}[{index}] lacks id")
        elif identifier in seen:
            errors.append(f"duplicate {label} id: {identifier}")
        else:
            seen.add(identifier)
    return errors
