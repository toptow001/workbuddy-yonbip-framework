# 工具资产管理机制（Tool Inventory & Management, TIM）· 本技能本地版

> **定位**：本技能（yonbip-cmjt-reimburse）制单/学习流程中创建的可复用工具（脚本、代码片段）**统一收纳、归纳精简、择优使用**的机制（本技能独立维护，不依赖其他技能文件）。
> 工具实体位置：**本技能 `scripts/tools/`** 与 **本技能 `scripts/archive_table.py`**（台账脚本为本技能本地独立副本，与 place-on-file 各维护一份，互不覆盖）。
> 触发：制单/学习流程需要下载、识别、解析、台账写入等可复用操作时；新建工具后；多方法并存需择优时。

---

## 一、工具收纳（T1：统一入库，避免重复创建）

### 1.1 新建工具前（必查，防重复）
- 先 `Grep`/读本技能 `scripts/tools/` 与 `references/tools-management.md` 工具清单——**同功能已有 → 直接复用，禁止临时重写**；
- 功能近似 → 优先**扩展现有工具**（加参数/模式）；
- 确无现成 → 创建后按 1.2 入库。

### 1.2 入库规则（新工具必须满足）
| 项 | 要求 |
|---|---|
| 位置 | 本技能 `scripts/tools/`（制单/学习专属）；台账脚本为本技能本地独立副本 `skills/yonbip-cmjt-reimburse/scripts/archive_table.py`（与 place-on-file 各维护一份） |
| 命名 | `{用途}.py` / `{用途}.js`，小写下划线 |
| 头注释 | 必须含：用途 / 调用示例 / 依赖 / **参考经验编号**（FE/SE，溯源） |
| 防污染 | Python 脚本首行 `sys.dont_write_bytecode = True`（不产生 `__pycache__`） |
| 验证 | **验证可运行后才入库**（`python -m py_compile` / node 冒烟；注意依赖的解释器，见工具注释） |
| 登记 | **在 `references/asset-inventory.md` 登记一条**（必填：创建原因 / 功能用途 / 调用方式 / 复用范围；格式见该文件「资产登记表」）——这是清理前置判定与快速复用判断的唯一索引（用户 2026-08-05 确立：创建即登记，使后续凭少量关键信息判断可复用性） |

### 1.3 当前工具
| 工具 | 位置 | 用途 | 调用 |
|---|---|---|---|
| `archive_table.py`（台账录入） | 本技能 `skills/yonbip-cmjt-reimburse/scripts/archive_table.py` | 归档报告登记表：`archive` 新增 / `batch` 批量 / `yonbip` 回填 / `status` 状态流转 / `audit` 孤儿行巡检 / **`pending` 待制单清单** / `init` 基线 | `python <WORKBUDDY_HOME>/skills/yonbip-cmjt-reimburse/scripts/archive_table.py <mode> ...` |
| `flow_engine.py`（规则引擎·代码层） | 本技能 `scripts/flow_engine.py` | 流程门禁 GATE / 根因分层 CLASSIFY_ROOT_CAUSE / 经验提取 EXTRACT_EXPERIENCE / L5 对账 RECONCILE / 制单台账 LEDGER_* / 阶段触发器 ON_SAVE_COMPLETE·ON_TASK_DONE·ON_CLEANUP·CLASSIFY_ASSET | 被 `agent_helpers` 合并进 `bh.sh` 命名空间，函数直接调用 |
| `ledgers/`（制单台账落盘） | 本技能 `scripts/ledgers/` | 每单 `<草稿号>.md`：EXPECTED 基线 / FILLED 逐格 / VERIFY 缺口报告，由 flow_engine 自动读写 | `flow_engine.LEDGER_INIT/FILL/VERIFY` |
| `asset-inventory.md`（资产清单·索引） | 本技能 `references/asset-inventory.md` | 可复用资产登记与快速判定索引（创建原因/功能用途/复用范围）；清理前置 `CLASSIFY_ASSET` 比对依据 | 人工维护 + `flow_engine.CLASSIFY_ASSET` 读取 |

---

## 二、工作记忆中的工具归纳与精简（T2）

