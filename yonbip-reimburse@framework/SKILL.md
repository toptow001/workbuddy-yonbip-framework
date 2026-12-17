---
name: yonbip-cmjt-reimburse
version: 2.0.0
agent_created: true
description: >
  <集团名称> YonBIP 财务数智平台（<业务系统域名>）费控/应付系统报账操作。
  触发：打开/查询/新增/学习 报账单据、用友费控/应付系统单据填写、制单完成后回填《归档报告登记表》（回填流程见 §4 A4 与 references/archive-integration.md）。
  浏览器连接用 ego-browser（ego lite）：先读 ego-browser 技能并运行 `ego-browser skill` 取最新使用指南；启动 ego lite 须经桌面快捷方式/桌面进程。
---

# YonBIP <集团名称>报账单据操作（控制平面）

> ⚠️ **浏览器通道（2026-12-16 起）**：唯一通道 = **ego-browser（ego lite）**。任何浏览器操作前先读 `<SKILLS_HOME>\ego-browser\SKILL.md` 并运行 `ego-browser skill` 取最新使用指南。**门禁 = `scripts/ego_gate.mjs`**（Node.js 新实现，状态文件仍为 `scripts/.gate_state.json`）；**固定流程套装 = `scripts/ego_nav.mjs`**（`NavSession`）；旧 browser-harness 文档已归档 `references/_deprecated/`（仅备查）；旧→新映射见 `references/L2-logic/interaction.md` 末尾。

> 本文件只定义「何时做、怎么做控制、红线、执行序列、闭环」。**领域规则不在此处**。
> **唯一索引**：任一**用友单据**的 L3 按钮文件与 L5 填法文件，一律到
> `references/L1-routing/architecture-routing.md` **§三 单据注册表**按行取指针（台账《归档报告登记表》无 L3 按钮，其填写方法与规范见 `references/archive-integration.md`，唯一独立文件），本文件不另列清单。
> 所有领域常量以 L5 为唯一源（L4 只发指令、不含业务值），本文件不重述，避免跨层重复。
>
> **模块分层（单向：具体层 → 通用层；执行流 L0→L1→L2→L3→L4→L5）**：
> - **L0 控制面** = 本文件（何时做 / 红线 / 执行序列 / 闭环）。
> - **L1 路由层** = `references/L1-routing/architecture-routing.md`：架构（§一）/ 选单决策（§二）/ **单据注册表 §三（docType → L3+L5 指针，全库唯一索引）**/ 业务链路（§四）/ 学习缺口（§五）。模块 A 制单流程见本文件 §4（A0–A4），模块 B 学习流程见 §5（5.1 读写 → 5.2 行为总结与经验提炼 → 5.3 晋升审计与写入 → 5.4 维护清理）。每次任务先到本层定「去哪、选哪张、走哪段业务链」，并**从 §三 取全下游文件指针**（L3 按钮 / L5 内容），避免逐层试探。
> - **L2 逻辑层** = `references/L2-logic/`：按逻辑目的族聚类的「为达成某目的该依次点哪些按钮 + 陷阱」——`references/L2-logic/lifecycle.md`(新建/复制/删除/打印) / `references/L2-logic/flow.md`(保存/提交/撤回+顺序陷阱) / `references/L2-logic/data-attach.md`(上传/查询/导出禁) / `references/L2-logic/exception.md`(会话失效/弹窗/顶会话等跨单据通用陷阱) / `references/L2-logic/interaction.md`(通用交互纪律 R-EG-001..008，ego-browser 版)。L1 路由定单据后到本层取按钮序列。
> - **L3 UI 组件层** = `references/L3-ui/`：按钮对应的身份（"点哪个"）。公共组件 `references/L3-ui/common.md`（C1 查询/C2 时间/C3 视图/C4 新增/C5 批量/C6 表单/C7 弹窗/C8 导航入口/C9 列表详情，★唯一源，**一处定义**）；单据细分组件各分文件只登记专属交互差异。L2 序列引用 C-id 后到本层查按钮身份。
> - **L4 交互层** = `references/L4-interaction/playbook.md`（yonbip 专属操作套餐 R-EG-*-Y/L，ego-browser 版；套装实现 `scripts/ego_nav.mjs`）。L3 知"点哪个"后到本层取"怎么点"的原语；指令下达终点是本层。
> - **L5 内容层** = `references/L5-content/`：跨系统公共库 `references/L5-content/common-rules.md`（固定值/事由公式/红线/结算模式/稽核）+ 按系统公共库（`references/L5-content/feikong-public.md` / `references/L5-content/yingfu-public.md`）+ 单据差异库（`feikong/` `yingfu/` 分文件，仅记专属填法差异）；字段/网格/innerText 细节已内联在各单据差异库（费控报销单通用见 `references/L5-content/feikong-public.md` §一）。**取哪个文件由 L1 §三 注册表决定**；L2 序列中 `{变量}` 的填值在此取。非用友台账《归档报告登记表》的填法**不在此层目录内**，其 A~E 用友侧回填规范唯一见 `references/archive-integration.md`。
> - **经验库（技能本地）** = `references/experiences/`（活经验两文件 + `promoted.md`）；结构与格式以 §5 引言为唯一权威源，本处不重述。
> - **公共模块统一管理为固定规范**：见 `references/L3-ui/common.md` 顶部「公共模块统一管理」+ `references/behavior-report.md` §2.5。运行中遇与 L3 不一致 → 全局分析根因 → 确有必要即更新 L3 公共文件（一改全生效）→ 反复同类问题优先统一修正，不逐单据打补丁。

