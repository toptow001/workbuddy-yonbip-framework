#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
task_pre_flight.py —— 收尾硬验证（yonbip-cmjt-reimburse 用友报账技能 · 方案A）
================================================================================
在 flow_engine.ON_TASK_DONE 内部自动调用，对一次任务做收尾前的强制验收：
  ① 门禁验证   —— 读 .gate_state.json：存在 + 通过 + 未过期；
  ② 阶段日志   —— 读 .stage_log.json：必须含 WAKE（0号动作）+ ON_SAVE_COMPLETE + ON_TASK_DONE；
  ③ 学习审计   —— 读 .learning_audit_done 标记：必须存在（即 learning_audit.py 已跑）。

有机械性缺失（门禁/阶段/审计未跑）→ 打印 [BLOCK] 并返回退出码 1，任务不得结束。
（注：待晋升经验未处理属于"需向用户确认"的交互步骤，由 ON_TASK_DONE 已显式抛出，
  此处仅作为 ACTION 提示，不硬阻断——避免每次任务都因历史待晋升卡死。）

用法：
  python task_pre_flight.py --skill cfg_get("wb_home") + "/skills/yonbip-cmjt-reimburse"
"""
from runtime_config import cfg_get, cfg_dict
import sys, os, argparse, json
from datetime import datetime

GATE_TTL = 30 * 60  # 与 flow_engine 保持一致


def _load_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill", required=True, help="技能目录绝对路径")
    args = ap.parse_args()
    skill = args.skill
    scripts = os.path.join(skill, "scripts")
    gate_file = os.path.join(scripts, ".gate_state.json")
    stage_file = os.path.join(scripts, ".stage_log.json")
    audit_file = os.path.join(scripts, ".learning_audit_done")

    print("=== 收尾硬验证（task_pre_flight）===")
    todos = []
    blocks = []

    # ① 门禁验证（g1/g2/g3 三道均须 passed 且各自未过期，逐键独立计时）
    st = _load_json(gate_file)
    if st is None:
        blocks.append("① 门禁：无 .gate_state.json（须先执行 node ego_gate.mjs prep/wake + gate1/gate2，失败后 gate3）")
    else:
        need = ["g1", "g2", "g3"]
        miss = [k for k in need if not isinstance(st.get(k), dict) or not st[k].get("passed")]
        if miss:
            blocks.append("① 门禁：未全部通过，缺/未过: " + ", ".join(miss) +
                          "（须 G1 路由 + G2 入口 + G3 失败均过；ego_gate.mjs 写入）")
        else:
            stale = []
            for k in need:
                node = st.get(k) or {}
                ts = (node.get("ts") if isinstance(node, dict) else None) or st.get("ts")
                a = GATE_TTL + 1
                if ts:
                    try:
                        a = (datetime.now() - datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")).total_seconds()
                    except Exception:
                        a = GATE_TTL + 1
                if a > GATE_TTL:
                    stale.append(k)
            if stale:
                blocks.append("① 门禁：部分已过期（%s 超过 %ds），须重新 ego_gate.mjs wake/prep"
                              % (", ".join(stale), GATE_TTL))
            else:
                print("  ① 门禁：PASS（g1 路由 / g2 入口 / g3 失败 均已过且未过期）")

    # ② 阶段日志
    log = _load_json(stage_file) or []
    stages = [e.get("stage") for e in log]
    required = ["WAKE", "ON_SAVE_COMPLETE", "ON_TASK_DONE"]
    missing = [s for s in required if s not in stages]
    if not log:
        blocks.append("② 阶段：无 .stage_log.json（全程未记录阶段触发）")
    elif missing:
        blocks.append("② 阶段：缺少 %s（须走完 唤醒→保存完成→收尾）" % ", ".join(missing))
    else:
        print("  ② 阶段：PASS（已记录 %s）" % " → ".join(required))

    # ③ 学习审计标记
    ad = _load_json(audit_file)
    if ad is None:
        blocks.append("③ 审计：无 .learning_audit_done 标记（learning_audit.py 未执行）")
    else:
        pend = ad.get("todo_items", []) or []
        if pend:
            # 待晋升未处理：作为 ACTION 提示，不硬阻断（交互步骤已由 ON_TASK_DONE 抛出）
            todos.append("③ 审计：有待晋升经验 %d 条未处理（%s）—— 须向用户确认晋升或保留"
                         % (len(pend), ", ".join(pend)))
            print("  ③ 审计：RAN（待晋升 %d 条待用户确认）" % len(pend))
        else:
            print("  ③ 审计：PASS（无遗留待晋升）")

    # 汇总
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
