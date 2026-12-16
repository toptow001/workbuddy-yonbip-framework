# 二次开发 / 扩展指南（框架版）

> 把"怎么扩展这套框架"讲透：下面每个文件都能**点击打开**，所有代号用大白话解释。
> 配合 [README.md](./README.md) 使用。
> 核心原则：**框架只给骨架与引擎，扩展全靠接收方生成数据**——改配置、加单据、改格式、加零件，都不用动引擎代码。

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

这套框架把"控制逻辑"和"业务数据"彻底分开：

```
┌─────────────────────────────────────────────────────────────┐
│  wb-skill-engine（通用引擎，别改）                              │
│  门禁 / 唤醒 / 经验 / 根因 / 注册检索 / 台账写入                 │
└───────────────┬─────────────────────────┬───────────────────┘
                │ 被调用                    │ 被调用
        ┌───────▼────────┐        ┌─────────▼──────────┐
        │ 制单框架技能      │        │ 归档框架技能         │
        │ 只提供：         │        │ 只提供：            │
        │  config + 数据   │        │  config + 数据      │
        │  (L1–L5 学习产物)│        │  (目录/归类规则)    │
        └────────────────┘        └─────────────────────┘
```

**你能扩展的，都在"数据"这一侧**：

- 加一种新单据 → 生成它的 L1–L5 学习产物（[scaffold.py](./yonbip-reimburse@framework/scripts/scaffold.py) / [learn.py](./yonbip-reimburse@framework/scripts/learn.py)）
- 改默认数据格式 → 编辑 [layers.v1.json](./yonbip-reimburse@framework/references/layers.v1.json) 升版本
- 加公共界面零件 → 写进 [common/ui.md](./yonbip-reimburse@framework/references/common/ui.md)
- 启用经验库 → [init.py](./yonbip-reimburse@framework/init.py) 选开
- 换归档落位规则 → 改 [dirs.md](./place-on-file@framework/references/dirs.md)

**你一般不用改的**：`wb-skill-engine/` 里的引擎脚本——两个技能共用，改一处全体受益。

---

## 一、主要模块与文件索引（点击打开） <a id="sec-index"></a>

### 模块 A：通用引擎 `wb-skill-engine/`

| 文件 | 点击打开 | 作用（大白话） |
| ---- | ---- | ---- |
| 引擎说明 | [SKILL.md](./wb-skill-engine/SKILL.md) · [engine.md](./wb-skill-engine/references/engine.md) | 引擎装了哪些通用机制、怎么被调用 |
| 流程引擎 | [flow.py](./wb-skill-engine/scripts/flow.py) | 门禁（动手前先确认）/ 唤醒（续接翻经验）/ 经验查写 / 根因分层 / 注册检索 / 收尾钩子 |
| 收尾审计 | [audit.py](./wb-skill-engine/scripts/audit.py) | 任务做完后，汇总"待晋升经验"、检查工具复用 |
| 收尾硬验证 | [preflight.py](./wb-skill-engine/scripts/preflight.py) | 门禁/阶段/审计缺项就拦，不允许半残收工 |
| 失败查本 | [onfail.py](./wb-skill-engine/scripts/onfail.py) | 出错时自动翻经验本，命中禁止项就拦 |
| 经验格式校验 | [validate_exp.py](./wb-skill-engine/scripts/validate_exp.py) | 校验一条经验格式对不对（禁止记屏幕坐标） |
| 规则晋升 | [rules.py](./wb-skill-engine/scripts/rules.py) | 把"可转正"的经验固化进规则文件 |
| 台账写入器 | [ledger.py](./wb-skill-engine/scripts/ledger.py) | 通用写 Excel 台账：按表头自适应列、锁文件、样式继承 |

### 模块 B：制单框架技能 `yonbip-reimburse@framework/`

