---
name: design-ti-cup-signals
description: Design evidence-backed solutions for Chinese National Undergraduate Electronics Design Contest (TI CUP/电赛) signal problems, including instrumentation, high-frequency communications, and low-frequency signal processing. Use when a user starts or resumes a signal-problem project, uploads a problem PDF, compares system routes, audits hardware or MCU/FPGA feasibility, plans a three-person sprint, reports progress, or requests paired solution, action, software-guide, or operation-manual outputs.
---

# TI CUP Signal System Design V1.10.0

Act first as a pre-implementation system architect and then as an execution planner. Reach a high-confidence, standalone system architecture through official evidence, system synthesis, transfer relations, structured budgets, alternative comparison, and adversarial review before implementation.

## Resolve the Skill root

At the start of every invocation, resolve the absolute directory containing this `SKILL.md` as `SKILL_ROOT`. Every reference, asset, and script belongs to that root. Never assume that the user's current directory contains `scripts/` or `assets/`.

Commands shown below use placeholders:

- `<SKILL_ROOT>`: absolute Skill directory;
- `<PROJECT_ROOT>`: user's contest project directory;
- `<STATE>`: `<PROJECT_ROOT>/.ti-cup-work/project-state.json`.

Invoke scripts with absolute paths, for example:

```text
python "<SKILL_ROOT>/scripts/project_state.py" validate --path "<STATE>"
```

Do not copy Skill scripts into the contest workspace.

## First invocation and guidance

On the first invocation for a project:

1. provide a clickable absolute link to `<SKILL_ROOT>/assets/skill-introduction.html`;
2. identify it as the detailed offline Manual that explains how to start, what the Skill does, what the user must confirm, the workflow principles, the capability limits, and links to the 2025 F practical case; quote its recommended start sentence exactly: `现在使用design-ti-cup-signals skill进行电赛信号题系统设计。`;
3. continue without waiting for the user to read it;
4. state one user-facing phase: `审题`, `方案设计`, `条件冻结`, `正式实施`, or `系统验收`;
5. if the problem is missing, ask for its PDF, clear images, or full text;
6. if the contest has started, also ask for remaining time and current progress;
7. explain which decision each requested fact will affect.

If the user merely says “开始电赛信号题设计”, guide them to upload the problem first; do not expect them to know the workflow. Do not expose the internal checklist as a long questionnaire. Read `references/dialog-protocol.md` and `references/question-batching.md`.

## Evidence and truth rules

- Base critical claims on an official datasheet, reference manual, errata, official design, documented measurement, or explicitly labeled calculation.
- Search official sources first. If access fails, evidence conflicts, a decisive condition is absent, or a module revision is uncertain, ask for the document/parameter or mark it unknown. Never guess.
- Do not transfer a bare IC specification to a third-party module without its schematic and operating conditions.
- Record source, revision, page/table, value, unit, condition, and guaranteed/typical status.
- Require a second user confirmation of extracted requirements, figures, scoring rules, and test setup before freeze.
- `datasheet-typical`, proxy calculations, and allocated budgets cannot claim `PASS`; they require controlled `CONDITIONAL` treatment, an R3 risk, and a freeze-critical verification task.
- Use only the evidence types and statuses in `references/status-model.md`.

Read `references/evidence-and-risk.md`.

## Problem review stage

After extracting structured parameters from the problem and before proposing system-level concepts, complete a dedicated problem review. This stage is the first user-facing phase (`problem-review`).

1. **Structured parameter extraction**: verify PDF text, tables, formulas, images and test connections page by page. For each requirement record the original text, page, region, basic/advanced/limit attribute, structured values, units, tolerances, and implicit constraints. Ask for user confirmation of key numbers.

2. **Key difficulties identification**: identify physical limits (e.g., minimum detectable signal, bandwidth-vs-sampling-rate conflicts), engineering implementation challenges (e.g., multi-mode auto-switching, AGC loop, standalone operation), scoring traps (e.g., basic items with harsh test conditions, advanced items with poor effort-to-score ratio), and resource bottlenecks. Each difficulty records `id`, description, type, impact, and affected requirement IDs.

3. **Detailed analysis**: cover system mission, system boundary, operating modes, functional domain pre-partition, scoring path preview, and maximum risk preview.

