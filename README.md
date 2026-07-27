# design-ti-cup-signals

[![Version](https://img.shields.io/badge/version-V1.10.0-245cff?style=flat-square)](skills/design-ti-cup-signals)
[![Platform](https://img.shields.io/badge/platform-Codex%20Skill-087d5c?style=flat-square)](https://opencode.ai)
[![License](https://img.shields.io/badge/license-MIT-a15d00?style=flat-square)](LICENSE)

面向全国大学生电子设计竞赛（TI CUP / 电赛）信号类题目的 Codex Skill。它通过对话引导完成赛题分析、审题重难点识别、系统级方案比较、真实证据核验、硬件与软件资源预算、风险冻结、三人行动规划和整机验收准备。

当前版本：**V1.10.0**

适用题型：

- 📊 仪器仪表；
- 📡 高频通信；
- 📈 低频信号处理；
- 🔌 与信号链相关的电源、显示、本机交互和脱机运行系统设计。

## 它解决什么问题

这套 Skill 的目标不是根据器件名称拼出一条信号链，而是建立可追踪的工程决策流程：

```text
赛题抽取与二次确认
→ 审题与重难点分析
→ 2–4 条系统级候选路线
→ 决策相关的资源盘点
→ 官方资料与器件角色审查
→ 信号链 / 电源 / 交互 / 功能 / 软件资源五项审查
→ 逐级预算、风险和回退
→ 用户确认与方案冻结
→ 三人实施计划
→ 整机验收记录
```

关键原则：

- 关键参数必须来自赛题、官方资料、明确计算或真实测量；
- 找不到可靠数据时向用户询问或标记未知，不凭空猜测；
- 先审题识别重难点，再做完整系统构想，再下钻器件；
- 分别记录每一级的输入、传递关系、直接输出、下游目标和余量；
- 硬件路线必须同时通过 MCU/FPGA 资源可行性审查；
- `datasheet-typical`、代理值和分配值只能支持条件结论；
- R4、基本功能断链和关键负余量不能通过口头接受绕过；
- 最终作品必须脱离电脑上位机独立运行。

## 安装

将 [`skills/design-ti-cup-signals`](skills/design-ti-cup-signals) 复制到 Codex 的 Skill 目录。

Windows PowerShell：

```powershell
New-Item -ItemType Directory -Force "$env:USERPROFILE\.codex\skills" | Out-Null
Copy-Item -Recurse ".\skills\design-ti-cup-signals" "$env:USERPROFILE\.codex\skills\"
```

macOS / Linux：

```bash
mkdir -p ~/.codex/skills
cp -R skills/design-ti-cup-signals ~/.codex/skills/
```

安装后重新打开 Codex 会话，使 Skill 被重新发现。

## 开始使用

在对话中发送：

```text
现在使用design-ti-cup-signals skill进行电赛信号题系统设计。
```

然后上传完整赛题 PDF、逐页清晰图片或完整文字。如果比赛已经开始，再告诉它：

- 剩余时间；
- 当前完成进度；
- 已知阻塞；
- 可以确定的模块、仪器和队员情况。

不需要一次整理全部参数。无法确认的内容可以直接说"不知道"，Skill 会说明该未知项影响哪个决定，并按风险处理。

详细操作说明：

- 📖 [离线使用 Manual](skills/design-ti-cup-signals/assets/skill-introduction.html)
- 🔬 [2025 F 题实践案例 HTML](skills/design-ti-cup-signals/assets/case-study-2025f.html)

> GitHub 通常不会直接执行仓库中的本地 HTML。请下载仓库后，用浏览器打开上述 HTML 文件。

## 工作阶段

### 1. 审题

提取结构化参数，识别重难点（物理极限、工程实现、评分陷阱、资源瓶颈），完成详细分析，用户确认后进入方案设计。

### 2. 方案设计

确认题面和测试边界，提出系统级候选路线，询问会改变路线的资源问题，并完成证据、预算和软硬件协同审查。

### 3. 条件冻结

展示工程图、关键预算、开放风险、回退和最早验证任务。用户明确确认后，得到以下结果之一：

- ✅ 冻结通过；
- ⚠️ 带风险冻结；
- ❌ 冻结失败。

### 4. 正式实施

只有冻结并获得用户授权后，才生成三人任务、DDL、采购、调试、止损和验收计划。

### 5. 系统验收

按赛题的连接、负载和测试环境记录模块与整机结果，包括冷启动、脱机运行、连续运行、基本项和发挥项。

## 输出物

正式项目固定生成四组 Markdown / 单文件 HTML：

```text
ti-cup-{year}-{problem}-signal-solution.md / .html
ti-cup-{year}-{problem}-action-guide.md / .html
ti-cup-{year}-{problem}-software-design-guide.md / .html
ti-cup-{year}-{problem}-operation-manual.md / .html
```

其中：

- 📐 技术方案用于方案比较、确认与冻结（含信号链图、信号链核算、电源树、电源树核算、整体装配框图、风险分析）；
- 📋 行动指南用于三人分工、DDL、当前进度和下一目标；
- 💻 软件设计指南负责平台资源与软硬件边界，不默认编写业务代码；
- 📦 整机操作手册按接线、上电、模式、结果、复位和异常组织。

## 实践案例

Skill 本体包含 2025 F 题《简易自动接收机》的实践案例子页面：

- [`case-study-2025f.html`](skills/design-ti-cup-signals/assets/case-study-2025f.html)：面向首次使用者的完整工作流讲解。

案例展示了题面确认、审题重难点、三条候选路线、器件证据、逐级预算、六项 R3、门禁失败与修正，以及三人实施任务。

案例终止于"正式实施授权"，尚未完成整机验收。它用于说明决策方法，不表示其中的器件组合已经制作并通过赛题。

## 目录结构

```text
.
├── README.md
└── skills/
    └── design-ti-cup-signals/
        ├── SKILL.md               # Skill 主流程
        ├── agents/openai.yaml     # Codex 展示与默认提示
        ├── assets/                # Manual、案例页和 HTML 模板
        ├── references/            # 审查规则、状态与工作流规范
        ├── scripts/               # 状态、审计、计算与渲染工具
        └── tests/test_v110.py     # V1.10 回归测试
```

## 本地验证

在仓库根目录执行：

```powershell
$env:PYTHONUTF8 = "1"
python skills\design-ti-cup-signals\tests\test_v110.py
python C:\Users\<用户名>\.codex\skills\.system\skill-creator\scripts\quick_validate.py skills\design-ti-cup-signals
```

第二条命令依赖本机 Codex 自带的 `skill-creator`。核心回归测试可独立运行。

## 能力边界

- 🔧 默认不编写或执行 MCU/FPGA 业务代码；
- 📝 除非用户明确要求，否则不主动审查已有代码；
- ⚠️ 计算成立不代表实物已经验证；
- 📋 芯片数据手册不能直接代表未知版本的第三方模块；
- ❓ 无法取得关键参数时只能给出未知、条件可行或失败结论；
- 🏆 不能替代比赛现场的实物调试和裁判测试。

## 发布说明

仓库只提交根目录 README 与 `skills/design-ti-cup-signals/` Skill 本体。本地项目状态、案例源报告、示例交付物、第三方数据手册、Python 缓存和 ZIP 发布包均不进入仓库。
