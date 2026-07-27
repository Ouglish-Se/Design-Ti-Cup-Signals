#!/usr/bin/env python3
"""Render canonical TI CUP state to deterministic paired Markdown and HTML."""

from __future__ import annotations

import argparse
import html
import json
import math
import re
from pathlib import Path
from typing import Any

from state_model import (
    SCHEMA_VERSION,
    bump_revision,
    deliverable_fingerprint,
    save_atomic,
    scoped_risks,
)


KINDS = (
    "signal-solution",
    "action-guide",
    "software-design-guide",
    "operation-manual",
)
TITLES = {
    "signal-solution": "电赛信号题技术方案",
    "action-guide": "四天三夜行动指南",
    "software-design-guide": "软件设计指南",
    "operation-manual": "脱机操作手册",
}
MANDATORY_DIAGRAMS = {
    "main_signal_flow": "总体信号链",
    "control_flow": "控制与软件流程",
    "power_tree_flow": "电源树与电源域",
    "assembly_flow": "整体装配框图",
}
ASSET_ROOT = Path(__file__).resolve().parents[1] / "assets"
STATUS_I18N = {
    "design": "方案设计阶段",
    "problem-review": "审题阶段",
    "conditional-freeze": "条件冻结阶段",
    "implementation": "正式实施阶段",
    "acceptance": "系统验收阶段",
    "RISK-FROZEN": "已带风险冻结",
    "FROZEN": "已冻结",
    "HYPOTHESIS": "候选构想，尚未选为主路线",
    "CANDIDATE": "当前候选方案",
    "REJECTED": "未采用",
    "CONDITIONAL": "条件可行，需按绑定任务验证",
    "OPEN": "风险仍在跟踪，已纳入控制与回退",
    "READY": "可开始执行",
    "NOT-STARTED": "尚未开始",
    "IN-PROGRESS": "正在执行",
    "VERIFYING": "正在验证",
    "DONE": "已完成",
    "CLOSED": "已关闭",
    "VERIFIED": "已验证",
    "PASS": "通过",
    "FAIL": "失败",
    "BLOCKED": "受阻",
    "STALE": "内容已过期，需要重新生成或复审",
    "REVISION-REQUIRED": "需要重新审查方案",
    "NOT-APPLICABLE": "不适用",
    "NOT-EVALUATED": "尚未评估",
    "ACCEPTED-CURRENT": "用户接受当前控制与回退",
    "USER-METHOD": "已采用用户补充的处理方法",
    "REJECTED-CONTROL": "用户不接受当前处理方法",
    "UNASKED": "尚未询问",
    "ASKED": "已询问，等待回答",
    "ANSWERED": "用户已回答",
    "UNKNOWN": "用户暂不清楚，按风险跟踪",
    "UNAVAILABLE": "当前无法取得信息，按风险跟踪",
}
DIAGRAM_TYPE_LABELS = {
    "signal-chain": "横向信号链",
    "state-machine": "控制状态机",
    "power-tree": "分支电源树",
    "assembly": "整体装配框图",
}

RISK_LEVEL_TONE = {
    "R1": "r1", "R2": "r2", "R3": "r3", "R4": "r4",
}
RISK_LEVEL_LABEL = {
    "R1": "R1 · 低", "R2": "R2 · 中", "R3": "R3 · 高", "R4": "R4 · 严重",
}


def display_status(value: object) -> str:
    text = str(value)
    return STATUS_I18N.get(text, STATUS_I18N.get(text.upper(), text))


def slug(value: object) -> str:
    result = re.sub(r"[^a-z0-9]+", "-", str(value).lower()).strip("-")
    if not result:
        raise ValueError(f"cannot create filename slug from {value!r}")
    return result


def compact(value: Any) -> str:
    if value is None or value == "" or value == [] or value == {}:
        return "未知（需说明影响）"
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, dict):
        if {"value", "unit"}.issubset(value):
            condition = f"（{value.get('condition')}）" if value.get("condition") else ""
            return f"{value['value']} {value['unit']}{condition}"
        return "；".join(f"{key}: {compact(item)}" for key, item in value.items())
    if isinstance(value, list):
        return "；".join(compact(item) for item in value) or "未知（需说明影响）"
    return str(value)


def field(item: dict, aliases: str | tuple[str, ...]) -> Any:
    keys = (aliases,) if isinstance(aliases, str) else aliases
    for key in keys:
        value = item.get(key)
        if value is not None and value != "" and value != [] and value != {}:
            return value
    return None


def table(
    items: list[dict], columns: list[tuple[str | tuple[str, ...], str]]
) -> dict:
    return {
        "type": "table",
        "columns": columns,
        "rows": [
            [
                display_status(field(item, key))
                if key == "status" else compact(field(item, key))
                for key, _ in columns
            ]
            for item in items
        ],
    }


def projected_table(labels: list[str], rows: list[list[object]]) -> dict:
    return {
        "type": "table",
        "columns": [(f"column_{index}", label) for index, label in enumerate(labels)],
        "rows": [[compact(value) for value in row] for row in rows],
    }


def validate_diagrams(state: dict) -> list[dict]:
    diagrams = state.get("diagrams")
    if not isinstance(diagrams, dict):
        raise ValueError("signal-solution requires structured diagrams")
    result: list[dict] = []
    for diagram_id, default_title in MANDATORY_DIAGRAMS.items():
        diagram = diagrams.get(diagram_id)
        if not isinstance(diagram, dict):
            raise ValueError(f"missing mandatory diagram: {diagram_id}")
        nodes, edges = diagram.get("nodes"), diagram.get("edges")
        if not isinstance(nodes, list) or len(nodes) < 2:
            raise ValueError(f"{diagram_id} requires at least two nodes")
        if not isinstance(edges, list) or not edges:
            raise ValueError(f"{diagram_id} requires at least one edge")
        node_ids = {node.get("id") for node in nodes if isinstance(node, dict)}
        if None in node_ids or len(node_ids) != len(nodes):
            raise ValueError(f"{diagram_id} node ids must be present and unique")
        for node in nodes:
            if not field(node, ("label", "text", "name")):
                raise ValueError(f"{diagram_id} node {node.get('id')} lacks label")
        for edge in edges:
            if edge.get("from") not in node_ids or edge.get("to") not in node_ids:
                raise ValueError(f"{diagram_id} edge references an unknown node")
        diagram_type = diagram.get("diagram_type")
        if diagram_type not in DIAGRAM_TYPE_LABELS:
            raise ValueError(f"{diagram_id} lacks a supported diagram_type")
        if diagram.get("direction") not in {"LR", "TB"}:
            raise ValueError(f"{diagram_id} lacks a valid direction")
        if diagram.get("layout") not in {"auto", "layered", "radial"}:
            raise ValueError(f"{diagram_id} lacks a valid layout")
        if diagram.get("topology_kind") not in {
            "linear", "branched", "cyclic", "tree", "wiring", "assembly",
        }:
            raise ValueError(f"{diagram_id} lacks a valid topology_kind")
        if not isinstance(diagram.get("branching_required"), bool):
            raise ValueError(f"{diagram_id} branching_required must be boolean")
        if any(not node.get("node_style") for node in nodes):
            raise ValueError(f"{diagram_id} contains a node without node_style")
        if any(not edge.get("edge_style") for edge in edges):
            raise ValueError(f"{diagram_id} contains an edge without edge_style")
        result.append({
            "type": "diagram",
            "id": diagram_id,
            "title": diagram.get("title") or default_title,
            "nodes": nodes,
            "edges": edges,
            "diagram_type": diagram_type,
            "direction": diagram["direction"],
            "layout": diagram["layout"],
            "topology_kind": diagram["topology_kind"],
            "branching_required": diagram["branching_required"],
            "branch_reason": diagram.get("branch_reason"),
            "highlight_path_ids": diagram.get("highlight_path_ids", []),
        })
    return result


