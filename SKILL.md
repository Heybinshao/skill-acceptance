---
name: skill-acceptance
description: "【Skill 验收与体检】验收/体检/整理skill、批量验收、第三方值不值。静态硬门→路径走查→报告→整理回归"
version: 3.1.0
license: CC BY-NC 4.0
author: 彬少
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [skill, 验收, 体检, 整理, quality]
    category: skill-maintenance
    related_skills: [path-simulation, skill-creation-rules, skill-edit-safety, skill-library-audit]
---

# Skill 验收、体检与整理标准（统一内核）

> 一套固定、自洽的 Skill 质检与整理标准：检查、修复整理、自检全部遵守同一套 `S / D / M / P` 四维宪章，由统一引擎 `scripts/skill_gate.py` 强制托底。
> **边界**：只管单个或批量 Skill 的质量验收、结构体检与健康整理；新建与命名落点归 `skill-creation-rules`，安全增量编辑归 `skill-edit-safety`，全库清理归 `skill-library-audit`，非 Skill 的通用流程/方案推演用独立 `path-simulation`。

---

## 一、三档模式路由（先定档，严禁小改拉全量）

| 模式 | 触发场景 | 执行内容 | 执行形态与硬上限 | 目标耗时 |
|---|---|---|---|---|
| **Mode S（结构体检）** | 「体检一下 / 查结构 / 改完复检」 | 跑 `skill_gate.py check`（`S1–S7`）+ 极简人工核查（触发词与照做命令） | 主会话直跑，**不派子代理** | 1–2 分钟 |
| **Mode Q（快档验收 · 默认）** | 日常小改、修 bug、微调版本 | `S1–S7` + 针对本轮 diff 的 1–2 条路径走查（`D1–D3`）+ 简版四区报告；**豁免全量 `S8`、源码考古与完整 5 轴矩阵** | 主会话单跳完成，或 1 个 ≤12 轮子代理 | 3–5 分钟 |
| **Mode F（全量验收 / 深度整理）** | 架构重构、首次发版、明说「全面验收/深度整理」 | `skill_gate.py check --deep`（`S1–S8`）+ 完整 `D1–D4` + 四区报告；确认后按 `M1–M4` 整理修复 | 派 1 个子代理（硬上限 ≤35 轮）；**主会话严禁并行重跑 Phase 1–3**，只做定界、派单、收单抽核与汇报 | 10–15 分钟 |

> **对象类型裁决**：流程类 → 按上表选档；纯知识类 → 只跑 `Mode S`（动态路径跳过并注理由）；生成类 → `Mode F` 另加产物双实例差分；方案/plan 类 → 动态走查追加可执行性 5 项；第三方/外来 skill → 只读不改，见 `references/special-modes.md`。

---

## 二、固定判断标准（四维宪章）

### S 维 · 静态硬门（`S1–S7`，100% 由 `scripts/skill_gate.py` 机械判定）

开场一律先跑绝对路径单命令（纯 Python 标准库，跨平台零依赖）：

```bash
python3 <本skill目录>/scripts/skill_gate.py check <被测skill绝对路径> [--deep] [--strict]
```

| 规则 | 检查内容 | 判定级别 |
|---|---|---|
| `S1` | frontmatter 存在且闭合、`name` 合法且等于目录名、跨根（含 `external_dirs`）无同名副本遮蔽；`description` ≤60 字符（读配置或默认 60）、无死 `triggers:` | 缺失/名不符/遮蔽 = 🔴 阻断；超限/死字段 = ⚠️ 注意 |
| `S2` | `SKILL.md` ↔ `references/` 引用双向差集（支持中文文件名；跨库需显式 `skill://` 归属，仅豁免 `<占位符>`） | 孤儿/真断裂 = 🔴 阻断 |
| `S3` | 主文及 `references/*.md` 内部相对 Markdown 链接按**所在文件目录**解析有效（杜绝 `references/references/` 恒绿盲区） | 相对断链 = 🔴 阻断 |
| `S4` | `SKILL.md` 无重复二级标题、全部 Markdown 代码块配对（strip 口径）、无真实 `U+FFFD` 编码损坏 | 任一不符 = 🔴 阻断 |
| `S5` | 静态 argparse 长参数与 docstring 双向对照；查 Markdown 缺项与明确 Python 调用中的多余参数，动态命令需人工核对 | 缺漏/多列 = ⚠️ 注意（`--strict` 阻断） |
| `S6` | 散文指路语线索（2c）、正文硬编码行号锚、本机私有绝对路径检测 | 线索/注意项，人工定性 |
| `S7` | 体量预算：`SKILL.md` 字符数（`len()` 口径）建议 ≤8,000 / 硬线 ≤12,000（判据密集型可显式传 `--budget-hard 15000` 豁免）；按需路由表须标加载时机 | 超线 = ⚠️ 注意（`--strict` 阻断） |
| `S8` | `--deep` 模式追加：跨文件高置信判据重复候选（数值/规则号/文件名） | 全量档人工逐对定性 |

