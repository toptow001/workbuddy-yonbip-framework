# workbuddy-yonbip-framework

一套**只含框架、不含业务数据**的自学习技能集合：把"网页制单填报"与"文件归档登记"两类常见办公流程，沉淀成可复用、可交接、可二次开发的技能骨架。

## 这是什么

本仓库把两类常见办公自动化流程做成**框架版**——只保留流程与方法论，所有个人经验、专属规则、真实业务数据都剥离出去，由接收方按自己的环境生成。整套设计围绕六个主要模块：

- **通用流程引擎（`wb-skill-engine`）**：把"动手前先过门禁、任务开始/中断先唤醒、失败先查经验、做完做审计"这套通用控制逻辑抽成独立引擎。两个框架技能共用它，自身只提供配置与数据，不重复实现控制流。
- **制单框架技能（`yonbip-reimburse@framework`，即浏览器单据填报）**：以 **L1–L5 分层数据库**承载业务单据（路由 / 逻辑 / 界面 / 交互 / 内容五层）；具有可扩展性，可由学习系统自动把录入内容沉淀为分层数据。
- **归档框架技能（`place-on-file@framework`，即文件归档登记）**：按规则把任意文件/单据落位到结构化目录并写入登记表；归档逻辑具备自学习能力，每处理一份新文件，其归类判断都可沉淀为可复用规则，越用越准。

- **经验库**：可开关的"经验本"，记录可复用的成败经验；支持**跨项目、跨对话**积累，并能**自清理**（过期/失效经验自动归档）。失败时自动翻本查"以前栽过的禁止项"并拦下，避免 Agent 蒙眼试错；确认有效的成功经验可直接复用、晋升为规则。
- **学习审计系统**：每次任务收尾自动跑审计，汇总待晋升经验、检查工具复用，形成"学—审—晋升"闭环。
- **脚本化触发与工具复用**：关键步骤以脚本（`python xxx.py`）显式触发，而非仅靠 Agent 自由发挥，可避免 Agent 跳过执行、步骤可追溯、结果可复现；收尾审计还会检查脚本/工具是否登记复用。脚本与工具一旦登记进复用清单，后续同类型任务直接调用，省去重复摸索、降低出错概率、统一执行口径；工具复用也让"踩过的坑"沉淀为可复用的稳定链路。

## 包含三个技能（同仓）

| 目录                            | 作用                                               |
| ----------------------------- | ------------------------------------------------ |
| `wb-skill-engine/`            | 通用引擎：门禁 / 唤醒 / 经验 / 根因 / 注册检索 / 台账写入（两个框架技能都依赖它） |
| `yonbip-reimburse@framework/` | 制单框架技能（浏览器单据填报：触发 / 门禁 / 分层学习 / 自动分流公共库·差异库）     |
| `place-on-file@framework/`    | 归档框架技能（查目录 → 取数 → 确认 → 落位 → 报告；归类逻辑可自学习）           |

## 依赖关系

```
yonbip-reimburse@framework ──┬──> wb-skill-engine（通用机制）
place-on-file@framework ─────┘
yonbip-reimburse@framework ──> ego-browser（仅制单技能依赖：浏览器执行器，ego lite）
```