def common_sections(state: dict) -> list[dict]:
    problem = state.get("problem", {})
    return [{
        "title": "状态摘要",
        "type": "kv",
        "items": [
            ("阶段", display_status(state.get("user_phase"))),
            ("活动架构", state.get("active_architecture_id")),
            ("候选树修订", state.get("candidate_tree_revision")),
            ("状态修订", state.get("state_revision")),
            ("题面二次确认", problem.get("confirmed")),
        ],
    }, {
        "title": "状态与编号说明",
        "type": "kv",
        "items": [
            ("条件可行", "方案按当前预算成立，但必须完成绑定的早期验证"),
            ("开放风险", "风险仍在跟踪，且已有负责人、验证方法与回退"),
            ("R3 风险", "可能影响基本功能或主路线，冻结前必须与用户协同确认"),
            ("代理证据", "资料未完全覆盖本题工况，只能近似判断，需早期验证"),
            ("ADC / DMA", "模数转换器 / 直接存储器访问"),
            ("IF / LO", "中频 / 本地振荡信号"),
            ("内部编号", "仅用于机器追踪；正文优先显示工程含义"),
        ],
    }]


def requirement_rows(state: dict) -> list[list[object]]:
    signal_nodes = {
        item.get("id"): item
        for item in state.get("signal_chain_audit", {}).get("nodes", [])
    }
    platforms = {
        item.get("id"): item
        for item in state.get("software_resource_audit", {}).get("platforms", [])
    }
    functions = {
        item.get("requirement_id"): item
        for item in state.get("function_audit", {}).get("items", [])
    }
    risks = {item.get("id"): item for item in scoped_risks(state)}
    tasks = {item.get("id"): item for item in state.get("tasks", [])}
    rows: list[list[object]] = []
    for requirement in state.get("problem", {}).get("requirements", []):
        requirement_id = requirement.get("id")
        trace = requirement.get("trace", {})
        function = functions.get(requirement_id, {})
        implementation = (
            function.get("function_loop")
            or trace.get("function")
            or "按系统功能闭环实现"
        )
        component_labels: list[str] = []
        for identifier in (
            trace.get("hardware_ids") or [trace.get("hardware")]
        ):
            node = signal_nodes.get(identifier, {})
            label = field(node, ("name", "label", "role", "transfer_relation"))
            if label:
                component_labels.append(compact(label))
        for identifier in (
            trace.get("software_ids") or [trace.get("software")]
        ):
            platform = platforms.get(identifier, {})
            label = field(platform, ("part_number", "role", "name"))
            if label:
                component_labels.append(compact(label))
        risk_notes = []
        for risk_id in trace.get("risk_ids", []):
            risk = risks.get(risk_id)
            if risk:
                risk_notes.append(compact(field(
                    risk, ("description", "text", "impact")
                )))
        acceptance_id = trace.get("acceptance_task_id")
        acceptance = tasks.get(acceptance_id, {})
        acceptance_text = field(
            acceptance,
            ("acceptance", "acceptance_limit", "method", "title", "description"),
        ) or function.get("acceptance") or "按题面测试条件验收"
        confidence = display_status(function.get("status") or "NOT-EVALUATED")
        rows.append([
            field(requirement, ("description", "text", "requirement")),
            implementation,
            component_labels or "见对应信号链与软件资源章节",
            confidence,
            risk_notes or "当前无活动风险",
            acceptance_text,
        ])
    return rows


def risk_rows(state: dict) -> list[list[object]]:
    rows = []
    for risk in scoped_risks(state):
        collaboration = display_status(
            risk.get("collaboration_status", "UNASKED")
        )
        user_note = risk.get("user_mitigation_note") or "尚待用户协同确认"
        rows.append([
            field(risk, ("description", "text", "impact")),
            risk.get("level"),
            field(risk, ("mitigation", "verification_method")),
            field(risk, ("fallback", "rollback")),
            collaboration,
            user_note,
            display_status(risk.get("status")),
        ])
    return rows


def team_name_map(state: dict) -> dict[str, str]:
    result: dict[str, str] = {}
    for member in state.get("team", {}).get("members", []):
        identifier = str(member.get("id", ""))
        name = member.get("name") or identifier
        if identifier:
            result[identifier] = f"{name}（{identifier}）"
    return result


def resolve_list(
    values: object, items: list[dict], aliases: tuple[str, ...]
) -> object:
    if not isinstance(values, list):
        return values
    lookup = {item.get("id"): item for item in items if item.get("id")}
    resolved = []
    for value in values:
        item = lookup.get(value)
        if item:
            resolved.append(
                field(item, aliases) or display_status(item.get("status"))
            )
        elif not re.match(r"^[A-Z]+(?:-[A-Z0-9]+)+$", str(value)):
            resolved.append(value)
    return resolved or "无"