## 1. 触发场景
- 用户指令打开/查询/新增/学习 任一报账单据。
- **归档侧交接指令**：归档流程 P5 落库成功后自动发起制单交接（本技能为**接受方**，交接后进入 A2 起正常流程；见 §4 A1）。
## 2. 前置（每次会话）
1. **内网环境检查（制单前必做，2026-08-03 确立）**：
   - 先探测 `https://<业务系统域名>/`（超时 8 秒）可达性；
   - **不可达** → 检查内网 VPN 客户端是否已打开：进程名 `<VPN客户端进程名>`（安装路径 `<VPN客户端安装路径>`）；
   - VPN 未运行 → **自动打开**（启动该路径下的客户端程序），提示用户完成登录/连接；
   - 连接后**重新探测**，仍不可达 → 停下向用户汇报（卡点规则，不硬闯）。
2. **浏览器操作通道（ego-browser + 门禁 ego_gate v2，2026-12-16 起）**：唯一通道 = ego-browser（ego lite）。
   - **指南按需读**：`"$NODE" scripts/ego_guide.mjs` 返回缓存指南路径（版本变才刷新，避免每次全量重打 `ego-browser skill` 的 49KB）；需要小节用 Grep 标题读，不必整本进上下文。
   - `NODE` = `<WORKBUDDY_HOME>\binaries\node\versions\22.23.4-6\node.exe`，在 `scripts/` 目录执行。
   - **开单一条龙（推荐）**：`"$NODE" ego_gate.mjs prep --space <SPACE> --json @<prep.json> --quiet`（= wake + G1 + G2 + 可选 G3 + 登录门，一条命令过门；JSON 写文件避免引号转义）→ `"$NODE" ego_gate.mjs run <脚本.mjs> [--quiet]`（门禁 + 审计校验后转交 ego-browser nodejs）。单条命令：`gate1 / gate2 / gate3 / gate-login --json '<json|@file>'`；用到 fieldid 前 `cite --id '<组件>'`；失败后 `gate3 --json '{"grep_keywords":"...","grep_hits":"...","attempted":"...","next_step":"..."}'`。
   - **space 约定（一任务一 space，跨轮复用）**：`SPACE = yonbip-<docType>-<YYYYMMDD>`；门禁状态按 space 分文件 `scripts/.gate_state.d/<space>.json`（并镜像旧 `.gate_state.json`）；脚本 `createTaskSpace|useTaskSpace(SPACE)` 必须与门禁 space 一致（不一致 `run` 直接 BLOCK）；多轮续做用 `useTaskSpace(SPACE)` 复用同一 page，任务全部结束才 `task.finish({keep:[]})`。
   - **运行时门控（审计）**：`NavSession` 每步写 `scripts/.ego_run_audit.jsonl`；`run` 结束校验「声明 vs 实际」——`action=query` 必须真调过 `nav.query()`（有 rowCount 数值）、`query.dateRange=true` 必须真调过 `widenDate/datePreset`、`nav` 声明必须真调过对应 `nav.to()`；只声明不调用 → **AUDIT BLOCK**。
   - 脚本结构化声明：`// @ego-gate {"docType":"...","action":"query|nav|form|read","nav":[...],"query":{"dateRange":true,"verifyRowCount":true},"fields":[...]}`（另有文本兜底校验）。
   - 固定点击流程一律调 `ego_nav.mjs` 的 `NavSession`：`nav.to / ensureOnPage / currentPage / login / handleLoginPopup / widenDate / query / clickSearch / selectVerifyState`；新目标先登记 `NAV_TARGETS`。
   - **启动 ego lite 必须经桌面快捷方式/桌面进程**：`explorer.exe "<DESKTOP>\ego (lite).lnk"`，或由桌面进程运行 `scripts/start-ego-lite.cmd`（`explorer.exe "<技能目录>\scripts\start-ego-lite.cmd"`）；**禁止从会话 shell 直接启动 ego.exe**（GPU/网络子进程被拒会白屏未响应）。
