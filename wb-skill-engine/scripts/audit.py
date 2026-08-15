#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
audit.py —— 学习闭环收尾审计（wb-skill-engine 通用）
==================================================
在 ON_TASK_DONE（flow.py 收尾）时自动调用，强制走两步：
  ① 经验回写检查 —— 扫成功本里“状态: 待晋升”的条目，汇总待晋升列表（供技能
                     向用户逐条确认是否晋升固化）。本脚本**不自动清除**经验库。
  ② 工具复用检查 —— 扫 scripts/ 里未在 references/tool-vault.md 登记的脚本 → 列 TODO。

缺任一步输出即视为流程未闭环。本脚本只读、绝不自动改写规则或清经验。

用法：
  python audit.py --skill "调用方技能目录"
  python audit.py --skill "调用方技能目录" --apply   # 执行登记（默认仅报告）
"""
import sys, os, re, argparse, json
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import flow as _flow

EXCLUDE_SCRIPT_DIRS = ("lib", "__pycache__", ".runtime", "ledgers")
EXCLUDE_SCRIPT_FILES = (
    ".gate_state.json", ".stage_log.json", ".learning_audit_done", ".pre_flight_ctx.json",
    "flow.py", "audit.py", "preflight.py", "onfail.py", "validate_exp.py", "rules.py", "ledger.py",
)


def split_blocks(md_text):
    blocks, cur = [], None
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
        if re.search(r"状态.*待晋升", "\n".join(b[1:])):
            out.append(m.group(1))
    return out


def step_experience_check(skill_dir):
    print("=== ① 经验回写检查 ===")
    suc = os.path.join(skill_dir, "references", "experiences", "success-experiences.md")
    if os.path.isfile(suc):
        pend = find_pending_se(open(suc, encoding="utf-8").read())
        if pend:
            print("  尚有 %d 条待晋升未处理：%s" % (len(pend), ", ".join(pend)))
            return pend
        print("  无遗留待晋升 ✓")
        return []
    print("  (经验库未启用或无成功本，跳过)")
    return []


def step_tools(skill_dir):
    print("=== ② 工具复用检查 ===")
    scripts_dir = os.path.join(skill_dir, "scripts")
    refs = os.path.join(skill_dir, "references")
    vault = None
    for rn in ("tool-vault.md", "asset-inventory.md", "tools-management.md"):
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
            if not (fn.endswith(".py") or fn.endswith(".js") or fn.endswith(".sh")):
                continue
            if fn in vault_text:
                continue
            found.append(os.path.relpath(os.path.join(root, fn), skill_dir))
    if not found:
        print("  所有可复用脚本均已登记 ✓")
    else:
        for rel in found:
            print("  [TODO] 未登记脚本：%s → 请补登 tool-vault.md" % rel)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill", required=True, help="调用方技能目录绝对路径")
    ap.add_argument("--apply", action="store_true", help="真正执行登记（默认仅报告）")
    args = ap.parse_args()
    if not os.path.isdir(args.skill):
        print("ERR 技能目录不存在: %s" % args.skill)
        sys.exit(2)
    print("# 学习闭环审计：%s" % args.skill)
    pend = step_experience_check(args.skill)
    step_tools(args.skill)
    print("\n# 两步均输出即视为流程闭环；含 [TODO] 须补完后再结束任务。")
    done_file = _flow._state_file(args.skill, ".learning_audit_done")
    try:
        with open(done_file, "w", encoding="utf-8") as f:
            json.dump({"has_todo": bool(pend), "todo_items": pend,
                       "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S")},
                      f, ensure_ascii=False, indent=2)
    except Exception:
        pass
    if pend:
        print("\n[TODO] 待晋升条目数：%d，须向用户确认晋升或保留" % len(pend))
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