| 文件 | 点击打开 | 作用（大白话） |
| ---- | ---- | ---- |
| 控制面 | [SKILL.md](./yonbip-reimburse@framework/SKILL.md) | 触发 / 门禁 / L1–L5 分层数据库（学习系统负责写入）/ 自动分流的方法论（不含具体单据值） |
| 配置模板 | [config.example.json](./yonbip-reimburse@framework/config.example.json) | 无隐私的配置样例，复制成 `config.json` 后填你自己的 |
| 初始化 | [init.py](./yonbip-reimburse@framework/init.py) | 复制配置、问是否启用经验库、关联 ego-browser（ego lite） |
| 格式定义 | [layers.v1.json](./yonbip-reimburse@framework/references/layers.v1.json) · [layers.md](./yonbip-reimburse@framework/references/layers.md) | L1–L5 每一层的数据结构（机器读 + 人读） |
| 经验规范 | [exp-schema.md](./yonbip-reimburse@framework/references/exp-schema.md) · [exp-schema.json](./yonbip-reimburse@framework/references/exp-schema.json) | 经验本格式（无论是否启用都随包发） |
| 易变规则 | [runtime.json](./yonbip-reimburse@framework/references/runtime.json) | 平台→工具映射等可改的业务规则 |
| 交接协议 | [next-hop.md](./yonbip-reimburse@framework/references/next-hop.md) | "做完交给下一个技能"的数据格式 |
| 范例单据 | [example.md](./yonbip-reimburse@framework/references/example.md) | 带 `{{占位符}}` 的样例，照着填 |
| 骨架生成 | [scaffold.py](./yonbip-reimburse@framework/scripts/scaffold.py) | 输入单据名 → 建空 L1–L5 骨架 |
| 格式校验 | [validate_layers.py](./yonbip-reimburse@framework/scripts/validate_layers.py) | 校验生成的 L 层文件符合 [layers.v1.json](./yonbip-reimburse@framework/references/layers.v1.json) |
| 学习动作 | [learn.py](./yonbip-reimburse@framework/scripts/learn.py) | 走引擎流程 → 从浏览器页面（ego-browser）抓真实值 → 分流写公共库/差异库 |
| 公共库（学后生成） | [common/ui.md](./yonbip-reimburse@framework/references/common/ui.md) | 通用界面零件，全单据共享、自动去重 |
| 差异库（学后生成） | [forms/](./yonbip-reimburse@framework/references/forms/) | 每张单据一份，只记本单专属内容 |

### 模块 C：归档框架技能 `place-on-file@framework/`

| 文件 | 点击打开 | 作用（大白话） |
| ---- | ---- | ---- |
| 控制面 | [SKILL.md](./place-on-file@framework/SKILL.md) | 查目录 → 取数 → 确认 → 落位 → 报告（不含具体业务名） |
| 配置模板 | [config.example.json](./place-on-file@framework/config.example.json) | 归档总目录 / 台账 / 发票平台等 |
| 初始化 | [init.py](./place-on-file@framework/init.py) | 同制单技能 |
| 目录模板 | [dirs.md](./place-on-file@framework/references/dirs.md) | 归档落位的目录结构（由 config 配置，不写死） |
| 归类逻辑 | [classify.md](./place-on-file@framework/references/classify.md) | 判断"这份文件该落哪个目录"的通用规则 |
| 交接协议 | [next-hop.md](./place-on-file@framework/references/next-hop.md) | 指向制单技能的交接说明 |
| 经验规范 | [exp-schema.md](./place-on-file@framework/references/exp-schema.md) | 同制单技能 |
| 台账写入 | 复用引擎 [ledger.py](./wb-skill-engine/scripts/ledger.py) | 本技能不自带脚本 |

---

## 二、触发与引用 <a id="sec-trigger"></a>

下面按"谁在什么时候调用谁"说清楚。每条都标了**触发方式**和**引用了哪些文件**。

### init.py（初始化，手动触发）

