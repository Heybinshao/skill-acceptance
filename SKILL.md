---
name: skill-acceptance
description: "【Skill 验收】验收/评审skill、验收方案、批量验收、第三方skill值不值。结构→场景→路径→报告"
version: 2.5.3
license: CC BY-NC 4.0
author: 彬少
platforms: [macos]
metadata:
  hermes:
    tags: [skill, 验收, quality, 编排]
    category: skill-maintenance
    related_skills: [skill-health-audit, path-simulation, skill-acceptance-report-schema, github-skill-publishing]
---

# Skill 验收流水线

> 一个动词拿到验收结果：结构体检 → 场景枚举 → 路径模拟 → 统一报告。
> 本 skill 是编排器，不复制方法论——各阶段按被引用 skill 的清单执行，方法论更新时自动跟随。

---

## 定位与分工

### Skill 治理家族边界

| Skill | 职责边界 | 何时用 |
|---|---|---|
| **`skill-acceptance`（本 skill）** | 单/批量与第三方 skill 验收编排（结构→场景→路径→报告，+可选效果层/设计品味） | 用户要验收 skill、验收方案、批量验收、判断第三方 skill 值不值 |
| **`skill-health-audit`** | 单 skill 结构体检清单与机械脚本（`audit_skill_health.py` / `preflight_check.py` / `check_orphan_dirs.py`） | 只做结构体检，或作为本流水线 Phase 1 的权威方法论源 |
| **`path-simulation`** | 场景枚举（步骤 0）+ 多路径流程走查（步骤 1 至末尾）+ 单目标流程走查模板 | 只做流程走查，或作为本流水线 Phase 2–3 的权威方法论源 |
| **`skill-acceptance-report-schema`** | 验收报告双层四区版式、台账字段口径（`scope`/`coverage`/`size`）与落盘规范权威 | 产出 Phase 4 报告、修复记录、效果层记录与登记 `ledger.json` 时参照 |

**⚠️ 成对发版约束（2026-12-08 定）**：本 skill 与 `skill-health-audit` 深度耦合——Phase 1 点名 `check_orphan_dirs.py` 与 5b/8i/8j 等步骤号、互引具体脚本；两仓版本必须**同轮推**（只发 acceptance 新版，拉旧版 health-audit 的用户 Phase 1 直接断链），`license` 字段跨仓同步统一（CC BY-NC 4.0）。

### 流水线阶段分工

| 阶段 | 引用 | 管什么 |
|---|---|---|
| Phase 1 结构体检 | **skill-health-audit**（体检清单 + audit_skill_health.py） | 按源清单全项执行（孤儿/断链、重复章节、代码块、权威声称、doc/script、触发词、旧口径对账、全量判据对账 8g 等，以源为准） |
| Phase 2 场景枚举 | **path-simulation 步骤 0** | 使用者场景矩阵（入口词/身份/输入形态/意图分支/产物去向），查整类用户未覆盖 |
| Phase 3 路径模拟 | **path-simulation 步骤 1 至末尾（含跨文件路径 #7）** | 3+ 条路径走查流程断链（标准/异常/跨文件必走），负例测试 + 回归用例 |
| 汇总报告 | path-simulation 步骤 4 | 问题清单（阻断/一般/建议）→ 等确认 → 修复重走；**报告版式以 `skill-acceptance-report-schema` 为权威**（与 path-simulation 单目标模板各自权威，仅共用严重度色点） |

**不做的**：不含发布到 GitHub 的流程（验收报告交付即止，发布由用户另行操作）；不含跨 skill 库级清理（`skill-library-audit` 职责）。

### 依赖关系（跨仓引用）

| 被引用 | 仓库 | 引用内容 | 未安装时 |
|---|---|---|---|
| skill-health-audit | github.com/Heybinshao/skill-health-audit | 体检清单 + audit_skill_health.py | 按 [附录 A](references/degraded-snapshots.md) 摘要执行（降级） |
| path-simulation | github.com/Heybinshao/path-simulation | 步骤 0 至末尾 + 场景矩阵 + 报告模板 | 按 [附录 B](references/degraded-snapshots.md) 最小流程执行（降级） |