def solution_sections(state: dict) -> list[dict]:
    active_id = state.get("active_architecture_id")
    board = state.get("confirmation_board", {})
    requirements = state.get("problem", {}).get("requirements", [])
    basic_count = sum(1 for item in requirements if item.get("is_basic") is True)
    advanced_count = len(requirements) - basic_count
    task_lookup = {
        item.get("id"): item for item in state.get("tasks", []) if item.get("id")
    }
    early_tasks = [
        task_lookup[item_id]
        for item_id in board.get("early_verification_task_ids", [])
        if item_id in task_lookup
    ][:5]
    open_risks = [
        risk for risk in scoped_risks(state)
        if str(risk.get("status", "")).upper()
        not in {"CLOSED", "DONE", "VERIFIED", "ACCEPTED", "PASS"}
    ]

    # ── Section 0: Compact summary (≤6 lines) ──
    summary_card = {"title": "方案摘要", "type": "kv", "items": [
        ("结论", board.get("one_line_conclusion")),
        ("主信号链", board.get("main_signal_chain")),
        ("基础项/发挥项", f"{basic_count} 基础 / {advanced_count} 发挥"),
        ("早期验证", f"{len(early_tasks)} 项"),
        ("开放风险", f"{len(open_risks)} 项"),
        ("确认语", board.get("risk_confirmation_statement")),
    ]}

    # ── Section 1-4: Diagrams (4 types) ──
    diagram_group = {"title": "工程图", "type": "diagram-group",
                     "diagrams": validate_diagrams(state)}

    # ── Section 5: Signal chain budget (enhanced with chip model + characteristics) ──
    signal_nodes = state.get("signal_chain_audit", {}).get("nodes", [])
    chain_rows = []
    for index, item in enumerate(signal_nodes):
        chain_rows.append([
            field(item, ("name", "label", "role"))
            or f"信号处理第 {index + 1} 级",
            field(item, ("chip_model", "chip", "part_number", "component"))
            or "未指定",
            field(item, ("chip_characteristics", "characteristics", "specs"))
            or "需补充",
            item.get("stage_role"),
            item.get("input_level") or item.get("input_range"),
            field(item, ("transfer_relation", "transfer", "transfer_kind"))
            or field(item.get("transfer", {}), ("expression", "kind"))
            or "未指定",
            item.get("direct_output"),
            item.get("downstream_target"),
            item.get("gain_gap"),
            item.get("gain_gap", {}).get("assigned_stage_id")
            if isinstance(item.get("gain_gap"), dict) else None,
            display_status(item.get("status")),
        ])

    chain_budget = {
        "title": "信号链核算",
        **projected_table(
            [
                "处理级", "芯片型号", "芯片关键特性", "角色",
                "输入", "传递关系", "直接输出", "下游目标",
                "缺口", "责任级", "结论",
            ],
            chain_rows,
        ),
    }

    # ── Section 6: Critical calculations ──
    calculations = {
        "title": "关键计算",
        "type": "calculations",
        "items": state.get("signal_chain_audit", {}).get(
            "critical_calculations", []
        ),
    }

    # ── Section 7: Power tree ──
    power_tree = {
        "title": "电源树",
        **table(state.get("power_tree", {}).get("rails", []), [
            (("name", "source"), "电源轨"), ("target_voltage", "目标电压"),
            ("peak_current", "峰值电流"), ("current_limit", "限流"),
            ("voltage_margin", "电压裕量"), ("status", "结论"),
        ]),
    }

    # ── Section 8: Power budget ──
    power_budget = {
        "title": "电源树核算",
        **table(state.get("power_tree", {}).get("operating_conditions", []), [
            ("name", "工况"), ("input_current", "入口电流"),
            ("rail_loads", "各轨负载"), ("ripple_target", "纹波目标"),
            ("startup_sequence", "启动顺序"), ("status", "结论"),
        ]),
    }

    # ── Section 9: Risk analysis ──
    risk_analysis = {
        "title": "风险分析",
        **projected_table(
            ["风险", "等级", "控制", "回退", "用户补充", "最早验证", "状态"],
            [[field(item, ("description", "text", "impact")), item.get("level"),
              field(item, ("mitigation", "control")),
              field(item, ("fallback", "rollback")),
              item.get("user_mitigation_note") or "无用户补充",
              field(item, ("earliest_verification", "deadline"))
              or ("已完成" if str(item.get("status", "")).upper()
                  in {"CLOSED", "DONE", "VERIFIED", "ACCEPTED", "PASS"}
                  else "实施开始后立即验证"),
              display_status(item.get("status"))] for item in scoped_risks(state)],
        ),
    }

    return [
        summary_card,
        diagram_group,
        chain_budget,
        calculations,
        power_tree,
        power_budget,
        risk_analysis,
    ]


def action_sections(state: dict) -> list[dict]:
    members = team_name_map(state)
    task_lookup = {
        item.get("id"): item for item in state.get("tasks", []) if item.get("id")
    }
    task_rows = []
    for task in state.get("tasks", []):
        owner = str(task.get("owner", ""))
        task_rows.append([
            field(task, ("title", "text", "description", "goal")) or "任务工作包",
            members.get(owner, owner or "待分配"),
            task.get("deadline"),
            [
                field(task_lookup.get(identifier, {}), (
                    "title", "text", "description", "goal",
                )) or "前置工作包"
                for identifier in task.get("dependency_ids", [])
            ] or "无前置依赖",
            field(task, ("acceptance", "acceptance_limit", "method")),
            display_status(task.get("status")),
        ])
    action_risk_rows = []
    for risk in scoped_risks(state):
        owner = str(risk.get("owner", ""))
        action_risk_rows.append([
            field(risk, ("description", "text", "impact")),
            members.get(owner, owner or "待分配"),
            risk.get("deadline"),
            risk.get("verification_method"),
            field(risk, ("fallback", "rollback")),
            display_status(risk.get("status")),
        ])
    return common_sections(state) + [
        {"title": "倒计时与里程碑", "type": "kv",
         "items": list(state.get("contest_clock", {}).items())},
        {
            "title": "三人分工",
            **projected_table(
                ["队员", "专长"],
                [
                    [
                        f"{member.get('name')}（{member.get('id')}）",
                        member.get("expertise"),
                    ]
                    for member in state.get("team", {}).get("members", [])
                ],
            ),
        },
        {
            "title": "当前任务",
            **projected_table(
                ["任务", "负责人", "DDL", "依赖", "验收", "状态"],
                task_rows,
            ),
        },
        {
            "title": "阻塞、采购与止损",
            **projected_table(
                ["事项", "负责人", "DDL", "验证", "回退", "状态"],
                action_risk_rows,
            ),
        },
        {
            "title": "验证矩阵",
            **projected_table(
                ["验证项目", "负责人", "DDL", "方法", "通过条件", "状态"],
                [
                    [
                        field(item, ("title", "description", "method"))
                        or "验证项目",
                        members.get(str(item.get("owner", "")),
                                    item.get("owner") or "待分配"),
                        item.get("deadline"), item.get("method"),
                        item.get("acceptance_limit"),
                        display_status(item.get("status")),
                    ]
                    for item in state.get("verification_matrix", [])
                ],
            ),
        },
    ]


def software_sections(state: dict) -> list[dict]:
    return common_sections(state) + [
        {
            "title": "平台资源预算",
            **table(
                state.get("software_resource_audit", {}).get("platforms", []),
                [
                    ("part_number", "器件"), ("role", "用途"), ("adc", "ADC"),
                    ("timers", "定时器"), ("dma", "DMA"), ("memory", "存储"),
                    ("interfaces", "接口"), ("compute_margin", "计算裕量"),
                ],
            ),
        },
        {
            "title": "功能闭环与软硬件边界",
            **projected_table(
                ["要求", "闭环", "硬件与软件责任", "当前把握", "风险", "验收"],
                requirement_rows(state),
            ),
        },
        {"title": "软件决策记录", "type": "pre", "value": state.get("software", {})},
    ]


def operation_sections(state: dict) -> list[dict]:
    return common_sections(state) + [
        {
            "title": "本机交互状态机",
            **table(state.get("interaction_state_machine", {}).get("states", []), [
                ("display", "界面状态"), ("input", "输入"), ("output", "输出"),
                ("allowed_actions", "操作"),
                ("timeout", "超时"), ("fallback", "异常回退"),
            ]),
        },
        {
            "title": "验收与异常处理",
            **table(state.get("acceptance_records", []), [
                ("input_conditions", "输入条件"), ("result", "结果"),
                ("date", "日期"), ("executor", "执行人"),
            ]),
        },
    ]


def sections_for(state: dict, kind: str) -> list[dict]:
    return {
        "signal-solution": solution_sections,
        "action-guide": action_sections,
        "software-design-guide": software_sections,
        "operation-manual": operation_sections,
    }[kind](state)


def md_table(columns: list[tuple[object, str]], rows: list[list[str]]) -> str:
    labels = [label for _, label in columns]
    safe = lambda value: str(value).replace("|", "\\|").replace("\n", "<br>")
    lines = [
        "| " + " | ".join(labels) + " |",
        "| " + " | ".join("---" for _ in labels) + " |",
    ]
    lines.extend(
        ("| " + " | ".join(safe(cell) for cell in row) + " |" for row in rows)
        if rows else ["| " + " | ".join("暂无条目" for _ in labels) + " |"]
    )
    return "\n".join(lines)


