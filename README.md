# workbuddy-yonbip-framework

一套**只含框架、不含业务数据**的自学习技能集合：把"浏览器单据填报"与"文件归档登记"两类常见办公流程，沉淀成可复用、可交接、可二次开发的**完整技能**（脚本齐全、脱敏、部署即可用）。

## 这是什么（先看结论）

- **完全脱敏**：包里没有姓名、公司、网址、账号、本机路径、供应商名——全部由初始化和学习生成。仓库可直接 grep 验证。
- **完整可用**：不是空骨架。门禁、导航、下载、台账、归档、学习、审计等脚本随包发布，部署后所有模块功能正常。
- **初始化只问 4 件事**：你的姓名、公司全称、业务系统网址、归档根目录。其余路径、node/浏览器位置自动探测推导，业务知识（供应商/科目/项目）由学习自动补全，不用手填占位符。

## 包含两个技能（各自完整）

| 目录 | 作用 |
| --- | --- |
| `yonbip-reimburse@framework/` | 浏览器制单框架技能：门禁 / 导航 / L1–L5 分层学习 / 抓页填报 / 台账回填 |
| `place-on-file@framework/` | 文件归档框架技能：查目录 → 取数 → 确认 → 落位 → 登记表 → 报告；归类逻辑可自学习 |

每个技能自带：
- `SKILL.md`：控制面（触发、门禁、流程、纪律）
- `profile.example.json`：配置模板（含个人信息，init 后生成的 `profile.json` 不随包）
- `init.py`：初始化（问 4 项必要信息，自动推导其余）
- `scripts/`：全部能力脚本（`runtime_config.py/.mjs` 配置层 + 门禁/导航/下载/台账/归档/学习等）
- `references/`：方法论与经验规范（业务数据初始为空，学习后生成）

## 依赖关系

```
yonbip-reimburse@framework ──> ego-browser（ego lite，浏览器执行器；仅制单技能需要）
两个技能各自 ──> Node.js >=18（门禁/导航脚本）+ Python 3.10+（台账/归档脚本）
```