⚠️ **本机装齐对应源 skill 时禁止照附录执行（读源不读附录）**，仅未装源时启用 [references/degraded-snapshots.md](references/degraded-snapshots.md) 降级快照。

---

## 按需加载路由表

> 执行中用 `grep -n` + `sed -n` 按需取节，禁止无脑整本加载全部 references。

| 场景 / 阶段 | 按需读取文件 | 内容摘要 |
|---|---|---|
| **执行单对象 Phase 0–5（默认单卡，自包含）** | [`references/acceptance-runbook.md`](references/acceptance-runbook.md) | 定界 / 结构 8 项 / 场景矩阵 / 3 条路径 / 四区报告 / 修复闸门；装了源 skill 也能直接跑 |
| 执行单对象 Phase 0–5 需核对完整判据与实测细则 | [`references/execution-details.md`](references/execution-details.md) | 派单 context 细则、并发改动处置、脚本绝对路径坑、收单复核、负例抽块实跑、残留与 2c 扫挡 |
| 生成类 skill / 第三方外来 skill / 效果层验证 | [`references/situational-phases.md`](references/situational-phases.md) | Phase 3 条 6 双实例差分、Phase 6b 第三方六步核查、Phase 6 效果层完整跑法与反模式 |
| 库内几十上百个 skill 批量/全量验收 | [`references/batch-acceptance.md`](references/batch-acceptance.md) | 主题聚批、频次×体量排序、429 冷却并发、交叉矛盾终审、台账收口与耗时预算 |
| Phase 5 修复前 / 规避主流程高频陷阱 | [`references/common-pitfalls.md`](references/common-pitfalls.md) | 修复五件套同步、双现场对账、禁写真实系统、并发改锚定、加载失控复盘与主流程陷阱表 |
| 评审 skill 的设计品味（Fable 5 七维度） | [`references/merged-fable5-skill-reviewer.md`](references/merged-fable5-skill-reviewer.md) | 原 `fable5-skill-reviewer` 全文：七维度评审标准与报告格式 |
| 历史降级快照（默认不读） | [`references/degraded-snapshots.md`](references/degraded-snapshots.md) | 仅在 runbook 不可用（离线 / 批量历史复核）时兜底；单对象验收用 runbook |

---

## 执行流程

> **默认单跳**：Phase 0–5 按 [`references/acceptance-runbook.md`](references/acceptance-runbook.md) 一页跑完（自包含，装不装 `skill-health-audit` / `path-simulation` 都能执行）。本文件下方各 Phase 是**编排与边界**；方法论的权威深版仍在源 skill，需要深挖/引用原文时再按分工表跳，不要为了跑一次普通验收先加载 3 个 skill。

### Phase 0: 定界（1 分钟）

> 完整细则（并发改处置、靶区防线、30K 拆轮与加载闸门事故复盘）见 [`references/execution-details.md`](references/execution-details.md)「Phase 0: 定界细则」。

