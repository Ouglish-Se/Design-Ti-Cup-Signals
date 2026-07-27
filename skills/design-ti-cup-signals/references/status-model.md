# Canonical schema 1.6 状态与证据词表

机器状态保存在 canonical state 中；面向用户的 Markdown/HTML 必须通过渲染映射显示中文。不得在主表格直接显示裸 `OPEN`、`CONDITIONAL`、`NOT-STARTED` 等枚举。原始值只保留在 metadata 或 HTML `title`，便于审计。

为避免同义词绕过门禁，canonical state 只使用以下机器状态。

## 审计状态

- `MISSING`：尚未建立；
- `STALE`：架构或候选修订变化后失效；
- `PASS`：由保证值、可靠实测或同等级证据闭环；
- `CONDITIONAL`：存在受控 R3，且已绑定验证任务；默认在 `IMPLEMENTATION-EARLY` 执行，只有架构决定性未知才允许 `PRE-FREEZE`；
- `NOT-APPLICABLE`：该域客观不适用，必须填写 `not_applicable_reason`；
- `FAIL`：已确认不满足。

`datasheet-typical`、`calculated-from-typical/proxy`、`allocated` 不能支持 `PASS`。

## 架构状态

`HYPOTHESIS`、`CANDIDATE`、`REVISION-REQUIRED`、`FROZEN`、`RISK-FROZEN`、`REJECTED`。

## 任务状态

`NOT-STARTED`、`READY`、`IN-PROGRESS`、`BLOCKED`、`VERIFYING`、`DONE`、`ABANDONED`。

## 风险等级

- `R1`：低影响，常规记录（绿色 pill）；
- `R2`：影响局部性能，需要负责人（蓝色 pill）；
- `R3`：可能影响基本要求或主路线，必须有负责人、DDL、验证方法与回退（黄色 pill）；
- `R4`：可能使基本功能或系统安全失败，冻结前必须关闭（红色 pill）。

HTML 渲染器使用 `risk-level-pill` 组件配合 `risk-level--r1/r2/r3/r4` 实现颜色区分：R1 绿色、R2 蓝色、R3 黄色、R4 红色。颜色不替代文字内容，仅作为视觉辅助。

## 证据类型

`datasheet-guaranteed`、`datasheet-typical`、`vendor-tool`、`calculated-from-guaranteed`、`calculated-from-typical/proxy`、`allocated`、`measurement`、`experiment`、`user-provided`。

证据条目必须记录来源、版本、页码或表号、数值、单位、条件及 guaranteed/typical 属性。
