# Canonical state V1.9 要点

V1.9 在 V1.8 基础上新增审题阶段、四类图（移除 `risk_fallback_flow`，`test_connection_flow` 更名为 `assembly_flow`）和风险等级颜色化。

## 审题字段

`problem` 对象新增：

```json
{
  "key_parameters": [
    {"name": "输入频段", "value": "88-108", "unit": "MHz", "source": "题面P1", "condition": "50Ω SMA"}
  ],
  "key_difficulties": [
    {"id": "DIFF-01", "description": "-95dBm弱信号AM解调", "type": "physical-limit", "impact": "决定前端增益与噪声预算", "requirement_ids": ["REQ-05"]}
  ],
  "analysis": "系统使命/边界/模式/功能域/评分路径/风险预判的完整文字描述",
  "review_completed": false
}
```

`review_completed` 为 `true` 后才能运行 `confirm-problem`。`confirm-problem` 将 `user_phase` 从 `problem-review` 推进到 `design`。

## 用户阶段

`user_phase` 新增 `problem-review`：

- `problem-review`：审题；
- `design`：方案设计；
- `conditional-freeze`：候选确认与冻结；
- `implementation`：正式实施；
- `acceptance`：系统验收。

初始状态 `user_phase` 为 `problem-review`。

## 信号物理闭环（延续 V1.8）

信号物理闭环与目标分配必须分开。关键节点除旧版可读字段外，必须包含 `stage_role`、`weak_signal`、`basic_function_critical`、`input_level`、`transfer`、`direct_output`、`downstream_target` 与 `gain_gap`。

V1.10 新增可选字段 `chip_model`（芯片型号）和 `chip_characteristics`（芯片关键特性），用于信号链核算表的增强展示。

```json
{
  "input_level": {
    "power_dbm": {"value": -95, "unit": "dBm", "condition": "50 ohm"},
    "voltage_rms": {"value": 3.98, "unit": "uV", "condition": "50 ohm"},
    "impedance": {"value": 50, "unit": "ohm", "condition": "RF input"},
    "frequency": {"value": 100, "unit": "MHz", "condition": "selected channel"}
  },
  "direct_output": {
    "voltage_rms": {"value": 126, "unit": "uV", "condition": "+30 dB"},
    "origin": "calculated"
  },
  "downstream_target": {
    "voltage_rms": {"value": 300, "unit": "mV", "condition": "ADC target"},
    "impedance": {"value": 1, "unit": "kohm", "condition": "ADC network"},
    "bandwidth": {"value": 200, "unit": "kHz", "condition": "IF"},
    "snr": {"value": 10, "unit": "dB", "condition": "minimum"}
  },
  "gain_gap": {
    "value": {"value": 67.55, "unit": "dB", "condition": "126 uV to 300 mV"},
    "assigned_stage_id": "IF-AMP-01",
    "status": "ASSIGNED"
  }
}
```

`direct_output.origin` 不得是 `allocated`、`requirement` 或 `downstream-target`。基础项存在正增益缺口且责任级为 `UNASSIGNED` 时冻结失败。

`signal_chain_audit.critical_calculations` 的每一步包含 `label`、`expression`、`result`、`evidence_type`；计算块包含 `kind`、`freeze_impact` 和 `status`。弱信号节点至少绑定一项 `kind: weak-signal-chain`。

`power_tree.operating_conditions` 必须精确覆盖 `cold-start`、`scan`、`locked-demodulation`、`max-audio-output`。

## 架构作用域

活动架构至少声明：

```json
{
  "id": "ARCH-01",
  "status": "CANDIDATE",
  "critical_component_ids": ["U1"],
  "signal_node_ids": ["SIG-01"],
  "power_rail_ids": ["PWR-01"],
  "software_platform_ids": ["SW-01"]
}
```

五项审计与每个系统域都必须填写相同的 `architecture_id` 和当前 `candidate_tree_revision`。节点覆盖集合必须与架构声明完全一致。

## 结构化量值

决定性参数必须使用：

```json
{
  "value": 120,
  "unit": "mA",
  "condition": "5 V 输入，屏幕最大亮度，射频输出满功率"
}
```

支持的单位包括 `A/mA/uA`、`V/mV/uV`、`W/mW`、`Hz/kHz/MHz/GHz`、`ohm/kohm/Mohm`、`dB`、`%`。审计器会换算同维度单位后比较，字符串数值不能通过门禁。

## 软件资源审计

`software_resource_audit.platforms[]` 至少包含：

- `id`、`role`、`part_number`、`resource_budget`；
- `adc`、`timers`、`dma`、`memory`、`interfaces`，每项都含非空 `checks`；
- `compute_margin` 结构化百分比；
- `pin_conflicts`、`evidence_ids`、`status`。