1. **校验 `skill_dir`**：确认本地绝对路径；**不存在或读不到 `SKILL.md` → 停**，不进入 Phase 1。
2. **确认类型**：流程类 → 全流程；纯知识类 → 只跑 Phase 1（Phase 2–3 跳过并注理由）；**生成类** → 全流程 + 双实例差分（Phase 3 条 6）；**方案/plan 类** → 全流程 + 先读 health-audit 8d 延伸与 path-simulation 坑表。
3. **确认 scope**：`增量`（默认，审本轮变更）或 `全量`（审整个 skill）。判据权威 = health-audit 8g「触发档位」；多参考文件时增量轮也不豁免 8g/#7，跳过须在「覆盖」行显式标注；`references` 数量不触发升全量。
4. **确认所有权**：自有 skill → 可修复；第三方/官方 → 只报告不修改。
5. **双现场基线与派单时刻重取锚点**：同时记本地与公开仓 frontmatter（仅认 `name`/`version`/`description`，`triggers:` 为死配置）。🔴 **派单时刻必须重取 `version` + `sha256` + 字符/字节数**；若验收期间被并发改，查 `.curator_ledger.jsonl` 定位来源，结论对终态重核并单列问题，禁静默替换基线。
6. **默认深度档位**：日常/小版本 → 增量档（**默认不配预埋靶区**，目标墙钟 ≤10 分钟）；大版本/发布前/明说「全面/深度」 → 全量档（可配定向靶区）。派单须显式声明档位与是否配靶区。
7. **自指场景**：验 `skill-acceptance` 自己照常全流程 + 派子代理，不降档。
8. **加载经济与分段部署**：跨 skill 用 `grep -n` + `sed -n`，**别整本 `skill_view`**；机械项先跑 `preflight_check.py`；>30K 长对象全量档可拆两轮；`skill_view` 返回 dedup 空壳时直接 `read_file` 读磁盘。
9. **🔴 单对象验收一律派子代理**：一律走 `delegate_task`，主会话只做定界、派单、收单、汇报与台账，不自跑 Phase 1–3。
   - **派单五项必填**：①绝对路径 + `version` + `sha256`；②本轮变更清单；③只验不修，**禁写真实系统、禁写被测目录**；④要跑的 Phase；⑤输出形状（问题清单 + 覆盖账 + 走查轨迹，标实读/未核实）。⚠️ `output_schema` 只写 `properties`/`required`，顶层不放 `type: "object"`——roster 类 delegation 后端不认顶层 `type`，整单拒发不启动，重发才跑得起来。
   - **加载闸门**：`SKILL.md` 分段读、`references/` 用 `grep`/`sed`、`skill_view` ≤1 次；同区间重复读 ≥3 次或累计 >30K 字符即停手改 `grep`/`sed`。

### Phase 1: 结构体检（按 skill-health-audit 执行）

> 源仓库：github.com/Heybinshao/skill-health-audit。未安装时按 [附录 A](references/degraded-snapshots.md) 降级执行；完整调用坑见 [`references/execution-details.md`](references/execution-details.md)「Phase 1: 结构体检细则」。

1. **定位并运行体检脚本（`find` 不限深度）**：`HA=$(find ~/.hermes/skills -name audit_skill_health.py | head -1)`，`python3 "$HA" <绝对路径>`。⚠️ **`<skill_dir>` 必须传绝对路径**，传相对路径会按 cwd 解析导致误报缺 `SKILL.md`。
2. **一次跑预检拿齐机械证据**：`python3 "$(dirname "$HA")/preflight_check.py" <绝对路径>`（元信息/引用/2b/2c/5b/8g 线索，替代十余条散装命令）；另跑 `check_orphan_dirs.py` 巡检孤儿目录（8k）。
3. **人工核实脚本不覆盖项**：按源清单逐项执行（7 权威声称、7b 可执行契约、7c 文档命令与外部指针、8/8b/8c/8d/8e/8f、8g 按候选与 lure 驱动对账、8h/8i/8j）。
4. **自动化初报不当结论**：孤儿/断裂与 2c 候选先定性（示例占位不修，跨 skill 引用由脚本识别为 ℹ️ 非问题）。
5. 结构问题记入问题清单第一段（标注「结构」类）。

### Phase 2: 场景枚举（按 path-simulation 步骤 0 执行）

> 源仓库：github.com/Heybinshao/path-simulation。未安装时按 [附录 B](references/degraded-snapshots.md) 降级执行。

1. 五维穷举：入口词 / 用户身份 / 输入形态 / 意图分支 / 产物去向。
2. 产出场景矩阵：用户类型 × 说法 × 期望结果 × 是否有指引。
3. **「无指引」行 = 横向缺口**，记入问题清单第二段（标注「覆盖」类）。
4. 选定 Phase 3 路径入口（至少标准 1 + 异常 1 + 跨文件 1），**每个触发词（含低频归档/发布/导出分支）至少被一条路径覆盖**。

### Phase 3: 路径模拟（按 path-simulation 步骤 1 至末尾执行）

