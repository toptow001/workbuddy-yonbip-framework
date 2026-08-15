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

## 目录与文件命名

- 脚本/文档均用简单单词：`flow.py / audit.py / preflight.py / onfail.py / validate_exp.py /
  rules.py / ledger.py / engine.md / exp-schema.md(.json) / layers.v1.json(.md) / runtime.json /
  next-hop.md / example.md / dirs.md / classify.md`。中文文件名一律不用。

## 设计来源

本框架由 `yonbip-cmjt-reimburse` 与 `place-on-file` 两个个人版，经一轮“盘问”设计后剥离打包而成。
完整决策与剥离清单见原《技能框架化打包方案》。
