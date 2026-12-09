# ✅ Skill 验收与体检（skill-acceptance） ![版本](https://img.shields.io/badge/版本-v3.0.2-blue) ![许可证](https://img.shields.io/badge/许可证-CC%20BY--NC%204.0-green)

> 一套固定、自洽的 Skill 质检与整理标准：`S / D / M / P` 四维宪章 + `Mode S / Q / F` 三档入口，统一引擎 `scripts/skill_gate.py` 机械托底，`scripts/selftest.py` 自指回归兜底。

---

## 这是什么（30 秒看懂）

你的 skill「看起来很完整但实际用不了」？这个仓库把**结构体检**与**报告/台账规范**合并为唯一自洽内核（v3.0.0），检查、修复整理、自检全部遵守同一套标准：

1. **S 维 · 静态硬门（S1–S8）**——frontmatter 完整性、引用双向差集、内部相对链接、重复标题与代码块配对、文档-脚本参数一致、体量预算，全部由 `skill_gate.py` 机械判定，零人工判分
2. **D 维 · 动态验证（D1–D4）**——5 轴场景覆盖、路径走查、命令与负例实跑、权威声称抽核
3. **M 维 · 整理与修复纪律（M1–M4）**——报告先于修复、改前可回滚且内容守恒、收敛优先于对齐、修后必过门禁与回归
4. **P 维 · 报告与台账契约（P1–P3）**——双层四区精简报告、报告与修复记录分离、台账操作全脚本化（`skill_gate.py ledger`）

v3.0.0 起为**独立单源仓**：原「结构体检」与「报告/台账规范」两套独立方法论已并入本内核，本仓不依赖任何其他仓库，装上即可全功能运行。

## 三档模式（先定档，严禁小改拉全量）

| 模式 | 触发场景 | 执行内容 | 目标耗时 |
|---|---|---|---|
| **Mode S（结构体检）** | 「体检一下 / 查结构 / 改完复检」 | `skill_gate.py check`（S1–S7）+ 极简人工核查 | 1–2 分钟 |
| **Mode Q（快档验收 · 默认）** | 日常小改、修 bug、微调版本 | S1–S7 + 针对本轮 diff 的 1–2 条路径走查 + 简版四区报告 | 3–5 分钟 |
| **Mode F（全量验收 / 深度整理）** | 架构重构、首次发版、明说「全面验收」 | `check --deep`（S1–S8）+ 完整 D1–D4 + 四区报告，确认后按 M1–M4 整理修复 | 10–15 分钟 |

> 对象类型裁决：流程类按上表选档；纯知识类只跑 Mode S；生成类另加产物双实例差分；方案/plan 类动态走查追加可执行性 5 项；第三方/外来 skill 只读不改。

## 怎么用

对 AI 助手说一句话：

> 「验收 XX skill」

或直接跑统一引擎（纯 Python 标准库，跨平台零依赖）：

```bash
python3 scripts/skill_gate.py check <被测skill绝对路径> [--deep] [--strict]
python3 scripts/skill_gate.py scan-all [skills_root]          # 全库巡检
python3 scripts/skill_gate.py ledger check|normalize|update   # 台账操作
python3 scripts/selftest.py                                   # 自指回归测试（改本仓自身必跑）
```

## 🔴 一条不可妥协纪律

**验收发现的问题，必须先出报告、等使用者确认后才修。** 对每一轮新发现都生效——「同会话拍板过大方向」「改动看起来机械」都不是跳过的理由（唯一例外：使用者明示授权「直接修」）。实测违反的后果：修复未经验证、格式错位、返工。

## 文件结构

```
skill-acceptance/
├── SKILL.md                              # 四维宪章 + 三档模式路由 + 执行红线 + 按需加载路由表
├── references/deep-and-remediation.md    # Mode F 全量档与整理修复细则；skill_gate.py 全参数与退出码
├── references/report-and-ledger.md       # 四区报告版式、严重度语义与台账契约
├── references/special-modes.md           # 批量验收 / 第三方 skill 评估 / 效果层对比 / 设计品味评审
├── references/self-test-scenarios.md     # 自指回归固化路径
├── scripts/skill_gate.py                 # 统一引擎（纯 Python 标准库）
├── scripts/selftest.py                   # 自指回归测试（含强制自指门禁）
└── LICENSE
```

## 关于作者

**彬少** —— 一个什么都折腾一下的人：装系统 · 玩AI · 搭知识库 · 做设计。这个仓库里的东西都是我自己的卡点长出来的，日常在用，做完就开源。

微信公众号 **「宝藏彬少」**：折腾，是为了更好用。欢迎关注交流。

## 许可证

[CC BY-NC 4.0](LICENSE) © 2026 Binshao