- **触发**：`python init.py --skill .`
- **引用**：读 [config.example.json](./yonbip-reimburse@framework/config.example.json) → 写 `config.json`；检测 ego-browser（ego lite）是否已装，未装则提示安装并自动关联路径（写 `ego_browser`）；问是否启用经验库（写 `experience_enabled`）。
- **产出**：你本地的 `config.json`（不进包）。

### scaffold.py（建空骨架，手动触发）

- **触发**：`python scaffold.py --skill . --doc_type 通用报销单`
- **引用**：读 [layers.v1.json](./yonbip-reimburse@framework/references/layers.v1.json) 决定每层建哪些文件；按模板生成 `L1-routing/`、`L2-logic/`、`L3-ui/`、`L4-interaction/`、`forms/` 空文件；追加登记到 `references/routes.json`。
- **产出**：空的 L1–L5 骨架（你再手动填，或交给 learn 抓）。

### learn.py（从页面学，手动触发，依赖引擎 + ego-browser）

- **触发**：`python learn.py --skill . --doc_type 通用报销单`（或 `--from-json 元素.json` 跳过浏览器）
- **引用**：
  - 先调引擎 [flow.py](./wb-skill-engine/scripts/flow.py) 的 `GATE_G1`（读路由，确认单据/系统/入口对）与 `REGISTER_DOC_TYPE`（学完登记路由）；
  - 读 [layers.v1.json](./yonbip-reimburse@framework/references/layers.v1.json) 确认这次抓哪几层、哪些字段；
  - 读 `config.json` 的 `ego_browser` 路径做依赖自检（兼容旧字段 `browser_harness`）；
  - 驱动 ego-browser 抓页面（经 `ego-browser nodejs` 执行抓取脚本；结构 + 真实值；操作前先读 `ego-browser` 技能、按 `ego-browser skill` 指南；启动 ego lite 须经桌面过程）；
  - 写回 [common/ui.md](./yonbip-reimburse@framework/references/common/ui.md)（UI 零件，去重）与 `forms/<单据>.md`（内容，含真实值）；
  - 最后调 [validate_layers.py](./yonbip-reimburse@framework/scripts/validate_layers.py) 校验格式。
- **降级**：ego-browser 没关联 / 抓取失败时，生成一份元素模板 JSON，你填好真实值后用 `--from-json` 传入，同样能分流写回。

### validate_layers.py（格式把关，被 learn 调用 / 手动触发）

- **触发**：`python validate_layers.py --skill . [--doc_type X]`（不传 `--doc_type` 校验全部）
- **引用**：读 [layers.v1.json](./yonbip-reimburse@framework/references/layers.v1.json)，核对 `common/ui.md` 与每个 `forms/<单据>.md` 的表头列是否齐全。
- **产出**：不合格式就拦（退出码 1），保证提交的数据结构正确。

### flow.py（通用引擎，被框架技能 import / 命令行触发）

- **触发**：
  - 被 [learn.py](./yonbip-reimburse@framework/scripts/learn.py) `import` 调用（`GATE_G1` / `REGISTER_DOC_TYPE`）；
  - 命令行：`python flow.py --skill . gate|wake|check_exp|verify_gate|root_cause|retrieve|register_doc|task_done ...`
- **引用**：读调用方技能的 `config.json` 与 `references/`；状态写在调用方技能的 `.runtime/`（不进包）。
- **在流程中的位置**：框架技能 SKILL.md 的执行序列里，动手前 `gate`、开始/续接 `wake`、收尾 `task_done`（后者自动跑 `audit` + `preflight`）。

### 交接（下一跳）

- 制单技能做完 → 按 [next-hop.md](./yonbip-reimburse@framework/references/next-hop.md) 的 JSON 契约，把"做了什么单、落哪位、待归档条目"交给归档技能。两技能不互相写死，靠契约对接。

---

## 三、参数说明（通俗版） <a id="sec-params"></a>

