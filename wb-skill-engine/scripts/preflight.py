#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
preflight.py —— 收尾硬验证（wb-skill-engine 通用）
=================================================
在 flow.ON_TASK_DONE 内部自动调用，对一次任务做收尾前的强制验收：
  ① 门禁验证   —— 读 .gate_state.json：三道门（g1/g2/g3）均通过且未过期；
  ② 阶段日志   —— 读 .stage_log.json：必须含 WAKE + ON_SAVE_COMPLETE + ON_TASK_DONE；
  ③ 学习审计   —— 读 .learning_audit_done 标记：必须存在（audit.py 已跑）。

有机械性缺失 → 打印 [BLOCK] 并退出码 1，任务不得结束。
（待晋升经验未处理属“需向用户确认”的交互步骤，仅作 ACTION 提示，不硬阻断。）

用法：
  python preflight.py --skill "调用方技能目录"
"""
import sys, os, argparse, json
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import flow as _flow

GATE_TTL = _flow.GATE_TTL


def _load_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill", required=True, help="调用方技能目录绝对路径")
    args = ap.parse_args()
    scripts = os.path.join(args.skill, ".runtime")
    gate_file = os.path.join(scripts, ".gate_state.json")
    stage_file = os.path.join(scripts, ".stage_log.json")
    audit_file = os.path.join(scripts, ".learning_audit_done")

    print("=== 收尾硬验证（preflight）===")
    todos, blocks = [], []

    # ① 门禁
    st = _load_json(gate_file)
    if st is None:
        blocks.append("① 门禁：无 .gate_state.json（须先 WAKE + GATE_G1/G2，失败后 GATE_G3）")
    else:
        need = ["g1", "g2", "g3"]
        miss = [k for k in need if not isinstance(st.get(k), dict) or not st[k].get("passed")]
        if miss:
            blocks.append("① 门禁：未全部通过，缺/未过: " + ", ".join(miss))
        else:
            stale = []
            for k in need:
                node = st.get(k) or {}
                ts = node.get("ts") or st.get("ts")
                age = GATE_TTL + 1
                if ts:
                    try:
                        age = (datetime.now() - datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")).total_seconds()
                    except Exception:
                        age = GATE_TTL + 1
                if age > GATE_TTL:
                    stale.append(k)
            if stale:
                blocks.append("① 门禁：部分已过期（%s 超 %ds），须重新 WAKE/GATE" % (", ".join(stale), GATE_TTL))
            else:
                print("  ① 门禁：PASS（g1 路由 / g2 入口 / g3 失败 均已过且未过期）")

    # ② 阶段
    log = _load_json(stage_file) or []
    stages = [e.get("stage") for e in log]
    required = ["WAKE", "ON_SAVE_COMPLETE", "ON_TASK_DONE"]
    missing = [s for s in required if s not in stages]
    if not log:
        blocks.append("② 阶段：无 .stage_log.json（全程未记录阶段触发）")
    elif missing:
        blocks.append("② 阶段：缺少 %s" % ", ".join(missing))
    else:
        print("  ② 阶段：PASS（已记录 %s）" % " → ".join(required))

    # ③ 审计标记
    ad = _load_json(audit_file)
    if ad is None:
        blocks.append("③ 审计：无 .learning_audit_done 标记（audit.py 未执行）")
    else:
        pend = ad.get("todo_items", []) or []
        if pend:
            todos.append("③ 审计：有待晋升经验 %d 条未处理（%s）—— 须向用户确认" % (len(pend), ", ".join(pend)))
            print("  ③ 审计：RAN（待晋升 %d 条待确认）" % len(pend))
        else:
            print("  ③ 审计：PASS（无遗留待晋升）")

    if todos:
        for t in todos:
            print("[ACTION] " + t)
    if blocks:
        for b in blocks:
            print("[BLOCK] " + b)
        print("\n[RESULT] 收尾验证未通过，任务不得结束，请补齐以上 [BLOCK] 项。")
        sys.exit(1)
    print("\n[OK] 收尾验证全部通过，任务可正常结束。")
    sys.exit(0)


if __name__ == "__main__":
    main()