- **wb-skill-engine**：两个框架技能共用的通用机制（门禁 / 唤醒 / 经验 / 审计）。
- **ego-browser（ego lite）**（仅 `yonbip-reimburse@framework` 依赖）：浏览器执行器——打开业务系统页面、按元素"身份"定位并抓取页面结构与真实值、执行点击填写与文件下载，是制单技能 `learn` 动作的浏览器侧执行者。安装方式：
  - 从 GitHub 仓库（[https://github.com/citrolabs/ego-lite](https://github.com/citrolabs/ego-lite)）获取，按其 `skills/ego-browser/references/install.md`（Windows 见 `install-windows.md`）安装 **ego lite** 程序；
  - 把仓库内 `skills/ego-browser` 目录注册为技能（复制到 `~/.workbuddy/skills/ego-browser`）；
  - 安装后按界面提示完成首次引导；**启动 ego lite 必须经桌面快捷方式 / 桌面进程**（如 `explorer.exe "…\ego (lite).lnk"`），不要从无桌面的自动化 shell 直接启动（会被环境限制导致白屏未响应）；
  - 每次做浏览器操作前，先读 `ego-browser` 的 `SKILL.md` 并运行 `ego-browser skill` 取最新使用指南。
  初始化时若未安装会提示并自动关联路径。

## 安装步骤

1. 把整个 `workbuddy-yonbip-framework/` 目录复制到你自己的  
   `~/.workbuddy/skills/` 下（可改名）。
2. 安装浏览器执行器：**wb-skill-engine** 已在内；**ego-browser（ego lite）** 按 [https://github.com/citrolabs/ego-lite](https://github.com/citrolabs/ego-lite) 的安装说明安装程序并注册 `ego-browser` 技能（见「依赖关系」）。
3. 分别进入两个 `@framework` 技能目录，运行初始化：
   ```
   cd yonbip-reimburse@framework
   python init.py --skill .
   cd ../place-on-file@framework
   python init.py --skill .
   ```
   初始化会复制 `config.example.json` → `config.json`，并问是否启用经验库、  
   关联 ego-browser（制单技能）。
4. 按提示修改 `config.json`：业务系统网址、台账路径、日志路径等。

## 怎么产出你自己的业务数据

- **手动**：`cd yonbip-reimburse@framework && python scripts/scaffold.py --doc_type 通用报销单`  
  再照 `references/example.md` 填。
- **从页面学**（制单技能）：`python scripts/learn.py --doc_type 通用报销单`  
  —— 先走引擎流程 → 从浏览器页面抓真实值 → 自动分流写公共库/差异库 → 校验。

## 隐私说明

- 框架包本身**不含任何个人数据**：无本机路径、无人名、无账号、无专属业务值。
- 初始化后生成的 `config.json` 和 `.runtime/` 是你的本地环境配置与运行时状态，默认已被 `.gitignore` 排除，**不会**随包提交。
- `references/forms/`、`references/common/` 及各 `L1–L5` 学习产物初始为空（仅占位）。你运行 `learn` 后写入的**真实单据结构与值**，默认已被 `.gitignore` 排除，**不会**随包提交。框架原包始终保持为空；如要把自己定制后的版本再发布，确认这些本地数据未被强制加入提交即可。

## 迭代记录

- **2026-12-16**：浏览器执行器由 `browser-harness` 切换为 **ego-browser（ego lite）**（原通道已停止维护/使用）。
  - `yonbip-reimburse@framework/init.py`：改为探测/关联 ego-browser（`config.ego_browser`；仍兼容旧参数 `--browser_harness`）；
  - `yonbip-reimburse@framework/scripts/learn.py`：抓页改为调用 `ego-browser nodejs` 执行抓取脚本（无 ego-browser 时降级为手动模板 + `--from-json`）；
  - `yonbip-reimburse@framework/config.example.json`、`references/runtime.json`、`SKILL.md` 及本 README、`extend.md` 同步更新。

## 许可证

本项目以 **GNU General Public License v3.0（GPLv3）** 发布。完整文本见仓库根目录 [LICENSE](LICENSE) 文件。

要点（大白话）：

- 你可以**自由使用、学习、修改**本框架，也可以把它用在自己的项目里。
- 但只要你**把修改后的版本再发布**（无论收费还是免费），就必须**同样以 GPLv3 开源**，并保留原版权与许可声明。这条"改了就要放出来"是 GPL 的核心（强 copyleft）。
- 本框架按"现状"提供，**不提供担保**；具体权利义务以 `LICENSE` 全文为准。

版权：© 2026 toptow001。

## 二次开发 / 扩展

完整的扩展指南（主要模块、文件索引、触发与引用、参数说明、作用机制、扩展流程、术语词典）单独成篇：👉 [extend.md](./extend.md)