> 全库巡检（description 预算 + 死 `triggers:` + 同名遮蔽 + 孤儿目录）用 `python3 <本skill目录>/scripts/skill_gate.py scan-all [skills_root]`。全参数与退出码（`0/1/2/3`）见 [references/deep-and-remediation.md](references/deep-and-remediation.md)。

### D 维 · 动态验证（`D1–D4`，路径走查与实跑）

> 本节为面向 Skill 的自包含精简口径；通用流程与方案走查的完整展开方法论以独立 skill `path-simulation` 为权威，两边共用「5 轴 / 3+ 路径 / 报告先于修复」核心原则。

- `D1` **场景覆盖**：按 5 轴（入口词 / 用户身份 / 输入形态 / 意图分支 / 产物去向）查横向缺口（快档仅查 diff 涉及轴）。
- `D2` **路径走查**：快档 1–2 条受影响路径；全量档至少 3 条（标准 + 异常 + 跨文件 `SKILL.md ↔ references ↔ scripts` 三方一致）。每步只记录卡点，不中途偷修。
- `D3` **命令与负例实跑**：第三方先人工审查副作用，不能安全隔离则不执行并标未验。Q 只跑受影响命令（纯元数据改动免跑），F 实跑核心命令；需实跑的脚本做正负例，**严禁对真实生产目录试写**。
- `D4` **权威声称抽核**：仅核实本轮新增或核心外部声称，不做全历史源码考古。

### M 维 · 整理与修复纪律（`M1–M4`，整理健康与修复必须遵守）

- `M1` **🔴 报告先于修复**：未出完整问题清单并获用户确认前禁止修改被测对象（默认优先于常规「直接修复」习惯；唯一例外：用户明示授权「直接修 / 完善它」）。
- `M2` **改前可回滚 + 内容守恒**：删除或外迁前先查全库消费方与唯一归属，不静默丢信息。
- `M3` **收敛优先于对齐 + 反棘轮原则**：同一规则出现两处 → 合并为唯一事实源 + 别处单行引用（速查表/报告模板允许复述权威锚点值，不另立定义）；**凡能写进 `skill_gate.py` 的检查，禁止堆成散文坑表**。
- `M4` **修后必过门禁与回归**：修复完成必须跑通 `skill_gate.py check` 全绿 + 新串正向落位 + 受影响路径复通；修改被测脚本须跑其自身回归，缺测试则补隔离正负例；改本验收器才跑本仓 `scripts/selftest.py`（含自指门禁）；大改/架构重构另补干净室裸跑与独立异源复核。

### P 维 · 报告与台账契约（`P1–P3`）

- `P1` **双层四区精简报告**：① 结论+覆盖+体量账 → ② 编号问题清单（按 🔴阻断 > 🟡一般 > 🟢建议 排序，带待拍板编号）→ ③ 表格证据区 → ④ 一行总评。
- `P2` **报告与修复记录分离**：报告落工作台为时点快照，修复后另立修复记录，不回改原报告。
- `P3` **台账操作全脚本化**：一律用 `skill_gate.py ledger check|normalize|update`，禁止手写临时脚本改 `ledger.json`。

---

## 三、关键执行红线

1. **派单锚点与防并发**：动工前以 `skill_gate.py check` 输出的 `version`、主文 `sha256`、字符数与 `input_sha256` 为锚点；收单对比 `inputs`，变化时只复查受影响项；若中途发现并发写入，必须对终态重核并明示。
2. **禁主从重复干活**：`Mode F` 派子代理后，主会话不得再并行跑一遍全量扫描与路径走查；收单后只抽核关键断言即可出报告。
3. **自指零豁免**：验收或整理本 skill 自身时，必须跑通 `python3 <本skill目录>/scripts/selftest.py`（自动执行 `check --deep --strict` 自验）并走完 [references/self-test-scenarios.md](references/self-test-scenarios.md) 固化回归路径。
4. **单源纯洁性**：本 skill 正文与参考文档禁止写入任何本机私名或私有绝对路径，私人台账路径一律通过环境变量或本地覆盖配置注入。

---

## 四、按需加载路由表

> 按触发条件按需打开，切勿开场一次性全读。

| 参考文件 | 何时才读 |
|---|---|
| [references/deep-and-remediation.md](references/deep-and-remediation.md) | 跑 `Mode F` 全量档、做健康整理修复（`M1–M4`），或查 `skill_gate.py` 全参数与退出码时 |
| [references/report-and-ledger.md](references/report-and-ledger.md) | 输出四区报告、核对严重度语义，或运行 `skill_gate.py ledger` 读写台账时 |
| [references/special-modes.md](references/special-modes.md) | 批量验收、第三方外来 skill 评估、效果层对比，或设计品味评审时 |
| [references/self-test-scenarios.md](references/self-test-scenarios.md) | 升级或重构本 skill 自身，需要跑自指路径模拟回归验证时 |
