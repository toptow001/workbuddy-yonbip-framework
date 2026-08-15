# workbuddy-yonbip-framework

把“用友 YonBIP 报账”与“发票归档”两个技能，整理成**只含框架**的版本，方便传给其他人使用。
框架版已**剥离所有个人经验与特定项目规则**（人名、组织名、银行账号、真实单据值、川煤专属逻辑），
业务数据靠 `scaffold.py` 建骨架、或 `learn.py` 从你自己的环境抓真实值来生成。

## 包含三个技能（同仓）

| 目录 | 作用 |
| ---- | ---- |
| `wb-skill-engine/` | 通用引擎：门禁/唤醒/经验/根因/台账写入等机制（两个框架技能都依赖它） |
| `yonbip-reimburse@framework/` | 用友报账框架技能（触发/门禁/分层学习/制单流程方法论） |
| `place-on-file@framework/` | 发票归档框架技能（查目录→取数→确认→落位→报告） |

## 依赖关系

```
yonbip-reimburse@framework ──┐
                             ├──> wb-skill-engine（通用机制）
place-on-file@framework ─────┘
```

- `yonbip-reimburse@framework` 额外依赖标准技能 **browser-harness**（驱动 YonBIP 页面、learn 抓取）。
  初始化时若未安装会提示安装并自动关联路径。

## 安装步骤

1. 把整个 `workbuddy-yonbip-framework/` 目录复制到你自己的
   `~/.workbuddy/skills/` 下（可改名，如 `yonbip-framework`）。
2. 安装依赖技能：**wb-skill-engine** 已在内；**browser-harness** 去 WorkBuddy 技能市场装。
3. 分别进入两个 `@framework` 技能目录，运行初始化：
   ```
   cd yonbip-reimburse@framework
   python init.py --skill .
   cd ../place-on-file@framework
   python init.py --skill .
   ```
   初始化会复制 `config.example.json` → `config.json`，并问是否启用经验库、
   关联 browser-harness（用友技能）。
4. 按提示修改 `config.json`：`yonbip_url`、台账路径、日志路径等。

## 怎么产出你自己的业务数据

- **手动**：`cd yonbip-reimburse@framework && python scripts/scaffold.py --doc_type 通用报销单`
  再照 `references/example.md` 填。
- **从页面学**（用友技能）：`python scripts/learn.py --doc_type 通用报销单`
  —— 先走引擎流程 → 抓真实值 → 自动分流写公共库/差异库 → 校验。

## 隐私说明

- 框架包本身**不含任何个人数据**：无 `toptow` 路径、无人名、无银行账号、无“物资表”等。
- 你初始化后生成的 `config.json`、`references/forms/`、`references/common/`、`.runtime/`
  都是你自己的数据，已排除在包外、建议加入 `.gitignore`，不要随框架公开发布。

## 许可证

本项目以 **GNU General Public License v3.0（GPLv3）** 发布。完整文本见仓库根目录 [`LICENSE`](LICENSE) 文件。

要点（大白话）：
- 你可以**自由使用、学习、修改**本框架，也可以把它用在自己的项目里。
- 但只要你**把修改后的版本再发布**（无论收费还是免费），就必须**同样以 GPLv3 开源**，并保留原版权与许可声明。这条“改了就要放出来”是 GPL 的核心（强 copyleft）。
- 本框架按“现状”提供，**不提供担保**；具体权利义务以 `LICENSE` 全文为准。

版权：© 2026 toptow001。

## 目录与文件命名

- 脚本/文档均用简单单词：`flow.py / audit.py / preflight.py / onfail.py / validate_exp.py /
  rules.py / ledger.py / engine.md / exp-schema.md(.json) / layers.v1.json(.md) / runtime.json /
  next-hop.md / example.md / dirs.md / classify.md`。中文文件名一律不用。

## 如何二次开发 / 扩展

本框架刻意做成“只有骨架、没有业务数据”，扩展全靠接收方自己生成。常见扩展路径：

### 1. 加一种新单据（用友技能）
```bash
cd yonbip-reimburse@framework
python scripts/scaffold.py --doc_type 我的单据   # 建空 L1-L5 骨架
python scripts/learn.py   --doc_type 我的单据   # 或从 YonBIP 页面抓真实值（需 browser-harness）
```
- `scaffold.py` 建好空骨架后，照 `references/example.md` 手动填。
- `learn.py` 会**先走引擎流程（读路由 → 读逻辑）→ 再驱动浏览器**，按 UI/内容自动分流写
  `references/common/ui.md`（公共零件，去重）和 `references/forms/<单据>.md`（差异库，只存本单不同的部分）。

### 2. 改 L1-L5 默认数据格式
- 编辑 `references/layers.v1.json`（格式的唯一真相源），把版本升到 `v2`。
- 重跑 `scaffold.py` 重建空骨架，`validate_layers.py` 自动按新格式把关。
- 旧数据仍按 `v1` 读取，不破坏已有单据库。

### 3. 加公共 UI 零件
- 让 `learn.py` 抓页面时自动去重写入 `common/ui.md`；或手动往里追加（零件按 `part_id` 标识）。

### 4. 启用经验库（可选）
- 初始化时 `init.py` 选“启用经验库” → 失败时自动查本、收尾做审计；关闭则干净跳过，不报错。

### 5. 引擎是共享的，别改两份
- 门禁 / 唤醒 / 学习钩子 / 台账写入都在 `wb-skill-engine/`。两个 `@framework` 技能只提供 `config.json` + 数据文件。
- 要增强通用机制，改 `wb-skill-engine/scripts/`；改完两个技能自动受益。

### 各技能文件作用（速查）

| 技能 | 关键文件 | 作用 |
| ---- | ---- | ---- |
| `wb-skill-engine` | `scripts/flow.py` | 通用流程引擎：门禁 / 唤醒 / 经验 / 根因 / 注册 / 检索 |
| | `scripts/ledger.py` | 通用台账写入器（路径 / 字段参数化） |
| | `scripts/{audit,preflight,onfail,validate_exp,rules}.py` | 收尾审计 / 硬验证 / 失败查本 / 经验格式校验 / 规则晋升 |
| `yonbip-reimburse@framework` | `references/layers.v1.json` | L1-L5 数据格式定义（改它 = 改格式） |
| | `references/{exp-schema,runtime,next-hop}.*` | 经验格式 / 易变业务规则 / 交接协议 |
| | `scripts/{scaffold,validate_layers,learn}.py` | 建骨架 / 校验 / 从页面学习 |
| `place-on-file@framework` | `references/{dirs,classify,next-hop}.md` | 归档目录模板 / 归类逻辑 / 交接协议 |
| | （无自带脚本） | 复用引擎 `ledger.py` 写台账 |

## 设计来源

本框架由 `yonbip-cmjt-reimburse` 与 `place-on-file` 两个个人版，经一轮“盘问”设计后剥离打包而成。
完整决策与剥离清单见原《技能框架化打包方案》。