def mermaid(diagram: dict) -> str:
    node_id = lambda value: "N_" + re.sub(r"[^A-Za-z0-9_]", "_", str(value))
    lines = ["```mermaid", f"flowchart {diagram.get('direction', 'LR')}"]
    for node in diagram["nodes"]:
        label = compact(field(node, ("label", "text", "name"))).replace('"', "'")
        lines.append(f'  {node_id(node["id"])}["{label}"]')
    for edge in diagram["edges"]:
        label = compact(field(edge, ("label", "condition")))
        connector = (
            f' -->|"{label.replace(chr(34), chr(39))}" '
            if label != "未知（需说明影响）" else " --> "
        )
        lines.append(f"  {node_id(edge['from'])}{connector}{node_id(edge['to'])}")
    return "\n".join(lines + ["```"])


def calculation_md(items: list[dict]) -> str:
    if not items:
        return "- 暂无关键计算"
    lines: list[str] = []
    for item in items:
        lines.extend([
            f"### {compact(item.get('title'))}",
            f"- 证据等级：{compact(item.get('evidence_type'))}",
            f"- 冻结影响：{compact(item.get('freeze_impact'))}",
        ])
        if item.get("gap_db") is not None:
            lines.append(f"- 尚缺增益：{item['gap_db']} dB")
        for step in item.get("steps", []):
            lines.append(
                f"1. **{compact(step.get('label'))}**："
                f"`{compact(step.get('expression'))}` → "
                f"{compact(step.get('result'))}；证据："
                f"{compact(step.get('evidence_type'))}"
            )
        lines.append("")
    return "\n".join(lines)


def render_md(state: dict, kind: str, sections: list[dict], fingerprint: str) -> str:
    project = state["project"]
    lines = [
        f"# {TITLES[kind]}", "",
        f"<!-- ti-cup-schema:{SCHEMA_VERSION} state-revision:{state['state_revision']} "
        f"candidate-revision:{state['candidate_tree_revision']} "
        f"content-fingerprint:{fingerprint} -->", "",
        f"> 项目：TI CUP {project['year']} {project['problem']}；"
        f"生成状态：{display_status(state.get('user_phase'))}。"
        "本文件由项目唯一状态生成。", "",
    ]
    for section in sections:
        lines.extend([f"## {section['title']}", ""])
        if section["type"] == "kv":
            items = section.get("items", [])
            lines.extend(
                (f"- {key}：{compact(value)}" for key, value in items)
                if items else ["- 暂无条目"]
            )
        elif section["type"] == "table":
            lines.append(md_table(section["columns"], section["rows"]))
        elif section["type"] == "diagram-group":
            for diagram in section["diagrams"]:
                lines.extend([
                    f"### {diagram['title']}",
                    f"<!-- diagram:{diagram['id']} -->", "", mermaid(diagram), "",
                ])
        elif section["type"] == "calculations":
            lines.append(calculation_md(section.get("items", [])))
        else:
            lines.extend([
                "```json",
                json.dumps(section.get("value"), ensure_ascii=False, indent=2),
                "```",
            ])
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _topology_metrics(diagram: dict) -> tuple[dict[str, int], dict[str, int], int]:
    node_ids = [str(node["id"]) for node in diagram["nodes"]]
    incoming = {identifier: 0 for identifier in node_ids}
    outgoing = {identifier: 0 for identifier in node_ids}
    for edge in diagram["edges"]:
        source, target = str(edge["from"]), str(edge["to"])
        if source != target:
            outgoing[source] += 1
            incoming[target] += 1
    branch_count = sum(value > 1 for value in incoming.values()) + sum(
        value > 1 for value in outgoing.values()
    )
    return incoming, outgoing, branch_count


def _layered_depths(diagram: dict) -> dict[str, int]:
    """Assign longest-path ranks while tolerating explicit feedback edges."""
    node_ids = [str(node["id"]) for node in diagram["nodes"]]
    order_index = {identifier: index for index, identifier in enumerate(node_ids)}
    outgoing: dict[str, list[str]] = {identifier: [] for identifier in node_ids}
    indegree = {identifier: 0 for identifier in node_ids}
    for edge in diagram["edges"]:
        source, target = str(edge["from"]), str(edge["to"])
        if source == target:
            continue
        outgoing[source].append(target)
        indegree[target] += 1
    queue = sorted(
        (identifier for identifier in node_ids if indegree[identifier] == 0),
        key=order_index.get,
    )
    depths = {identifier: 0 for identifier in queue}
    visited: list[str] = []
    while queue:
        source = queue.pop(0)
        visited.append(source)
        for target in sorted(outgoing[source], key=order_index.get):
            depths[target] = max(depths.get(target, 0), depths[source] + 1)
            indegree[target] -= 1
            if indegree[target] == 0:
                queue.append(target)
                queue.sort(key=order_index.get)
    # Cyclic remnants keep their authored order after the acyclic backbone.
    next_depth = max(depths.values(), default=-1) + 1
    for identifier in node_ids:
        if identifier not in visited:
            depths.setdefault(identifier, next_depth)
            next_depth += 1
    for node in diagram["nodes"]:
        rank = node.get("rank")
        if isinstance(rank, int) and rank >= 0:
            depths[str(node["id"])] = rank
    return depths


def _reduce_crossings(
    diagram: dict, depths: dict[str, int]
) -> dict[str, list[dict]]:
    """Sugiyama-inspired barycenter crossing reduction."""
    nodes = diagram["nodes"]
    node_ids = [str(node["id"]) for node in nodes]
    node_map = {str(node["id"]): node for node in nodes}
    authored_order = {nid: i for i, nid in enumerate(node_ids)}

    groups: dict[int, list[str]] = {}
    for nid in node_ids:
        groups.setdefault(depths[nid], []).append(nid)
    for group in groups.values():
        group.sort(key=lambda n: (str(node_map[n].get("lane", "")), authored_order[n]))

    outgoing: dict[str, list[str]] = {nid: [] for nid in node_ids}
    incoming: dict[str, list[str]] = {nid: [] for nid in node_ids}
    for edge in diagram["edges"]:
        s, t = str(edge["from"]), str(edge["to"])
        outgoing[s].append(t)
        incoming[t].append(s)

    sorted_depths = sorted(groups.keys())
    pos_map: dict[str, float] = {}

    for d in sorted_depths:
        group = groups[d]
        if d > 0 and any(incoming[n] for n in group):
            def bary_down(nid, inc=incoming):
                upper = inc[nid]
                if not upper:
                    return authored_order[nid]
                return sum(pos_map.get(u, 0) for u in upper) / len(upper)
            group.sort(key=lambda n: (
                str(node_map[n].get("lane", "")),
                bary_down(n),
            ))
        for i, nid in enumerate(group):
            pos_map[nid] = float(i)

    for d in reversed(sorted_depths):
        group = groups[d]
        if d < max(sorted_depths) and any(outgoing[n] for n in group):
            def bary_up(nid, out=outgoing):
                lower = out[nid]
                if not lower:
                    return pos_map.get(nid, authored_order[nid])
                return sum(pos_map.get(l, 0) for l in lower) / len(lower)
            group.sort(key=lambda n: (
                str(node_map[n].get("lane", "")),
                bary_up(n),
            ))
        for i, nid in enumerate(group):
            pos_map[nid] = float(i)

    for d in sorted_depths:
        group = groups[d]
        if d > 0 and any(incoming[n] for n in group):
            def bary_final(nid, inc=incoming):
                upper = inc[nid]
                if not upper:
                    return pos_map.get(nid, authored_order[nid])
                return sum(pos_map.get(u, 0) for u in upper) / len(upper)
            group.sort(key=lambda n: (
                str(node_map[n].get("lane", "")),
                bary_final(n),
            ))
        for i, nid in enumerate(group):
            pos_map[nid] = float(i)

    result: dict[int, list[dict]] = {}
    for d in sorted_depths:
        result[d] = [node_map[nid] for nid in groups[d]]
    return result


