---
title: "wb-skill-engine"
summary: "通用技能引擎：门禁/唤醒/经验/根因/台账写入等可复用机制。供框架技能依赖调用，不含任何业务内容。"
read_when:
  - 构建或维护“xx@framework”框架技能
  - 需要门禁拦截、唤醒续接、失败查经验、Excel 台账自适应写入
---

# wb-skill-engine —— 通用技能引擎

这不是一个直接干活的技能，而是一套**可复用机制库**。框架技能（如
`yonbip-reimburse@framework`、`place-on-file@framework`）依赖它来获得：

- **三道门禁**（路由 / 入口 / 失败）：动手前逐道确认，没过就停。
- **唤醒（WAKE）**：任务开始或中断续接时，翻经验本、检查阶段状态。
- **失败查经验（onfail）**：失败时先查经验库，命中禁止项就拦，禁止盲试。
- **根因分层**：把失败现象归到 环境/数据/交互/逻辑 一类。
- **学习闭环**：经验回写 + 收尾审计（audit）+ 规则晋升检查（rules）。
- **通用台账写入器（ledger）**：自适应列检测 + 锁文件 + 样式继承。

## 设计铁律

1. 引擎**不认任何具体业务**：报销、归档、还是别的场景，都靠调用方技能传来的
   `config.json`（配置）和 `references/`（数据）驱动。
2. 引擎**不写死任何本机绝对路径**：所有路径从调用方 config 推导；状态文件写在
   调用方技能的 `.runtime/` 目录（不进包、不提交 Git）。
3. 隐私清零：引擎里没有任何个人名、组织名、银行账号、业务字段。

## 怎么被调用

两种用法（见 `references/engine.md` 详解）：

- 命令行：`python flow.py --skill "调用方技能目录" gate --doc_type ...`
- import：在框架技能脚本里 `sys.path.insert` 本引擎 `scripts/` 后 `from flow import ...`

## 文件清单

- `scripts/flow.py`    通用流程引擎（门禁/唤醒/经验/根因/注册/检索/收尾）
- `scripts/audit.py`   学习闭环收尾审计
- `scripts/preflight.py` 收尾硬验证
- `scripts/onfail.py`  失败时自动经验查询
- `scripts/validate_exp.py` 经验格式校验（禁坐标红线，读 exp-schema.json）
- `scripts/rules.py`   规则晋升检查（RIP）
- `scripts/ledger.py`  通用台账写入器

## 依赖

- Python 3.10+；`ledger.py` 需要 `openpyxl`（`pip install openpyxl`）。
- 其余脚本仅用标准库。

## 与浏览器执行器的关系

本引擎只管通用机制（门禁 / 唤醒 / 经验 / 审计 / 台账），**不绑定具体浏览器工具**。
框架技能需要驱动网页时，统一交给 **ego-browser（ego lite）** 执行（见 `references/engine.md`）：
- 启动 ego lite 必须经桌面快捷方式 / 桌面进程，禁止从无桌面 shell 直接启动；
- 每次浏览器操作前先读 `ego-browser` 技能并运行 `ego-browser skill` 取最新指南；
- 浏览器抓取/填写的失败经验里只记元素身份（文字/控件类型），不记屏幕坐标（见 `validate_exp.py` 红线）。