3. 打开 `https://<业务系统域名>`：
   - **任务 0 号预检 / 登录**：先跑 `scripts/ego_bmp_preflight.template.mjs` 的副本（改 `SPACE` 与任务一致）：已登录 → `LOGIN_OK`；未登录 → 自动 `task.handOff()` 请用户在 ego lite 窗口手动登录一次。脚本内 `nav.login()`（幂等）：已登录秒过、自动处置「登录管理提示」；键盘 ↓+Enter 自动填充在 ego lite 实测常不触发 → 失败即 handOff，不猜密码。**禁止逐项打印 iframe 字段 / 反复 `nav.currentPage()` 探状态**。
   - **单据入口已改名**：物资出库单现入口 = **「物料出库单-WZ」**（首页最近使用，`nav.to('物料出库单-WZ')` 已登记）；旧「物料出库单」是 `ssc_general_work_order` 审批工单视图，不是业务单据列表，勿点。
   - **情形 A·已播种 profile / 多会话弹「登录管理提示」**：点「登录并保留其他用户」→「确定」。
   - **情形 B·首屏回登录页（iframe CAS 表单，会话失效时）**：`<业务系统域名>` 首屏为同源 `iframe#yonbip_login_id`（账号已预填，**密码框自动填充只显示圆点、`.value` 仍空**）。**禁凭印象问用户"怎么登"、禁截图坐标点**：调 `nav.login()`（ego lite Profile 1 已从 Edge 导入登录数据/用友 Cookie）。若自动填充失败（密码框仍空）→ `await task.handOff()` 请用户在 ego lite 窗口**手动输一次密码**；不猜密码、不 JS 赋 value。
   - **登录成功判据（不看 title，2026-08-16 实测打脸）**：① `iframe#yonbip_login_id` **消失**；② 正文出现工作台菜单（首页/工作台/费控/应付/税务/报销…至少一个）；③ 头像区显示登录人（如「<报销人姓名>」）。三者齐全才算进系统；仅 title=「🐴 数字化工作台」**不可信**（登录页也挂此标题，假阳性）。
4. 失败即停、向用户汇报，不自行绕过。

## 3. 制单红线（最高优先级，不可违反）
- 系统锁定/自动生成字段（`disabled` 控件、表头汇总金额、单号/状态/汇率/时间戳/业务伙伴等）**一律留空、绝不手动改**（禁止 JS 赋值、禁止移除 disabled、禁止改 DOM）。
- 这些字段在保存/提交时由系统自动计算或回写。
- 填单受阻于只读项或自动字段未如预期 → **立即停下向用户汇报**，不强制、不瞎试。
- 提交不可逆：制单完成后点「**保存**」（**不是「保存草稿」**——本工作流不涉及草稿，特殊情形用户会另行告知）；**提交/送审/过账严格按任务指令执行**——任务未包含提交指令时，保存即收尾，**不自行发起、也不主动询问用户是否提交**（用户 2026-08-05 明确：未要求默认不提交、不用询问；不擅自加提交确认门）。

## 3.1 制单铁律（最高优先级规则集 · 由 SE-20260803-004 晋升固化 2026-08-05）