> 未安装时按 [附录 B](references/degraded-snapshots.md) 最小流程执行。

1. 逐路径走查，只记录不报告。
2. **断言复核纪律**：脚本断言报 ✗ 先三查断言自身（编码/前提/归因），模拟器也会错。
3. 带脚本的对象跑负例测试（喂坏输入验证真能拦）。
4. 跨文件路径必走：`SKILL.md` ↔ `references/` ↔ `scripts/` 三方一致性。
5. 全部路径走完后与 Phase 1 结构问题合并成统一问题清单。
6. **生成类对象走双实例差分（产物对产物）**：用被测 skill 与权威路径以同参数各建一实例，逐项 diff 产物与创建后副作用；建/删真实对象须主会话执行或明确授权，删前先把实测值落进被测 skill。完整操作细则见 [`references/situational-phases.md`](references/situational-phases.md)「Phase 3 条 6：生成类对象走双实例差分（产物对产物）」。

### Phase 4: 统一报告（🔴 报告先于修复）

> 报告版式与台账口径以姊妹 skill `skill-acceptance-report-schema` 为唯一权威；收单复核与落账细则见 [`references/execution-details.md`](references/execution-details.md)「Phase 4: 统一报告、收单复核与台账细则」。

- **报告结构与覆盖声明**：双层四区输出，问题按严重度排序编号并标**责任三分**（本轮引入 / 存量 / 流程失误）；「覆盖」行必写执行形态（子代理附 delegation id 与轮次）。
- **汇报交付**：报告落盘后用 `MEDIA:` 交付绝对路径卡片，正文只给**精编三件**（①问题清单表 ②覆盖账一行 ③待拍板表），不复述全文。
- **🔴 待拍板表红线**：每行一个可回编号（用户回「1 3」即执行），列「事项｜类型｜我的推荐｜不做会怎样」，**禁用 P1/P2/P3 或散文替代编号**。
- **收单复核**：通读覆盖账与走查轨迹（顺手观察坐实并入、证伪入误报表）；报「矛盾」必读整段三分类；逐条核「建议修法」字段/命令/路径可执行性。
- **🔴 脚本全绿 ≠ 交付可用**：audit/preflight/linter 全绿后仍须人工核已知盲区（照做命令实跑、引号节名可 grep、外迁未断消费方、未超体量线），另加两类**恒绿盲区**——references/ 内部的相对链接、指针括注里的宣称数，清单与核法见 [`references/common-pitfalls.md`](references/common-pitfalls.md)「结构体检的恒绿盲区」。
- **确认与台账**：**等使用者确认后才修**；交付后登记 `~/workspace/skill-acceptance/ledger.json`（批量落 `batch-*/ledger.json`；若被归档先 `find ~/workspace -name ledger.json` 找回，禁新建空台账），必填 `status`/`issues`/`fixed`/`note`/`scope`/`coverage`/`executor`/`size`（`len()` 字符数）。

### Phase 5: 修复与重走（确认后执行）

> 修复前必读 [`references/common-pitfalls.md`](references/common-pitfalls.md)；负例抽块与扫挡细则见 [`references/execution-details.md`](references/execution-details.md)「Phase 5: 修复、负例实跑与收尾扫描细则」。

1. 按确认范围修；**「全修」含 🟢 建议级**，确不修某条须在修复记录单列理由与既有落点，不静默跳过；`issues` 固定记本轮发现数，`fixed` 可大于 `issues`。修完**逐条正向 grep 每条修复的新串落位**，不只反向 grep 旧串清零——漏 patch 的那条旧串本来就命中不到，反向检查恒绿，只有新串落位能当场抓出漏改。
2. 负例 + 回归验证；**文档内可执行代码块原样抽取在副本数据上实跑正负例**，绝不对真实库试写。
3. 修复涉及新坑模式 → 询问是否回写被测 skill 的 `references/common-pitfalls.md`。
4. 重走验证并复跑体检脚本与预检，确认结构不回退。
5. 终态另立 `<日期>-修复记录-v<新版本>.md`（与报告同目录），**不回改验收报告**；台账追加 `fixed`/`note`/`size`。
6. 🔴 解释数字/口径差异前必须追到实测出处，无实测支撑的改如实口径，禁编解释。
7. 数字/口径类批量修复必跑**残留扫描**（旧值 0 命中、新值命中数符合预期），结果写入修复记录。
8. 修复轮收尾必重跑 **health-audit 2c 全量扫挡**，逐条核验全部引号节名防止改标题打断刚补的指针。