- **ego-browser（ego lite）**：浏览器执行器——打开业务系统页面、按元素"身份"定位抓取页面结构与真实值、执行点击填写与文件下载。安装：
  - 从 [https://github.com/citrolabs/ego-lite](https://github.com/citrolabs/ego-lite) 获取，按 `skills/ego-browser/references/install.md`（Windows 见 `install-windows.md`）安装 ego lite 程序；
  - 把 `skills/ego-browser` 注册为技能（复制到 `~/.workbuddy/skills/ego-browser`）；
  - **启动 ego lite 必须经桌面快捷方式 / 桌面进程**（如 `explorer.exe "…\ego (lite).lnk"`），不要从无桌面的自动化 shell 直接启动（会被环境限制导致白屏未响应）；
  - 每次浏览器操作前先读 `ego-browser` 的 `SKILL.md` 并运行 `ego-browser skill` 取最新指南。
  - init 会自动探测是否已安装并关联；没装也能初始化，只是制单抓页会降级为手动模板。

## 安装步骤

### 方式 A：一句话让 Agent 帮你装（推荐）

把下面这段**整段复制**给你正在用的 Agent（WorkBuddy / Claude 等），它会自动完成克隆、静默安装 ego lite、初始化、验证。你只需在它问你时回答 4 个问题（姓名、公司全称、业务系统网址、归档根目录）。

```
请帮我安装 workbuddy-yonbip-framework（浏览器制单 + 文件归档两个技能）：

1. 克隆仓库到技能目录（Windows 把 ~ 换成用户目录，路径加引号）：
   git clone https://github.com/toptow001/workbuddy-yonbip-framework.git ~/.workbuddy/skills/workbuddy-yonbip-framework

2. 帮我装好 ego lite：https://github.com/citrolabs/ego-lite
   阅读 skills/ego-browser/references/install.md，按步骤安装 ego lite，并把 skills/ego-browser 注册为技能。
   再确认本机有 Python 3.10+ 和 Node.js >=18，缺的先装。
   启动 ego lite 必须经桌面快捷方式/桌面进程，不要从命令行 shell 直接启动。

3. 初始化两个技能（会问我 4 件事：姓名、公司全称、业务系统网址、归档根目录；
   其余路径和 node/浏览器位置自动探测，业务知识留空由学习补全）。
   注意：只读取本次克隆包内的文件，不要读取 skills 目录下其他同名技能的数据：
   python ~/.workbuddy/skills/workbuddy-yonbip-framework/yonbip-reimburse@framework/init.py --skill ~/.workbuddy/skills/workbuddy-yonbip-framework/yonbip-reimburse@framework
   python ~/.workbuddy/skills/workbuddy-yonbip-framework/place-on-file@framework/init.py --skill ~/.workbuddy/skills/workbuddy-yonbip-framework/place-on-file@framework

4. 验证并汇报：对两个技能跑语法自检（python -m compileall -q scripts、node --check scripts/*.mjs），
   然后告诉我：是否初始化成功、profile.json 是否生成、ego-browser 是否关联。
```

### 方式 B：手动安装

1. 克隆/下载本仓库到你自己的 `~/.workbuddy/skills/` 下（可改名）。
2. 按上面「依赖关系」安装 Node.js >=18、Python 3.10+；制单技能还需要 ego-browser（ego lite）。
3. 分别进入两个技能目录运行初始化（只需回答 4 个必要问题，其余自动推导）：
   ```
   cd yonbip-reimburse@framework && python init.py --skill .
   cd ../place-on-file@framework && python init.py --skill .
   ```
   初始化会生成 `profile.json`（含个人信息，不随包发布），自动探测 node/ego-browser 路径，业务知识留空待学习。
4. 完成。日常使用直接触发技能即可；业务知识会在处理真实文件时由学习工具自动沉淀。

## 怎么产出你自己的业务数据

不用手填占位符——业务知识在使用中自动生成：

- **制单技能**：按 `SKILL.md` 的 L1–L5 流程，用 ego-browser 从你的业务系统页面抓真实值，经 `ego_gate.mjs` 门禁 + `ego_nav.mjs` 导航写入分层数据；`archive_table.py` 负责台账回填。
- **归档技能**：日常归档时，技能把你真实的供应商、科目、目录结构、账号等沉淀到 `profile.json` 的业务知识字典（`suppliers`/`locations`/`subjects`/`utility_accounts`），越用越准。
- `scripts/` 里的每个脚本都在 `SKILL.md` 里说明了触发时机和用法，需要哪个调哪个。

## 隐私说明

- 框架包本身**不含任何个人数据**：无本机路径、无人名、无账号、无公司名、无供应商名、无账号、无专属业务值（可直接 grep 验证）。
- 初始化生成的 `profile.json`（个人信息与环境路径）和运行时状态默认被 `.gitignore` 排除，**不会**随包提交。
- 业务知识字典初始为空，由你在实际使用中学习生成，同样是你本地数据。
- 如要把自己定制后的版本再发布，确认 `profile.json` / `.runtime/` / 学习产生的业务数据未被强制加入提交即可。

## 迭代记录

- **2026-12-17**：按本地真实结构重构（路线 B）——移除旧 `wb-skill-engine` 骨架，两技能各自带完整脚本；所有身份/环境硬编码改为从 `profile.json` 读取，init 只问 4 项必要信息、自动推导其余、业务知识靠学习；加入可复制的一键安装提示词；全仓脱敏 grep 零命中。
- **2026-12-16**：浏览器执行器由 `browser-harness` 切换为 **ego-browser（ego lite）**。

## 许可证

本项目以 **GNU General Public License v3.0（GPLv3）** 发布。完整文本见 [LICENSE](LICENSE)。

要点（大白话）：可自由使用、学习、修改、用于自己的项目；但把修改版再发布时必须同样以 GPLv3 开源并保留版权声明；按"现状"提供、不提供担保。

版权：© 2026 Framework Contributors。

## 二次开发 / 扩展

完整的扩展指南（主要模块、文件索引、触发与引用、参数说明、作用机制、术语词典）：👉 [extend.md](./extend.md)