> 覆盖"选单 / 卡点 / 样本 / 报销人 / 事前申请 / 发票前置"六类高频错误点。本节约制规则、不内联业务值；业务常量以 L5 为唯一源。

1. **单据定型只看 L1 注册表**：燃油费 → 车辆费报销单（费控·报销）；燃料/动力应付 → 燃料及动力应付单（应付）。定型以 `references/L1-routing/architecture-routing.md` §三 为唯一答案；**任何向导卡点不得擅自换单据类型**。
2. **卡点处置不自由探索**：向导/交互卡住 → 停下汇报 或 按 L1 路由兜底查询（费用规则总则 / 先例库 / 经验库），**绝不自由探索、不臆测换单**；用户要求"制单过程中严格按技能流程走"。
3. **学习样本校验**：学已审批单前先验证 单据类型 == 目标单据（SE-20260803-003）；类型不符的样本一律弃用。
4. **报销人默认**：非培训费/差旅费报销单，报销人 = 登录人（<报销人姓名>，值见 L5 各单据差异库）；培训/差旅按各自规则取实际报销人。
5. **经办人等单元格**：按已审批同类型单据填，不乱猜、该留空留空。
6. **费用事前申请判定**：查费用规则总则（需事前申请：差旅/业务费/会议/培训/办公用品/车辆维修保养费；**车辆燃料费无需**）。"无需事前申请" ≠ "不走对应单据"——仍走 L1 定型单据，向导强制关联时按系统实际处理或停下问。
7. **费控填单前置：必须先上传发票到账单池**（SE-20260803-005）：任何费控报销单填表前**必须先上传发票**（添加账单 → 发票采集 → 本地上传 → 选入票单明细），再从账单池选入报销明细 → 填表 → 保存。"填单 → 补发票"是错序。

## 3.5 流程门禁（Gate · 硬性前置，违反即判执行错误）

> **立规原因**：见 `references/changelog.md` §A（盲试根因与门禁设计动机）。
> **可核验原则**：三道门禁的答案**必须逐行输出到给用户的回复中**。**未输出 = 未过门 = 执行错误**。

| Gate | 触发时机 | 必查文件 | 命令（`scripts/ego_gate.mjs` · 唯一实现） |
|---|---|---|---|
| **G1 路由门** | A2 类型判定完成后 | L1 §二/§三注册表 | `node ego_gate.mjs gate1 --json '{doc_type,system,l3,l5,status,next_step}'` |
| **G2 入口门** | 进入单据/导航/新增/登录前 | L3 C8+C4 | `node ego_gate.mjs gate2 --json '{entry,add_mode,tab_reuse,next_step}'` |
| **G3 失败门** | 任一操作失败后 | 经验库 Grep | `node ego_gate.mjs gate3 --json '{grep_keywords,grep_hits,attempted,next_step}'` |

> 一条龙：`node ego_gate.mjs prep --space <SPACE> --json @prep.json --quiet`（= wake+G1+G2+G3基线+登录门，推荐）；其余子命令：`wake / gate-login / gate-lite / cite --id <fieldid 前缀> / status / run <脚本.mjs> / reset`。状态文件按 space 存 `scripts/.gate_state.d/<space>.json`（镜像 `.gate_state.json` 供 Python 只读兼容；字段语义不变）。

