#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
learning_audit.py —— 学习闭环强制审计（place-on-file 归档技能）
=================================================================
在任一技能执行收尾（对应 flow_engine.on_task_done）调用，强制走完三步：
  ① 经验回写检查  —— 扫描成功库中"状态: 待晋升"条目，汇总待晋升列表（供收尾向用户
                     逐条确认晋升，见 SKILL §5）；**本脚本绝不自动清除活经验库条目**（方案① · 2026-08-12）。
  ② 工具复用检查  —— 扫描 scripts/ 中未在 tool-vault.md 登记的可复用工具 → 打印登记 TODO；
  ③ 写标记        —— 写 .learning_audit_done（含 has_todo 与 pending 列表），供 archive_pre_flight 判定。

缺任一步输出即视为流程未闭环（与 flow_engine 阶段触发器同机制：缺调用 = 执行错误）。
本脚本只读、**绝不自动改写规则文件或清除活经验库条目**（晋升固化与活库清退由用户确认后的
SKILL §5 流程执行，方案①）。

用法：
  python learning_audit.py --skill cfg_get("wb_home") + "/skills/place-on-file"
  python learning_audit.py --skill "C:/.../place-on-file" --apply   # 报告模式外仅控制是否登记（本审计不自动清除）
"""
from runtime_config import cfg_get, cfg_dict
import sys, os, re, argparse, json
from datetime import datetime

# 晋升机制（方案① · 2026-08-12）：晋升须用户显式确认，本脚本不自动清除活经验库条目。
# 待晋升条目由 ① 汇总后交 SKILL 收尾向用户逐条询问；确认晋升走固化流程并清退活库。

EXCLUDE_SCRIPT_DIRS = ("lib", "__pycache__")
# 控制平面（框架）脚本不是"可复用工具"，不要求登记到 tool-vault，扫描时跳过
EXCLUDE_SCRIPT_FILES = (
    ".gate_state.json", ".stage_log.json", ".learning_audit_done", ".pre_flight_ctx.json",
    "flow_engine.py", "learning_audit.py", "archive_op.py",
    "archive_pre_flight.py", "on_failure_check.py", "archive_table.py",
)


def split_blocks(md_text):
    """按 '## [' 标题切分条目块，返回 [(header_line, body_lines)]。"""
    blocks = []
    cur = None
    for line in md_text.splitlines():
        if line.startswith("## ["):
            if cur:
                blocks.append(cur)
            cur = [line]
        elif cur is not None:
            cur.append(line)
    if cur:
        blocks.append(cur)
    return blocks


def find_pending_se(md_text):
    out = []
    for b in split_blocks(md_text):
        head = b[0]
        m = re.match(r"## \[(SE-\d{8}-\d{3})\]", head)
        if not m:
            continue
        body = "\n".join(b[1:])
        if re.search(r"状态.*待晋升", body):
            out.append(m.group(1))
    return out


def step_promote_review(skill_dir):
    """晋升复核（只读）：汇总待晋升条目，供收尾向用户逐条确认；绝不自动清除活库。"""
    print("=== ② 晋升复核（只读，待用户确认） ===")
    suc = os.path.join(skill_dir, "references", "experiences", "success-experiences.md")
    if not os.path.isfile(suc):
        print("  (无成功经验库)")
        return []
    pend = find_pending_se(open(suc, encoding="utf-8").read())
    if not pend:
        print("  无待晋升条目 ✓")
        return []
    for se_id in pend:
        print("  [待确认] %s：须在任务结束前向用户确认晋升或保留（方案① 不自动清除）" % se_id)
    return pend


def step_tools(skill_dir):
    print("=== ③ 工具复用检查 ===")
    scripts_dir = os.path.join(skill_dir, "scripts")
    refs = os.path.join(skill_dir, "references")
    # 兼容多种工具登记注册表文件名（不同技能命名不同）
    registry_names = ("tool-vault.md", "asset-inventory.md", "tools-management.md")
    vault = None
    for rn in registry_names:
        p = os.path.join(refs, rn)
        if os.path.isfile(p):
            vault = p
            break
    if not os.path.isdir(scripts_dir):
        print("  (无 scripts 目录，跳过)")
        return
    if vault is None:
        print("  (无工具登记注册表，跳过)")
        return
    vault_text = open(vault, encoding="utf-8").read()
    found = []
    for root, dirs, files in os.walk(scripts_dir):
        dirs[:] = [d for d in dirs if d not in EXCLUDE_SCRIPT_DIRS]
        for fn in files:
            if fn in EXCLUDE_SCRIPT_FILES:
                continue
            if not (fn.endswith(".py") or fn.endswith(".js")):
                continue
            if fn in vault_text:
                continue
            found.append(os.path.relpath(os.path.join(root, fn), skill_dir))
    if not found:
        print("  所有可复用工具均已登记 ✓")
    else:
        for rel in found:
            print(f"  [TODO] 未登记工具：{rel} → 请补登 tool-vault.md（用途/场景/依赖/调用/已知坑/择优）")


def step_experience_check(skill_dir):
    print("=== ① 经验回写检查 ===")
    suc = os.path.join(skill_dir, "references", "experiences", "success-experiences.md")
    if os.path.isfile(suc):
        pend = find_pending_se(open(suc, encoding="utf-8").read())
        if pend:
            print(f"  尚有 {len(pend)} 条待晋升未处理：{', '.join(pend)}（见步骤②）")
            return pend  # 返回待晋升列表，供外部使用
        else:
            print("  无遗留待晋升 ✓")
            return []
    else:
        print("  (无成功经验库)")
        return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill", required=True, help="技能目录绝对路径")
    ap.add_argument("--apply", action="store_true", help="真正执行清除+登记（默认仅报告）")
    args = ap.parse_args()
    if not os.path.isdir(args.skill):
        print(f"ERR 技能目录不存在: {args.skill}")
        sys.exit(2)
    print(f"# 学习闭环审计：{args.skill}")
    print(f"# 模式：{'APPLY(执行)' if args.apply else 'REPORT(仅报告)'}（本审计只读复核，绝不自动清除活经验库）")
    pend = step_experience_check(args.skill)
    step_promote_review(args.skill)  # 只读复核，待用户确认晋升
    step_tools(args.skill)
    print("\n# 三步均输出即视为流程闭环；含 [TODO] 项须补完后再结束任务。")

    # 写审计标记（供 pre_flight 判定；无论有无 TODO 都写，避免标记缺失导致永远 BLOCK）
    done_file = os.path.join(args.skill, "scripts", ".learning_audit_done")
    try:
        with open(done_file, "w", encoding="utf-8") as f:
            json.dump({
                "has_todo": bool(pend),
                "todo_items": pend,
                "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            }, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

    # 输出待晋升计数（供前置检查判断）
    if pend:
        print(f"\n[TODO] 待晋升条目数：{len(pend)}，须在任务结束前处理")
        sys.exit(1)


if __name__ == "__main__":
    main()