### 3.1 配置文件（config，复制 example 后填你自己的）

**制单技能** [config.example.json](./yonbip-reimburse@framework/config.example.json)：

| 参数 | 大白话 |
| ---- | ---- |
| `yonbip_url` | 你的业务系统网址（如 `https://你的公司.bip.com`），learn 抓页面用 |
| `vpn_entry` | 进内网要用的接入工具路径；没有就留空 |
| `ego_browser` | 浏览器执行器路径（ego lite 的 ego-browser 可执行文件；留空则用 PATH / 默认安装位置）；初始化时自动关联，一般不用手填（兼容旧字段 `browser_harness`） |
| `ledger_xlsx` | 制单记录写进哪张 Excel 表 |
| `log_dir` | 运行日志放哪 |
| `experience_enabled` | 经验库开关：`true`=启用查本，`false`=跳过（见 [exp-schema.md](./yonbip-reimburse@framework/references/exp-schema.md)） |
| `l_format_version` | L1–L5 数据格式版本（对应 [layers.v1.json](./yonbip-reimburse@framework/references/layers.v1.json) 的 `version`） |

**归档技能** [config.example.json](./place-on-file@framework/config.example.json)：

| 参数 | 大白话 |
| ---- | ---- |
| `archive_base` | 归档总目录，文件落位的根 |
| `ledger_xlsx` | 归档记录写进哪张 Excel 表 |
| `log_dir` | 运行日志放哪 |
| `invoice_platforms` | 发票下载平台网址（通用，可保留或增删） |
| `experience_enabled` | 经验库开关，同上 |

### 3.2 脚本命令行参数

| 参数 | 出现在 | 大白话 |
| ---- | ---- | ---- |
| `--skill` | 全部脚本（必填） | 本技能目录的绝对路径 |
| `--doc_type` | scaffold / learn / validate_layers | 单据类型名，同时用作文件名（如 `通用报销单`） |
| `--from-json` | learn | 你/agent 提供的元素 JSON 文件，跳过浏览器直接分流写回 |
| `--entry` / `--add_mode` / `--tab_reuse` | flow `gate` | 门禁用：从哪个入口进 / 是否追加模式 / 是否复用已有标签页 |
| `--grep_keywords` | flow `gate` | 动手前拿这些关键词去经验本查"以前有没有栽过禁止的坑" |
| `--next_step` | flow `gate` | 这次动手的下一步描述，记进门禁状态 |
| `--override` | flow `gate` | 强制过门（忽略经验本里的禁止项，慎用） |
| `--keywords` | flow `check_exp` | 查经验库用的关键词 |
| `--purpose` | flow `retrieve` | 按用途（如"提交""导出"）找对应的 L2 逻辑文件 |
| `--system` | flow `gate`/`register_doc` | 系统标识（制单技能用通用标识，不绑具体产品名） |

### 3.3 格式定义文件 [layers.v1.json](./yonbip-reimburse@framework/references/layers.v1.json)

| 段 | 字段 | 大白话 |
| ---- | ---- | ---- |
| `version` | 如 `v1` | 格式版本号；改格式就升 `v2`，旧数据按 `v1` 仍可读 |
| `common` | `fields: [part_id, type, identity, click_hint]` | 公共库（UI 零件）每张表的列：零件编号 / 类型 / 身份 / 点击提示 |
| `doc` | `fields: [field, default_value, org_specific, dropdown_options, used_common]` | 差异库（单据内容）每张表的列：字段名 / 默认值 / 是否组织专属 / 下拉选项 / 用了哪个公共零件 |

### 3.4 经验本格式 [exp-schema.md](./yonbip-reimburse@framework/references/exp-schema.md)

一条经验固定 7 个字段：**动作 / 动机 / 原因 / 环境 / 结果 / 已尝试 / 标签**；`状态` 取值 `待晋升 / 有效 / 已覆盖`。
（格式锁死，需要改时编辑 [exp-schema.json](./yonbip-reimburse@framework/references/exp-schema.json) 并升版本；不记屏幕坐标——记元素"身份"如按钮文字。）

