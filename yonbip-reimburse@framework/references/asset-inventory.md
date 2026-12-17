# 可复用资产清单（Asset Inventory）· 本技能本地版

> **定位**：记录本技能创建/沉淀的可复用脚本、工具、代码资产。**清理前置判定依据**——删除任何本次会话创建的脚本/工具前，先查本清单（代码层见 `scripts/flow_engine.py` `CLASSIFY_ASSET`）。
> **核心价值（用户 2026-08-05 确立）**：每条用「少量关键信息」让后续分析**快速判断该工具是否可复用**——重点看「创建原因」「功能用途」「复用范围」三列。
> **维护纪律**：新建/修改资产 → 立即更新本清单对应条目（创建原因/功能用途/调用方式/复用范围必填）；资产 90 天未引用 → 标记「待归档」（见 `tools-management.md` 生命周期）。本文件**只登记可复用资产，不登记一次性代码**（一次性代码随 §6 清理删除）。
> **调用入口**：`python <WORKBUDDY_HOME>/skills/yonbip-cmjt-reimburse/scripts/<资产>`

---

## 资产登记表

| 资产名 | 位置 | 创建日期 | 创建原因（为何建） | 功能用途（一句话+关键能力） | 调用方式 | 输入→输出 | 复用范围 | 关联经验 | 状态 |
|---|---|---|---|---|---|---|---|---|---|
| `flow_engine.py` | `scripts/flow_engine.py` | 2026-08-04 | 制单流程反复"凭印象盲试、门禁可跳过、L5 不随填报更新、对账靠记忆"——需把流程/门禁/根因分层/经验提取/对账做成**硬约束**（不调用就缺动作） | 规则引擎代码层：GATE(三道门禁强制输出) / CLASSIFY_ROOT_CAUSE(L0~L5 分层) / EXTRACT_EXPERIENCE(FE/SE 格式化) / RECONCILE(L5 必填对账) / LEDGER_*(填格台账落盘) / ON_SAVE_COMPLETE·ON_TASK_DONE·ON_CLEANUP·CLASSIFY_ASSET(阶段触发器) | `python scripts/flow_engine.py`（被 agent_helpers 合并进 bh.sh 命名空间，可直接调用函数） | 调用参数→门禁输出/根因层/经验条目/缺口报告/触发动作清单 | **所有** yonbip 制单/学习会话的"流程纪律与阶段触发" | SE-20260804-001 / FE-20260805-001 | 在用 |
| `archive_table.py` | `skills/yonbip-cmjt-reimburse/scripts/archive_table.py` | 2026-08-03 | 归档报告登记表须程序化回填（J 列定位发票行、A~E 回填、M 状态流转、孤儿行巡检、待制单清单），手工改表违反红线 | 归档报告登记表操作：yonbip 回填 / status 状态流转 / audit 孤儿行巡检 / pending 待制单清单 / batch 批量 / init 基线 | `python scripts/archive_table.py <mode> --invoice <发票号> --data '{...}'` | 发票号+数据 → 写库行 / 状态变更 / 巡检清单 | 所有需回填《归档报告登记表》的制单交接任务 | SE-20260803-005 / A4 台账填写 | 在用 |
| `ledgers/`（目录） | `scripts/ledgers/` | 2026-08-04 | 制单填格台账需**文件化落盘**（EXPECTED→FILLED→VERIFY），不靠记忆 | 每单一个 `<草稿号>.md`：EXPECTED 必填基线 / FILLED 逐格记录 / VERIFY 缺口报告 | 由 `flow_engine.LEDGER_INIT/FILL/VERIFY` 自动读写 | 草稿号→台账文件 | 单张单据制单过程的填格对账 | SE-20260804-001 | 在用 |
| `nav_suite.py` | `scripts/nav_suite.py` | 2026-08-17 | 固定点击流程（菜单导航/登录/日期widen/状态筛选/查询）不能靠每次临时拼 click 序列，须登记为函数套装（§3.5 约束11） | `NAV_TARGETS` 注册表 + `NavSession`：`to(target)`（点击→轮询断言）/`login_bmp()`（**2026-12-16 新增**：打开bmp→↓+Enter自动填充→登录→等iframe消失→处理多端弹窗）/`handle_login_popup`/`widen_date`/`select_verify_state`/`click_search` | `bash D:/wb-bh/bh_gate.sh <<'PY' ... nav.to('物料出库单-WZ') / nav.login_bmp() ... PY`（bh_gate prelude 注入） | 目标名→页签状态 JSON；登录→{popup_seen,popup_handled,login_ok} | 所有 yonbip 登录/导航/查询（当前已登记：薪酬计提单/薪酬付款单/税金计提业务/税金支付业务/进入工作台/**物料出库单-WZ**） | SE-20261216-005 / FE-20261216-003 | 在用 |
| `preflight_check.py` | `scripts/preflight_check.py` | 2026-08-17 | 操作前须校验当前页签/导航目标/引用声明（--cite 强制引用 L3/L4 组件定义） | 前置检查：`--check page/nav/experience`、`--cite <component>` 引用声明 | `python scripts/preflight_check.py --cite 'C1'` 等 | 组件名→引用确认 | 所有 yonbip 浏览器操作前 | SE-20260817 | 在用 |
| `learning_tracker.py` | `scripts/learning_tracker.py` | 2026-08-17 | 学习样本（CMDN 等）需登记 pending/done，bh_gate 学习场景检查用 | 学习样本追踪：登记/标记完成 | `python scripts/learning_tracker.py --done <SAMPLE_ID>` | 样本ID→状态 | yonbip 学习类任务 | — | 在用 |
| `bh.sh`（外部依赖·非本技能资产） | `D:/wb-bh/bh.sh` | 2026-07-28 | browser-harness 本地入口（拉起可见 Edge 9222 + 加载 agent_helpers） | 浏览器自动化运行入口：`/d/wb-bh/bh.sh <<'PY' ... PY'`，注入 click_at_xy/fill_input/js/list_tabs 等原语 | `bash D:/wb-bh/bh.sh`（脚本经 stdin 传入） | 脚本→浏览器操作结果 | 所有 browser-harness 场景（跨技能通用） | edge-visible-attach skill | 外部引用 |

---

## 快速判定规则（清理时套用）

1. 路径在 `scripts/` 下（非 `__pycache__`、非 `ledgers` 中间产物）→ **可复用，保留**。
2. 表中有名 → **可复用，保留**（若实现已变，先更新本表再保留）。
3. 工作区根/会话临时目录自建、且**本表无名** → **一次性 temp，可删**（删除前仍须 `CLASSIFY_ASSET` 复核）。
4. 任何删除前必须跑 `flow_engine.ON_CLEANUP()` 资产分析门，不得以"临时脚本"误删可复用资产。

*本技能本地版 v1.0 · 2026-08-05 · 与 `tools-management.md`(TIM) / §6 清理清单 联动。*

## 2026-12-16 ego-browser 迁移登记（追加）
- **新增（可复用）**：`scripts/ego_gate.mjs` — Node.js 流程门禁（wake/gate1/gate2/gate3/gate/gate-lite/gate-login/cite/status/run，状态文件 `.gate_state.json` 字段语义沿用旧版）
- **新增（可复用）**：`scripts/ego_nav.mjs` — ego-browser 版固定点击流程套装（`NAV_TARGETS` + `NavSession`: to/login/handleLoginPopup/widenDate/selectVerifyState/clickSearch/currentPage/ensureOnPage）
- **归档**：`scripts/nav_suite.py`、`scripts/preflight_check.py` → `references/_deprecated/scripts/`（旧 browser-harness 通道实现）
- **沿用（无浏览器依赖）**：`flow_engine.py`（已改为从 ego_nav.mjs 读 NAV_TARGETS、R-EG 编号）、`learning_audit.py`、`learning_tracker.py`、`task_pre_flight.py`、`on_failure_check.py`、`validate_experience.py`、`rules_ingest.py`、`archive_table.py`
- **旧环境归档**：`D://wb-bh` 已整体改名归档为 `D://wb-bh-archive`（2026-12-16，包含原 bh.sh/bh_gate.sh 与 Edge profile 及用户业务文件；原路径不再存在）。