**硬性约束**：
1. **G2 禁止截图定位**：元素身份取自 L3；L3 无记载 → 枚举 `textContent` 求身份；仍取不到 → **停下汇报**。
2. **下发前必过门禁**：`node ego_gate.mjs prep`（或 wake + gate1 + gate2）通过、`ego_gate.mjs run` 校验放行才下发指令；门禁未过 → **不下发**。（Python 侧 `flow_engine.verify_gate()` 仅作只读兼容包装，不再写门禁。）
3. **G3 二次即停**：连续 2 次失败 → 调 `inc_fail_count(target_key)`，返回 `block=True` 时强制停下。
4. **经验与实测冲突**：调 `mark_l3_stale(component_id, reason)` 标记，**当次收尾前必须修订 L3**。
5. **跨会话续做 = 新任务**：三门重走。
6. **轻量检查走 gate-lite**：无失败操作调 `node ego_gate.mjs gate-lite --json @prep.json`（仅 G1+G2），不触发 G3 全量读。
7. **登录弹窗必经门**：打开 bmp 后、导航前调 `gate-login --json '{"popup_seen":"否","popup_handled":"否","login_ok":true}'`（或 `nav.handleLoginPopup()` 后按实际结果落盘）；`ego_gate.mjs run` 运行时护栏校验 g_login（30 分钟有效）。
8. **日期筛选硬规则**：列表查询返回0行时，**必须**按 L3 C2 调 `nav.widenDate(start, end)` 填日期范围；**禁**用预设按钮（今天/近7天/近30天；`widenDate` 仅按 L3 C2.3 例外使用预设）。查询后 rowCount 验证由 `ego_gate.mjs run` 强制检查。
9. **click OK ≠ 导航成功**：每步点击后必须断言预期状态（激活页签+fieldid前缀+.up-search），不符即 G3。
10. **固定点击流程必须登记**：导航/登录/widen_date 等固化进 `scripts/ego_nav.mjs` 的 `NAV_TARGETS` 与 `NavSession` 方法，业务脚本调 `nav.to(...)` 等；`ego_gate.mjs run` 运行时护栏检测未登记目标/裸导航/缺 `currentPage()` 即 BLOCK。

**运行时护栏（`ego_gate.mjs run`）**：执行前校验 `.gate_state.json` 的 g1/g2/g3 三键均 passed 且各自未过期；脚本含查询而 g2.next_step 未声明 C2 → BLOCK；含导航意图未用 `nav.` 套装 / 目标未登记 / 未先 `currentPage()` → BLOCK；含 `fieldid` 未 `cite` → BLOCK；登录 g_login 缺失/超 30 分钟 → BLOCK。结构化声明 `// @ego-gate {...}` 校验为主，关键文本兜底。

## 3.6 流程唤醒协议（会话 START / RESUME 的 0 号动作 · 强制）

> **立规原因**：见 `references/changelog.md` §B（盲试根因与唤醒机制动机）。
- **任何阶段「开始 / 恢复 / 继续」任务**，**0 号动作 = `node ego_gate.mjs wake`**（内部：恢复检查 + G3 门禁 + 阶段日志标记；或直接 `prep` 一条龙重走三门）。
- **跨会话续做 = 新任务**：三门重走。
- **运行时缓存清场**：`node ego_gate.mjs wake` 判定为全新任务时自动作废 `.gate_state.d/` / `.gate_state.json` / `.layer_state.json` / `.stage_log.json` / `.task_state.json` / `.ego_run_audit.jsonl`；恢复续做不清场。
- **浏览器操作通道须走护栏**：所有浏览器操作经 `ego_gate.mjs run <脚本.mjs>` 下发（先过门禁）；**启动 ego lite 须经桌面快捷方式/桌面进程**（禁止会话 shell 直启 ego.exe）。
- **阶段触发锚点**：
  - 开始/恢复 → `node ego_gate.mjs wake`（或 `prep`）
  - 导航/新增前 → `node ego_gate.mjs gate2 --json @prep.json`
  - 失败后 → `node ego_gate.mjs gate3 --json '{...}'`
  - 保存后 → `ON_SAVE_COMPLETE()`
  - 收尾 → `ON_TASK_DONE()`（内含 `learning_audit.py --apply` + `task_pre_flight.py`）
  - 关页签 → 在 ego-browser 脚本内按页签条 LI 文本做 JS 文本点击 ×（保留用户基线页签；`ON_DOC_TAB_CLOSE()` 旧 harness 函数已删除）
  - 清理 → `ON_CLEANUP()`（资产分析→删临时）
  - 新建工具前 → `check_tool(...)`
- **所有 `ON_*` 执行时写 `.stage_log.json`**，供收尾验证。

## 3.7 L1~L5 检索代码化（方案A）

> **方案A 内核**：自然语言层文件是"被读的数据"，代码函数是"执行约束"。把"软纪律"下沉为"代码强制 + 状态文件"。