def _diagram_layout(diagram: dict) -> tuple[int, int, dict[str, tuple[float, float]]]:
    nodes = diagram["nodes"]
    diagram_type = diagram["diagram_type"]
    node_w, node_h = 168, 78

    # ── Adaptive node width based on longest label ──
    max_label_len = 0
    for node in nodes:
        label = compact(field(node, ("label", "text", "name")))
        max_label_len = max(max_label_len, len(str(label)))
    if max_label_len > 12:
        node_w = min(240, max(168, int(max_label_len * 13)))

    layout = diagram.get("layout", "auto")

    # ── State machine: proper circle (not flattened ellipse) ──
    if diagram_type == "state-machine" and layout != "layered":
        count = max(len(nodes), 1)
        width, height = max(900, count * 180), max(420, count * 130)
        radius_x = min(width * .33, 270)
        radius_y = min(radius_x, 160)
        center_x, center_y = width / 2, height / 2
        positions = {}
        for index, node in enumerate(nodes):
            angle = -1.5708 + 6.2832 * index / count
            positions[str(node["id"])] = (
                center_x + radius_x * math.cos(angle) - node_w / 2,
                center_y + radius_y * math.sin(angle) - node_h / 2,
            )
        return width, height, positions

    # ── Power tree: dedicated top-down tree layout ──
    if diagram_type == "power-tree":
        return _power_tree_layout(diagram, node_w, node_h)

    depths = _layered_depths(diagram)
    max_depth = max(depths.values(), default=0)

    # ── Crossing reduction via barycenter heuristic ──
    groups = _reduce_crossings(diagram, depths)

    max_group = max((len(group) for group in groups.values()), default=1)
    horizontal = diagram.get("direction", "LR") == "LR"

    # ── Adaptive spacing based on edge density ──
    edge_count_between: dict[int, int] = {}
    for edge in diagram["edges"]:
        s, t = str(edge["from"]), str(edge["to"])
        d_s, d_t = depths.get(s, 0), depths.get(t, 0)
        gap = min(d_s, d_t)
        edge_count_between[gap] = edge_count_between.get(gap, 0) + 1
    max_edge_density = max(edge_count_between.values(), default=1)

    rank_gap = max(226, node_w + 58 + max_edge_density * 4)
    lane_gap = max(118, node_h + 44 + max_edge_density * 4)
    margin = 54

    # ── Feedback channel reservation ──
    feedback_edges = [
        edge for edge in diagram["edges"]
        if depths.get(str(edge["to"]), 0) <= depths.get(str(edge["from"]), 0)
        and str(edge["from"]) != str(edge["to"])
    ]
    feedback_channel_height = len(feedback_edges) * 30 if feedback_edges else 0

    if horizontal:
        width = max(900, margin * 2 + node_w + max_depth * rank_gap)
        height = max(300, margin * 2 + max_group * lane_gap + feedback_channel_height)
    else:
        width = max(900, margin * 2 + max_group * (node_w + 44))
        height = max(420, margin * 2 + node_h + max_depth * lane_gap + feedback_channel_height)

    positions: dict[str, tuple[float, float]] = {}
    for depth, group in groups.items():
        if horizontal:
            x = margin + depth * rank_gap
            group_height = (len(group) - 1) * lane_gap
            start_y = height / 2 - group_height / 2 - node_h / 2 - feedback_channel_height / 2
            for row, node in enumerate(group):
                positions[str(node["id"])] = (x, start_y + row * lane_gap)
        else:
            y = margin + depth * lane_gap
            group_width = (len(group) - 1) * (node_w + 44)
            start_x = width / 2 - group_width / 2 - node_w / 2
            for column, node in enumerate(group):
                positions[str(node["id"])] = (
                    start_x + column * (node_w + 44), y
                )
    return width, height, positions


def _power_tree_layout(
    diagram: dict, node_w: int, node_h: int
) -> tuple[int, int, dict[str, tuple[float, float]]]:
    """Dedicated top-down tree layout for power trees."""
    nodes = diagram["nodes"]
    node_ids = [str(node["id"]) for node in nodes]

    # Build parent -> children mapping
    children: dict[str, list[str]] = {nid: [] for nid in node_ids}
    parent: dict[str, str | None] = {nid: None for nid in node_ids}
    for edge in diagram["edges"]:
        s, t = str(edge["from"]), str(edge["to"])
        children[s].append(t)
        parent[t] = s

    # Find roots
    roots = [nid for nid in node_ids if parent[nid] is None]

    # Compute subtree widths recursively
    subtree_width: dict[str, int] = {}

    def compute_width(nid: str) -> int:
        kids = children[nid]
        if not kids:
            subtree_width[nid] = 1
            return 1
        total = sum(compute_width(k) for k in kids)
        subtree_width[nid] = max(1, total)
        return subtree_width[nid]

    for r in roots:
        compute_width(r)

    # Assign positions top-down
    lane_gap_x = node_w + 44
    rank_gap_y = node_h + 56
    margin = 54
    positions: dict[str, tuple[float, float]] = {}
    x_counter = [0]

    def assign_pos(nid: str, depth: int) -> int:
        kids = children[nid]
        if not kids:
            x = margin + x_counter[0] * lane_gap_x
            positions[nid] = (x, margin + depth * rank_gap_y)
            x_counter[0] += 1
            return x + node_w / 2

        kid_centers = []
        for k in kids:
            kc = assign_pos(k, depth + 1)
            kid_centers.append(kc)

        center_x = sum(kid_centers) / len(kid_centers)
        positions[nid] = (center_x - node_w / 2, margin + depth * rank_gap_y)
        return center_x

    for r in roots:
        assign_pos(r, 0)

    max_x = max((p[0] + node_w for p in positions.values()), default=900)
    max_y = max((p[1] + node_h for p in positions.values()), default=420)
    width = max(900, int(max_x + margin))
    height = max(420, int(max_y + margin))
    return width, height, positions


def _svg_label(label: str, x: float, y: float) -> str:
    clean = label.strip()
    chunks = [clean[index:index + 12] for index in range(0, len(clean), 12)][:3]
    start_y = y - (len(chunks) - 1) * 9
    return "".join(
        f'<tspan x="{x:.1f}" y="{start_y + index * 20:.1f}">'
        f"{html.escape(chunk)}</tspan>"
        for index, chunk in enumerate(chunks)
    )


