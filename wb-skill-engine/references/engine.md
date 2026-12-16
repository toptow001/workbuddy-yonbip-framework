# 引擎对外接口说明（大白话）

两个框架技能调用本引擎，通常只做三件事：

## 1. 开门禁（flow.py）

干活前调引擎“拦截关卡”，逐道确认：

- `GATE_G1`（路由门）：目标单据类型 / 系统 / 入口页面对得上吗？
- `GATE_G2`（入口门）：从哪个入口进、是否追加、是否复用标签页？
- `GATE_G3`（失败门）：动手前先查经验库，确认同一种操作以前没栽过禁止性坑。

命令行：
```
python flow.py --skill <调用方目录> gate \
  --doc_type 通用报销单 --system yonbip \
  --entry "新建报销单" --grep_keywords "报销,保存" --next_step "填写并提交"
```
没过任一门 → 停止，不继续。

## 2. 唤醒（flow.py · WAKE）

任务开始 / 中断续接时调用，自动翻经验本（若启用）+ 检查阶段状态：

```
python flow.py --skill <调用方目录> wake
```
返回：`{ "resume_at": 上次停在哪, "exp": 经验命中 }`

## 3. 写台账（ledger.py）

活干完调“通用台账写入器”，告诉它“写哪张表、哪些列、什么值”，引擎自己适配列序、
防锁文件冲突、继承样式：

```
python ledger.py --skill <调用方目录> append --data '{"关联发票号":"...","报销人员":"..."}'
python ledger.py --skill <调用方目录> update --key 关联发票号 --value "...2611" --data '{...}'
```

## 浏览器执行器（ego-browser）

框架技能驱动网页统一走 ego-browser（ego lite）：`learn.py` 把抓取脚本写到
`<调用方目录>/.runtime/ego_capture.mjs`，用
`ego-browser nodejs -e "await import(<file url>)"` 执行（抓取脚本内 `page.goto` +
`page.evaluate` 收集元素，输出 `EGO_CAPTURE_JSON=...` 一行供 `learn.py` 解析）。
- 安装：https://github.com/citrolabs/ego-lite → `skills/ego-browser/references/install.md`；
- 启动：必须经桌面快捷方式 / 桌面进程（如 `explorer.exe "<桌面快捷方式>"`），不要从无桌面 shell 直启（会白屏未响应）；
- 操作前先读 `ego-browser` 技能并运行 `ego-browser skill` 取最新使用指南；
- 未安装 / 抓取失败时 `learn.py` 降级为手动模板 + `--from-json`，不中途报错。

## 失败查经验（onfail.py）

任一浏览器操作 / 脚本失败时调用，先查经验库：

```
python onfail.py --skill <调用方目录> --keywords "车辆费,listrefer,坐标" --error "退出码1"
```
命中禁止项 → 退出码 1 阻断（禁止盲试）。

## 收尾（flow.py · ON_TASK_DONE）

任务收尾自动串起：记阶段 → 跑审计（audit.py）→ 跑硬验证（preflight.py）。

## 状态文件位置

所有运行时状态（`.gate_state.json` / `.stage_log.json` / `.learning_audit_done`）
写在**调用方技能目录**的 `.runtime/` 子目录，已排除在包外、不提交 Git。