- **RESOLVE_DOC(doc_type)** → 解析 L1 §三 注册表，返回 `{system, l3, l5, status, matched}`；未命中 → 兜底 `reimbursement-type-map.md` 或向用户确认。
- **RETRIEVE(doc_type, purpose, invoice)** → A2→A3 边界一次性建 L1~L5 指针清单，落盘 `.layer_state.json`。
- **GET_FILL_PLAN()** → 读缓存，A3 步骤②~⑤依此取文件；重试不重读。
- **verify_layers(["L2","L3","L4","L5"])** → A4 保存前硬校验，层未解析/过期 → `[BLOCK]`。
- **REGISTER(layer, **kwargs)** → 统一扩展入口，按层分发到各 `REGISTER_*` 函数。

**强制链**：`ego_gate prep/wake` → `RESOLVE_DOC`+`ego_gate gate1` → `RETRIEVE` → A3 步骤②~⑤ → `ego_gate gate2`／失败后 `gate3` → `LEDGER_VERIFY`+`verify_layers` → `ON_SAVE_COMPLETE` → `ON_TASK_DONE`。

## 4. 执行序列（A0→A4）
- **A0 连接**：见 §2。
- **A1 触发判定**：归档侧交接（自动）/ 用户手动指令（打开/查询/新增/学习）。**交接上下文优先读 `<SKILLS_HOME>//place-on-file//scripts//handoff_to_yonbip.json`**（`make_handoff.py` 落盘：doc_type/subject/amount/payee/month/archived_path/report_row/note；`consumed=false` 时使用，处理完 `python make_handoff.py --consumed` 标记），避免对话复述业务数据；文件不存在再用对话/台账信息。
- **A2 类型判定 + 防重复**：L1 §三 注册表定型 → 取 L3/L5 指针。
- **A3 数据录入**（按依赖顺序读，途中不重读）：
  - 层文件指针由 §3.7 一次性解析，`GET_FILL_PLAN()` 读取缓存。
  - **步骤②** 取逻辑序列（L2）→ **步骤③** 取按钮身份（L3 C-id）→ **步骤④** 取交互套餐（L4）→ **步骤⑤** 取填法（L5）。
  - **步骤⑥** 动作前自检：`node ego_gate.mjs gate2 --json @prep.json`（下发前）+ 失败后 `node ego_gate.mjs gate3 --json '{...}'`。
  - **步骤⑦** 填格台账：`LEDGER_INIT/FILL/VERIFY` 落盘 `scripts/ledgers/<draft>.md`。
  - **缺档自学**：取样→只读采集→归纳写入→销缺口（改 L5 + 更新注册表状态 → 删 §五 缺口）。
- **A4 保存 + 收尾**：
  - 保存前硬校验：`verify_layers(["L2","L3","L4","L5"])` 返回 `ok=True` 才允许点保存。
  - **A4.0 关闭提示框**：`ON_SAVE_COMPLETE()` 第一动作。
  - **A4.1 回填归档报告**：`ON_SAVE_COMPLETE()` 第二动作。
  - 经验回写 + 收尾晋升询问（见 §5.0）。

## 5. 经验调用链（执行前后）

> **四步顺序**：**5.1 经验库读写** → **5.2 行为总结与提炼** → **5.3 晋升审计与写入** → **5.4 维护与清理**。
> 经验库 = `references/experiences/`：**活经验两文件**（`failure-experiences.md` / `success-experiences.md`）+ **已晋升登记**（`promoted.md`）。记录格式见 `experience-schema.md`。

### 5.0 收尾晋升询问（任务收尾必走 · 用户补充要求 2026-08-05 · 强制）

