---
name: place-on-file
description: "发票归档（put on file）。两类输入：(A) 用户已给发票 PDF/XML/图片、运单明细、申请单等附件，要求归档到『<归档根>/1发票』与『<归档根>/2报销单』（触发词：发票归档、整理发票、归档票据、报销单归档、票据落位）；(B) 用户发来四川省电子税务局『二维码交付』发票图片，需扫码下载后归档（触发词：扫码下载发票、下载票据、二维码交付、四川税务电子发票）。两类输入共用一条执行序列 P0→P5：查目录→取票面→确认科目/细分/人名（关键属性已明确则不追问）→改名落位→报告落库；归档后自动交接 yonbip-cmjt-reimburse 制单。另含 P5.8：手签扫描汇总件按原件拆分归档，入库单与出库单两分支（触发词：手签扫描件、扫描件拆分、入库单扫描件替换、出库单扫描件、出库单重排、扫描件重新归档）；P5.9：按归档出库单编制《材料耗用分配表》（触发词：材料耗用分配表、材料出账、出库单编制分配表、耗用分配表编制、材料成本分摊表）；P5.10：按水电发票编制《水电成本分配表》与《水电结算单》（触发词：水电费、水电出账、水电成本分配表、水电结算单、电费分配表、水费分配表、编制水电分配表）。"
agent_created: true
---

# 发票归档（控制平面）

> ⚠️ **浏览器通道已切换（2026-12-16）**：唯一浏览器自动化通道 = **ego-browser（ego lite）**（先读 `<SKILLS_HOME>\ego-browser\SKILL.md` 并运行 `ego-browser skill` 取最新指南）；原 browser-harness / edge-visible-attach 已归档停用。输入 B 发票下载为**双轨**：优先 ego-browser（`waitForEvent("download")` + `saveAs`），不通回退原 Edge 9222 下载器（阶段二改造）。
>
> 本文件只定义「何时触发、按什么顺序做、什么绝不能做、下一跳去哪」。
> **领域细则不在此处**，只引用不重述（全部位于本技能目录内，按 P 阶段拆分，每步只读所需的一个文件）：
> - P1/P3/P4 目录与细分 → `references/directories.md`；
> - P2/P4 取数与命名 → `references/naming.md`；
> - P5 报告与落库 → `references/ledger.md`；
> - P2/P3 文件识别与智能推理 → `references/intelligent-routing.md`（先例库 `references/classification-cases.md`，按销售方 `Grep` 检索、不整读）；
> - 自学习与审计 → `references/self-learning-guide.md`（引擎执行版，惰性触发）+ `references/self-learning-log.md`（审计日志，90 天滚动）；
> - 用户规则/经验 → 技能规范的转化流水线 → `references/rule-engineering.md`（五步：收集→提炼→结构化→写入→校验）；
> - 可复用工具注册表 → `references/tool-vault.md`（工具实体 `scripts/tools/`，识别/下载步骤择优选择）；
> - 报销单类型判定（交接制单用） → `references/expense-reimbursement-rules.md`；
> - 输入 B 二维码下载全过程 + 接口参数 + 浏览器动作规则 → `references/invoice-download.md`；
> - 本技能经验库 → `references/experiences/`（failure-/success-experiences.md）；
> - 台账录入脚本（本技能本地） → `<WORKBUDDY_HOME>/skills/place-on-file/scripts/archive_table.py`；
> - 浏览器自动化通道 → `ego-browser` 技能（ego lite；先跑 `ego-browser skill`）。

## 1. 触发与输入判定

| 用户给的东西 | 输入类型 |
|---|---|
| PDF / XML / 图片 / 运单明细 / 申请单等附件，要求归档、整理发票、报销单归档 | **A 已有附件** |
| 含「二维码交付」弹窗的发票图片；或指令含 扫码下载 / 四川税务电子发票；或图片可见 国家税务总局 / 四川省电子税务局 | **B 二维码交付** |
| 要求**编制/更新水电费成本分配表、水电结算单**（"把水电费出账""做水电结算单""编水电分配表"） | **P5.10 编制类** |
| 要求**编制材料耗用分配表**（"材料出账""按出库单编分配表"） | **P5.9 编制类** |

A、B **只在 P2 取数方式不同**，其余步骤完全一致。
**编制类（P5.9 / P5.10）不是归档**：跳过 P0→P4 的目录判定与改名落位，直接进对应 P 阶段跑脚本；发票本身若还没归档，先按 A 类补归档再编制。

## 2. 关键路径