**触发（强制，非惰性）**：制单/学习会话结束、进入 §6 步骤⓪ 清理前置门时，**必须**扫描本次会话「新建工具 / 修改资产 / 重复脚本 / 临时代码块」——本扫描即 `flow_engine.ON_CLEANUP()` 的"资产分析"第一动作，**缺失即"未收尾=执行错误"**；无信号也得显式跑一遍 `CLASSIFY_ASSET` 确认无资产遗留，不得"零操作跳过"。

**归纳动作**：
1. **识别**：会话中出现过的新脚本、内联代码块、重复写的处理片段；
2. **提炼**：提取可复用逻辑 → 参数化 → 候选工具；
3. **精简**：同功能多个脚本 → 合并保留最优，删除其余（agent 自建临时文件直接删，遵循用户级清理规则）；内联代码重复 ≥2 次 → 升级为工具；一次性代码不保留；
4. **登记**：新工具入库登记；被合并旧工具标注「已并入 X」；
5. **防膨胀红线**：工具库只留「可复用、有明确调用方式、验证过」的工具；测试/调试脚本一律不进库。

---

## 三、步骤择优选择（T3：方法优先级）

### 3.1 择优表（本技能场景）
| 步骤 | 首选 | 次选 | 兜底 | 依据 |
|---|---|---|---|---|
| 台账回填/状态流转 | **本技能 `skills/yonbip-cmjt-reimburse/scripts/archive_table.py` `yonbip`/`status` 模式** | 手工改表（禁止，红线） | 停下汇报 | 脚本实测 / archive-integration.md |
| 孤儿行巡检 | `archive_table.py audit`（只读） | — | 人工核对 | 脚本实测 |
| 待制单清单 | **`archive_table.py pending`**（只读，A=尚未制单 且 M=尚未制单 且 备注无「不制单」） | — | 人工核对 | 脚本实测（2026-08-03 加） |
| 单据类型判定 | 本地注册表 → `reimbursement-type-map.md` | 向用户确认 | — | L1 选单决策 |

### 3.2 择优规则
1. **优先级**：首选 = 已验证成功率最高且失败代价最小者；
2. **失败回退**：首选失败 → 记一次 FE（含失败现象）→ 降级次选；**连续失败 ≥2 次** → 停下汇报，不盲试；
3. **升级/降级**：新方法连续成功 ≥3 次 → 可提首选（记 SE）；首选出问题 → 降级并标注原因；
4. **省 token**：执行命中择优表且结果一致 → 不写日志；异常 → 更新表 + 回写经验库。

### 3.3 与经验库联动
- 工具创建/改进溯源（为什么这么做、踩过什么坑）→ 记 FE/SE 并在工具头注释引用编号；
- 择优结论有 FE/SE 依据，防止"拍脑袋择优"。

---

## 四、生命周期

- 工具 **90 天未被引用** → 标记「待归档」，转存用户级知识库 `logs/`（不静默删）；
- 工具更新：修改脚本后**同步更新清单描述**（防描述与实现脱节）；
- 新增依赖：登记到工具「依赖」字段，安装一次即可（只走托管环境，不污染用户环境）。

---

## 五、红线（硬性）

- 工具**禁止**放会话临时目录/工作区根目录（会随清理丢失）；
- 工具**禁止**改动 SKILL.md 正文（工具是资产，规则是规则，分开管理）；
- 不删除用户已有文件；只清理 agent 自建临时工具（遵循用户级清理分层原则）；
- 新工具入库前必须验证可运行，未验证不进库。

---

## 与既有机制衔接（本技能内部）

| 机制 | 关系 |
|---|---|
| RIP（`rules-ingest.md`） | 工具调用方式的择优/规则化走 RIP；工具本体走本机制 |
| `SKILL.md` §6 清理清单 | 会话临时工具随清理清单删除；正式工具保留 |
| 经验库 FE/SE | 工具择优依据 + 创建溯源 |

*本技能本地版 v1.0 · 2026-08-03 · 独立维护，不依赖其他技能文件。*

## 2026-12-16 ego-browser 迁移登记（追加）
- 新门禁 `scripts/ego_gate.mjs` 与新流程套装 `scripts/ego_nav.mjs` 已按工具管理流程启用；旧 `nav_suite.py` / `preflight_check.py` 归档 `references/_deprecated/scripts/`。