- **触发**：一次完整制单 / 学习任务收尾时（A4 完成 / 本章闭环完成）即触发，与 5.1~5.4 并列，不得省略。这是"规则引擎"在任务收尾阶段的触发点，可靠性等同 5.1（执行中遇失败即查经验）。
- **动作**：扫描活经验库 `success-experiences.md` 中标注 `状态: 待晋升` 的条目 → 汇总后**向用户逐条询问是否晋升为正式规则**；用户确认晋升的走 5.3 晋升审计固化并清退活库。
  - **代码强制（方案① · 2026-08-12）**：`flow_engine.ON_TASK_DONE()` 内部**先跑 `scripts/learning_audit.py --apply`**（仅做① 待晋升汇总 + ③ 工具复用检查，写 `.learning_audit_done` 标记；**不做自动清除**），再跑 `scripts/task_pre_flight.py` 收尾硬验证；返回 `promote_pending` 列表，未向用户询问/未通过不得收尾。
  - **晋升不自动清除（收敛原双归属）**：`learning_audit.py` 仅汇总待晋升条目（供本步向用户逐条询问），**绝不自动清除活经验库或改写规则文件**；用户确认晋升后由 §5.3 流程固化并清退活库（§5.3「晋升即清」）。这消除了原"脚本自动清除（`PROMOTION_MAP` 分支）"与"向用户显式询问"两条矛盾路径——自动清除分支已删除。
  - `task_pre_flight.py` 校验：门禁状态(`.gate_state.json`)+阶段日志(`.stage_log.json` 含 WAKE/ON_SAVE_COMPLETE/ON_TASK_DONE)+审计标记；有机械性缺失即 `[BLOCK]`，任务不得结束。
- **预期**：凡带晋升标记的经验在任务收尾时被显式询问，不遗漏、不静默跳过。

### 5.1 经验库读写（执行前 / 执行中 / 执行后）

1. **执行前**：**不预读经验库**（省 token）。仅在执行遇阻时按需 `Grep`。
2. **执行中遇失败/报错/异常（强制阻断 · 2026-08-03 升级，方案A 强化 2026-08-11）**：**立即停下当前操作**，先 `Grep` `references/experiences/failure-experiences.md`（陷阱/根因）/ `references/experiences/success-experiences.md`（正解），按 FE-/SE- 编号或关键词复用；**未完成检索并得出复用/新方案前，禁止发起下一次浏览器操作**（防"失败→盲试→再失败"死循环；本规则为硬性阻断，非建议）。调用 `scripts/on_failure_check.py --keywords "<本次关键词>" --error "<现象>"` 可自动查经验库（优先读 `.gate_state.json` 缓存、命中 ⛔ 直接退出码 1 阻断盲试），省去手工 Grep。
3. **执行后回写**：
   - 失败 → `references/experiences/failure-experiences.md` 追加（含「对应成功经验 → SE-xxx」链接）；
   - 成功 → `references/experiences/success-experiences.md` 追加（含「相关失败经验 ← FE-xxx」链接）；
   - **同问题新方法覆盖旧条（＝重复/覆盖清理的唯一定义处，5.4 不重复定义）**：追加前先 `Grep` 同问题，已存在则删旧留新；
   - **规则缺口**（现有规则不完整/有缺陷）→ 在 `references/experiences/success-experiences.md` 追加一条（标 `状态: 待晋升`，写清"原规则缺口 + 补充方法 + 关联文件"），留待 5.3 晋升审计处理。

### 5.2 行为总结与经验提炼（只交付，不写入）

- 制单 / 学习完成后，总结本次行为，提炼可复用经验（行为模式、DOM/菜单知识、易错点、触发条件）。
- **只交付，不写入**：提炼结果先交付用户确认，不直接写入经验库或层文件；正式写入由 5.3 执行。
- 提炼的结构化方法、打点约定与分类落位规则见 `references/behavior-report.md`（§2.5 公共模块统一管理）。

### 5.3 晋升审计与写入
- 经验经用户确认、具通用性后，调 `validate_layer_content(layer, content)` 校验层门禁 → 落层落文件 → 溯源登记 `promoted.md`。
- **晋升即清**：经验固化后从活经验库删除，登记 `promoted.md`。

### 5.4 经验库维护与清理
- **失效清理**：UI/字段/路径已被正式规则覆盖 → 列入清单待确认后删除。
- **重复清理**：由 5.1 即时完成（同问题新方法覆盖旧条）。
- **复核触发**：用户指令 / 学习闭环顺带核对 / 可选自动化。

## 6. 过程文件清理清单（A4 收尾必查）

> **清理前置门（步骤⓪）不可跳过**：先判资产、再删临时。
- **`ON_CLEANUP()` 第一动作**：调 `CLASSIFY_ASSET(<路径>)` 判定：
  - `reusable` → **保留**并登记 `asset-inventory.md`
  - `temp` → 才标记删除
  - 删除前必须过此判定，禁止误删可复用资产（如 `flow_engine.py`）
- **创建即登记**：任何日常新建脚本/工具，**完成即登记 `asset-inventory.md`**。