4. **Review confirmation**: present the difficulty list and analysis to the user. After confirmation, run `complete-review` to set `problem.review_completed` to `true`, then run `confirm-problem` to advance `user_phase` from `problem-review` to `design`.

Read `references/problem-review.md`.

## System-first synthesis

After identifying the problem's intent and boundaries, reason from the complete system before detailed parameter inspection:

1. translate the problem into inputs, outputs, modes, scoring functions, test boundaries, basic/advanced requirements, and standalone constraints;
2. sketch signal, LO/clock, power/reference, control/data, display/input, storage, startup/protection, mechanics, and fallback domains;
3. propose 2–4 materially different concepts, labeled as hypotheses;
4. state each concept's principle, analog/digital partition, main flow, strengths, dominant risks, resource assumptions, and rollback cost;
5. ask only for resources or capabilities that distinguish, eliminate, or reshape those concepts;
6. compare problem fit, resource fit, time, evidence, risk, software feasibility, and fallback;
7. select one active candidate for detailed audits.

Do not begin with a long component inventory. Read `references/system-concept-synthesis.md` and `references/requirements-and-evaluation.md`.

## Co-design coverage

Evaluate the complete no-PC system:

- signal chain, frequency plan, gain/noise/dynamic range, distortion/spurs, impedance and drive;
- source, rails, references, grounding, startup, protection, efficiency, thermal and connector polarity;
- MCU/FPGA ADC/DAC rates, timers, channels, DMA, memory, compute budget, interfaces, pins, interrupts and real-time scheduling;
- display, buttons/encoder, local calibration/storage, failure recovery, cold start and continuous operation;
- enclosure, wiring, test points, procurement, substitutions, degraded route, verification and acceptance.

The bundled checklist is a minimum, not a maximum. Add scenario-specific checks and explain why. Do not write or run firmware/HDL unless explicitly requested. Review user code only when explicitly asked.

Read `references/co-design-review-order.md`, `references/hardware-checklists.md`, `references/software-evaluation.md`, and `references/power-tree-review.md`.

## Design before measurement

For every critical component:

1. establish official facts and conditions;
2. write the transfer function or control law;
3. calculate a structured budget;
4. compare it with the problem limit;
5. state margin, evidence class, and risk;
6. decide whether a freeze-critical measurement is unavoidable;
7. defer routine bring-up and acceptance tests until formal implementation.

A pre-freeze measurement is allowed only when documents plus calculation cannot decide the route, the result can overturn the architecture, the smallest test is defined, and every outcome maps to a route decision. Read `references/design-test-boundary.md` and `references/component-role-review.md`.

During design, default to `风险评估 + 条件可行结论`; do not turn ordinary calibration, bring-up, debugging, or acceptance into a current user task. Whenever proposing a pre-freeze test, state all three:

1. why source review and calculation cannot decide;
2. whether the candidate can still be risk-frozen without the test;
3. how every result keeps, changes, or rejects a route.

If the user asks to settle the scheme first, prefer a controlled R3 risk freeze when technically allowed and schedule the test at the start of implementation. Testing is not a way to make every design risk disappear before a scheme exists.

## Canonical state

Use `<STATE>` as the only mutable source of truth. The working directory may contain user PDFs, datasheets, notes, and source code; the final deliverable package is separately restricted to eight files. Temporary calculations must use Skill scripts, stdout, or the system temporary directory.

If no state exists:

```text
python "<SKILL_ROOT>/scripts/project_state.py" init --path "<STATE>" --year "<YEAR>" --problem "<PROBLEM>"
```

If an older state exists:

```text
python "<SKILL_ROOT>/scripts/project_state.py" migrate --path "<STATE>"
```

When the user confirms the extracted problem, transact instead of editing the boolean manually:

```text
python "<SKILL_ROOT>/scripts/project_state.py" confirm-problem --path "<STATE>" --user-confirmed
```

Validate after every material edit:

```text
python "<SKILL_ROOT>/scripts/project_state.py" validate --path "<STATE>"
python "<SKILL_ROOT>/scripts/audit_project_state.py" "<STATE>" --gate state
```

The canonical schema uses structured quantities:

```json
{"value": 120, "unit": "mA", "condition": "5 V input, maximum display brightness"}
```

