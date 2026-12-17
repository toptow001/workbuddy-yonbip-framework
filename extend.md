# 二次开发 / 扩展指南（框架版）

> 把"怎么扩展这套框架"讲透：下面每个文件都能**点击打开**，所有代号用大白话解释。
> 配合 [README.md](./README.md) 使用。
> 核心原则：**框架给完整能力与配置层，扩展全靠接收方生成数据**——改配置、加单据、改格式、加零件，都不用改核心脚本。

## 目录

- [整体扩展思路（总览）](#sec-overview)
- [一、主要模块与文件索引（点击打开）](#sec-index)
- [二、触发与引用](#sec-trigger)
- [三、参数说明（通俗版）](#sec-params)
- [四、作用机制](#sec-mechanism)
- [五、完整扩展流程](#sec-flow)
- [六、术语词典（减少专业词）](#sec-gloss)

---

## 整体扩展思路（总览） <a id="sec-overview"></a>

这套框架把"代码能力"和"你的业务数据"彻底分开：

```
┌─────────────────────────────────────────────────────────────┐
│  框架包（随仓库发布，完全脱敏，脚本齐全）                         │
│  ┌───────────────────────┐  ┌───────────────────────────┐   │
│  │ 制单技能               │  │ 归档技能                   │   │
│  │ scripts/ 全套能力脚本   │  │ scripts/ 全套能力脚本      │   │
│  │  · 门禁 ego_gate.mjs   │  │  · 归档/台账/下载/预检      │   │
│  │  · 导航 ego_nav.mjs    │  │  · 学习/审计/工具集        │   │
│  │  · 抓页 learn.py       │  │ references/ 方法论         │   │
│  │  · 配置层 runtime_cfg  │  │ 配置层 runtime_cfg        │   │
│  └───────────┬───────────┘  └─────────────┬─────────────┘   │
└──────────────┼──────────────────────────────┼─────────────────┘
               │ init 初始化                   │ init 初始化
       ┌───────▼────────┐            ┌─────────▼──────────┐
       │ profile.json    │            │ profile.json       │
       │ (你的个人信息,   │            │ (你的个人信息,      │
       │  不随包发布)     │            │  不随包发布)        │
       │ + 业务知识字典   │            │ + 业务知识字典      │
       └────────────────┘            └────────────────────┘
```

**初始化只做两件事**：问你 4 个必要信息（姓名 / 公司 / 网址 / 归档根），自动推导其余路径并探测 node / ego-browser；业务知识字典留空，实际使用中由学习工具自动补全。所有脚本通过 `runtime_config.py/.mjs` 从 `profile.json` 读取这些值——**没有写死在代码里**。

**你能扩展的**：
- 加一种新单据 → 生成 L1–L5 学习产物（[scaffold.py](./yonbip-reimburse@framework/scripts/scaffold.py) / [learn.py](./yonbip-reimburse@framework/scripts/learn.py)）
- 改默认数据格式 → 编辑 [layers.v1.json](./yonbip-reimburse@framework/references/layers.v1.json) 升版本
- 改个人信息 / 环境路径 → 初始化时的 `profile.json`（不用改代码）
- 改业务知识（供应商/科目/项目/账号）→ 由学习沉淀到 `profile.json` 的字典（不用手填）
- 换归档落位规则 → 改 [dirs.md](./place-on-file@framework/references/dirs.md) 或让学习更新归类规则

**你一般不用改的**：`scripts/` 里的能力脚本——它们是脱敏、配置驱动、经过验证的通用逻辑。

---

## 一、主要模块与文件索引（点击打开） <a id="sec-index"></a>

### 模块 A：制单框架技能 `yonbip-reimburse@framework/`

| 文件 | 点击打开 | 作用（大白话） |
| ---- | ---- | ---- |
| 控制面 | [SKILL.md](./yonbip-reimburse@framework/SKILL.md) | 触发 / 门禁 / L1–L5 分层数据库 / 自动分流的方法论（不含具体单据值） |
| 配置模板 | [profile.example.json](./yonbip-reimburse@framework/profile.example.json) | 无隐私的配置样例，init 后生成 `profile.json` |
| 初始化 | [init.py](./yonbip-reimburse@framework/init.py) | 问 4 项必要信息 → 自动推导路径 → 探测 node/ego-browser → 写 profile.json |
| 配置读取层 | [runtime_config.py](./yonbip-reimburse@framework/scripts/runtime_config.py) | 所有脚本从这里读配置（Python） |
| 配置读取层(JS) | [runtime_config.mjs](./yonbip-reimburse@framework/scripts/runtime_config.mjs) | 所有 mjs 脚本从这里读配置（Node） |
| 门禁护栏 | [ego_gate.mjs](./yonbip-reimburse@framework/scripts/ego_gate.mjs) | 门禁唯一实现（Node）：一条龙过门 / 运行时审计 / 防串任务 |
| 固定流程套装 | [ego_nav.mjs](./yonbip-reimburse@framework/scripts/ego_nav.mjs) | 导航 / 登录 / 查询 / 日期筛选等确定性操作 |
| 指南缓存 | [ego_guide.mjs](./yonbip-reimburse@framework/scripts/ego_guide.mjs) | 把 ego-browser 指南缓存到本地，按需读节、省 token |
| 登录预检模板 | [ego_bmp_preflight.template.mjs](./yonbip-reimburse@framework/scripts/ego_bmp_preflight.template.mjs) | 复制后改 space 名即用；登录态判定读 profile 的用户名 |
| 学习动作 | [learn.py](./yonbip-reimburse@framework/scripts/learn.py) | 走门禁 → ego-browser 抓真实值 → 分流写公共库/差异库 → 校验 |
| 骨架生成 | [scaffold.py](./yonbip-reimburse@framework/scripts/scaffold.py) | 输入单据名 → 建空 L1–L5 骨架 |
| 格式校验 | [validate_layers.py](./yonbip-reimburse@framework/scripts/validate_layers.py) | 校验 L 层文件符合 layers.v1.json |
| 格式定义 | [layers.v1.json](./yonbip-reimburse@framework/references/layers.v1.json) · [layers.md](./yonbip-reimburse@framework/references/layers.md) | L1–L5 每层的数据结构（机器读 + 人读） |
| 经验规范 | [exp-schema.md](./yonbip-reimburse@framework/references/exp-schema.md) | 经验本格式（无论是否启用都随包发） |
| 交接协议 | [next-hop.md](./yonbip-reimburse@framework/references/next-hop.md) | "做完交给下一个技能"的数据格式 |

### 模块 B：归档框架技能 `place-on-file@framework/`

| 文件 | 点击打开 | 作用（大白话） |
| ---- | ---- | ---- |
| 控制面 | [SKILL.md](./place-on-file@framework/SKILL.md) | 查目录 → 取数 → 确认 → 落位 → 登记表 → 报告 |
| 配置模板 | [profile.example.json](./place-on-file@framework/profile.example.json) | 同制单技能 |
| 初始化 | [init.py](./place-on-file@framework/init.py) | 问 4 项必要信息 + 自动推导（同制单技能） |
| 配置读取层 | [runtime_config.py](./place-on-file@framework/scripts/runtime_config.py) · [.mjs](./place-on-file@framework/scripts/runtime_config.mjs) | 从 profile.json 读配置 |
| 归档编排 | [archive_supplier_packages.py](./place-on-file@framework/scripts/archive_supplier_packages.py) | 解压→删审核页→移出库单→提元数据→归档→落库→清理 一条龙 |
| 台账写入 | [archive_table.py](./place-on-file@framework/scripts/archive_table.py) | 写 Excel 登记表：archive/batch/yonbip/status/audit 等模式 |
| 归档操作 | [archive_op.py](./place-on-file@framework/scripts/archive_op.py) · [classify_cleanup.py](./place-on-file@framework/scripts/classify_cleanup.py) | 落位与清理的机械动作 |
| 预检 / 学习 / 审计 | [archive_pre_flight.py](./place-on-file@framework/scripts/archive_pre_flight.py) · [learning_audit.py](./place-on-file@framework/scripts/learning_audit.py) · [on_failure_check.py](./place-on-file@framework/scripts/on_failure_check.py) | 动手前预检 / 收尾审计 / 失败查本 |
| 交接 | [make_handoff.py](./place-on-file@framework/scripts/make_handoff.py) | 写交接 JSON 给制单技能 |
| 工具集（tools/） | ego 下载库 / 二维码下载 / 扫描拆分 / 分配表生成 / 空白页清理 等 | 各归档子场景的专用工具，参数化后随包发布 |
| 共享工具库 | [lib/common.py](./place-on-file@framework/scripts/lib/common.py) | 解压、元数据提取、附件分类等可复用纯函数 |
| 目录模板 | [dirs.md](./place-on-file@framework/references/dirs.md) | 归档落位目录结构（根目录由 profile.archive_root 决定，不写死） |
| 工具注册表 | [tool-vault.md](./place-on-file@framework/references/tool-vault.md) | 有哪些工具、怎么调用、依赖什么 |

---

## 二、触发与引用 <a id="sec-trigger"></a>

### init.py（初始化，手动触发一次）

- **触发**：`python init.py --skill .`
- **只问 4 件必要信息**：姓名、公司全称、业务系统网址、归档根目录。
- **自动推导**：技能家目录、知识库路径、台账/日志路径、node 可执行文件、ego-browser 位置、公司简称。
- **业务知识留空**：`suppliers`/`locations`/`subjects`/`utility_accounts` 初始为空，由学习补全。
- **产出**：本地 `profile.json`（含个人信息，不进包）。

### learn.py（制单：从页面学）

- **触发**：`python scripts/learn.py --doc_type 通用报销单`（或 `--from-json 元素.json` 跳过浏览器）
- **引用**：走 `ego_gate.mjs` 门禁 → 读 `profile.json` 的 `yonbip_url`/`ego_browser` → 经 `ego-browser nodejs` 抓页面 → 分流写 `common/ui.md` 与 `forms/<单据>.md` → `validate_layers.py` 校验。
- **降级**：ego-browser 未关联 / 抓页失败时生成元素模板 JSON，`--from-json` 传入同样能分流。

### ego_gate.mjs / ego_nav.mjs（门禁与导航，制单运行时）

- **门禁**：`node scripts/ego_gate.mjs prep --json @prep.json`（wake+g1+g2 一条龙）；运行时审计、防串任务，状态按空间分文件。
- **导航**：固定点击流程调 `ego_nav.mjs` 的 `NavSession`（导航/查询/登录/填写）。
- **配置**：网址从 `profile.yonbip_url` 读，登录人从 `profile.user_name` 读，不再写死。

### 归档工具（归档运行时）

- 按 [SKILL.md](./place-on-file@framework/SKILL.md) 的阶段（P0–P5）触发对应脚本；所有路径从 `profile.archive_root` 读，业务规则从 `profile` 的业务知识字典读（学习生成）。

### 交接（下一跳）

- 归档技能做完 → `make_handoff.py` 写交接 JSON → 制单技能读它（避免对话复述业务数据）。两技能靠契约对接，不写死对方名字。

---

## 三、参数说明（通俗版） <a id="sec-params"></a>

### 3.1 配置文件 profile.json（init 生成，不随包）

| 参数 | 谁填的 | 大白话 |
| ---- | ---- | ---- |
| `user_name` | 你（初始化问） | 你的姓名，用于报销人 / 登录态判定 |
| `company_name` | 你（初始化问） | 公司全称，用于发票购方等 |
| `yonbip_url` | 你（初始化问） | 业务系统网址，learn 抓页面用 |
| `archive_root` | 你（初始化问） | 归档根目录，文件落位的根 |
| `company_short` / `wb_home` / `kb_home` / `ledger_xlsx` / `log_dir` / `desktop` / `node_bin` / `ego_browser` | init 自动推导 | 各类路径与可执行文件位置，不用手填 |
| `suppliers` / `locations` / `subjects` / `utility_accounts` | 学习自动生成 | 供应商、地点、科目、水电账号等业务知识；初始为空 |
| `experience_enabled` | init 问开关 | 经验库：`true` 启用查本，`false` 跳过 |

### 3.2 脚本命令行参数（常用）

| 参数 | 出现在 | 大白话 |
| ---- | ---- | ---- |
| `--skill` | 初始化 / 部分脚本 | 本技能目录的绝对路径 |
| `--doc_type` | scaffold / learn / validate_layers | 单据类型名，同时用作文件名 |
| `--from-json` | learn | 你提供的元素 JSON 文件，跳过浏览器直接分流 |
| `--space` / `--json` | ego_gate | 门禁：任务空间名 / 门禁载荷（支持 @文件） |
| `--quiet` | ego_gate | 只输出一行结果，省 token |
| `--apply` | 归档类脚本 | 真正执行（不加通常是预览/dry-run） |

### 3.3 格式定义 layers.v1.json

| 段 | 字段 | 大白话 |
| ---- | ---- | ---- |
| `version` | 如 `v1` | 格式版本号；改格式升 `v2` |
| `common` | `fields` | 公共库（UI 零件）的列：零件编号 / 类型 / 身份 / 点击提示 |
| `doc` | `fields` | 差异库（单据内容）的列：字段名 / 默认值 / 是否组织专属 / 下拉项 |

### 3.4 经验本格式 exp-schema.md

一条经验固定 7 字段：**动作 / 动机 / 原因 / 环境 / 结果 / 已尝试 / 标签**；`状态` 取值 `待晋升 / 有效 / 已覆盖`。不记屏幕坐标，只记元素"身份"（按钮文字、控件类型）。

---

## 四、作用机制 <a id="sec-mechanism"></a>

### 4.1 门禁（动手前先确认）—— ego_gate.mjs

三道关 + 运行时审计，过完才允许真正操作：

- **G1 路由门**：去哪个单据、哪个系统、入口对不对；
- **G2 入口门**：从哪个入口进、是否追加、是否复用标签页；
- **G3 失败门**：动手前查经验本有没有禁止性坑，命中就拦。
- **运行时审计**：脚本声明"要查询"必须有真的查询动作与行数证据；声明导航必须有导航记录；防串任务（空间名不一致直接拦）。

门禁状态按任务空间分文件，30 分钟有效（过期需重新 `wake`/`prep`）。

### 4.2 配置层（脱敏的核心）

所有原本写死的信息（姓名 / 公司 / 网址 / 路径 / 账号 / 供应商）统一走 `runtime_config.py/.mjs` 从 `profile.json` 读取：

- 未初始化（占位符）时返回安全默认值，脚本不崩；
- 初始化后读到你的真实值，功能完整；
- 业务知识字典为空时，相关脚本用通用默认 / 提示学习，不硬编码任何一家的数据。

### 4.3 经验库与学习审计（可选）

由 `profile.experience_enabled` 统一控制：

- **开着**：失败自动查本（禁止项命中就拦）+ 收尾自动审计（汇总待晋升经验、检查工具复用），形成"学 → 审 → 晋升"闭环；
- **关着**：干净跳过，不报错、不半残。

### 4.4 L1–L5 分层数据库 + 自动分流（learn.py）

```
读路由(G1) → 读逻辑(layers.v1.json 定抓哪层)
   → 配置自检(profile 的 yonbip_url / ego_browser)
   → ego-browser 抓页面(结构 + 真实值)
   → 分流写回：UI 类→common/ui.md（去重）；内容类→forms/<单据>.md
   → validate_layers 校验
```

### 4.5 归档流水线与自学习

按 SKILL.md 的 P0–P5 阶段推进；每处理一份真实文件，归类判断（供应商、科目、目录、账号）沉淀进 `profile.json` 的业务知识字典，越用越准，无需手填。

### 4.6 脚本化触发与工具复用

关键步骤都是独立脚本显式触发（`init.py`/`learn.py`/`ego_gate.mjs`/`archive_table.py` 等），好处：Agent 不能跳过、入参产物落文件可复现、收尾审计核对工具是否登记复用。

---

## 五、完整扩展流程 <a id="sec-flow"></a>

### 流程 A：新增一种单据

```
scaffold.py --doc_type 我的单据        # 建空 L1–L5 骨架
   ├─ 手动：照 example.md 填 forms/<我的单据>.md
   └─ 从页面学：learn.py --doc_type 我的单据 → 抓真实值 → 分流写库
validate_layers.py --doc_type 我的单据   # 校验格式（不合就拦）
```

### 流程 B：改 L1–L5 默认格式

```
编辑 layers.v1.json（version v1→v2，改 fields）
   → scaffold.py 按新格式重建骨架 → validate_layers.py 按 v2 把关
旧数据仍按 v1 读取，不破坏已有单据库。
```

### 流程 C：启用经验库

```
init.py 选启用 → profile.experience_enabled=true
   → 失败查本 + 收尾审计（学→审→晋升闭环）
```

### 流程 D：补充业务知识（不用手填）

```
日常归档/制单中，技能把真实供应商/科目/地点/账号
   → 自动沉淀到 profile.json 的 suppliers/locations/subjects/utility_accounts
后续同类任务直接用，越用越准；这些是你本地数据，不随包发布。
```

---

## 六、术语词典（减少专业词） <a id="sec-gloss"></a>

| 词 | 大白话 |
| ---- | ---- |
| 门禁（GATE） | 动手前先过的确认关：去哪、从哪进、以前有没有栽过禁止的坑；由 ego_gate.mjs 实现 |
| 唤醒（WAKE） | 任务开始/中断续接时，翻经验本 + 看上次停在哪 |
| 经验库 | 记"这次成败中学到的可复用方法"的本子；可选，关了就跳过 |
| 分层（L1–L5） | 把单据知识分 5 层：L1 路由 → L2 逻辑 → L3 界面 → L4 交互 → L5 内容 |
| 公共库 / 差异库 | 公共库=所有单据通用的界面零件（去重共享）；差异库=每张单据专属内容 |
| 下一跳 | 一个技能做完，把结果结构化交给下一个技能的约定（JSON 契约） |
| 台账 | 一张 Excel 记录表，记"做了什么单/落哪位" |
| profile.json | 你的个人/环境配置（init 生成，含姓名公司网址路径，不随包发布） |
| runtime_config | 配置读取层：脚本通过它读 profile.json，实现脱敏 |
| 业务知识字典 | profile 里的 suppliers/locations/subjects/utility_accounts，由学习生成 |
| 制单 | 在浏览器里把一笔业务填成系统里的单据草稿 |
| 归档 | 把文件/单据按规则放进结构化目录，并登记 |
| ego-browser（ego lite） | 浏览器执行器：打开页面、定位元素、抓结构/真实值、点击填写与下载；须经桌面进程启动 |
