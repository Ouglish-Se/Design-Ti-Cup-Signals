# 工作流与项目状态（Skill V1.10.0 / schema 1.9.0）

## 唯一状态源

`.ti-cup-work/project-state.json` 是唯一可变事实源。MD/HTML 只能从它生成，不能分别维护，也不能从 HTML 反向恢复状态。

所有脚本从 Skill 的绝对目录运行：

```text
python "<SKILL_ROOT>/scripts/project_state.py" init --path "<STATE>" --year "<YEAR>" --problem "<PROBLEM>"
python "<SKILL_ROOT>/scripts/project_state.py" migrate --path "<STATE>"
python "<SKILL_ROOT>/scripts/project_state.py" validate --path "<STATE>"
```

迁移支持 V1.1–V1.4。迁移不会把旧数据当作已通过：它会撤销正式开工、使五项审计和看板过期、标记交付物过期，并建立待关闭的迁移修订事件。

完整字段与量值格式见 `state-schema-v1.8.md`，状态词表见 `status-model.md`。

## 五个用户阶段

- `problem-review`：审题（参数提取、重难点分析、详细分析）；
- `design`：方案设计；
- `conditional-freeze`：候选确认与冻结；
- `implementation`：正式实施；
- `acceptance`：系统验收。

阶段不是线性表单。内部覆盖矩阵可以按主导风险回跳，但状态转换必须由事务命令执行。

## 关键事务

正确冻结顺序：

1. 审题阶段完成 `complete-review`，将 `problem.review_completed` 设为 `true`；
2. `confirm-problem` 确认题面并推进到 `design`；
3. 初步看板；
2. 五项审计；
3. `--gate preflight` 批量提出可消除 R3 的短问题；
4. 对每个仍开放的 R3 完成用户风险控制协同；
5. 生成含五类专用连接图的 `signal-solution` MD/HTML 决策材料；
6. 用户阅读 HTML 后展示最终看板；
7. `confirm-board`；
8. `freeze`；
9. 用户明确开工后 `authorize`；
10. 确认三名队员代号与专长，或让用户接受默认角色，再生成行动指南。

```text
python "<SKILL_ROOT>/scripts/project_state.py" confirm-board --path "<STATE>" --architecture-id "ARCH-01"
python "<SKILL_ROOT>/scripts/project_state.py" freeze --path "<STATE>" --outcome PASS --user-confirmed
python "<SKILL_ROOT>/scripts/project_state.py" authorize --path "<STATE>" --user-confirmed
python "<SKILL_ROOT>/scripts/project_state.py" set-team --path "<STATE>" --accept-default-roles
```

`confirm-board` 同时检查当前决策 HTML、五类流程图和审计指纹；架构、要求、审计、流程图或活动风险变化后，旧确认不可复用。

## 回退

```text
python "<SKILL_ROOT>/scripts/project_state.py" reenter --path "<STATE>" --reason "具体问题" --source user-technical-objection --domain signal_chain_audit
```

`--domain` 可重复；省略表示五项审计全部过期。命令会增加候选修订、撤销开工授权、使最终看板和交付物过期，并打开修订事件。

## 更新纪律

- 所有 ID 唯一且稳定，不因排序变化；
- 关键数值使用 `{value, unit, condition}`；
- 新事实覆盖旧事实时保留决策与修订原因；
- 测量记录包含仪器、接线、负载、环境、输入、原始值、时间和执行人；
- working directory 可以保存用户资料；final package 只能包含八个固定交付文件；
- 临时计算使用 stdout 或系统临时目录；
- 每次重要更新后运行 state validate 和相应 gate audit。