| 用途 | 路径 |
|---|---|
| 发票主档 | `<DESKTOP>\<归档根>\1发票\{月}\{科目}\{细分}\` |
| 附件 / 报销单 | 两种布局，由 `lib.common.attach_supplier_root(month)` 自动判定（**禁止硬编码**）：① 老布局（月内有 `报销` 层）`…\2报销单\供应商\{月}\报销\{科目}\{细分}\`；② 平铺布局（月内无 `报销` 层，2026-11 起）`…\2报销单\供应商\{月}\{科目}\{细分}\`。判定规则：`{月}\报销` 目录存在 → ①，否则 → ② |
| 本技能细则（按阶段） | `<WORKBUDDY_HOME>\skills\place-on-file\references\`（directories.md / naming.md / ledger.md / expense-reimbursement-rules.md / invoice-download.md / intelligent-routing.md / classification-cases.md / self-learning-guide.md / self-learning-log.md / rule-engineering.md / tool-vault.md） |
| 本技能经验库 | `<WORKBUDDY_HOME>\skills\place-on-file\references\experiences\` |
| 台账录入脚本 | `<WORKBUDDY_HOME>\skills\place-on-file\scripts\archive_table.py` |
| 流程触发锚点 | `<WORKBUDDY_HOME>\skills\place-on-file\scripts\flow_engine.py` |
| 工具注册表 / 工具实体 | `<WORKBUDDY_HOME>\skills\place-on-file\references\tool-vault.md` / `scripts\tools\`（qr-decode.py / invoice-fetch.js / sichuan-invoice-fetch.js / **separate_safety_outbound.py** / **batch_qr_download.py（批量二维码下载编排，tool-vault #17）** / **split_scanned_inbound.py（P5.8 入库单分支，tool-vault #19）** / **split_scanned_outbound.py（P5.8 出库单分支，tool-vault #22）**） |
| P5.6 出库单安全费分离细则 | `<WORKBUDDY_HOME>\skills\place-on-file\references\safety-outbound-separation.md` |
| P5.8 手签扫描件拆分细则（入库单 + 出库单） | `<WORKBUDDY_HOME>\skills\place-on-file\references\handwritten-scan-split.md` |
| 登记表（Excel 台账） | `<WORKBUDDY_HOME>\knowledge_base\archive_reports.xlsx`《归档报告登记表》 |

## 3. 归档红线（最高优先级，不可违反）

1. **归档月份 = 用户把文件交付给我的当月**（本次任务 2026-08 交付 → `八月/`），**不看开票日期、也不看结算单内部日期**。同一批次所有文件——主附件 `2报销单/...` 与发票 `1发票/...`——**必须用同一个归档月份**；禁止发票按「开票日期」另取月份（2026-08-06 实战：北新防水 + 明锦/侨佳凡/全欣/海伯伦 共 5 张误按开票日期(7 月)归到 `七月/`，已纠正为 `八月/`）。月份在 P0 锁定为单一变量 `MONTH`，后续所有落位（含发票子文件夹）一律引用它，不得二次推算。
2. **费用科目逐张由用户确认**，禁止按销售方名称自动归类。
3. **问科目前必须先查当月目录**（P1）：未 `ls` 过两个目录，不得向用户提问科目。
4. **确认完就做完**：拿到科目/人名后必须一路执行到落位 + 落库，不许停在提问环节。
5. **不可逆操作前二次确认**（删除 / 覆盖 / 跨目录移动）。本机禁用回收站 API，优先「移到暂存」代替直接删。
6. **下载 / 网络 / 外部动作前必须已完成 G3 经验实查**（调用 `flow_engine.py check_exp` 或 `wake` 自动实查）；未实查（G3 BLOCK）不得执行任何四川税务/诺诺/外部下载或浏览器动作。本规则是 §3.5 硬性约束 #3/#4 的落地，属最高优先级红线，不可违反。**该门禁已由被调方代码强制（见 §3.8）：经验门只在 `wake` 实查一次并写入 `.gate_state.json`，下载/解码工具（`sichuan-invoice-fetch.js` / `invoice-fetch.js` / `qr-decode.py`）动作前统一 `verify_gate` 只读该状态、未过即拒绝；文件移动统一走 `archive_op.py` 受 `verify_gate` 拦控，不可裸 `mv`。即便 agent 完全漏调 `wake`，工具也因「无门禁状态文件」而拒绝动作。**

## 3.5 流程唤醒协议（会话 START / RESUME 的 0 号动作 · 强制）

> **立规原因**：归档流程多次在「未判定输入 / 未查目录 / 未查经验」的状态下直接动手，导致科目误归、路径不合规、重复归档等返工。  
> 机制参考 yonbip-cmjt-reimburse 的「0 号动作 / 三道门禁」思路，但**独立实现、互不引用**。  
> - **任何阶段「开始 / 恢复 / 继续 / 中断 / 重启 / 跨会话续做」一次归档任务**，0 号动作 = 先调用 `flow_engine.py wake`（自动实查经验库）输出三道门禁；**未输出 G1/G2/G3 不得动手**；  
> - **任何归档类用户消息（含新会话 / 续做 / 中断恢复 / 重启）的第一条动作必须是 `wake`**；  
> - **跨会话续做 / 中断恢复 = 新任务**：三门重走，不凭记忆续做；  
> - 三门输出后方可进入 P0 / P1。

| 门禁 | 触发时机 | 必查内容 | 必须输出（一行，可核验） |
|---|---|---|---|
| **G1 输入门** | 任何归档任务开始、P0 判定前 | 用户给的东西属于 A（已有附件）还是 B（二维码交付）；发票号/来源是否已识别 | `GATE-G1-输入 input=<A|B> source=<已有附件|二维码交付> 发票号=<...\|待提取>` |
| **G2 目录门** | 进入 P1 后、向用户提问科目前 | 已 `ls 1发票/{月}/` 与 `2报销单/供应商/{月}/报销/`（红线 3） | `GATE-G2-目录 1发票=<n>项 2报销单=<n>项` |
| **G3 经验门** | **强制触发（无条件）**：① 任务开始 0 号动作；② **每次进入 P2-B 下载 / 任何网络或外部动作前**；③ **中断 / 重启 / 接续（含跨会话续做）重走 0 号动作时** | 调用 `flow_engine.py wake`（传入本次输入特征 `keywords`，脚本自动 Grep 两经验库实查）或单独 `flow_engine.py check_exp`；命中失败经验 → 先按 SE/FE 正解执行 | `GATE-G3-经验 hits=<FE/SE 编号或"无（已实查）">` |

**硬性约束**：
1. 未输出 G1/G2/G3 不得下发文件移动/改名/台账写入等任何归档动作；
2. G2 未通过（未查目录）禁止向用户问科目；
3. **G3 未实查（exp_checked=false）→ BLOCK，禁止进入任何下载/网络/外部动作**；G3 命中失败经验 → 必须先按 SE/FE 正解执行，未完成前禁止盲试；
4. **任何归档类用户消息（含新会话 / 续做 / 中断恢复 / 重启）的第一条动作 = `flow_engine.py wake`**；未输出 G1/G2/G3 结果前，不得执行任何归档/下载/网络动作。中断/重启/接续一律视为新任务，重走 0 号动作，不凭记忆续做。

## 3.6 归档阶段触发锚点（flow_engine · 强制）

> 目的：把「P0→P5 每个阶段结束后必须做什么」从执行者的内心记忆变成函数调用，缺调用 = 缺动作 = 执行错误。  
> 参考 yonbip-cmjt-reimburse 的 `flow_engine` 阶段触发思路，但**本技能独立实现**，不互相引用。

阶段触发器清单（由 `scripts/flow_engine.py` 提供）：

| 触发器 | 调用时机 | 强制动作 | 返回 `ok=False` 时 |
|---|---|---|---|
| `flow_engine.wake(ctx)` | 0 号动作（G1+G2+G3 一起输出） | 输出三门核验行 | 任何一门 BLOCK → 停下补查 |
| `flow_engine.on_input_locked(ctx)` | P0/P1 完成后 | 锁定输入类型 + 月份 + 目录快照 | — |
| `flow_engine.on_data_extracted(ctx)` | P2 完成后 | 校验票面字段（销售方/金额/发票号/日期）非空，缺失返回 `ok=False` | 缺失 → 停下补提取或问用户 |
| `flow_engine.on_classification_locked(ctx)` | P3 完成后 | 确认科目/细分/人名已最终确定 | — |
| `flow_engine.on_files_placed(ctx)` | P4 完成后 | 校验目标路径文件确实存在 | 缺失 → 停下核对 |
| `flow_engine.on_ledger_written(ctx)` | P5 落库成功后 | 确认台账行号；返回 `next_action`（默认 `handoff_yonbip`） | — |
| `flow_engine.on_cleanup(ctx)` | P5 清理阶段 | 资产分析 + 删除本技能 `scripts/__pycache__` | — |
| `flow_engine.on_task_done(ctx)` | 任务收尾 | **先**运行 `learning_audit.py --apply`（晋升清零 + 写 `.learning_audit_done` 标记），**再**调用 `archive_pre_flight.py` 前置验证 | 有 [TODO] 项 → 补完前不得结束任务 |

**调用规范**：
- 触发器返回值中的清单必须逐项落实并在回复中确认；
- 未调用触发器即进入下一阶段 = 执行错误；
- `ctx` 为 JSON 对象，具体字段由触发器定义（见 `scripts/flow_engine.py` 注释）。

**阶段记录文件**：每次触发器调用自动写入 `scripts/.stage_log.json`，供前置检查验证流程完整性。

## 3.7 流程去重与 token 优化（2026-08-06 用户指正优化）

> 原则：精简冗余步骤、合并重复读取、降 token；不影响交付质量与完整性。

**已移除 / 合并的重复环节**：
1. **G2 目录门不再要求把完整目录清单塞进 ctx**：原 `wake_g2` 需 `dir_snapshot`（两次 `ls` 全量清单）重数；改为仅声明 `dirs_checked=true`（+可选 `n1/n2` 计数），实际清单留执行上下文，省一次重复嵌入（flow_engine 已落地）。
2. **G3 经验门由"装饰性回显"改为"实查"**：原 `wake_g3_exp` 只回显 ctx 里随手填的 `exp_hits`，不真正检索；改为 `flow_engine.check_exp` 真实 Grep 两经验库，一次 CLI 调用拿到命中，**替代"手动 Grep 经验库 + 手工汇报"两步**，且无可绕过（未实查即 BLOCK）。
3. **删除"失败后才查经验"的按需逻辑**：G3 改为"下载/网络动作前 + 任务开始/中断/重启/接续 强制实查"，移除原"任何操作失败/异常前按需"的豁免口（红线 #6）。
4. **目录只 `ls` 一次（P1）**：P1 取目录快照后全程复用，禁止每步重 `ls`；仅在 P5 收尾做一次最终校验，不在每次文件移动后都重 `ls`。
5. **SKILL.md 不在每轮重读**：控制平面随技能加载即在上下文；每步只按 §参考文件表 读"所需一个细则文件"，不整读 SKILL.md。

**简化后步骤顺序（0 号 → P5）**：
0. `flow_engine.py wake --ctx '{"input_type":..,"keywords":[..],"dirs_checked":true,"invoice_no":..}'` → 一次输出 G1/G2/G3（G3 含真实经验命中）
1. P1 一次 `ls` 两目录（拿科目/细分选项）
2. P2 取数/下载（B 走 tool-vault 已验证工具；G3 已在 0 号实查，命中则先按 SE/FE 正解）
3. P3 仅问未明确项
4. P4 改名落位
5. P5 报告 + 落库 + `on_ledger_written` + **一次最终校验**（受影响文件夹）+ `on_cleanup` + 学习审计；**材料供应商追加 P5.5**：运行 `verify_material_receipts.py --month <MONTH>` 出两方不含税核对报告并呈现

**预期效果**：重复 `ls`/Read 减少约 50–70%；G3 由"被提醒才查"变为"动作前硬门禁自动实查、不可绕过"；单张发票归档整体 token 与轮次下降。

## 3.8 被调方强制门禁（callee-enforced · 杜绝"忘调 wake 就跳过"）

> 立规原因：经验门原为「调用方门禁」——写进 SKILL、靠 agent 第一条动作调 `wake` 才生效；一旦跨会话续做、技能上下文被折叠、或 agent 漏调，门禁即被跳过。为使"下载/网络动作前必须过经验门"成为**结构性必然**而非"靠自觉"，把强制逻辑移入被调方（动作工具自身），即 fail-closed。

**机制（不依赖调用方是否先 wake）**：
1. 三个下载/解码工具（`sichuan-invoice-fetch.js` / `invoice-fetch.js` / `qr-decode.py`）在动作前统一调 `flow_engine.verify_gate` **只读** `wake` 已写入的 `.gate_state.json` 门禁状态（通过且未过期 → 放行，否则 `exit 2` 拒绝）。**不再重复 grep 经验库**——经验门只在 `wake`（0 号动作）实查一次，工具直接复用结果（经验检索从单次任务 3~4 次降到 1 次）。即便完全漏调 `wake`，工具因「无门禁状态文件」也会拒绝动作，强制依然成立。
2. 文件移动/改名**禁止裸 `mv`**：统一走 `scripts/archive_op.py`，执行前调 `flow_engine.verify_gate`，未过门禁（无状态文件/过期/关键词不足）→ 拒绝执行。
3. `flow_engine.gate_check` 命中带禁止标记的失败经验（`⛔` / `状态:禁止` / `[BLOCK]` / `禁止复用`）→ 硬 BLOCK；除非显式 `--gate-override <理由>`（override 须写明理由并记入门禁状态，杜绝静默绕过）。

**对 agent 的要求降为底线**：`wake` 仍是 0 号可见动作（用于审阅命中），但即便漏调，被调方门禁也会拦下危险动作——强制已从"靠自觉"升级为"靠代码"。

**门禁状态**：`scripts/.gate_state.json` 记录最近一次 `gate`/`wake` 结果（`ts`/`keywords`/`passed`/`prohibited`/`override`），有效期 30 分钟（`GATE_TTL`）。
**跨任务清场（防污染 · 2026-08-12）**：`wake` 判定为全新/过期任务（无近期进行中任务），或 `on_task_done` 收尾验证通过后，自动作废 `.gate_state/.stage_log/.learning_audit_done/.pre_flight_ctx` 全部运行时缓存，确保本任务从干净状态开始，避免连做两笔归档时误用上笔的门禁/阶段状态。恢复续做（近期有进行中任务）不清场；手动切换单据可显式 `flow_engine.reset_state`。

## 3.9 本地脚本/环境铁律（R1/R2 · 继承自环境底座，已并入本技能 · 2026-08-06）

> 原 `workbuddy-env-ops` 通用环境底座于 2026-08-06 删除，其两条已晋升规则（R1/R2）及全部经验并入本技能本地库（经验见 `references/experiences/`，晋升溯源见 `references/experiences/promoted.md`）。本技能写/运行本地脚本、抽取文件数据时遵守以下铁律。

### R1 抽取文件数据必须用脚本，禁止对话内 Read 大文件
- **触发条件**：需要从 PDF / Excel / XML / 大段文本抽取字段、金额、汇总等数据。
- **执行动作**：① 先 `Glob`/`ls` 确认文件路径与层级；② 写脚本只抽取所需字段（如发票 XML `TotalAmWithoutTax`、PDF 坐标定位「无税金额」列合计），`print` 精简摘要（数字 / 字段名），**禁止在对话内 Read 整个文件**；③ 输出写文件（`--out`）或 stdout，结论在回复总结；抽取器先小样本验证字段名 / 坐标再全量跑。通用底座实现：`scripts/extract_fields.py`。
- **预期结果**：token 消耗从"整页文字"降到"几行数字"；抽取稳定可复现；对话上下文不塞大文件。

### R2 Windows 下写/运行本地脚本的路径与解释器铁律
- **触发条件**：在本机写或运行 Python / Node 脚本。
- **执行动作**：① 脚本用 Write 工具写到工作区绝对路径（如 `D:/Productivity Tools/workspace/2026-08-06-13-09-32/_probe/x.py`），路径硬写 Windows 绝对路径（`C:/`/`D:/` 正斜杠），**禁止 Bash heredoc `<<` 拼路径变量**；② 运行用受管解释器绝对路径：`<WORKBUDDY_HOME>/binaries/python/versions/3.13.12.old.26392/python.exe "D:/.../x.py"`（第三方库如 PyMuPDF 先确认已装，否则建 venv）；③ 临时文件路径用工作区或 `$HOME`，**禁止 `/tmp`**（Git Bash 解析为 `d:\tmp` 不存在）。
- **预期结果**：脚本稳定生成与运行，无路径错乱、无静默失败。

## 4. 执行序列 P0→P5（每步只读所需文件）

- **P0 判定输入**：按 §1 定 A / B。
- **P1 查目录**：`ls 1发票/{月}/` 与 `ls 2报销单/供应商/{月}/报销/`，取回现有科目与细分清单，作为 P3 的选项来源（红线 3）。目录结构规则读 `references/directories.md`。
  - **目录不存在**（当月尚未建档）→ 视为空清单，照常进入 P3（选项为空，可新建科目/细分），不中断流程。
- **P2 取票面数据** —— 仅此步分 A / B：
  - **A**：解析本地 PDF/XML → 价税合计、销售方、发票号、开票日期；人名取运单明细「寄方」首条。字段路径与命名规则读 `references/naming.md`。
  - **B**：读 `references/invoice-download.md` 执行下载，拿到 PDF/XML 后按 A 同法解析。
    - **⚠️ 动手下载前必须通过 G3 经验门实查**（调用 `flow_engine.py wake` 自动实查，或单独 `flow_engine.py check_exp`），确认已验证方案（四川税务 → SE-20260730-001 / SE-20260806-005，诺诺 → invoice-fetch.js）后再动手；**未实查（G3 BLOCK）禁止进入下载**。**禁止抛开已验证方法另试新手段**（Network 拦截、坐标点击等未验证手段均已失败，见 FE-20260806-002）；工具报错先查根因，不要直接换方案。调试只用 `goto_url` 单标签，绝不用 `new_tab`（R-POF-001）。
  - **工具择优**：识别/下载工具按 `references/tool-vault.md` §二 择优选择，**优先复用 `scripts/tools/` 沉淀工具**（qr-decode.py 解码、invoice-fetch.js 诺诺抓链、sichuan-invoice-fetch.js 四川税务单标签下载、**batch_qr_download.py 批量二维码下载编排（tool-vault #17，输入 B ≥2 张首选用）**），**禁止每次归档临时重写**；
  - 识别产出：按 `references/intelligent-routing.md` §一 判定文件类型（发票/运单/申请单/其他；数电/传统/图片型），识别置信度 <0.7 先向用户确认，不猜。
  - **批次识别**（多张原始文件一次交付时）：按 §六 逐文件识别 → 按销售方/票类聚类 → 按报销人（运单寄方）拆子组 → 补充附件按 §七 关联到发票组；输出组清单。
  - **附件关联**（补充附件判断）：按 §七 匹配"附件 ↔ 本批发票 / 已归档发票 / 无匹配"三类；疑似重复发票（同号已在台账）→ 立即停下汇报，不归档。
  - 人名缺失或不清 → 不单独追问，并入 P3。
- **P3 只问未明确的项（关键属性已明确 → 不问用户）**：
  - **判定"明确"**（三项逐项判定）：
    ① 费用科目：**用户在本指令/上下文中已明确指定**（如"办公费""党建活动费"）→ 明确；否则走**智能推理**：按 `references/intelligent-routing.md` §二 多源证据评分产候选 + 依据链 + 置信度——同特征先例 ≥2 条且 0 纠正 → 视为明确（自主放行，简报展示依据链，用户可改）；否则不明确（**禁止按销售方名称自动归类**，红线 2）；
    ② 落位层级：科目下**无子文件夹** → 留科目层（明确）；有子文件夹但销售方**唯一对应**某已有细分 → 转入该细分（明确）；有子文件夹且无法唯一确定 → 不明确；
    ③ 人名：已从运单明细「寄方」首条提取成功 → 明确；缺失或不清 → 不明确。
  - 三项均明确 → **跳过提问，直接进入 P4**，落位理由并入 P5 简报；
  - 任一不明确 → **只问不明确项**（把 P1 的现有科目 + 智能推理候选作为选项），一次答完，禁止多轮往返；
  - 用户确认或纠正后 → **先例自动入库**（`references/classification-cases.md`，同销售方覆盖旧条；检索用 `Grep` 按销售方/特征定位，**不整读文件**）；
  - **用户纠正归属** → 除更新先例外，**强制回写** `references/experiences/failure-experiences.md` 一条 FE（错误归属过程 + 根因，防重犯，见 §7）；
  - 漏答某项 → 仅补问一次；仍无明确答复 → **停下汇报**，不擅自代填。
  - **批次提问**（多张一次交付时）：按 `intelligent-routing.md` §六 以**组**为单位提问（每组问一次：科目/细分），一次呈现全部组的候选表，一次答完，不逐张往返。
  细分确认规则读 `references/directories.md`，推理规则读 `references/intelligent-routing.md`（高频阈值内联见 §7）。
- **P4 改名 + 落位**：按 `¥价税合计 + 销售方（人名）` 重命名 `.pdf` / `.xml`（命名细则见 `references/naming.md`）
  → 移入 `1发票/…`；非 PDF 附件（运单明细/申请单等）移入 `2报销单/…` **相同科目/细分**；目录缺失自动创建。
  - **XML 必须尽力补全（硬性 · 2026-12-10 立）**：凡目录里只有 `¥金额销方.pdf` 没有同名 `.xml`，即视为**未完成**——`1发票` 的命名规范要求 PDF/XML 同前缀，且 P5.9/P5.10 与不含税核对默认取 XML。
    - 归档当场：供应商包走 `archive_supplier_packages.py` 时**默认 `--fill-xml`**（有本地 PDF 也要按包内二维码补 XML，`--no-fill-xml` 才关），日志出现 `[XML-FILL]` 即表示已补；未补会打 `[XML-FILL][WARN]`，须当场追。
    - 事后补：`python scripts/tools/fill_missing_xml.py --month <月> [--subject 供应商]`（预览）→ `--apply`（下载落位）。**禁止**用「整包重跑」补 XML（会二次搬 `0出库`、覆盖附件）。
    - 入口是包内/暂存的**二维码图**，不必找供应商要；短链（`t.17win.com` 等）须先跟 302 解析，17dz 交付页可能只给 XML 不给 PDF，此时票面改从 XML 反推。
  - **附件跟随发票**：补充附件按 §七 关联到的发票组/已归档行落位（已归档发票 → 直接落 `2报销单/...` 对应科目细分，不新建发票行）。
- **P5 报告 + 落库 + 交接**：
  1. 向用户输出归档简报（应含项见 `references/ledger.md` §一）。
  2. 落库前**查重**：先按 J 列「关联发票号」查登记表是否已存在 → 已存在则停下汇报"该发票已归档"，不重复落库（见 `references/ledger.md` §二-7）。
  3. 落库：`python <WORKBUDDY_HOME>/skills/place-on-file/scripts/archive_table.py archive --data '{...}'`（多张一次可走 `batch` 模式）
     → 写 F~L，A 列置「（尚未制单）」，**M 列「制单状态」由脚本自动写「尚未制单」**。列定义与格式由脚本读表实时套用，**勿硬编码**（见 `references/ledger.md` §二）。
  3.1. **落库后强制触发**：调用 `flow_engine.on_ledger_written(ctx)`，确认台账行号并输出 `NEXT_ACTION`；默认 `handoff_yonbip`，进入 §5 制单交接；备注含「不制单」时 `next_action=skip`。
  4. 利息类发票的台账归属（是否登记利息台账、是否写归档台账）严格按 `references/ledger.md` §三 判定：**利息台账仅登记「<项目A>」利息（供应商=<供应商前缀>贸易/<供应商前缀>供应链），<项目B>利息不登记；所有利息类均不写归档台账**。
  5. 交接制单：见 §5（**归档侧为主动方**——落库成功后本技能**必须当场继续**发起 yonbip 制单，直至 A 列回填真实单号或制单受阻停下汇报；**不得以"归档完成"作为会话终点**，见 §5）。
  6. **写全局日志**：落库完成后，向 `<WORKBUDDY_HOME>\knowledge_base\logs\归档\YYYY-MM-DD.md` **追加一行**（格式见该目录 `README.md`：`- [HH:MM] 归档 | 发票号 | 科目 | 结果 | 路径`），只追加不覆盖。
  7. **学习与审计**（P5 收尾后，惰性）：按 §7 判定五类信号，有则走 `references/self-learning-guide.md`，无则跳过。
  8. **清理检查单**（P5 收尾必查）：先调用 `flow_engine.on_cleanup(ctx)` 做资产分析，再按 §8 清理本次过程文件（临时 PNG / 下载文件 / pycache）。

- **P5.5 材料供应商不含税核验（自动）**：P5 落库后，**材料供应商**（落位含 `入库单`）→ **必跑** `python scripts/verify_material_receipts.py --month <MONTH> --out "<DESKTOP>/<归档根>/报表/<月>供应商入库出库不含税核对.md"`，报告**呈现给用户**；出现「不一致」→ 归档回复**显著提示**人工核对。非材料供应商不触发。口径/阈值/配对规则见 `references/material-receipt-verify.md`（不重述）。

- **P5.6 出库单安全文明施工费分离（自动）**：出库单落入 `0出库/` 后（`archive_supplier_packages.py` 分离，或用户单独交付到 `0出库/{结算}/`）→ **必跑** `python scripts/tools/separate_safety_outbound.py <0出库根目录> --apply`（逐页按内容拆成 `{包名}安全文明施工出库单.pdf` + `{包名}出库单.pdf`，**拆不复制**；纯安全单只留安全文件）。**禁整单改名**；疑似页只入 uncertain 清单不阻塞；扫描件跳过并报告；幂等（已存在即跳过，`--force` 重做）；`--apply` 首次自动备份 `0出库.bak-safety-<ts>`。下游归类：安全单 → 分配表 **J12 / 供应商（安全）**，其余 K6 / K9。口径与命令见 `references/safety-outbound-separation.md`（不重述）。

- **P5.7 出入库单空白页清理（自动）**：`archive_supplier_packages.py` 出库单分离至 `0出库/` 后、落发票前自动对入库单+已分离出库单执行；存量手动 `python scripts/tools/remove_blank_pages.py <目录或PDF> [--apply]`。三重安全判定（无文字层 + 无嵌入图片 + 墨迹率<0.5%）任一不满足不删；**疑似页只报告不删**（`[BLANK-PAGE][疑似-未动]`）；`--apply` 备份 `<pdf>.bak-blank-<ts>`、幂等。细则见 `references/blank-page-cleanup.md`。

- **P5.8 手签扫描件按原件拆分归档（自动）**：先 `python scripts/tools/split_scanned_outbound.py detect --pdf "<汇总件>" --kind auto` 按**页数唯一匹配**判分支（=入库单原件合计 → `split_scanned_inbound.py auto --pdf ... --month <MONTH>`；=出库单合计 → `split_scanned_outbound.py auto --pdf ... --month <MONTH> --yes`；**两边都等或都不等 → `exit 5` 停下问用户，不得任选**）。必须同时满足：汇总件无文字层 + 目录内已有对应原件 + 用户语境为"已签/已扫/替换"（缺原件基准 → 停下问）。页序按原件（OCR 编号有号=新单首页、无号=续页），**禁按扫描物理顺序切**。**六道门禁**（G-0 归属/G-A 形态/G-B 覆盖/G-C 编号/G-D 备份/G-E 回读）fail-closed；出库单分支三点注意：一包可 2 个出库单文件、堆叠常逆序需重排、目标可能只读（`S_IWRITE` 预检）。**P5.5 必须早于 P5.8**；`apply` 前经验门实查（`gate_check`，不复用缓存）；扫描页在 P5.7 必落"疑似"（P5.7 删不掉）。门禁矩阵/坑位/命令见 `references/handwritten-scan-split.md`。

- **P5.9 材料耗用分配表编制（按需）**：触发=用户要求「编制/更新《材料耗用分配表》」或「本月材料出账」→ 第一步固定 `python scripts/tools/build_material_allocation.py scan --month <MONTH>`（≥1 sheet 才进流程；返回 5 停下汇报；**禁先手工填 Excel**）。前置：P5.6 + P5.7 已完成。一条命令：`build_material_allocation.py apply --month <MONTH>`（`plan` 预览 / `verify` 校验）。取数：专票不含税、普票含税；**一般 K6 = 发票入账额 − 安全出库单额（差额法）**；安全 J12；科技 K9；钢筋/钢材例外 K6=出库单不含税；备用金（<项目B>）K6=发票入账额。粒度：一包×一去向=一 sheet（同供应商不同结算分开）；顺序 `StrCmpLogicalW` 自然排序。五道门禁 fail-closed（G-A 经验（`gate_check` 实查）/G-B 形态/G-C 数据/G-D 幂等/G-E 回滚），只写 B2/G2/K6/J12/K9 其余继承模板；作废发票排除；签字扫描件拆分走 `split_allocation_scan.py`（一页=一 sheet、按金额唯一匹配、六门）。口径/公式/门禁/坑位见 `references/material-allocation-sheet.md`（不重述）。

- **P5.10 水电费成本分配表 + 水电结算单（按需）**：触发关键词（水电费 / 水电成本分配表 / 水电结算单 / 电费分配 / 水费分配 / 水电出账）→ 一条命令 `python scripts/tools/build_utility_allocation.py apply --month <月> --yes`（`detect` 探测 / `plan` 预览 / `verify` 校验 / `auto` 全链路；`--template-dir`/`--out-dir`/`--force`/`--allow-partial`/`--gate-override`）。输入 `1发票/<月>/水电费/电费|水费/` 的 PDF+XML，每期固定 2 张（1 应税 + 1 不征税代收）；输出 `报销/水电费/水电成本分配表.xlsx` + `水电结算单.docx`。票种按 `TaxRate`（0.13/0.03 应税、不征税 代收）判；六道门禁（G-0 经验/G-A 形态/G-B 数据/G-C 期次≤3/G-D 备份/G-E 回读）。口径/列映射/防坑见 `references/utility-allocation.md`（不重述）。

- **材料供应商结算压缩包归档（P2/P4 专用）**：`python scripts/archive_supplier_packages.py` 一站式（解压归位 → 出库单分离 `0出库/` → P5.6 安全费分离 → 二维码图下载发票（经 G3）→ 发票归档 → 台账 → 清理）；价税合计/销售方/发票号抽取走 `scripts/extract_invoice_meta.py`（**价税合计取竖排大写金额行下一行 `¥`**）；月份一律用红线 #1 单一变量 `MONTH`。扫描件审核表页处理、XML 落位（`.xml.zip` 解压真 XML）、附件保留分级（材料/租赁/专业分包/劳务分包）、设备租赁类无票包（不建发票目录/不落台账/不待制单）见 `references/supplier-package-flow.md`（不重述）。

## 5. 交接：强制制单（归档侧为主动方 · 2026-08-03 强化）

> **交接单落盘（2026-12-16 新增）**：P5 落库后调用 `python scripts/make_handoff.py --doc-type "<单据类型>" --subject "<科目>" --amount <金额> --payee "<收款方>" --month "<月>" --archived_path "<已归档路径>" --report_row <台账行号>` → 写出 `scripts/handoff_to_yonbip.json`（字段：doc_type/subject/amount/payee/month/archived_path/report_row/note/source/created_at/consumed）。随后加载 yonbip 技能时它按该文件取业务上下文，**不再靠对话复述**；yonbip 处理完可 `--consumed` 标记或删除。

- **强制衔接（A）**：**本技能（归档侧）是交接的主动方**——P5 落库成功后**必须当场在同一会话继续**加载 `yonbip-cmjt-reimburse` 技能执行制单（其 §4 A1 接受「归档侧交接指令」），直到 A 列回填**真实单号**，或制单受阻停下汇报；**禁止以"归档完成"结束会话而漏掉制单**（2026-08-03 实测定论：跨会话依赖执行者自觉导致 5 张票漏制单）。
- 落库后《归档报告登记表》A 列仍为「（尚未制单）」且 M 列「制单状态」=「尚未制单」→ 发起 yonbip 制单；**M 列「制单中」置位改由 yonbip 自身 A3 步骤⓪ 负责**（避免两技能重复置位），本技能不再于交接时置 M（见 `references/ledger.md` §二-2）。
- A 列已是真实单号 → 用户已自行填过，**跳过，不重复建单**（终止条件，防止两技能来回触发）。
- **例外（C，唯一豁免）**：台账该行**备注含「不制单」** → 跳过制单（如"不制单；含利息扫描件"）；**其余一律默认必须制单**。用户显式指示"只归档不制单"同理。
- **中断恢复**：制单中途失败/中断时 M 列停在「制单中」，下次会话据此判断"曾尝试未完成"，继续制单而非重复建单；若 A 列仍为占位且 M 列为「尚未制单」→ 从未尝试，正常发起。
- **待办扫描（B，兜底）**：会话开始时若发现台账存在 A 列=「（尚未制单）」且 M 列=「尚未制单」的行（用 `archive_table.py pending` 查询）→ 视为**交接待办**，自动发起制单（除非备注含「不制单」）；批次制单时**按科目整目录处理**（如"燃油费全部发票"），不只针对本次归档的几张。
- **写表串行**：登记表同一时刻只允许一个写入方；顺序固定「归档写 F~L+M → 制单回填 A~E + M 流转」，**不得反序或并行**（见 `references/ledger.md` §二-6）。
- 报销单类型判定（费控类本地缺失时） → `references/expense-reimbursement-rules.md`「报销单类型对照」。

## 6. 兜底（规则未覆盖时）

技能规则无办法 → 查本技能 `references/` 全部细则文件 + 经验库（`references/experiences/`）
→ 仍无解 → 看该类单据「上一个已审批完成」的单据（YonBIP「我的单据」筛审批完成）作参照
→ 仍无解 → **停下来问用户**。宁可多问一句，不可归错类。

**缺附件**：先看已审批单据的附件内容 → 再到 `2报销单\供应商\` 找**日期最近**的同类文档，**复制**到本次归档目录后编辑，**禁止直接改原件**。

## 7. 自动学习与审计（P5 收尾后触发 · 惰性）

> 执行指南：`references/self-learning-guide.md`；日志：`references/self-learning-log.md`。
> **用户显式规则/经验** → 走规则工程流水线 `references/rule-engineering.md`（优先级最高，不经自动学习信号）；**可复用工具** → 走工具资产化 `references/tool-vault.md`（self-learning-guide §7）。
> **惰性触发（省 token）**：仅当本次执行出现五类信号之一（新对象 / 新格式 / 纠正 / 异常 / 表结构）才进入学习流程；**无信号 → 零操作、零日志、零 token**。

1. **归纳**：信号 → 候选规则（触发条件 / 执行动作 / 预期结果 / 建议落点 / 脱敏来源）。
2. **审计**（只审本次候选，不全局扫描）：
   - 层门禁：业务→细则三文件；归属→先例库；成败→经验库；下载→invoice-download；SKILL/脚本代码**禁止自动改**；
   - 文件门禁：只追加、不覆盖用户手写段落；
   - 四条精神：真实 / 必要 / 无冲突 / 可复用，逐条过。
3. **写入或降级**：全过 → 写入目标文件 + 日志记 `SL-YYYYMMDD-NNN`；不过 → 降级为 `experiences/success-experiences.md`（标 `状态: 待晋升`）+ 日志；同问题覆盖旧条。
   - **晋升须用户显式确认（方案① · 2026-08-12）**：凡标记 `待晋升` 的条目，收尾由 `learning_audit.py` 汇总为 `[待确认]` 清单交 agent 向用户逐条询问——**确认晋升**则走规则工程流水线固化并清退活库；**保留**则留待后续。本审计**只读复核、绝不自动清除活经验库条目**（原"marker 命中即自动清除"已移除，避免误删用户尚未确认的经验）。`archive_pre_flight` 对待晋升仅作 `[ACTION]` 提示、不硬阻断（属需用户确认的交互步骤），机械性缺失（审计未跑）才 BLOCK。
4. **纠正闭环**：用户纠正归属 → 更新先例（同销售方覆盖）+ **强制回写 FE**。
5. **日志生命周期**：90 天滚动，超期转存用户级知识库 `logs/`，不静默删。

**智能推理高频阈值（内联，省 token）**：
- 识别置信度 < 0.7 → 向用户确认，不猜；
- 推理置信度：≥0.85 且同特征先例 ≥2 条 → 建议放行（展示依据链，用户可改）；0.70–0.85 → 建议确认；<0.70 → 只给选项；
- 证据权重序：`用户指示 > 历史先例 > 票面证据 > 目录现状`（w1>w3>w2>w4）；
- 自主放行条件：同特征先例 ≥2 条 **且 0 纠正**；一旦被纠正即降权回到询问态。

## 8. 易变业务规则数据化（runtime-config.json · 可扩展性 · 2026-08-12）

> **动机**：原 `lib/common.py` 中"包内文件分类关键词 / 审核表页标记 / 销方名后缀 / 链接类型→下载方法"均为写死常量，遇到新单据类型、新交付平台需改核心代码。现全部外置到 `references/runtime-config.json`，由加载器自修复（文件缺失/损坏即重置为内置兜底），并暴露 `REGISTER_*` 函数供学习系统在新场景**自动追加**，无需人工改核心代码即可扩展。

**数据驱动的业务层（改数据文件即生效，不改代码）**：
| 易变层 | 配置键 | 说明 |
|---|---|---|
| 包内文件分类 | `package_classify_rules` + `package_default_bucket` | 出库/入库/结算/支付申请/二维码 等关键词→桶映射 |
| 审核表页识别 | `audit_page_markers` | 结算单审核表页眉标记 |
| 销方名后缀 | `seller_name_suffixes` | 公司/厂/商行… 等单位形态词 |
| 链接类型→下载方法 | `download_methods` | 平台域名 → 工具脚本（四川/诺诺已内置） |

**学习系统自动扩展入口（写数据文件，不碰核心代码）**：
- `lib.common.REGISTER_PACKAGE_RULE(bucket, keywords, file_types)` — 新单据/附件类型分类
- `lib.common.REGISTER_AUDIT_MARKER(marker)` — 新结算单模板页眉
- `lib.common.REGISTER_SELLER_SUFFIX(suffix)` — 新单位形态
- `lib.common.REGISTER_DOWNLOAD_METHOD(host_pattern, tool, note)` — 新交付平台下载方法
- `lib.common.EXTEND_CONFIG(section, item)` — 通用追加

> 调用示例（新平台自动接入）：
> `REGISTER_DOWNLOAD_METHOD("invoice.jiangsu.chinatax.gov.cn", "tools/js-jiangsu-fetch.js", "江苏税务")`
> 后续 `archive_supplier_packages._browser_download` 经 `resolve_download_method(url)` 自动选用该平台工具，核心脚本零改动。

## 8. 过程文件清理检查单（P5 收尾必查）

> 每次归档完成后，先调用 `flow_engine.on_cleanup(ctx)` 做资产分析，再按本清单清理本次产生的过程/缓存文件（用户级 MEMORY「诊断排障临时文件自动清理」规则的技能内落地）。

| # | 清理项 | 动作 |
|---|---|---|
| 1 | pymupdf 临时 PNG / OCR 中间图 | 删除本次生成的转换图 |
| 2 | 输入 B 下载的 PDF/XML/zip | 删除下载落盘的临时票据与解压包（归档正本已移入 `1发票/`，系统已有正本） |
| 3 | `scripts/__pycache__` / `*.pyc` | 若本次执行脚本产生，立即删除（语法检查改用 `ast.parse` 或检查后清） |
| 4 | 暂存文件夹（重复件） | 每月核对一次（**由「暂存文件夹月度核对」自动化触发**，automation id `automation-1785716145708`，每月 1 日 10:00）：用户已确认 → 清空；未确认 → 保留（不静默删） |
| 5 | 学习/审计日志超期 | `self-learning-log.md` 超 90 天条目转存用户级 `logs/` |
| 6 | 工作区临时脚本/截图 | 按用户级清理原则删除本会话自建临时文件 |
| 7 | `scripts/.audit_review/` 审查渲染图 | 扫描件审核表页定位/删除后，清理渲染目录（clean-pages 执行后自动删；audit-pages 单独渲染未消费的也要清） |
| 8 | 可复用临时工具 | 本次创建的临时脚本/命令若对后续有通用价值 → **移入 `scripts/tools/` 并登记 `tool-vault.md`**；否则删除（禁止每次归档临时重写） |

> 例外：用户明确要求保留的文件、有持久价值的产物（报告/技能文件）不删。

## 9. 工具查询触发（P0 后强制 · 红线 #7）

> **立规原因**：之前多次"临时重写"已有工具（qr-decode.py / invoice-fetch.js / sichuan-invoice-fetch.js），导致重复踩坑（FE-20260806-001/002）。

**触发条件**：P0 判定输入类型后、P2 动手取数/下载前

**强制动作**：
1. 查 `references/tool-vault.md`，确认本次操作所需工具是否已登记
2. 有现成工具 → **直接用现成工具**，禁止另起炉灶
3. 无现成工具 → 记录到待写清单，任务结束前归档

**硬规则**：
> 红线 #7：P2 动手前，必须查 `tool-vault.md`。有现成工具就用现成，禁止临时重写。

## 10. 脚本保持触发（任务结束前强制 · 红线 #8）

> **立规原因**：临时写的脚本/命令没有归档机制，下次任务又重写一遍。

**触发条件**：P5 收尾阶段，`on_cleanup` 后

**强制动作**：
1. 扫描本次任务创建的临时脚本/命令
2. 有通用价值 → 移入 `scripts/tools/` + 登记 `tool-vault.md`
3. 无通用价值 → 删除（清理检查单 #7）
4. 执行 `learning_audit.py --apply` 验证工具登记是否完整

**硬规则**：
> 红线 #8：任务结束前必须执行工具复用检查（`learning_audit.py --apply`）。有 `[TODO] 未登记工具` 项 → 补登后再结束任务，禁止遗留。

## 11. 失败自动查经验（任何工具失败后强制 · 红线 #9）

> **立规原因**：工具失败后凭印象盲试，未查经验库就换方案（FE-20260806-002）。

**触发条件**：任何归档相关脚本/工具返回非 0 退出码

**强制动作**：
1. 调用 `python scripts/on_failure_check.py --keywords "<关键词>" --error "<错误描述>"`
2. 输出经验命中，按正解处理
3. 禁止凭印象盲试新方案

**硬规则**：
> 红线 #9：工具失败后必须先查经验库，禁止盲试。

## 参考文件（按需加载，每步只读所需一个文件，勿预读）

| 步骤 | 读什么 |
|---|---|
| P1 查目录 / P3 细分确认 | `references/directories.md` — 目录树 / 细分规则 / 实例对照 |
| P2 取数 / P4 命名 | `references/naming.md` — XML 字段路径 / 人名提取 / 命名公式 |
| P2/P3 识别与推理 | `references/intelligent-routing.md` — 识别四维 / 推理评分 / 匹配规则（高频阈值内联见 SKILL §7）；先例库 `references/classification-cases.md`（Grep 按销售方检索） |
| P5 后学习与审计 | `references/self-learning-guide.md` — 惰性触发 / 归纳 / 审计 / 写入 / 降级；日志 `references/self-learning-log.md` |
| 用户规则/经验转化 | `references/rule-engineering.md` — 五步流水线（收集 → 提炼 → CAE 结构化 → 写入 → 校验反馈） |
| P2 识别/下载择优 | `references/tool-vault.md` — 工具注册表 + 择优规则（qr-decode.py / invoice-fetch.js / sichuan-invoice-fetch.js / **batch_qr_download.py**，实体在 `scripts/tools/`） |
| P5 收尾清理 | SKILL §8 清理检查单 — 临时 PNG / 下载文件 / pycache / 暂存 / 日志滚动；触发器 `flow_engine.on_cleanup` |
| 流程阶段触发 | `scripts/flow_engine.py` — 0 号动作 / 阶段锚点（P0→P5 各阶段强制触发） |
| P5 报告落库 / 利息台账 | `references/ledger.md` — 简报要求 / 落库列 / 查重 / 利息台账 / 经验回写 |
| P5.5 材料供应商入库出库不含税核验（自动） | `references/material-receipt-verify.md` — 触发 / 口径 / 配对 / 阈值 / 报告；脚本 `scripts/verify_material_receipts.py` |
| P5.6 出库单安全文明施工费分离（自动） | `references/safety-outbound-separation.md` — 触发 / 逐页关键词 / 按内容拆分两文件口径 / 幂等备份；脚本 `scripts/tools/separate_safety_outbound.py` |
| P5.7 出入库单空白页清理（自动） | SKILL §4 P5.7 — 三重安全判定（无文字+无图+墨迹率<0.5%）/ 疑似页只报告不删 / 备份；脚本 `scripts/tools/remove_blank_pages.py` |
| P5.8 手签扫描件拆分归档（自动） | `references/handwritten-scan-split.md` — 触发判定（页数唯一匹配定分支）/ 页序规则（编号映射非物理顺序）/ 门禁矩阵 / 参数 / 坑位；脚本 `scripts/tools/split_scanned_inbound.py`（入库单，一包一文件）、`scripts/tools/split_scanned_outbound.py`（出库单，一包可 1~2 文件 + 页序重排 + 只读预检） |
| P5.9 材料耗用分配表编制（按需） | `references/material-allocation-sheet.md` — 四类取数口径（差额法/钢筋例外/科技 K9/备用金）/ sheet 粒度与命名 / 顺序 / 五道门禁 / 10 条实测坑位；脚本 `scripts/tools/build_material_allocation.py` |
| P5.10 水电费分配表 + 结算单（按需） | `references/utility-allocation.md` — 两个文件结构 / 每期两张发票的落格 / 单元格映射 / 期次规则 / 手工兜底步骤 / 10 条坑位；脚本 `scripts/tools/build_utility_allocation.py`（detect/plan/apply/verify/auto，六道门禁） |
| 输入 B 需下载（P2） | `references/invoice-download.md` — 解码 / 单页导航 / 抓链 / 落盘 / 接口参数 / 坑位 / R-POF 规则 |
| 报销单类型判定（交接） | `references/expense-reimbursement-rules.md` — 报销单类型对照 / 费用编码 / 必传附件 |
| 浏览器自动化通道 | `ego-browser` 技能（ego lite；先跑 `ego-browser skill`） |

<!-- SKILLOPT-SLEEP:LEARNED START -->
<!-- SKILLOPT-SLEEP:LEARNED END -->

<!-- exp-rule-v1 -->
## 经验库 & 规则库关联（强制）
本技能经验库：`<WORKBUDDY_HOME>/skills/place-on-file/references/experiences/`
- **记录格式唯一源**：所有 FE/SE 条目按本技能 `references/experience-schema.md`（本地独立副本，用户级知识库同名文件同步维护）结构化字段记录（动作/动机/原因/环境/结果/标签 9 字段，本技能两经验库头部已内联模板副本）；**禁止模糊描述**（具体报错/字段/结果，见 schema §三），检索按字段键/标签 Grep（schema §四）。
- **触发查询（强制，无条件）**：**进入任何下载 / 网络 / 外部动作前，以及任务开始 / 中断 / 重启 / 接续时**，用 `flow_engine.py check_exp`（或 `wake` 自动实查）按本次输入特征关键词检索本技能 `failure-experiences.md`(陷阱)、`success-experiences.md`(正解)，复用成功方法、规避失败；**不得等"失败后才查"**。本技能经验库即唯一本地库（知识库不再承载经验库，跨场景通用经验亦已并入本技能本地库）。G3 未实查（exp_checked=false）→ 红线 #6 BLOCK。
- **经验不写入本 SKILL.md**：具体成败只入本技能 `failure-`/`success-experiences.md`；规则性补丁入 `success-experiences.md`（标 `状态: 待晋升`）。本文件只放规则，不放经验。
- 新发现可复用方法/陷阱，按两文件顶部模板追加（同问题新方法覆盖旧方法）。

<!-- opt-trigger-v1 -->
- 优化技能/跑一遍优化流程 → 按 `~/.workbuddy/skill-opt-config.json` 跑 skillopt(skillopt-sleep)+skillhone 全流程（统一编排入口见 `skill-optimize-pipeline` skill）。