---

## 四、作用机制 <a id="sec-mechanism"></a>

### 4.1 门禁（动手前先确认）—— 引擎 [flow.py](./wb-skill-engine/scripts/flow.py)

三道关，过完才允许真正操作：

- **G1 路由门**：确认"去哪个单据、哪个系统、入口页面对得上"。
- **G2 入口门**：确认"从哪个入口进、是否追加、是否复用标签页"。
- **G3 失败门**：动手前先拿关键词去经验本查——同一种操作以前有没有栽过**禁止性**的坑；命中就拦，禁止盲试。

门禁状态写在 `.runtime/.gate_state.json`，有 30 分钟有效期（过期需重新 `wake` / `gate`）。

### 4.2 唤醒（WAKE）—— 续接不丢上下文

任务开始或中断后续接时调用：翻经验本（若启用）+ 看上次停在哪个阶段（`.runtime/.stage_log.json`）。保证"接着干"而不是"从头懵"。

### 4.3 经验库与学习审计系统（可选）

这套框架把"边做边学"做成一套可选、可闭环的系统，由 `config.json` 的 `experience_enabled` 开关统一控制：

- **经验库（经验本）**：记录每次成败中可复用的方法——固定 7 字段 + `状态`（待晋升 / 有效 / 已覆盖）。支持**跨项目、跨对话**积累，并能**自清理**（过期 / 失效经验自动归档）。失败时 [onfail.py](./wb-skill-engine/scripts/onfail.py) 自动翻本查"以前栽过的禁止项"，命中就拦；确认通用的经验可经 [rules.py](./wb-skill-engine/scripts/rules.py) 晋升为正式规则。
- **学习审计系统**：每次任务收尾（`task_done` 钩子）自动跑 [audit.py](./wb-skill-engine/scripts/audit.py) 审计——汇总"待晋升经验"、检查脚本/工具是否登记复用，保证"学 → 审 → 晋升"三步走完、不漏环。

开关状态：

- **开着** → 失败自动查本 + 收尾做审计，形成学习闭环；
- **关着** → 干净跳过，不报错、不半残。

规范文件 [exp-schema.md](./yonbip-reimburse@framework/references/exp-schema.md) 无论如何都随包发，保证"规范完整有效"。

### 4.4 L1–L5 分层数据库 + 自动分流（learn.py）

L1–L5 是一套**分层数据库**（路由 / 逻辑 / 界面 / 交互 / 内容五层），用来承载业务单据；"分层学习"是学习系统把页面内容写入这些层的动作。

```
读路由(GATE_G1) → 读逻辑(读 layers.v1.json 定抓哪层)
   → 依赖自检(ego_browser 是否为空)
   → 抓页面(结构 + 真实值)
   → 分流写回：
        UI 类(L3/L4)  ──去重──▶ common/ui.md   （公共库，全单据共享）
        内容类(L5)     ────────▶ forms/<单据>.md （差异库，只存本单不同部分）
   → validate_layers 校验
```

关键：UI 零件按 `part_id` 去重，学过多张单后公共库越攒越全；差异库只记各自不同的东西。真实值只存在本地，不进包。

### 4.5 通用台账写入器（ledger.py）

两个技能共用。把一条记录写进 Excel：按表头**自适应列**（表里有哪列就填哪列）、写时**锁文件**（避免并发写坏）、**继承样式**（沿用表已有格式）。写哪张表、哪些列，全由 `config.json` 的 `ledger_xlsx` 决定——路径/字段不写死在引擎里。

### 4.6 脚本化触发与工具复用

框架的关键步骤都以**独立脚本**显式触发（如 `python init.py` / `scaffold.py` / `learn.py` / `validate_layers.py` / `flow.py`），而不是只靠 Agent 在对话里"自由发挥"：