def html_diagram(diagram: dict) -> str:
    node_h = 78
    # Adaptive node width matching _diagram_layout
    max_label_len = 0
    for node in diagram["nodes"]:
        label = compact(field(node, ("label", "text", "name")))
        max_label_len = max(max_label_len, len(str(label)))
    node_w = min(240, max(168, int(max_label_len * 13))) if max_label_len > 12 else 168
    width, height, positions = _diagram_layout(diagram)
    prefix = re.sub(r"[^A-Za-z0-9]", "-", diagram["id"])
    markers = "".join(
        f'<marker id="{prefix}-arrow-{style}" viewBox="0 0 10 10" '
        'refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
        f'<path d="M 0 0 L 10 5 L 0 10 z" class="arrow-{style}"/></marker>'
        for style in ("signal", "control", "power", "ground", "measurement", "fallback")
    )
    _, _, branch_count = _topology_metrics(diagram)
    edge_svg = []
    edge_text = []

    # Identify feedback edges for dedicated channel routing
    depths_cache = _layered_depths(diagram)
    feedback_edges = []
    forward_edges = []
    for edge in diagram["edges"]:
        source_id, target_id = str(edge["from"]), str(edge["to"])
        d_s = depths_cache.get(source_id, 0)
        d_t = depths_cache.get(target_id, 0)
        if d_t <= d_s and source_id != target_id:
            feedback_edges.append(edge)
        else:
            forward_edges.append(edge)

    # Distribute forward edge bend points to avoid overlap
    bend_offset_map: dict[tuple[str, str], float] = {}
    gap_groups: dict[int, list] = {}
    for edge in forward_edges:
        d_s = depths_cache.get(str(edge["from"]), 0)
        gap = min(d_s, depths_cache.get(str(edge["to"]), 0))
        gap_groups.setdefault(gap, []).append(edge)
    for gap, edges in gap_groups.items():
        for i, edge in enumerate(edges):
            offset = (i - (len(edges) - 1) / 2) * 24
            bend_offset_map[(str(edge["from"]), str(edge["to"]))] = offset

    feedback_index: dict[str, int] = {}
    for i, edge in enumerate(feedback_edges):
        feedback_index[f"{edge['from']}->{edge['to']}"] = i

    all_edges = forward_edges + feedback_edges
    for edge in all_edges:
        source_id, target_id = str(edge["from"]), str(edge["to"])
        sx, sy = positions[source_id]
        tx, ty = positions[target_id]
        style = str(edge.get("edge_style", "signal"))
        if style not in {
            "signal", "control", "power", "ground", "measurement", "fallback"
        }:
            style = "signal"
        if diagram.get("direction") == "TB":
            start = (sx + node_w / 2, sy + node_h)
            end = (tx + node_w / 2, ty)
        else:
            start = (sx + node_w, sy + node_h / 2)
            end = (tx, ty + node_h / 2)
        is_feedback = edge in feedback_edges
        if source_id == target_id:
            path = (
                f"M {sx + node_w * .72:.1f} {sy:.1f} "
                f"C {sx + node_w + 56:.1f} {sy - 70:.1f}, "
                f"{sx + node_w + 56:.1f} {sy + node_h + 70:.1f}, "
                f"{sx + node_w * .72:.1f} {sy + node_h:.1f}"
            )
            label_x, label_y = sx + node_w + 42, sy + node_h / 2
        elif is_feedback and diagram.get("direction") != "TB":
            # Feedback channel above the main flow
            fi = feedback_index[f"{edge['from']}->{edge['to']}"]
            channel_y = min(sy, ty) - 36 - fi * 30
            path = (
                f"M {start[0]:.1f} {start[1]:.1f} "
                f"V {channel_y:.1f} H {end[0]:.1f} V {end[1]:.1f}"
            )
            label_x, label_y = (start[0] + end[0]) / 2, channel_y - 10
        elif is_feedback and diagram.get("direction") == "TB":
            fi = feedback_index[f"{edge['from']}->{edge['to']}"]
            channel_x = min(sx, tx) - 36 - fi * 30
            path = (
                f"M {start[0]:.1f} {start[1]:.1f} "
                f"H {channel_x:.1f} V {end[1]:.1f} H {end[0]:.1f}"
            )
            label_x, label_y = channel_x - 10, (start[1] + end[1]) / 2
        elif diagram.get("direction") == "TB":
            bend = (start[1] + end[1]) / 2
            if end[1] > start[1]:
                path = (
                    f"M {start[0]:.1f} {start[1]:.1f} "
                    f"V {bend:.1f} H {end[0]:.1f} V {end[1]:.1f}"
                )
            else:
                detour = min(start[0], end[0]) - 70
                path = (
                    f"M {start[0]:.1f} {start[1]:.1f} "
                    f"H {detour:.1f} V {end[1]:.1f} H {end[0]:.1f}"
                )
            label_x, label_y = (start[0] + end[0]) / 2, bend - 10
        else:
            offset = bend_offset_map.get((source_id, target_id), 0)
            bend = (start[0] + end[0]) / 2 + offset
            if end[0] > start[0]:
                path = (
                    f"M {start[0]:.1f} {start[1]:.1f} "
                    f"H {bend:.1f} V {end[1]:.1f} H {end[0]:.1f}"
                )
            else:
                detour = min(start[1], end[1]) - 64
                path = (
                    f"M {start[0]:.1f} {start[1]:.1f} "
                    f"V {detour:.1f} H {end[0]:.1f} V {end[1]:.1f}"
                )
            label_x, label_y = bend, (start[1] + end[1]) / 2 - 10
        label = compact(field(edge, ("label", "condition", "quantity", "action")))
        edge_svg.append(
            f'<path class="diagram-edge edge--{html.escape(style)}" d="{path}" '
            f'marker-end="url(#{prefix}-arrow-{html.escape(style)})"/>'
            f'<text class="edge-label" x="{label_x:.1f}" y="{label_y:.1f}">'
            f"{html.escape(label)}</text>"
        )
        source_label = compact(field(
            next(node for node in diagram["nodes"] if str(node["id"]) == source_id),
            ("label", "text", "name"),
        ))
        target_label = compact(field(
            next(node for node in diagram["nodes"] if str(node["id"]) == target_id),
            ("label", "text", "name"),
        ))
        edge_text.append(
            f"<li>{html.escape(source_label)} → {html.escape(target_label)}："
            f"{html.escape(label)}</li>"
        )
    node_svg = []
    for node in diagram["nodes"]:
        identifier = str(node["id"])
        x, y = positions[identifier]
        style = str(node.get("node_style", "default"))
        label = compact(field(node, ("label", "text", "name")))
        node_svg.append(
            f'<g class="diagram-node node--{html.escape(style)}" '
            f'data-node-id="{html.escape(identifier)}">'
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{node_w}" height="{node_h}" rx="13"/>'
            f'<text x="{x + node_w / 2:.1f}" y="{y + node_h / 2:.1f}" '
            f'text-anchor="middle">{_svg_label(label, x + node_w / 2, y + node_h / 2)}</text>'
            "</g>"
        )
    diagram_type = diagram["diagram_type"]
    layout_label = (
        "分层分支图" if branch_count else
        ("状态回路图" if diagram_type == "state-machine" else "工程流程图")
    )
    return (
        f'<article class="diagram-card" data-diagram-id="{html.escape(diagram["id"])}" '
        f'data-diagram-type="{html.escape(diagram_type)}" '
        f'data-layout="{html.escape("layered-branch" if branch_count else diagram.get("layout", "auto"))}" '
        f'data-branch-count="{branch_count}">'
        f'<div class="diagram-card__head"><h3>{html.escape(diagram["title"])}</h3>'
        f'<span>{html.escape(DIAGRAM_TYPE_LABELS[diagram_type])} · '
        f'{html.escape(layout_label)}</span></div>'
        '<div class="diagram-scroll-hint">横向滑动查看完整连接 →</div>'
        f'<div class="diagram-canvas"><svg viewBox="0 0 {width} {height}" '
        f'role="img" aria-labelledby="{prefix}-title {prefix}-desc">'
        f'<title id="{prefix}-title">{html.escape(diagram["title"])}</title>'
        f'<desc id="{prefix}-desc">节点通过带方向和工程量标签的连线构成。</desc>'
        f"<defs>{markers}</defs>{''.join(edge_svg)}{''.join(node_svg)}</svg></div>"
        f'<details class="diagram-text"><summary>查看文字连接说明</summary>'
        f"<ul>{''.join(edge_text)}</ul></details></article>"
    )


