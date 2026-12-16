---
title: "yonbip-reimburse@framework"
summary: "浏览器制单框架技能（仅框架，不含任何个人经验与特定项目数据）。提供触发/门禁/分层学习/制单流程的方法论，业务数据靠 scaffold 或 learn 从你的环境生成。"
read_when:
  - 想给自己的浏览器制单填报场景搭一个技能
  - 需要“归档→制单”链路里的制单一侧
  - 接收方使用本框架（非原个人版制单技能）
---

# yonbip-reimburse@framework —— 浏览器制单框架技能

本技能是**框架版**：只含流程与方法论，**不含任何个人经验、人名、组织名、银行账号、真实单据值**。
业务数据靠 `scaffold.py`（建空骨架）或 `learn.py`（从你的业务系统页面抓真实值）生成。

## 一、触发

- 用户说“去业务系统做一张 XX 报销单 / 制单 / 回填”等意图时触发。
- 或由 `place-on-file` 技能通过“下一跳”协议（references/next-hop.md）交接进来。

## 二、依赖

- **ego-browser（ego lite）**（标准技能，自行安装）：浏览器执行器，用于真正驱动浏览器页面与 `learn` 抓取。
  安装：按 https://github.com/citrolabs/ego-lite 的 `skills/ego-browser/references/install.md` 安装 ego lite 并把
  `skills/ego-browser` 注册为技能；**启动 ego lite 必须经桌面快捷方式 / 桌面进程**（禁止从无桌面 shell 直接启动）；
  每次浏览器操作前先读 `ego-browser` 技能并运行 `ego-browser skill` 取最新指南。
  初始化时若未安装会提示安装并自动关联路径（见 init.py，写 config.ego_browser），不要求手填。
- **wb-skill-engine**（同仓引擎技能）：门禁/唤醒/经验/台账写入等通用机制。

## 三、执行顺序（纪律）

1. **唤醒**：`python <engine>/flow.py --skill . wake` —— 翻经验本（若启用）+ 检查阶段。
2. **门禁**：`flow.py gate --doc_type ... --system yonbip --entry ... --grep_keywords ...`
   —— 路由/入口/失败三道门，没过就停。
3. **取资料**：`flow.py retrieve --doc_type ...` —— 取回 L2 逻辑 + L5 差异库（若有）。
4. **干活**：按 L2/L4 逻辑在业务系统填单、提交（经 ego-browser）。
5. **保存完成**：`flow.py task_done` 收尾（自动跑审计 + 硬验证）。

## 四、分层学习方法论（L1-L5）

- L1 路由 / L2 逻辑 / L3 界面 / L4 交互 / L5 内容。
- **公共库 vs 差异库**：L3/L4 的 UI 零件写进 `references/common/ui.md`（全单据共享、去重）；
  L5 的内容差异写进 `references/forms/<单据名>.md`（每张单据不同）。
- 格式真相源：`references/layers.v1.json`（机器校验）；改格式改它 + 升版本。
- 新建单据：`python scaffold.py --doc_type 通用报销单`
- 从页面学：`python learn.py --doc_type 通用报销单`（先走引擎流程→抓真实值→分流写回→校验）

## 五、经验库（可选）

- 开关在 `config.json` 的 `experience_enabled`；开着查本、关着干净跳过（不报错、不半残）。
- 规范永远随包发：`references/exp-schema.md` / `exp-schema.json`。
- 失败经验红线：禁止记录坐标/截图定位，只记元素身份（按钮文字、控件类型）。

## 六、下一跳（交接）

- 制单完成后，向 `place-on-file` 回传交接 JSON（见 references/next-hop.md）：
  `source_skill=doc-fill`，`target_hint=archive`，`trigger=on_reimburse_done`，
  `payload` 含单据号、台账行号等。不绑死对方技能名。

## 七、数据落位约定

- 所有运行时状态写在 `.runtime/`（不进包、不提交 Git）。
- 真实业务数据（差异库/公共库）在 `references/forms` 与 `references/common`，属接收方本地，
  建议也加入 .gitignore（含隐私，不随框架公开发布）。

## 八、文件清单

- `SKILL.md` 本文件（控制面）
- `config.example.json` 配置模板（无隐私，随包发）
- `init.py` 初始化（依赖关联 + 经验库开关）
- `references/` exp-schema.*（经验规范）、layers.*（分层格式）、runtime.json（易变规则）、
  next-hop.md（交接）、example.md（范例单据）、common/（公共库）、forms/（差异库）
- `scripts/` scaffold.py（骨架）、validate_layers.py（校验）、learn.py（学习）
