---
title: "place-on-file@framework"
summary: "发票/单据归档框架技能（仅框架，不含个人经验与特定项目数据）。提供查目录→取数→确认→落位→报告的通用流程方法论，业务路径靠 config 配置。"
read_when:
  - 想给自己的发票/单据归档场景搭一个技能
  - 需要“归档→制单”链路里的归档一侧
  - 接收方使用本框架（非原个人版 place-on-file）
---

# place-on-file@framework —— 发票归档框架技能

本技能是**框架版**：只含流程与方法论，**不含任何个人经验、川煤专属规则、写死的购方名/目录名**。
具体路径靠 `config.json` 配置，归类逻辑靠 `references/classify.md` 的通用框架。

## 一、触发

- 用户说“把这批发票/单据归档”“整理附件落位”等意图时触发。

## 二、依赖

- **wb-skill-engine**（同仓引擎技能）：门禁/唤醒/经验/台账写入等通用机制。
- 本技能不依赖浏览器（归档是文件操作）。

## 三、执行顺序（控制面）

1. **查目录**：读 `config.archive_base`，确认落位根目录与子目录（见 references/dirs.md）。
2. **取数**：识别文件类型（发票/报销单/申请单），提取关键字段（发票号、金额、日期、单据类型）。
   发票可从 `config.invoice_platforms` 下载。
3. **确认**：按 references/classify.md 的通用规则判定落位；同发票号已存在 → 提示用户，不静默覆盖。
4. **落位**：把文件移到对应子目录；路径经引擎 `ledger.py` 规范化（绝对路径、单反斜杠）。
5. **报告**：写台账（`ledger.py append`）+ 生成“下一跳”交接 JSON（见 references/next-hop.md），
   交给制单技能接手。

## 四、门禁与唤醒（来自引擎）

- 动手前 `flow.py gate` 过三道门；任务开始/续接 `flow.py wake` 翻经验本（若启用）。
- 收尾 `flow.py task_done` 自动跑审计 + 硬验证。

## 五、经验库（可选）

- 开关在 `config.json` 的 `experience_enabled`；开着查本、关着干净跳过。
- 规范随包发：`references/exp-schema.md` / `exp-schema.json`。
- 失败经验红线：禁止记录坐标/截图定位，只记元素身份。

## 六、数据落位约定

- 运行时状态写在 `.runtime/`（不进包、不提交 Git）。
- 真实落位的文件在 `config.archive_base`，含隐私，不随框架公开发布。

## 七、文件清单

- `SKILL.md` 本文件（控制面）
- `config.example.json` 配置模板（无隐私）
- `init.py` 初始化（经验库开关）
- `references/` exp-schema.md（经验规范）、dirs.md（目录模板）、classify.md（归类逻辑）、next-hop.md（交接）
- `scripts/` 复用 wb-skill-engine 的 ledger.py（本技能不自带业务脚本）