| # | 清理项 | 动作 |
|---|---|---|
| 1 | ego-browser 临时截图 / 快照 | 删除本次会话生成的临时 PNG/JSON |
| 2 | 缺档自学临时下载/导出 | 学习采集若产生临时文件（禁止导出，万一产生立即删） |
| 3 | 脚本 `__pycache__` / `*.pyc` | 若本次执行产生，立即删除 |
| 4 | 工作区临时脚本/截图 | 按步骤⓪ 判定为 `temp` 的才删 |
| 5 | 台账回填中间产物 | `archive_table.py` 不产生中间文件；若手工导出过核对表，删除临时副本 |
| 6 | 日志超期 | 全局日志 `knowledge_base/logs/报销制单/` 跨项目留存 |

> 例外：用户明确要求保留的文件、或经步骤⓪ 判定为**可复用资产**一律不删。
> 孤儿行巡检：`python scripts/archive_table.py audit`（只读，F~L 全空即孤儿行）。

## 7. 规则与工具入库管理（RIP / TIM）

> 执行中提炼出可复用方法/工具时走本节。执行指南见 `references/rules-ingest.md` 与 `references/tools-management.md`。

- **RIP（规则入库，五步流水线）**：R1 输入收集 → R2 提炼加工 → R3 结构规范化（CAE 三段式） → R4 技能写入（层门禁：L5/L3/L2/L1 注册表/经验库） → R5 校验与反馈。
- **TIM（工具管理）**：
  - 工具收纳：`scripts/tools/`（制单/学习专属）；台账脚本 `archive_table.py`（独立副本）。
  - **查询触发（强制）**：新建工具前先调 `check_tool(name, keywords)` 查 `scripts/` 与 `asset-inventory.md`，有则复用。
  - 工具归纳精简：新工具/重复脚本 → 提炼参数化 → 合并保留最优 → 登记 `asset-inventory.md`。
  - **框架脚本（控制平面，非业务工具）**：`flow_engine.py` / `learning_audit.py` / `task_pre_flight.py` / `on_failure_check.py` / `validate_experience.py` / `rules_ingest.py`（排除清单，不计入 tools 收纳）。
  - **易变业务规则数据文件**：L0 `references/rules/auto-rules.md`；L1 注册表；L2 `runtime-config.json`；L3 `references/L3-ui/*.md`；L4 `playbook.md`；L5 `references/L5-content/<系统>/<单据>.md`。新增只改数据文件，核心脚本保持只读。

<!-- exp-rule-v1 -->
## 经验库 & 规则库关联（强制）
经验库（技能本地）：活经验两文件 `references/experiences/failure-experiences.md` + `references/experiences/success-experiences.md`；已晋升登记 `references/experiences/promoted.md`
- 经验只入活经验两文件（`failure-`/`references/experiences/success-experiences.md`），规则性补丁（规则缺口）记作 `references/experiences/success-experiences.md` 一条（标 `状态: 待晋升`），本文件只放规则不放经验。
- **严防像素点 / 截图定位信息入库（2026-08-04 用户确立）**：经验条目（FE/SE）一律不写坐标、`page.mouse.click(x,y)` 实测值、截图估坐标；元素身份只用 fieldid/class/AX role+name/文本，填格只用 DOM 身份 + `page.fill`/`page.evaluate` 写入（旧 `click_at_xy`/`fill_input` 已停用）。含坐标/截图写法的旧条目已清理。
- 稳定可复用的经验按各层「## 内容准入」直接落层（新建 L2 目的族 / L3 单据分文件 / L5 差异库须同一次挂 L1 §三 注册表指针），不随手写回 SKILL.md；晋升溯源登记 `references/experiences/promoted.md`。
- 新可复用方法/陷阱按两文件顶部模板追加（同问题新方法覆盖旧方法）。
- 本 `SKILL.md` 全部规则须符合 `skill-authoring-standard.md`（硬性约束 / 触发链 / 用词 / 逻辑自洽）；详见知识库 `knowledge_base/skill-authoring-standard.md`。

<!-- opt-trigger-v1 -->
- 优化技能 → 按 `~/.workbuddy/skill-opt-config.json` 跑 skillopt+skillhone。
