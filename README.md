# workbuddy-yonbip-framework

一套**只含框架、不含业务数据**的技能集合：把"网页制单填报"与"文件归档登记"两类常见办公流程，沉淀成可复用、可交接、可二次开发的技能骨架。

## 〇、这是什么（全局分析）

本仓库把两类常见办公自动化流程做成**框架版**——只保留流程与方法论，所有个人经验、专属规则、真实业务数据都剥离出去，由接收方按自己的环境生成。整套设计围绕三个主要模块，并贯穿几项特色机制：

- **通用流程引擎（`wb-skill-engine`）**：把"动手前先过门禁、任务开始/中断先唤醒、失败先查经验、做完做审计"这套通用控制逻辑抽成独立引擎。两个框架技能共用它，自身只提供配置与数据，不重复实现控制流。
- **制单框架技能（`yonbip-reimburse@framework`，即浏览器单据填报）**：在浏览器里按"路由 → 逻辑 → 界面 → 交互 → 内容"分层学习并填报业务单据；学完自动把"通用界面零件"沉淀为公共库，把"本单专属内容"沉淀为差异库。
- **归档框架技能（`place-on-file@framework`，即文件归档登记）**：把任意文件/单据按规则落位到结构化目录，并写入登记表；**不限文件类型**，发票只是其中一种用法。

特色机制：① 分层学习（L1–L5）让"界面"与"内容"分离，学一张单就自动生长出公共库与差异库；② 可选经验库（初始化时开启，关闭则干净跳过、不报错）；③ 下一跳交接协议（一个技能做完，把结果结构化交给下一个技能）；④ 通用台账写入器（路径/字段全参数化，两个技能共用）。

## 包含三个技能（同仓）

| 目录 | 作用 |
| ---- | ---- |
| `wb-skill-engine/` | 通用引擎：门禁 / 唤醒 / 经验 / 根因 / 注册检索 / 台账写入（两个框架技能都依赖它） |
| `yonbip-reimburse@framework/` | 制单框架技能（浏览器单据填报：触发 / 门禁 / 分层学习 / 自动分流公共库·差异库） |
| `place-on-file@framework/` | 归档框架技能（查目录 → 取数 → 确认 → 落位 → 报告；不限文件类型） |

## 依赖关系

```
yonbip-reimburse@framework ──┐
                             ├──> wb-skill-engine（通用机制）
place-on-file@framework ─────┘
```

- `yonbip-reimburse@framework` 额外依赖标准技能 **browser-harness**（驱动浏览器页面、learn 抓取）。
  初始化时若未安装会提示安装并自动关联路径。

## 安装步骤

1. 把整个 `workbuddy-yonbip-framework/` 目录复制到你自己的
   `~/.workbuddy/skills/` 下（可改名）。
2. 安装依赖技能：**wb-skill-engine** 已在内；**browser-harness** 去 WorkBuddy 技能市场装。
3. 分别进入两个 `@framework` 技能目录，运行初始化：
   ```
   cd yonbip-reimburse@framework
   python init.py --skill .
   cd ../place-on-file@framework
   python init.py --skill .
   ```
   初始化会复制 `config.example.json` → `config.json`，并问是否启用经验库、
   关联 browser-harness（制单技能）。
4. 按提示修改 `config.json`：业务系统网址、台账路径、日志路径等。

## 怎么产出你自己的业务数据

- **手动**：`cd yonbip-reimburse@framework && python scripts/scaffold.py --doc_type 通用报销单`
  再照 `references/example.md` 填。
- **从页面学**（制单技能）：`python scripts/learn.py --doc_type 通用报销单`
  —— 先走引擎流程 → 从浏览器页面抓真实值 → 自动分流写公共库/差异库 → 校验。

## 隐私说明

- 框架包本身**不含任何个人数据**：无本机路径、无人名、无银行账号、无专属业务值（如组织名、购方名、目录名）。
- 初始化后生成的 `config.json` 和 `.runtime/` 是你的本地环境配置与运行时状态，默认已被 `.gitignore` 排除，**不会**随包提交。
- `references/forms/`、`references/common/` 及各 `L1–L5` 学习产物初始为空（仅占位）。你运行 `learn` 后写入的**真实单据结构与值**，默认已被 `.gitignore` 排除，**不会**随包提交。框架原包始终保持为空；如要把自己定制后的版本再发布，确认这些本地数据未被强制加入提交即可。

## 许可证

本项目以 **GNU General Public License v3.0（GPLv3）** 发布。完整文本见仓库根目录 [LICENSE](LICENSE) 文件。

要点（大白话）：
- 你可以**自由使用、学习、修改**本框架，也可以把它用在自己的项目里。
- 但只要你**把修改后的版本再发布**（无论收费还是免费），就必须**同样以 GPLv3 开源**，并保留原版权与许可声明。这条"改了就要放出来"是 GPL 的核心（强 copyleft）。
- 本框架按"现状"提供，**不提供担保**；具体权利义务以 `LICENSE` 全文为准。

版权：© 2026 toptow001。

## 目录与文件命名

- 脚本/文档均用简单单词：`flow.py / audit.py / preflight.py / onfail.py / validate_exp.py /
  rules.py / ledger.py / engine.md / exp-schema.md(.json) / layers.v1.json(.md) / runtime.json /
  next-hop.md / example.md / dirs.md / classify.md`。中文文件名一律不用。

## 二次开发 / 扩展

完整的扩展指南（主要模块、文件索引、触发与引用、参数说明、作用机制、扩展流程、术语词典）单独成篇：👉 [extend.md](./extend.md)

## 设计来源

本框架由"原个人版制单技能"与"原个人版归档技能"两个版本，经一轮设计梳理后剥离打包而成。完整决策与剥离清单见原《技能框架化打包方案》。
