#!/usr/bin/env python3
"""Integration tests for the V1.10 problem-review, layout and risk-pill workflow."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

from audit_project_state import audit, preflight  # noqa: E402
from project_state import (  # noqa: E402
    answer_risk, authorize, complete_review, confirm_board,
    confirm_problem, confirm_risk_control, freeze, initial_state,
    migrate, set_team,
)
from state_model import save_atomic  # noqa: E402


def q(value: float, unit: str, condition: str = "worst case") -> dict:
    return {"value": value, "unit": unit, "condition": condition}


def diagrams() -> dict:
    labels = {
        "main_signal_flow": ("输入", "处理", "输出"),
        "control_flow": ("按键", "MCU", "显示"),
        "power_tree_flow": ("5 V 输入", "3.3 V 转换", "系统负载"),
        "assembly_flow": ("信号源", "被测系统", "示波器"),
    }
    diagram_types = {
        "main_signal_flow": "signal-chain",
        "control_flow": "state-machine",
        "power_tree_flow": "power-tree",
        "assembly_flow": "assembly",
    }
    node_styles = {
        "main_signal_flow": ("analog", "digital", "output"),
        "control_flow": ("control", "digital", "output"),
        "power_tree_flow": ("power", "power", "digital"),
        "assembly_flow": ("measurement", "digital", "measurement"),
    }
    edge_styles = {
        "main_signal_flow": "signal",
        "control_flow": "control",
        "power_tree_flow": "power",
        "assembly_flow": "measurement",
    }
    return {
        key: {
            "title": key,
            "diagram_type": diagram_types[key],
            "direction": "LR",
            "layout": "radial" if key == "control_flow" else "layered",
            "topology_kind": "linear",
            "branching_required": False,
            "nodes": [
                {"id": f"{key}-1", "label": values[0],
                 "node_style": node_styles[key][0]},
                {"id": f"{key}-2", "label": values[1],
                 "node_style": node_styles[key][1]},
                {"id": f"{key}-3", "label": values[2],
                 "node_style": node_styles[key][2]},
            ],
            "edges": [
                {"from": f"{key}-1", "to": f"{key}-2", "label": "进入",
                 "edge_style": edge_styles[key]},
                {"from": f"{key}-2", "to": f"{key}-3", "label": "完成",
                 "edge_style": edge_styles[key]},
            ],
        }
        for key, values in labels.items()
    }


def passing_state() -> dict:
    state = initial_state("2026", "A")
    state["problem"] = {
        "confirmed": True,
        "review_completed": True,
        "key_parameters": [
            {"name": "输入频段", "value": "88-108", "unit": "MHz",
             "source": "题面P1", "condition": "50Ω SMA"},
        ],
        "key_difficulties": [
            {"id": "DIFF-01", "description": "弱信号解调",
             "type": "physical-limit", "impact": "前端增益",
             "requirement_ids": ["REQ-001"]},
        ],
        "analysis": "系统使命/边界/模式/功能域/评分路径/风险预判",
        "ambiguities": [],
        "requirements": [{
            "id": "REQ-001",
            "text": "完成基本信号处理功能",
            "is_basic": True,
            "confirmed_by_user": True,
            "trace": {
                "function": "FUNC-001",
                "hardware": "SIG-001",
                "software": "SW-001",
                "evidence_ids": ["EVD-001"],
                "budget_ids": ["BUD-001"],
                "risk_ids": ["RISK-001"],
                "acceptance_task_id": "TASK-A-001",
            },
        }],
    }
    state["evidence"] = [{
        "id": "EVD-001", "type": "datasheet-guaranteed",
        "source": "official datasheet", "revision": "A",
        "location": "table 1", "condition": "worst case",
    }]
    state["budgets"] = [{
        "id": "BUD-001", "evidence_type": "datasheet-guaranteed", "status": "PASS",
    }]
    state["tasks"] = [{
        "id": "TASK-A-001", "kind": "acceptance", "status": "NOT-STARTED",
        "title": "基本功能验收", "owner": "C", "deadline": "T+48h",
        "acceptance": "按题面边界完成整机验收",
    }]
    state["risks"] = [{
        "id": "RISK-001", "global": True, "level": "R2", "status": "CLOSED",
        "text": "已由保证值关闭", "mitigation": "数据手册核验",
        "fallback": "替代模块",
    }]
    state["architectures"] = [
        {
            "id": "ARCH-001", "status": "CANDIDATE",
            "principle": "模拟调理后由 MCU 采样处理",
            "rationale": "资源与时间匹配",
            "resource_assumptions": "MCU、示波器和模块均已确认",
            "fallback": "切换全模拟路线",
            "critical_component_ids": [],
            "signal_node_ids": ["SIG-001"],
            "power_rail_ids": ["PWR-001"],
            "software_platform_ids": ["SW-001"],
        },
        {
            "id": "ARCH-002", "status": "REJECTED",
            "principle": "全模拟处理",
            "rationale": "校准难度较高",
            "resource_assumptions": "需要更多模拟调试时间",
            "fallback": "仅作为主路线失败时回退",
        },
    ]
    state["active_architecture_id"] = "ARCH-001"
    state["user_phase"] = "conditional-freeze"
    state["diagrams"] = diagrams()
    revision = state["candidate_tree_revision"]
    bound = {"architecture_id": "ARCH-001", "candidate_tree_revision": revision}
    state["signal_chain_audit"] = {
        **bound, "status": "PASS",
        "nodes": [{
            "id": "SIG-001", "requirement_ids": ["REQ-001"],
            "input_range": "0.1–1 Vpp", "input_impedance": "1 Mohm",
            "transfer_relation": "Vout=2*Vin", "output_range": "0.2–2 Vpp",
            "output_frequency": "1–10 kHz", "output_impedance": "50 ohm",
            "downstream_requirement": ">=0.15 Vpp",
            "drive_margin": q(2.5, "dB"), "noise_or_threshold": "5 mV",
            "dynamic_range": "20 dB",
            "stage_role": "低频调理与 ADC 驱动",
            "chip_model": "OPA2333",
            "chip_characteristics": "零漂移、GBW=2MHz、单电源",
            "input_level": {
                "voltage_rms": q(0.1, "V"), "impedance": q(1, "Mohm"),
                "frequency": q(10, "kHz"),
            },
            "transfer": {
                "kind": "voltage-gain", "expression": "Vout=2*Vin",
                "gain_db": q(6.0206, "dB"),
            },
            "direct_output": {
                "voltage_rms": q(0.2, "V"), "origin": "calculated",
            },
            "downstream_target": {
                "voltage_rms": q(0.15, "V"), "impedance": q(1, "Mohm"),
                "bandwidth": q(10, "kHz"), "snr": q(20, "dB"),
            },
            "gain_gap": {
                "value": q(0, "dB"), "assigned_stage_id": "SIG-001",
                "status": "CLOSED",
            },
            "basic_function_critical": True, "weak_signal": False,
            "evidence_type": "datasheet-guaranteed",
            "evidence_ids": ["EVD-001"], "status": "PASS",
        }],
    }
    state["power_tree"] = {
        **bound, "status": "PASS",
        "checks": [{"item": "全部电源轨闭合", "result": "PASS"}],
        "source_budget": {
            "input_voltage": q(5, "V"), "current_limit": q(1, "A"),
            "estimated_peak_current": q(650, "mA"), "power_margin": q(25, "%"),
            "evidence_type": "datasheet-guaranteed",
            "evidence_ids": ["EVD-001"], "status": "PASS",
        },
        "rails": [{
            "id": "PWR-001", "name": "+3V3", "source": "5 V input",
            "topology": "buck", "target_voltage": q(3.3, "V"),
            "loads": ["MCU", "display"], "steady_current": q(180, "mA"),
            "peak_current": q(300, "mA"), "current_limit": q(500, "mA"),
            "efficiency": q(85, "%"), "voltage_margin": q(8, "%"),
            "ripple_target": q(30, "mV"), "filtering": "LC plus decoupling",
            "startup_order": "power then reset", "ground_return": "star return",
            "thermal": "below limit", "acceptance": "scope load step",
            "fallback": "LDO module", "evidence_ids": ["EVD-001"],
            "status": "PASS",
        }],
        "operating_conditions": [{
            "id": identifier, "name": name, "input_current": q(current, "mA"),
            "rail_loads": ["PWR-001"], "ripple_target": q(30, "mV"),
            "startup_sequence": "5 V 上电后复位",
            "evidence_type": "datasheet-guaranteed", "status": "PASS",
        } for identifier, name, current in (
            ("cold-start", "冷启动", 650),
            ("scan", "扫描", 420),
            ("locked-demodulation", "锁定解调", 380),
            ("max-audio-output", "最大音频输出", 600),
        )],
    }
    state["interaction_state_machine"] = {
        **bound, "status": "PASS",
        "states": [{
            "id": "IDLE", "input": "button", "output": "none",
            "display": "ready", "allowed_actions": ["start"],
            "timeout": "none", "fallback": "ERROR",
        }],
        "required_state_ids": ["IDLE"],
    }
    state["function_audit"] = {
        **bound, "status": "PASS",
        "items": [{
            "requirement_id": "REQ-001", "function_loop": "input-process-output",
            "hardware": "SIG-001", "software": "SW-001", "budget": "BUD-001",
            "acceptance": "TASK-A-001", "status": "PASS",
        }],
    }
    checks = {"checks": [{"item": "数量和速率", "result": "PASS"}]}
    state["software_resource_audit"] = {
        **bound, "status": "PASS",
        "platforms": [{
            "id": "SW-001", "role": "sampling and control", "part_number": "MCU-X",
            "resource_budget": "worst-case allocation recorded",
            "adc": checks, "timers": checks, "dma": checks, "memory": checks,
            "compute_margin": q(35, "%"), "interfaces": checks,
            "pin_conflicts": "none", "evidence_ids": ["EVD-001"], "status": "PASS",
        }],
    }
    for name in {
        "signal_chain", "frequency_plan", "gain_noise_dynamic_range",
        "clock_tree", "grounding_partition", "startup_sequence",
        "control_and_display", "software_resources", "standalone_operation",
        "fallback", "verification_matrix",
    }:
        state["system_domains"][name] = {
            **bound, "status": "PASS",
            "checks": [{"item": name, "result": "PASS"}],
        }
    state["verification_matrix"] = [{
        "id": "VER-001", "method": "台架验收", "status": "NOT-STARTED",
        "owner": "C", "deadline": "T+48h", "acceptance_limit": "满足基本要求",
    }]
    state["confirmation_board"] = {
        **bound, "status": "READY", "displayed": True, "user_confirmed": False,
        "main_signal_chain": "SIG-001", "clock_tree": "MCU internal clock",
        "power_tree": "5V→3V3", "control_data_chain": "ADC→DSP→display",
        "output_chain": "buffer→load", "critical_budgets": ["BUD-001"],
        "open_risks": [], "unresolved_items": [],
        "fallback_routes": ["ARCH-002"],
        "confirmation_questions": ["确认主路线"],
        "one_line_conclusion": "主路线在当前逐级预算下可实现",
        "basic_closure": "基础信号处理闭环",
        "advanced_strategy": "先闭合基础项，再实现发挥项",
        "key_calculation_ids": [],
        "early_verification_task_ids": ["TASK-A-001"],
        "risk_confirmation_statement": "我已理解当前风险、控制与回退路线",
        "audit_fingerprint": None,
    }
    return state


def render(state: dict, root: Path, kind: str = "signal-solution") -> tuple[dict, Path, Path]:
    state_path = root / ".ti-cup-work" / "project-state.json"
    output = root / "output"
    save_atomic(state_path, state)
    subprocess.run(
        [
            sys.executable, str(SCRIPTS / "render_deliverables.py"),
            "--state", str(state_path), "--output-dir", str(output), "--kind", kind,
        ],
        check=True, capture_output=True, text=True,
    )
    return json.loads(state_path.read_text(encoding="utf-8")), state_path, output


def main() -> None:
    # ── Migration tests: V1.9 → V1.10 ──
    legacy = passing_state()
    legacy["schema_version"] = "1.4.0"
    legacy["skill_version"] = "1.4.0"
    legacy.pop("diagrams")
    migrated, changed = migrate(legacy)
    assert changed and migrated["schema_version"] == "1.9.0"
    assert migrated["skill_version"] == "1.10.0"
    assert migrated["architecture_revision_required"] is True
    assert migrated["formal_work_authorized"] is False

    visual_upgrade = passing_state()
    visual_upgrade["schema_version"] = "1.5.0"
    visual_upgrade["skill_version"] = "1.6.0"
    visual_upgrade["deliverables"] = {
        "signal-solution": {"generated": True, "stale": False}
    }
    upgraded, changed = migrate(visual_upgrade)
    assert changed and upgraded["schema_version"] == "1.9.0"
    assert upgraded["skill_version"] == "1.10.0"
    assert upgraded["deliverables"]["signal-solution"]["stale"] is True

    topology_upgrade = passing_state()
    topology_upgrade["schema_version"] = "1.7.0"
    topology_upgrade["skill_version"] = "1.8.0"
    for diagram in topology_upgrade["diagrams"].values():
        diagram.pop("layout")
        diagram.pop("topology_kind")
        diagram.pop("branching_required")
    upgraded, changed = migrate(topology_upgrade)
    assert changed and upgraded["schema_version"] == "1.9.0"
    assert upgraded["skill_version"] == "1.10.0"
    assert all(
        diagram["layout"] == "auto"
        and diagram["topology_kind"] == "linear"
        and diagram["branching_required"] is False
        for diagram in upgraded["diagrams"].values()
    )

    # ── V1.8→V1.9 migration: risk_fallback_flow removed, test_connection_flow→assembly_flow ──
    v18_state = passing_state()
    v18_state["schema_version"] = "1.8.0"
    v18_state["skill_version"] = "1.9.0"
    v18_state["diagrams"]["risk_fallback_flow"] = v18_state["diagrams"]["main_signal_flow"].copy()
    v18_state["diagrams"]["risk_fallback_flow"]["diagram_type"] = "decision-tree"
    v18_state["diagrams"]["test_connection_flow"] = v18_state["diagrams"]["assembly_flow"].copy()
    v18_state["diagrams"]["test_connection_flow"]["diagram_type"] = "test-wiring"
    v18_state["diagrams"].pop("assembly_flow")
    v18_state["user_phase"] = "design"
    v18_state["problem"]["review_completed"] = False
    upgraded, changed = migrate(v18_state)
    assert changed and upgraded["schema_version"] == "1.9.0"
    assert upgraded["skill_version"] == "1.10.0"
    assert "risk_fallback_flow" not in upgraded["diagrams"]
    assert "assembly_flow" in upgraded["diagrams"]
    assert "test_connection_flow" not in upgraded["diagrams"]
    assert upgraded["diagrams"]["assembly_flow"]["diagram_type"] == "assembly"
    assert upgraded["user_phase"] == "problem-review"
    assert upgraded["problem"]["review_completed"] is False

    # ── Initial state starts in problem-review ──
    fresh = initial_state("2027", "B")
    assert fresh["user_phase"] == "problem-review"
    assert fresh["problem"]["review_completed"] is False
    assert fresh["problem"]["key_parameters"] == []
    assert fresh["problem"]["key_difficulties"] == []

    # ── complete-review sets review_completed and fills fields ──
    review_state = initial_state("2027", "B")
    review_state["problem"]["requirements"] = [{
        "id": "REQ-001", "text": "test", "is_basic": True,
    }]
    complete_review(
        review_state,
        [{"name": "freq", "value": "1-10", "unit": "MHz", "source": "P1", "condition": "50Ω"}],
        [{"id": "DIFF-01", "description": "weak signal", "type": "physical-limit",
          "impact": "gain budget", "requirement_ids": ["REQ-001"]}],
        "mission/boundary/modes",
    )
    assert review_state["problem"]["review_completed"] is True
    assert len(review_state["problem"]["key_parameters"]) == 1
    assert len(review_state["problem"]["key_difficulties"]) == 1

    # ── confirm-problem requires review_completed ──
    no_review = passing_state()
    no_review["problem"]["confirmed"] = False
    no_review["problem"]["review_completed"] = False
    try:
        confirm_problem(no_review, True)
    except ValueError as exc:
        assert "review" in str(exc).lower()
    else:
        raise AssertionError("confirm-problem passed without review_completed")

    # ── confirm-problem advances from problem-review to design ──
    problem_confirmation = passing_state()
    problem_confirmation["problem"]["confirmed"] = False
    problem_confirmation["user_phase"] = "problem-review"
    confirm_problem(problem_confirmation, True)
    assert problem_confirmation["problem"]["confirmed"] is True
    assert problem_confirmation["user_phase"] == "design"
    assert all(
        item["confirmed_by_user"]
        for item in problem_confirmation["problem"]["requirements"]
    )

    # ── Full render + freeze + authorize + team ──
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        state, state_path, output = render(passing_state(), root)
        confirm_board(state, "ARCH-001")
        freeze(state, "PASS", [], True)
        state, state_path, output = render(state, root)
        authorize(state, True)
        set_team(
            state,
            ["A|小王|硬件与射频", "B|小李|MCU 与算法", "C|小陈|测试与报告"],
            False,
        )
        state["risks"].append({
            "id": "RISK-INACTIVE", "architecture_id": "ARCH-002",
            "level": "R3", "status": "OPEN",
            "text": "仅备用路线存在的 ADC 风险",
        })
        save_atomic(state_path, state)
        state, state_path, output = render(state, root, "all")
        errors, _ = audit(state, "formal-work")
        assert not errors, errors
        subprocess.run(
            [
                sys.executable, str(SCRIPTS / "validate_outputs.py"),
                str(output), "--year", "2026", "--problem", "a",
                "--state", str(state_path), "--require-all", "--final-package",
            ],
            check=True, capture_output=True, text=True,
        )
        html_text = (output / "ti-cup-2026-a-signal-solution.html").read_text("utf-8")
        md_text = (output / "ti-cup-2026-a-signal-solution.md").read_text("utf-8")

        # ── V1.10: 4 diagrams (not 5) ──
        assert all(f'data-diagram-id="{item}"' in html_text for item in diagrams())
        assert 'data-diagram-type="decision-tree"' not in html_text
        assert 'data-diagram-type="test-wiring"' not in html_text
        assert all(f"<!-- diagram:{item} -->" in md_text for item in diagrams())

        # ── V1.10: Solution structure (compact summary + 7 engineering blocks) ──
        assert "方案摘要" in html_text
        assert "信号链核算" in html_text
        assert "电源树" in html_text
        assert "电源树核算" in html_text
        assert "风险分析" in html_text
        # Old 8-part board should NOT appear
        assert "一句话结论" not in html_text
        assert "基础项闭环" not in html_text
        assert "发挥项策略" not in html_text
        assert "必须早期验证" not in html_text
        assert "用户确认语" not in html_text
        assert "候选架构与选择依据" not in html_text
        assert "要求与追踪" not in html_text
        assert "软件资源可行性" not in html_text
        assert "活动风险与回退" not in html_text

        # ── V1.10: Signal chain budget includes chip model + characteristics ──
        assert "芯片型号" in html_text
        assert "芯片关键特性" in html_text
        assert "OPA2333" in html_text
        assert "零漂移" in html_text

        # ── V1.10: Risk level color pills ──
        assert 'class="risk-level-pill risk-level--r2"' in html_text
        assert "R2 · 中" in html_text

        # ── V1.10: Template structure ──
        assert all(marker in html_text for marker in (
            'class="hero"', 'class="metric-strip"', 'class="page-shell"',
            'class="toc"', 'class="doc-section"', 'class="diagram-card"',
        ))
        assert "{{" not in html_text
        assert "function:" not in html_text
        assert "主路线在当前逐级预算下可实现" in html_text
        assert "OPA2333" in html_text
        action_html = (
            output / "ti-cup-2026-a-action-guide.html"
        ).read_text("utf-8")
        assert "小王（A）" in action_html or "小陈（C）" in action_html
        assert "仅备用路线存在的 ADC 风险" not in action_html

    # ── Freeze gate: negative margin ──
    with tempfile.TemporaryDirectory() as directory:
        bad = passing_state()
        bad["signal_chain_audit"]["nodes"][0]["drive_margin"] = "-1 dB"
        bad, _, _ = render(bad, Path(directory))
        confirm_board(bad, "ARCH-001")
        bad["freeze_decision"] = {
            "outcome": "PASS", "user_confirmed": True, "accepted_risk_ids": []
        }
        errors, _ = audit(bad, "freeze")
        assert any("invalid quantity" in error for error in errors), errors

    # ── Conditional freeze with R3 ──
    with tempfile.TemporaryDirectory() as directory:
        conditional = passing_state()
        conditional["tasks"].append({
            "id": "TASK-A-002", "kind": "test", "status": "NOT-STARTED",
        })
        conditional["risks"].append({
            "id": "RISK-002", "architecture_id": "ARCH-001", "level": "R3",
            "status": "OPEN", "text": "模块典型值需要实施早期确认",
            "owner": "A", "deadline": "T+2h",
            "verification_method": "模块级小信号测试",
            "mitigation": "限制输入范围", "fallback": "更换保证值器件",
        })
        for item in (
            conditional["signal_chain_audit"],
            conditional["signal_chain_audit"]["nodes"][0],
        ):
            item.update({
                "status": "CONDITIONAL", "risk_id": "RISK-002",
                "verification_task_id": "TASK-A-002",
                "verification_phase": "IMPLEMENTATION-EARLY",
            })
        conditional["signal_chain_audit"]["nodes"][0][
            "evidence_type"
        ] = "datasheet-typical"
        conditional["confirmation_board"]["open_risks"] = ["RISK-002"]
        conditional, _, _ = render(conditional, Path(directory))
        try:
            confirm_board(conditional, "ARCH-001")
        except ValueError as exc:
            assert "risk-control collaboration" in str(exc)
        else:
            raise AssertionError("R3 without user collaboration passed confirmation")
        confirm_risk_control(
            conditional, "RISK-002", "USER-METHOD",
            "优先限制输入范围，失败则更换保证值器件",
        )
        conditional["confirmation_board"].update({
            "status": "READY", "displayed": True,
        })
        conditional, _, conditional_output = render(
            conditional, Path(directory)
        )
        conditional_html = (
            conditional_output / "ti-cup-2026-a-signal-solution.html"
        ).read_text("utf-8")
        assert "优先限制输入范围，失败则更换保证值器件" in conditional_html
        # R3 risk pill should appear
        assert 'risk-level--r3' in conditional_html
        confirm_board(conditional, "ARCH-001")
        freeze(conditional, "RISK-ACCEPTED", ["RISK-002"], True)
        assert conditional["architectures"][0]["status"] == "RISK-FROZEN"

    # ── Preflight short-answer R3 ──
    question_state = passing_state()
    question_state["risks"].append({
        "id": "RISK-002", "architecture_id": "ARCH-001", "level": "R3",
        "status": "OPEN", "text": "MCU 型号未知", "impact": "软件资源无法闭合",
        "owner": "A", "deadline": "T+1h", "verification_method": "询问型号",
        "fallback": "使用已知资源平台", "mitigation": "确认型号",
        "resolvable_by_short_answer": True, "resolution_status": "UNASKED",
        "resolution_question": "MCU/FPGA 型号是什么？", "answer_format": "型号 / 不知道",
        "decision_impact": "决定软件资源审计是否可关闭",
    })
    result = preflight(question_state)
    assert any(item["id"] == "RISK-002" for item in result["short_answer_questions"])
    answered = passing_state()
    answered["risks"].append(dict(question_state["risks"][-1]))
    answer_risk(answered, "RISK-002", "UNKNOWN", "暂时不知道具体型号")
    assert answered["risks"][-1]["resolution_status"] == "UNKNOWN"
    assert not any(
        item["id"] == "RISK-002" for item in preflight(answered)["short_answer_questions"]
    )
    assert any(
        item["id"] == "RISK-002"
        for item in preflight(answered)["risk_collaboration_questions"]
    )
    confirm_risk_control(answered, "RISK-002", "ACCEPT-CURRENT", "")
    assert answered["risks"][-1]["user_accepts_current_mitigation"] is True
    with tempfile.TemporaryDirectory() as directory:
        question_state, _, _ = render(question_state, Path(directory))
        try:
            confirm_board(question_state, "ARCH-001")
        except ValueError as exc:
            assert "user answers" in str(exc)
        else:
            raise AssertionError("unasked short-answer R3 passed confirmation")

    # ── Action guide without team fails ──
    with tempfile.TemporaryDirectory() as directory:
        no_team = passing_state()
        no_team["formal_work_authorized"] = True
        no_team["user_phase"] = "implementation"
        try:
            render(no_team, Path(directory), "action-guide")
        except subprocess.CalledProcessError:
            pass
        else:
            raise AssertionError("action guide rendered without three-person assignment")

    # ── Weak signal R4 blocker ──
    weak = passing_state()
    node = weak["signal_chain_audit"]["nodes"][0]
    node.update({
        "weak_signal": True,
        "input_level": {
            "power_dbm": q(-95, "dBm"), "voltage_rms": q(3.976, "uV"),
            "impedance": q(50, "ohm"), "frequency": q(100, "MHz"),
        },
        "stage_role": "射频前置增益；不承担后续 IF 电压放大",
        "direct_output": {
            "voltage_rms": q(125.7, "uV"), "origin": "calculated",
        },
        "downstream_target": {
            "voltage_rms": q(300, "mV"), "impedance": q(1, "kohm"),
            "bandwidth": q(200, "kHz"), "snr": q(10, "dB"),
        },
        "gain_gap": {
            "value": q(67.55, "dB"), "assigned_stage_id": "UNASSIGNED",
            "status": "UNASSIGNED",
        },
        "status": "FAIL",
    })
    weak["signal_chain_audit"]["critical_calculations"] = [{
        "id": "CALC-RF-001", "title": "弱信号到 ADC 的逐级闭环",
        "kind": "weak-signal-chain",
        "evidence_type": "calculated-from-guaranteed",
        "freeze_impact": "未分配 67.55 dB 增益时基础项不可冻结",
        "gap_db": 67.55, "status": "FAIL",
        "steps": [{
            "label": "射频输入换算", "expression": "-95 dBm @ 50 ohm",
            "result": "3.98 uVrms",
            "evidence_type": "calculated-from-guaranteed",
        }, {
            "label": "前置增益后", "expression": "-95 dBm + 30 dB",
            "result": "-65 dBm = 126 uVrms",
            "evidence_type": "calculated-from-guaranteed",
        }, {
            "label": "下游目标差额",
            "expression": "20log10(300 mV / 126 uV)",
            "result": "仍缺 67.55 dB", "evidence_type": "allocated",
        }],
    }]
    errors, _ = audit(weak, "freeze")
    assert any("R4 basic-function blocker" in error for error in errors), errors

    # ── Engineering calculations ──
    calculation = subprocess.run(
        [
            sys.executable, str(SCRIPTS / "engineering_calculations.py"),
            "weak-rf-chain", "--input-dbm", "-95", "--impedance-ohm", "50",
            "--front-gain-db", "30", "--target-vrms", "0.03",
            "--target-vrms", "0.3",
        ], check=True, capture_output=True, text=True,
    )
    result = json.loads(calculation.stdout)["result"]
    assert abs(result["input_vrms"] - 3.976e-6) < 1e-9
    assert abs(result["targets"][0]["remaining_gain_db"] - 47.55) < .02
    assert abs(result["targets"][1]["remaining_gain_db"] - 67.55) < .02

    # ── Component role review ──
    role = passing_state()
    role["architectures"][0]["critical_component_ids"] = ["MIXER-001"]
    role["component_role_reviews"] = [{
        "component_id": "MIXER-001", "intended_role": "下变频",
        "can_do": "混频", "role_boundary": "只负责变频",
        "match_assessment": "MATCH", "evidence_ids": ["EVD-001"],
    }]
    errors, _ = audit(role, "freeze")
    assert any("cannot_do" in error for error in errors), errors

    # ── Operating condition coverage ──
    missing_condition = passing_state()
    missing_condition["power_tree"]["operating_conditions"].pop()
    errors, _ = audit(missing_condition, "freeze")
    assert any("operating-condition coverage" in error for error in errors), errors

    # ── Weak signal render shows calculation card ──
    with tempfile.TemporaryDirectory() as directory:
        weak["confirmation_board"]["status"] = "READY"
        weak["confirmation_board"]["displayed"] = True
        _, _, weak_output = render(weak, Path(directory))
        weak_html = (
            weak_output / "ti-cup-2026-a-signal-solution.html"
        ).read_text("utf-8")
        assert 'class="calculation-card"' in weak_html
        assert "仍缺 67.55 dB" in weak_html
        assert "冻结影响" in weak_html and "evidence-badge" in weak_html
        # R4 risk pill should NOT appear (FAIL is not R4 per se, but check r1-r4 pill presence)
        assert "risk-level-pill" in weak_html

    # ── Branch diagram: crossing reduction and layout ──
    branch_state = passing_state()
    branch_state["diagrams"]["main_signal_flow"] = {
        "title": "带音频与特征提取分支的总体信号链",
        "diagram_type": "signal-chain", "direction": "LR",
        "layout": "layered", "topology_kind": "branched",
        "branching_required": True,
        "branch_reason": "检波输出同时进入音频输出链和 ADC 特征提取链",
        "nodes": [
            {"id": "RF", "label": "射频输入", "node_style": "analog"},
            {"id": "DET", "label": "检波/鉴频", "node_style": "analog"},
            {"id": "ADC", "label": "ADC 特征提取", "node_style": "digital",
             "lane": "A"},
            {"id": "AUDIO", "label": "音频放大", "node_style": "analog",
             "lane": "B"},
            {"id": "OUT", "label": "本机显示与扬声器", "node_style": "output"},
        ],
        "edges": [
            {"from": "RF", "to": "DET", "label": "IF 输入",
             "edge_style": "signal"},
            {"from": "DET", "to": "ADC", "label": "特征信号",
             "edge_style": "signal"},
            {"from": "DET", "to": "AUDIO", "label": "音频信号",
             "edge_style": "signal"},
            {"from": "ADC", "to": "OUT", "label": "识别结果",
             "edge_style": "control"},
            {"from": "AUDIO", "to": "OUT", "label": "8 Ω 音频",
             "edge_style": "signal"},
        ],
    }
    with tempfile.TemporaryDirectory() as directory:
        branch_rendered, branch_state_path, branch_output = render(
            branch_state, Path(directory)
        )
        branch_html = (
            branch_output / "ti-cup-2026-a-signal-solution.html"
        ).read_text("utf-8")
        assert 'data-layout="layered-branch"' in branch_html
        assert 'data-branch-count="2"' in branch_html
        adc_y = re.search(
            r'data-node-id="ADC">\s*<rect x="[^"]+" y="([^"]+)"',
            branch_html,
        )
        audio_y = re.search(
            r'data-node-id="AUDIO">\s*<rect x="[^"]+" y="([^"]+)"',
            branch_html,
        )
        assert adc_y and audio_y and adc_y.group(1) != audio_y.group(1)
        assert "分层分支图" in branch_html
        subprocess.run(
            [
                sys.executable, str(SCRIPTS / "validate_outputs.py"),
                str(branch_output), "--year", "2026", "--problem", "a",
                "--state", str(branch_state_path),
            ],
            check=True, capture_output=True, text=True,
        )

    # ── Flattened branch fails ──
    flattened = passing_state()
    flattened["diagrams"]["main_signal_flow"]["branching_required"] = True
    errors, _ = audit(flattened, "freeze")
    assert any("declares a branch but is flattened" in error for error in errors)

    # ── Manual and case study content checks ──
    manual = (ROOT / "assets" / "skill-introduction.html").read_text("utf-8")
    assert "现在使用design-ti-cup-signals skill进行电赛信号题系统设计。" in manual
    assert all(marker in manual for marker in (
        "职责边界", "收到赛题后会发生什么", "你需要提供什么",
        "工作流原理", "为什么要确认与冻结", "你在每个阶段需要做什么",
        "项目状态如何更新", "最终输出文件", "实践案例", "能力限制",
    ))
    assert all(marker in manual for marker in (
        "唯一项目状态", "系统优先", "逐级预算", "证据分级", "审查门禁",
        "默认不生成或执行 MCU/FPGA 代码",
    ))
    assert "<main>" in manual and 'aria-label="Manual 目录"' in manual
    assert "这不是器件推荐器" not in manual
    assert "MANUAL VERSION" not in manual
    assert 'href="case-study-2025f.html"' in manual
    assert "V1.10.0" in manual

    case_page = (ROOT / "assets" / "case-study-2025f.html").read_text("utf-8")
    assert all(marker in case_page for marker in (
        "2025 F 题：简易自动接收机", "已授权实施，尚未完成整机验收",
        "先把题面变成系统任务", "对话只问会改变路线的问题",
        "先比较系统路线，再选器件", "真实数据改变了方案选择",
        "最终系统不是一条直线", "逐级预算如何影响设计",
        "硬件路线必须经过软件资源审查", "六项 R3 为什么可以带风险冻结",
        "门禁失败不是异常，而是发现缺口", "冻结后先验证最可能推翻路线的事项",
        "应复用的是决策方法，不是器件组合",
    ))
    assert 'href="skill-introduction.html"' in case_page
    assert "<svg" in case_page and "RSSI 分支" in case_page and "AGC1 控制" in case_page
    assert "不代表实物已验收" in case_page
    assert "http://" not in case_page and "https://" not in case_page
    assert "V1.10.0" in case_page

    print("V1.10 integration tests passed")


if __name__ == "__main__":
    main()