def status_cell(value: object) -> str:
    text = str(value)
    normalized = text.upper()
    if normalized in {"R1", "R2", "R3", "R4"}:
        return risk_level_cell(text)
    if normalized in {"PASS", "VERIFIED", "DONE", "CLOSED", "FROZEN"}:
        tone = "success"
    elif normalized in {
        "CONDITIONAL", "RISK-FROZEN", "IN-PROGRESS", "VERIFYING",
        "READY", "NOT-STARTED",
    }:
        tone = "warning"
    elif normalized in {"FAIL", "BLOCKED", "STALE", "REVISION-REQUIRED"}:
        tone = "danger"
    elif "PROXY" in normalized or normalized == "ALLOCATED":
        tone = "proxy"
    else:
        translated = display_status(text)
        return html.escape(translated)
    translated = display_status(text)
    return (
        f'<span class="status-pill status--{tone}" title="{html.escape(text)}">'
        f"{html.escape(translated)}</span>"
    )


def risk_level_cell(level: object) -> str:
    text = str(level).upper().strip()
    tone = RISK_LEVEL_TONE.get(text)
    if not tone:
        return html.escape(str(level))
    label = RISK_LEVEL_LABEL.get(text, text)
    return (
        f'<span class="risk-level-pill risk-level--{tone}" '
        f'title="{html.escape(text)}">{html.escape(label)}</span>'
    )


def html_calculations(items: list[dict]) -> str:
    if not items:
        return '<p class="empty-state">暂无关键计算</p>'
    cards = []
    for item in items:
        gap = item.get("gap_db")
        gap_html = ""
        if gap is not None:
            tone = "danger" if float(gap) > 0 else "success"
            gap_html = (
                f'<div class="calculation-gap calculation-gap--{tone}">'
                f'尚缺增益 <strong>{html.escape(str(gap))} dB</strong></div>'
            )
        steps = "".join(
            '<li><div class="calculation-step__label">'
            f'{html.escape(compact(step.get("label")))}</div>'
            f'<code>{html.escape(compact(step.get("expression")))}</code>'
            f'<strong>{html.escape(compact(step.get("result")))}</strong>'
            f'<span class="evidence-badge">{html.escape(compact(step.get("evidence_type")))}</span>'
            '</li>'
            for step in item.get("steps", [])
        )
        cards.append(
            '<article class="calculation-card">'
            f'<header><h3>{html.escape(compact(item.get("title")))}</h3>'
            f'<span class="evidence-badge">{html.escape(compact(item.get("evidence_type")))}</span>'
            f'</header>{gap_html}<ol>{steps}</ol>'
            f'<footer>冻结影响：{html.escape(compact(item.get("freeze_impact")))}</footer>'
            '</article>'
        )
    return '<div class="calculation-grid">' + "".join(cards) + "</div>"


def section_anchor(index: int, title: str) -> str:
    del title
    return f"section-{index:02d}"


def metrics_for(state: dict, kind: str) -> list[tuple[str, str, str]]:
    basic = sum(
        item.get("is_basic") is True
        for item in state.get("problem", {}).get("requirements", [])
    )
    risk_source = (
        scoped_risks(state)
        if kind in {"signal-solution", "action-guide"}
        else state.get("risks", [])
    )
    open_risks = sum(
        str(item.get("status", "")).upper()
        not in {"CLOSED", "DONE", "VERIFIED", "ACCEPTED", "PASS"}
        for item in risk_source
    )
    if kind == "signal-solution":
        audit_count = sum(
            str(state.get(key, {}).get("status", "")).upper()
            in {"PASS", "CONDITIONAL", "NOT-APPLICABLE"}
            for key in (
                "signal_chain_audit", "power_tree", "interaction_state_machine",
                "function_audit", "software_resource_audit",
            )
        )
        return [
            ("基本要求", str(basic), "已建立追踪的基本项"),
            ("审计覆盖", f"{audit_count}/5", "硬件、软件与系统闭环"),
            ("开放风险", str(open_risks), "当前未关闭 R1–R4"),
            ("工程图", str(len(state.get("diagrams", {}))), "离线结构图"),
        ]
    if kind == "action-guide":
        active = sum(
            str(item.get("status", "")).upper()
            in {"READY", "IN-PROGRESS", "BLOCKED", "VERIFYING"}
            for item in state.get("tasks", [])
        )
        blocked = sum(
            str(item.get("status", "")).upper() == "BLOCKED"
            for item in state.get("tasks", [])
        )
        return [
            ("当前任务", str(active), "待推进工作包"),
            ("阻塞任务", str(blocked), "需要立即处理"),
            ("团队人数", str(len(state.get("team", {}).get("members", []))), "三人并行"),
            ("验证项目", str(len(state.get("verification_matrix", []))), "调试与验收"),
        ]
    if kind == "software-design-guide":
        return [
            ("计算平台", str(len(state.get("software_resource_audit", {}).get("platforms", []))), "MCU / FPGA"),
            ("功能闭环", str(len(state.get("function_audit", {}).get("items", []))), "责任映射"),
            ("接口数量", str(len(state.get("interfaces", []))), "控制与数据"),
            ("开放风险", str(open_risks), "含软件风险"),
        ]
    return [
        ("交互状态", str(len(state.get("interaction_state_machine", {}).get("states", []))), "本机操作"),
        ("验收记录", str(len(state.get("acceptance_records", []))), "测试证据"),
        ("验证项目", str(len(state.get("verification_matrix", []))), "整机测试"),
        ("基本要求", str(basic), "操作覆盖"),
    ]


def replace_tokens(template: str, values: dict[str, object]) -> str:
    result = template
    for key, value in values.items():
        result = result.replace("{{" + key + "}}", str(value))
    leftovers = re.findall(r"\{\{[A-Z0-9_]+\}\}", result)
    if leftovers:
        raise ValueError("unresolved template tokens: " + ",".join(sorted(set(leftovers))))
    return result