### Phase 6: 效果层（2026-09-27 增 · 可选 · 正交档，不占主流程编号）

> 答的是**「第二次是否比第一次省」**（跳过不影响 `status`，未跑则报告标「效果层未跑（理由）」）。完整跑法、基线取数与独立落盘细则见 [`references/situational-phases.md`](references/situational-phases.md)「Phase 6：效果层（2026-09-27 增 · 可选 · 正交档，不占主流程编号）」。

- **前置与跑法**：高频日常 skill 或用户明说验证效果时跑；须有同口径历史首轮基线（`session_search` 或 `~/.hermes/backups/skills/` 旧版，两处皆无即停）；必须**开新会话 + 换未参与编写的真实案例 + 走用户触发词入口**。
- **反模式与落盘**：🔴 禁自测/同会话派单充效果档，禁拿绝对值当结论；结论落独立 `<日期>-效果层-<skill名>-v<版本>.md`，不回改已交付验收报告。

### Phase 6b: 第三方/外来 skill 的适用性验证（无基线场景）

> 触发：用户说「这是别人的 skill，先验证一下有没有用」，或问 hub / GitHub 装来的 skill 值不值得留。
> 与 Phase 6 的分工：6 比「第二次 vs 第一次」，6b 比「**它 vs 你现在的手段**」。外来 skill 没有首轮基线，调用模型判定照 skill-health-audit 8i 四问先答。结论必出两个量化数：**有效率**（分区）与**成本对比**（token），不给二元「能用/不能用」。
>
> 完整六步核查细则与结论形态见 [`references/situational-phases.md`](references/situational-phases.md)「Phase 6b：第三方/外来 skill 的适用性验证（无基线场景）」。

---

## 批量验收模式

库里几十上百个 skill 全量验收时启用：按主题聚批 → 按「使用频次 × 体量」降序 → `delegate_task` 并发只验不修（遇 429 冷却 4 分钟缩并发）→ 子代理交叉矛盾由主会话读源码终审 → 脚本断言同样复核 → 逐条登记台账（`coverage` + `scope`，禁裸「已验收」，默认不跑效果层）→ 按体量估算耗时预算。

完整 7 条实战细则见 [`references/batch-acceptance.md`](references/batch-acceptance.md)。

## 修复环节常见坑

⚠️ 验收修复（版本 bump / 双现场同步 / 元数据五件套）的高频坑见 [references/common-pitfalls.md](references/common-pitfalls.md)——执行 Phase 5 修复前必读：push ≠ 发布完成、版本号 replace 静默滑过、双现场互为基线。主流程高频陷阱表（增量免走令、副本漂移、自动化初报、无取数步骤判据等）同见该文件「验收主流程高频陷阱」节。

## 报告落盘

验收报告写到**工作台**（如 `~/workspace/skill-acceptance/<skill名>/`），不写进被测 skill 目录——被测 skill 只收「修复后的内容变更」，验收过程件不进。

## 附录：降级快照（权威在被指 skill 仓库）

**只在**当前环境装不了 `skill-health-audit` / `path-simulation` 时读它；装了就走 Phase 1 / Phase 3 的权威流程——摘要与权威并存 = 双向漂移源（2026-09-22 外迁，附则外迁后主文件显著缩小；具体字符数是一次性统计的产物，此处不复写——写死必漂）。

→ [references/degraded-snapshots.md](references/degraded-snapshots.md)：附录 A 体检摘要（8c 触发词 ≤60 硬约束仍适用）｜附录 B 最小路径模拟五步 + 「🔴 报告先于修复」。