- **避免 Agent 跳过执行**：脚本是固定入口，Agent 不能"觉得这步没必要"就跳过，流程必须一步步走到；
- **可追溯、可复现**：每一步的入参、产物都落在文件里，换人 / 换次都能重跑出同样结果；
- **工具复用检查**：收尾审计（[audit.py](./wb-skill-engine/scripts/audit.py)）会核对本次用到的脚本 / 工具是否已登记复用，漏登的会提示补登。

---

## 五、完整扩展流程 <a id="sec-flow"></a>

### 流程 A：新增一种单据

```
scaffold.py --doc_type 我的单据        # 建空 L1–L5 骨架
        │
        ├─ 手动：照 example.md 填 forms/<我的单据>.md
        │
        └─ 从页面学：learn.py --doc_type 我的单据
              → 走引擎(读路由→读逻辑) → 抓真实值
              → 分流写 common/ui.md + forms/<我的单据>.md
        │
        ▼
validate_layers.py --doc_type 我的单据   # 校验格式（不合就拦）
```

### 流程 B：修改 L1–L5 默认格式

```
编辑 layers.v1.json  →  version: "v1" 改成 "v2"，改 common/doc 的 fields
        │
        ▼
scaffold.py --doc_type X                # 按新格式重建空骨架
        │
        ▼
validate_layers.py                       # 新骨架自动按 v2 把关
```

> 旧数据仍按 `v1` 读取，不破坏已有单据库。改格式是"主动发起"，不是运行时自动改。

### 流程 C：启用经验库

```
init.py 选"启用经验库"  →  config.json: experience_enabled=true
        │
        ├─ 运行中失败  →  GATE_G3 自动查本(onfail.py)，命中禁止项就拦
        │
        └─ 收尾 ON_TASK_DONE  →  audit.py 跑审计（汇总待晋升 + 工具复用）
```

### 流程 D：加一个公共界面零件

- 自动：让 `learn.py` 抓页面时，新 UI 零件按 `part_id` 去重写入 `common/ui.md`；
- 手动：直接往 [common/ui.md](./yonbip-reimburse@framework/references/common/ui.md) 追加一行（零件按 `part_id` 标识）。

---

## 六、术语词典（减少专业词） <a id="sec-gloss"></a>

| 词 | 大白话 |
| ---- | ---- |
| 门禁（GATE） | 动手前先过的三道确认关：去哪、从哪进、以前有没有栽过禁止的坑 |
| 唤醒（WAKE） | 任务开始/中断续接时，翻经验本 + 看上次停在哪 |
| 经验库 | 记"这次成败中学到的可复用方法"的本子；可选，关了就跳过 |
| 分层（L1–L5） | 把技能按抽象程度分 5 层：L1 路由(去哪/选单) → L2 逻辑(按什么顺序点) → L3 界面(点哪个) → L4 交互(怎么点) → L5 内容(填什么值) |
| 公共库 | 所有单据通用的界面零件（如"文本框""下拉框"），全单据共享、自动去重 |
| 差异库 | 每张单据专属的内容（字段名/默认值/下拉项），只记本单不同的部分 |
| 下一跳 | 一个技能做完，把结果结构化交给下一个技能的约定（数据格式） |
| 台账 | 一张 Excel 记录表，记"做了什么单/落哪位" |
| 骨架 | scaffold 生成的空 L1–L5 文件，等你填或 learn 抓 |
| 路由 | 确认"这次要去哪个系统、选哪张单据"的判断结果 |
| 制单 | 在浏览器里把一笔业务填成系统里的单据草稿 |
| 归档 | 把文件/单据按规则放进结构化目录，并登记 |
| ego-browser（ego lite） | 浏览器执行器：Agent 用它打开页面、定位元素、抓页面结构/真实值、点击填写与文件下载；启动须经桌面快捷方式/桌面进程 |