纯模拟系统可以将整个软件审计设为 `NOT-APPLICABLE`，但必须说明原因；不可用空对象或一句 `READY` 代替。

## 系统域

系统域对象示例：

```json
{
  "status": "PASS",
  "architecture_id": "ARCH-01",
  "candidate_tree_revision": 2,
  "checks": [
    {"item": "冷启动", "result": "PASS", "evidence_ids": ["EV-12"]}
  ]
}
```

`NOT-APPLICABLE` 必须给出 `not_applicable_reason`。

## 风险作用域

风险必须使用 `architecture_id` 绑定某一候选，或使用 `global: true` 表示全局风险。被淘汰架构的风险不得阻塞活动架构冻结。

风险等级 R1–R4 在 HTML 中使用颜色 pill 渲染：R1 绿色、R2 蓝色、R3 黄色、R4 红色。

若 R3 可由一个用户短答消除，还应记录：

```json
{
  "resolvable_by_short_answer": true,
  "resolution_status": "UNASKED",
  "resolution_question": "MCU/FPGA 型号是什么？",
  "answer_format": "型号 / 不知道",
  "decision_impact": "决定软件资源审计能否关闭"
}
```

`resolution_status` 使用 `UNASKED`、`ASKED`、`ANSWERED`、`UNKNOWN` 或 `UNAVAILABLE`。前两种状态不得进入最终确认。

每个仍开放的活动/全局 R3 还必须记录用户风险协同：

```json
{
  "collaboration_status": "ACCEPTED-CURRENT",
  "user_accepts_current_mitigation": true,
  "user_mitigation_note": "用户接受当前控制方法与回退路线"
}
```

`collaboration_status` 只使用 `UNASKED`、`ACCEPTED-CURRENT`、`USER-METHOD` 或 `REJECTED`。`USER-METHOD` 必须保存用户实际方法；`REJECTED` 不得进入最终确认。

## 三人团队

正式实施授权后、生成行动指南前，`team.members` 必须正好包含三名成员，每项含 `id`、用户可识别的 `name`/代号和 `expertise`。若用户明确接受默认分工，记录 `default_team_roles_user_accepted: true`，并填充默认三角色；不得仅由渲染器临时生成角色。

## 条件项的验证时机

`CONDITIONAL` 项必须绑定 `risk_id`、`verification_task_id` 和 `verification_phase`。验证时机只使用：

- `IMPLEMENTATION-EARLY`：默认；允许带受控 R3 冻结，在正式实施第一个相关工作包验证；
- `PRE-FREEZE`：严格例外；还必须填写 `freeze_critical_task_id`，并证明资料审计无法决定且结果会推翻架构。

不得仅因为"实测更放心"就使用 `PRE-FREEZE`。

## 方案流程图（V1.9 四类）

顶层 `diagrams` 必须包含：

`main_signal_flow`、`control_flow`、`power_tree_flow`、`assembly_flow`。

V1.8 的 `risk_fallback_flow` 已移除；`test_connection_flow` 更名为 `assembly_flow`，`diagram_type` 由 `test-wiring` 改为 `assembly`。

每项格式：

```json
{
  "title": "总体信号链",
  "diagram_type": "signal-chain",
  "direction": "LR",
  "layout": "layered",
  "topology_kind": "branched",
  "branching_required": true,
  "branch_reason": "检波后同时进入音频输出与 ADC 特征提取",
  "nodes": [
    {"id": "IN", "label": "输入端口", "node_style": "analog"},
    {"id": "PROC", "label": "信号处理", "node_style": "digital"}
  ],
  "edges": [
    {
      "from": "IN",
      "to": "PROC",
      "label": "0.1–1 Vpp",
      "edge_style": "signal"
    }
  ]
}
```

四类图依次使用 `signal-chain`、`state-machine`、`power-tree`、`assembly`。`topology_kind` 取 `linear/branched/cyclic/tree/wiring/assembly`，`layout` 取 `auto/layered/radial`。节点可选 `lane` 和 `rank` 只控制视觉位置；连接关系只能由 edges 决定。

节点样式可用 `analog/digital/control/output/power/measurement/risk/fallback`；边样式可用 `signal/control/power/ground/measurement/fallback`。边标签必须给出工程量、动作或触发条件。若 `branching_required: true`，至少有一个节点入度或出度大于 1；分支图必须填写 `branch_reason`。禁止由渲染器凭器件名称猜测拓扑；AI 必须在状态中明确节点、边、条件、汇合与回退。

## 确认绑定

最终确认板由事务命令写入 `audit_fingerprint`。决策文件另有 `content_fingerprint`，覆盖其真实渲染输入。确认前必须存在与当前候选及内容指纹一致的 MD/HTML 对和四类流程图。