def render_html(state: dict, kind: str, sections: list[dict], fingerprint: str) -> str:
    blocks: list[str] = []
    navigation: list[str] = []
    for index, section in enumerate(sections, start=1):
        anchor = section_anchor(index, section["title"])
        navigation.append(
            f'<a href="#{anchor}"><span>{index:02d}</span> '
            f'{html.escape(section["title"])}</a>'
        )
        if section["type"] == "kv":
            body = '<dl class="facts">' + "".join(
                f'<div class="fact"><dt>{html.escape(str(key))}</dt>'
                f"<dd>{status_cell(compact(value))}</dd></div>"
                for key, value in section.get("items", [])
            ) + "</dl>"
        elif section["type"] == "table":
            headers = "".join(
                f"<th>{html.escape(label)}</th>" for _, label in section["columns"]
            )
            rows = section["rows"] or [["暂无条目"] * len(section["columns"])]
            row_html = "".join(
                "<tr>" + "".join(f"<td>{status_cell(cell)}</td>" for cell in row)
                + "</tr>" for row in rows
            )
            body = (
                f'<div class="table-wrap"><table><thead><tr>{headers}</tr></thead>'
                f"<tbody>{row_html}</tbody></table></div>"
            )
        elif section["type"] == "diagram-group":
            body = '<div class="diagram-grid">' + "".join(
                html_diagram(diagram) for diagram in section["diagrams"]
            ) + "</div>"
        elif section["type"] == "calculations":
            body = html_calculations(section.get("items", []))
        else:
            body = (
                f"<pre>{html.escape(json.dumps(section.get('value'), ensure_ascii=False, indent=2))}</pre>"
            )
        blocks.append(
            f'<section class="doc-section" id="{anchor}">'
            f'<div class="doc-section__head"><span class="doc-section__index">'
            f'{index:02d}</span><h2>{html.escape(section["title"])}</h2></div>'
            f"{body}</section>"
        )

    active = next(
        (
            item for item in state.get("architectures", [])
            if item.get("id") == state.get("active_architecture_id")
        ),
        {},
    )
    summary = compact(
        field(active, ("summary", "principle", "main_flow"))
        or "围绕当前候选架构整理工程事实、预算与风险。"
    )
    verdict = str(
        state.get("freeze_decision", {}).get("outcome")
        or active.get("status")
        or "ENGINEERING REVIEW"
    )
    if verdict == "NOT-EVALUATED":
        verdict = "工程审查草案"
    else:
        verdict = display_status(verdict)
    metrics = "".join(
        f'<article class="metric"><div class="metric__label">{html.escape(label)}</div>'
        f'<div class="metric__value">{html.escape(value)}</div>'
        f'<div class="metric__detail">{html.escape(detail)}</div></article>'
        for label, value, detail in metrics_for(state, kind)
    )
    metadata = "".join(
        f"<div><dt>{html.escape(label)}</dt><dd>{html.escape(str(value))}</dd></div>"
        for label, value in (
            ("活动架构", state.get("active_architecture_id") or "未选择"),
            ("候选修订", state.get("candidate_tree_revision")),
            ("状态修订", state.get("state_revision")),
            ("题面确认", "已确认" if state.get("problem", {}).get("confirmed") else "待确认"),
        )
    )
    active_tasks = [
        item for item in state.get("tasks", [])
        if str(item.get("status", "")).upper()
        in {"READY", "IN-PROGRESS", "BLOCKED", "VERIFYING"}
    ]
    next_action = (
        compact(field(active_tasks[0], ("title", "text", "description", "id")))
        if active_tasks else "按当前门禁推进"
    )
    project = state["project"]
    template_name = (
        "action-dashboard-template.html"
        if kind == "action-guide" else "engineering-document-template.html"
    )
    template = (ASSET_ROOT / template_name).read_text(encoding="utf-8")
    visual_system = (ASSET_ROOT / "html-visual-system.css").read_text(encoding="utf-8")
    return replace_tokens(template, {
        "SCHEMA_VERSION": SCHEMA_VERSION,
        "STATE_REVISION": state["state_revision"],
        "CANDIDATE_REVISION": state["candidate_tree_revision"],
        "CONTENT_FINGERPRINT": fingerprint,
        "VISUAL_SYSTEM": visual_system,
        "TITLE": html.escape(TITLES[kind]),
        "DOCUMENT_KIND": html.escape(TITLES[kind]),
        "DOCUMENT_STATUS": html.escape(display_status(state.get("user_phase"))),
        "PROJECT_META": html.escape(
            f"TI CUP {project['year']} · {project['problem']} · "
            f"候选修订 {state.get('candidate_tree_revision')}"
        ),
        "SUMMARY": html.escape(summary),
        "VERDICT": html.escape(verdict),
        "DOCUMENT_META": metadata,
        "KEY_METRICS": metrics,
        "NAVIGATION": "".join(navigation),
        "CONTENT": "".join(blocks),
        "FOOTER_META": html.escape(
            f"状态格式 {SCHEMA_VERSION} · 状态修订 {state['state_revision']} · "
            "离线单文件文档"
        ),
        "NEXT_GATE": html.escape(display_status(state.get("user_phase"))),
        "STAGE": html.escape(display_status(state.get("user_phase"))),
        "NEXT_ACTION": html.escape(next_action),
    })


def write_atomic(path: Path, text: str) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--kind", choices=KINDS + ("all",), required=True)
    args = parser.parse_args()
    state = json.loads(args.state.read_text(encoding="utf-8"))
    if state.get("schema_version") != SCHEMA_VERSION:
        parser.error(f"state must use schema {SCHEMA_VERSION}")
    kinds = KINDS if args.kind == "all" else (args.kind,)
    if "action-guide" in kinds and not state.get("formal_work_authorized"):
        parser.error("action guide requires formal-work authorization")
    if "action-guide" in kinds:
        members = state.get("team", {}).get("members", [])
        if len(members) != 3:
            parser.error(
                "action guide requires three-person assignment; run set-team or "
                "record explicit acceptance of the default roles"
            )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    year = slug(state.get("project", {}).get("year"))
    problem = slug(state.get("project", {}).get("problem"))
    bump_revision(state)
    generated: list[str] = []
    for kind in kinds:
        sections = sections_for(state, kind)
        fingerprint = deliverable_fingerprint(state, kind)
        basename = f"ti-cup-{year}-{problem}-{kind}"
        md_path = (args.output_dir / f"{basename}.md").resolve()
        html_path = (args.output_dir / f"{basename}.html").resolve()
        md_text = render_md(state, kind, sections, fingerprint)
        html_text = render_html(state, kind, sections, fingerprint)
        if kind == "signal-solution" and "未知（需说明影响）" in md_text:
            parser.error(
                "signal-solution has unexplained key fields; record the value or explain "
                "the unknown and its decision impact in canonical state"
            )
        write_atomic(md_path, md_text)
        write_atomic(html_path, html_text)
        record = {
            "generated": True,
            "formats": ["md", "html"],
            "files": [md_path.name, html_path.name],
            "paths": [str(md_path), str(html_path)],
            "state_revision": state["state_revision"],
            "candidate_tree_revision": state.get("candidate_tree_revision"),
            "content_fingerprint": fingerprint,
            "stale": False,
        }
        if kind == "signal-solution":
            record["diagram_ids"] = list(MANDATORY_DIAGRAMS)
        state.setdefault("deliverables", {})[kind] = record
        generated.extend([md_path.name, html_path.name])
    save_atomic(args.state, state)
    print(json.dumps(
        {"generated": generated, "state_revision": state["state_revision"]},
        ensure_ascii=False, indent=2,
    ))


if __name__ == "__main__":
    main()
