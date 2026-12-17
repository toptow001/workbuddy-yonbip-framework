#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""archive_pre_flight.py — 任务结束前置检查脚本（place-on-file 归档技能）
==============================================================
在 flow_engine.on_task_done 触发时自动调用，强制验证：
  ① 门禁状态（.gate_state.json）是否存在且通过
  ② 阶段触发器记录（.stage_log.json）是否按顺序执行
  ③ 目标文件是否确实落位
  ④ 学习审计结果（learning_audit.py 是否已执行）

有任何一项不通过 → 返回 ok=False + 待办清单，阻止任务结束。

用法：
  python archive_pre_flight.py --skill <技能目录> --ctx-file <上下文文件>
"""
import sys, os, json, argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import flow_engine


def check_gate_state(skill_dir):
    """检查门禁状态文件是否存在、通过且未过期。"""
    import datetime as _dt
    state_file = os.path.join(skill_dir, "scripts", ".gate_state.json")
    GATE_TTL = 30 * 60
    if not os.path.isfile(state_file):
        return {"ok": False, "reason": "门禁状态文件不存在（须先执行 wake 或 gate）"}
    try:
        st = json.load(open(state_file, encoding="utf-8"))
    except Exception as e:
        return {"ok": False, "reason": "门禁状态文件读取失败: " + str(e)}
    if not st.get("passed"):
        return {"ok": False, "reason": "门禁未通过: " + st.get("detail", "")}
    # TTL 校验：陈旧门禁（即便 passed=True）视为未过，防止跨任务误用
    ts = st.get("ts")
    if ts:
        try:
            age = (_dt.datetime.now() - _dt.datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")).total_seconds()
            if age > GATE_TTL:
                return {"ok": False, "reason": "门禁已过期（%ds > %ds），须重新 gate" % (int(age), GATE_TTL)}
        except Exception:
            return {"ok": False, "reason": "门禁时间戳异常"}
    return {"ok": True, "keywords": st.get("keywords", [])}


def check_stage_log(skill_dir):
    """检查阶段触发器记录是否按顺序执行。"""
    log_file = os.path.join(skill_dir, "scripts", ".stage_log.json")
    if not os.path.isfile(log_file):
        return {"ok": False, "reason": "阶段触发器记录不存在（须先执行 wake 及各阶段触发器）"}
    try:
        log = json.load(open(log_file, encoding="utf-8"))
    except Exception as e:
        return {"ok": False, "reason": "阶段触发器记录读取失败: " + str(e)}
    
    # 检查必须有的阶段（按顺序）
    required_stages = ["wake", "on_input_locked", "on_classification_locked", 
                       "on_files_placed", "on_ledger_written", "on_cleanup", "on_task_done"]
    recorded = [entry.get("stage") for entry in log]
    missing = [s for s in required_stages if s not in recorded]
    if missing:
        return {"ok": False, "reason": "阶段触发器缺失: " + ", ".join(missing)}
    
    # 检查顺序（wake 必须在最前）
    wake_idx = recorded.index("wake")
    if wake_idx != 0:
        return {"ok": False, "reason": "wake 不在阶段触发器记录首位（顺序错误）"}
    
    return {"ok": True, "stages": recorded}


def check_learning_audit(skill_dir):
    """检查学习审计是否已执行（通过检查 .learning_audit_done 标记文件）。
    注意：待晋升条目属"需用户确认"的交互步骤（方案①），仅作 ACTION 提示不硬阻断，
    避免每次任务因历史待晋升卡死；机械性缺失（审计未跑）才 BLOCK。"""
    done_file = os.path.join(skill_dir, "scripts", ".learning_audit_done")
    if not os.path.isfile(done_file):
        return {"ok": False, "reason": "学习审计未执行（须先运行 learning_audit.py --apply）"}
    try:
        data = json.load(open(done_file, encoding="utf-8"))
        if data.get("has_todo"):
            return {"ok": True, "action": "学习审计有待晋升条目未处理: " +
                    str(data.get("todo_items", [])) + "（须向用户确认晋升或保留）"}
    except Exception as e:
        return {"ok": False, "reason": "学习审计记录读取失败: " + str(e)}
    return {"ok": True}


def check_files_placed(ctx):
    """检查目标文件是否确实落位（从 ctx 中读取 placed_files）。"""
    placed_files = ctx.get("placed_files", [])
    if not placed_files:
        return {"ok": True, "reason": "无目标文件需要验证（本次无文件落位）"}
    missing = [p for p in placed_files if not os.path.isfile(p)]
    if missing:
        return {"ok": False, "reason": "目标文件缺失: " + ", ".join(missing)}
    return {"ok": True, "files": len(placed_files)}


def main():
    ap = argparse.ArgumentParser(description="任务结束前置检查（阻止未闭环任务结束）")
    ap.add_argument("--skill", required=True, help="技能目录绝对路径")
    ap.add_argument("--ctx-file", required=True, help="上下文 JSON 文件路径（含 placed_files 等）")
    args = ap.parse_args()
    
    if not os.path.isdir(args.skill):
        print("[BLOCK] 技能目录不存在: " + args.skill)
        sys.exit(2)
    
    with open(args.ctx_file, encoding="utf-8") as f:
        ctx = json.load(f)
    
    results = []
    todos = []
    
    # ① 检查门禁状态
    r1 = check_gate_state(args.skill)
    results.append(r1)
    if not r1["ok"]:
        todos.append("① 门禁状态验证: " + r1["reason"])
    
    # ② 检查阶段触发器记录
    r2 = check_stage_log(args.skill)
    results.append(r2)
    if not r2["ok"]:
        todos.append("② 阶段触发器记录: " + r2["reason"])
    
    # ③ 检查学习审计（已合并待晋升判定：统一读 .learning_audit_done 标记，不再重复跑 learning_audit）
    r3 = check_learning_audit(args.skill)
    results.append(r3)
    if not r3["ok"]:
        todos.append("③ 学习审计/待晋升: " + r3["reason"])
    
    # ④ 检查目标文件落位
    r4 = check_files_placed(ctx)
    results.append(r4)
    if not r4["ok"]:
        todos.append("④ 目标文件验证: " + r4["reason"])
    
    # 汇总
    all_ok = all(r["ok"] for r in results)
    print("=" * 60)
    print("# 任务结束前置检查")
    print("=" * 60)
    for r in results:
        status = "✓" if r["ok"] else "✗"
        note = r.get("reason") or r.get("detail") or r.get("action") or ""
        print(f"  [{status}] {note}")
    
    if not all_ok:
        print("\n[BLOCK] 任务未闭环，待办事项:")
        for t in todos:
            print(f"  - {t}")
        print("\n请补完所有待办后再结束任务。")
        sys.exit(1)
    else:
        print("\n[OK] 所有检查通过，任务可正常结束。")
        sys.exit(0)


if __name__ == "__main__":
    main()