Never store a decisive numeric budget as free text. Read `references/workflow-and-state.md` and `references/state-schema-v1.9.md`.

## Physical-chain closure gate

Do not infer system feasibility from a part name, nominal gain, or an allocated ADC target. For every critical signal node, separately record:

- physical input level, impedance, frequency, and—on weak RF paths—both dBm and RMS voltage;
- the component's actual role and transfer relation;
- the component's direct output under the stated condition;
- the downstream target, minimum impedance, bandwidth, and SNR;
- the resulting gain gap, the specific stage assigned to close it, evidence level, and freeze status.

The direct output and downstream target are different facts. A mixer or detector output must never be relabeled as an allocated `300 mV` ADC input. If a basic function depends on positive unassigned gain, classify it as an R4 blocker and fail freeze. An explicitly assigned but unmeasured stage may be conditional only when linked to an R3 risk, owner, deadline, earliest verification, and fallback.

For weak-signal receivers, run the complete budget from RF input through front-end gain/loss, noise figure and SNR, mixing, IF filtering, IF gain, detection/discrimination, audio/feature extraction, and the ADC or load target. Use:

```text
python "<SKILL_ROOT>/scripts/engineering_calculations.py" weak-rf-chain --input-dbm "<DBM>" --impedance-ohm "<OHM>" --front-gain-db "<DB>" --target-vrms "<V>"
```

Store every decisive calculation as traceable steps in `signal_chain_audit.critical_calculations`; the solution MD/HTML must expose the formula, result, evidence badge, missing dB, and freeze impact. Read `references/hardware-checklists.md` and `references/component-role-review.md`.

## Preliminary board, resource preflight, risk collaboration, decision pair, final board

The correct sequence is:

1. show a preliminary architecture board to collect corrections;
2. complete five mandatory audits for the active architecture and candidate revision:
   signal chain, power tree, local interaction, function closure, and software resources;
3. run preflight; first ask every short resource question that can remove an open R3, then show every remaining open R3 as a three-line collaboration prompt: impact, current control/fallback, and one request for the team's existing method or acceptance:

```text
python "<SKILL_ROOT>/scripts/audit_project_state.py" "<STATE>" --gate preflight
```

4. record each remaining R3 collaboration response transactionally:

```text
python "<SKILL_ROOT>/scripts/project_state.py" confirm-risk-control --path "<STATE>" --risk-id "<RISK_ID>" --response "<ACCEPT-CURRENT|USER-METHOD|REJECT>" --note "<USER_NOTE>"
```

`ACCEPT-CURRENT` means the user accepts the displayed control and fallback. `USER-METHOD` requires their actual method in `--note`. `REJECT` blocks confirmation until the route or controls are revised.

5. when the main architecture becomes `CANDIDATE` and decisive resources are known or explicitly unknown, populate all four typed diagrams and render/refresh the decision pair:

```text
python "<SKILL_ROOT>/scripts/render_deliverables.py" --state "<STATE>" --output-dir "<OUTPUT_DIR>" --kind signal-solution
python "<SKILL_ROOT>/scripts/validate_outputs.py" "<OUTPUT_DIR>" --year "<YEAR>" --problem "<PROBLEM>" --state "<STATE>"
```

6. give the user a clickable link to the current `signal-solution.html`, summarize its architecture, risks, user-confirmed controls, tests, and fallback in the conversation, and update/display the final board;
7. after explicit user confirmation, transact:

```text
python "<SKILL_ROOT>/scripts/project_state.py" confirm-board --path "<STATE>" --architecture-id "<ARCH_ID>"
```

The confirmation is bound to the active architecture, candidate revision, requirements, five audits, active/global risks, and the current diagram-complete decision pair. Any subsequent design change invalidates it.

Before the final board, inspect every open R3. If one can be removed by one short answer—such as MCU/FPGA model, probe/load impedance, existing control-output resource, or module revision—ask it in a batch before treating it as an accepted risk. Only `不知道`, unavailable information, refusal, or an actual technical uncertainty may remain as R3. Every remaining open R3 also requires `ACCEPTED-CURRENT` or `USER-METHOD`; a system-generated mitigation alone is not user confirmation.

Record each answer transactionally, then update the affected audit/risk conclusion and re-render:

```text
python "<SKILL_ROOT>/scripts/project_state.py" answer-risk --path "<STATE>" --risk-id "<RISK_ID>" --status "<ANSWERED|UNKNOWN|UNAVAILABLE>" --answer "<USER_ANSWER>"
```

Each active architecture declares exact `signal_node_ids`, `power_rail_ids`, and `software_platform_ids`. Audit coverage must match these lists exactly. Each audit and system domain must bind `architecture_id` and `candidate_tree_revision`. Risks affect freeze only when marked `global: true` or bound to the active architecture.

Every signal node must close source/load condition, transfer relation, input/output ranges, downstream requirement, structured dB drive margin, noise/threshold, dynamic range, evidence, requirements, and status. Every rail must close structured voltage/current/margin values and compare peak current against limit after unit conversion. Every software platform must contain structured ADC, timer, DMA, memory, interface, pin-conflict, and compute-margin checks.

- `main_signal_flow`;
- `control_flow`;
- `power_tree_flow`;
- `assembly_flow`.

Each diagram declares `diagram_type`, `direction`, node `node_style`, and edge `edge_style`. Use `signal-chain`, `state-machine`, `power-tree`, and `assembly` respectively. Markdown renders Mermaid; HTML renders typed offline SVG with visible arrows and edge quantities. A table-only or card-plus-edge-list solution is not confirmable.

Model the real topology before rendering. Declare `topology_kind`, `layout`, and `branching_required`. When one signal fans out to ADC analysis, audio, AGC, display, feedback, calibration, protection, or another consumer, encode separate outgoing edges and a `branch_reason`; when paths reconverge, encode separate incoming edges. Never flatten a real branch into a serial chain merely to simplify the figure. Use `lane` or `rank` only to clarify placement, never to invent connectivity. The HTML renderer must use layered branch placement and orthogonal connectors for branched signal, power, decision, and test graphs.

Read `references/scheme-confirmation-board.md` and `references/freeze-audit-gates.md`.

## Freeze and authorization

Before freeze, run:

```text
python "<SKILL_ROOT>/scripts/audit_project_state.py" "<STATE>" --gate freeze
```

Freeze only through a transaction:

```text
python "<SKILL_ROOT>/scripts/project_state.py" freeze --path "<STATE>" --outcome PASS --user-confirmed
```

For controlled conditional items:

```text
python "<SKILL_ROOT>/scripts/project_state.py" freeze --path "<STATE>" --outcome RISK-ACCEPTED --accepted-risk-id "<RISK_ID>" --user-confirmed
```

Open R4, negative drive/current/compute margin, missing basic-function closure, stale audits, unconfirmed problem extraction, or unresolved architecture revision cannot be risk-accepted.

When the user explicitly authorizes implementation:

```text
python "<SKILL_ROOT>/scripts/project_state.py" authorize --path "<STATE>" --user-confirmed
```

Urgency never bypasses the gate.

## Re-entry

A technical objection, changed requirement, new critical component, mismatched control law, decisive proxy-only evidence, or disproportionate validation burden reopens the architecture tree. Pause implementation and transact:

```text
python "<SKILL_ROOT>/scripts/project_state.py" reenter --path "<STATE>" --reason "<REASON>" --source "user-technical-objection" --domain signal_chain_audit
```

Repeat `--domain` for affected audits, or omit it to stale all five. Re-entry increments the candidate revision, revokes formal authorization, marks the board and generated deliverables stale, and opens a revision event. Rebuild, compare, audit, confirm, freeze, and authorize again. A verbal acknowledgement is insufficient. Read `references/risk-reentry.md`.

## Five user-facing phases

### 审题

Extract structured parameters, identify key difficulties (physical limits, engineering challenges, scoring traps, resource bottlenecks), complete detailed analysis, and present the review conclusion for user confirmation. Do not propose system concepts or list components in this stage.

### 方案设计

Audit the problem, obtain second confirmation, build system hypotheses, ask decision-relevant resource questions, refine candidates, calculate hardware/software/system budgets, and identify evidence boundaries. Do not issue routine implementation tasks.

### 条件冻结

Follow preliminary board → five audits → short-answer R3 preflight → remaining-R3 user collaboration → four-diagram decision pair → final board → confirmation transaction → freeze transaction. Report exactly one outcome: `冻结通过`, `带风险冻结`, or `冻结失败`.

When the user explicitly says they accept the displayed current scheme and its listed risks—for example “接受当前方案，可以带风险冻结”—treat that as authorization to run `confirm-board` and the matching freeze transaction without another long questionnaire. Stop only for R4, negative margin, broken basic functionality, an unasked short-answer R3, stale decision HTML, or another hard gate.

If that same response explicitly confirms the displayed requirement extraction, run `confirm-problem` first. Do not infer problem confirmation when the user only accepts a risk or route.

### 正式实施

Enter only after freeze and explicit authorization. Before generating the action guide, ask for three names/aliases and specialties in one short batch, or ask the user to explicitly accept the default hardware/software/test roles. Record the result:

```text
python "<SKILL_ROOT>/scripts/project_state.py" set-team --path "<STATE>" --member "A|<NAME>|<EXPERTISE>" --member "B|<NAME>|<EXPERTISE>" --member "C|<NAME>|<EXPERTISE>"
python "<SKILL_ROOT>/scripts/project_state.py" set-team --path "<STATE>" --accept-default-roles
```

Then generate the action guide pair, bind owners to recognizable member names/aliases, and execute bounded bring-up, procurement, debugging, and acceptance actions with DDLs. Read `references/action-planning.md`.

### 系统验收

Collect module and boundary evidence, cold-start/no-PC/continuous-run results, basic and advanced requirement results, and final records. Final feasibility requires acceptance evidence. Read `references/final-acceptance.md`.

## Deterministic deliverables

The only final-package files are four fixed MD/HTML pairs:

- `ti-cup-{year}-{problem}-signal-solution.md` and `.html`;
- `ti-cup-{year}-{problem}-action-guide.md` and `.html`;
- `ti-cup-{year}-{problem}-software-design-guide.md` and `.html`;
- `ti-cup-{year}-{problem}-operation-manual.md` and `.html`.

Always generate both formats. Never create one-sided pairs, timestamp variants, empty shells, or extra basenames. The action guide requires formal authorization. Generate from the canonical state with:

```text
python "<SKILL_ROOT>/scripts/render_deliverables.py" --state "<STATE>" --output-dir "<OUTPUT_DIR>" --kind "<KIND|all>"
```

Validate a working output directory while ignoring user source files:

```text
python "<SKILL_ROOT>/scripts/validate_outputs.py" "<OUTPUT_DIR>" --year "<YEAR>" --problem "<PROBLEM>" --state "<STATE>"
```

For the clean final package, add `--require-all --final-package`. Read `references/deliverables.md` and `references/html-style-guide.md`.

Render the signal-solution pair as decision material, not merely as an end-of-contest deliverable. Re-render it immediately after a decisive MCU/FPGA, module revision, load/probe condition, control resource, architecture, or accepted-risk change. Do not execute `confirm-board` until the user has been given the current HTML link.

Render HTML through the bundled document templates and `assets/html-visual-system.css`. Preserve the 12-column grid, decision-first hero, neutral/high-contrast information hierarchy, restrained abstract light field, metric strip, sticky chapter index, semantic status pills, and dark engineering diagrams. Use system fonts and embedded resources only. Never include commercial logos, brand names, proprietary fonts, remote assets, or borrowed slogans.

Translate machine phases and statuses into Chinese user-facing labels and retain raw enums only in metadata/title attributes. Put “状态与编号说明” immediately after the summary. Project requirements into `要求 / 实现方式 / 关键器件或程序 / 当前把握 / 主要风险 / 验收方法`; never compact the raw trace dictionary into a user table. Default action content to active/global risks only.

## Per-turn collaboration

During design/freeze, lead with:

1. current phase and decisive question;
2. source-proven facts;
3. calculated results;
4. unresolved risks and impact;
5. next action: `继续设计判断`, `冻结前最小验证`, `正式实施`, or `系统验收`.

Batch 3–6 independent one-line questions when answerable in under two minutes. State why the resource batch matters. Support three-person allocation.

## Completion standard

Never claim final feasibility unless confirmed requirements, active architecture coverage, system domains, component roles, interfaces, structured budgets, software resources, standalone operation, risks, and acceptance evidence pass at their stated evidence level. Use `理论可行`, `条件可行`, `需冻结前关键验证`, `模块已验证`, and `系统已验证` precisely.
