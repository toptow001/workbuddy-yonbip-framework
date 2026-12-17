#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
on_failure_check.py —— 失败时自动经验查询（禁止盲试 · 方案A）
=================================================================
任一浏览器操作 / 脚本失败（非 0 退出、报错、无预期反应）时自动调用，
先读 .gate_state.json 缓存（不重复 Grep），命中禁止性经验则退出码 1 阻断。

用法（失败时由 agent 或工具内部调用）：
  python on_failure_check.py --keywords "车辆费,listrefer,坐标" --error "退出码1"
  python on_failure_check.py --keywords "诺诺,发票下载" --stage "A3步骤④" --error "页面无反应"

设计目标：失败不靠"凭印象再试一次"，而是先查经验库拿到正解 / 禁止项，再决定下一步。
"""
import sys, os, argparse, json, re

# 把本目录加入路径，便于 import 同目录的 flow_engine
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import flow_engine

PROHIBIT_MARKERS = flow_engine.PROHIBIT_MARKERS
GATE_STATE_FILE = flow_engine.GATE_STATE_FILE


def main():
    ap = argparse.ArgumentParser(description="失败时自动经验查询（禁止盲试，先查经验库）")
    ap.add_argument("--keywords", required=True,
                    help="本次失败相关的关键词（逗号分隔，如 车辆费,listrefer,坐标）")
    ap.add_argument("--stage", default="", help="失败发生的阶段（如 A3步骤④ / 下载发票），用于日志")
    ap.add_argument("--error", default="", help="错误描述（如 退出码1 / 页面无反应）")
    args = ap.parse_args()

    keywords = [k.strip() for k in args.keywords.split(",") if k.strip()]
    if not keywords:
        print("[E] 未提供关键词，无法查询经验库")
        sys.exit(2)

    print("=" * 60)
    print("# 失败经验查询（禁止盲试，先查经验库）")
    print("=" * 60)
    if args.stage:
        print("# 失败阶段: %s" % args.stage)
    if args.error:
        print("# 错误描述: %s" % args.error)
    print("# 查询关键词: %s" % ", ".join(keywords))
    print()

    # 优先读 .gate_state.json 缓存（唤醒/门禁已查过则直接复用，不重复 Grep）
    cached_hits = []
    if os.path.isfile(GATE_STATE_FILE):
        try:
            st = json.load(open(GATE_STATE_FILE, encoding="utf-8"))
            cached_hits = (st.get("g3") or {}).get("hits", []) or []
        except Exception:
            cached_hits = []

    result = flow_engine.check_exp({"keywords": keywords})
    if not result.get("ok"):
        print("[E] 经验查询失败: " + result.get("reason", "未知错误"))
        sys.exit(2)

    hits = result.get("hits", [])
    failure_hits = result.get("failure_hits", [])
    prohibited = result.get("prohibited", [])

    if cached_hits:
        print("[缓存] 门禁状态命中: %s" % "; ".join(cached_hits))

    if not hits:
        print("[INFO] 经验库无命中（本次为新问题，请谨慎操作，必要时停下汇报）")
        sys.exit(0)

    print("[命中] 共 %d 条经验:" % len(hits))
    for h in hits:
        print("  - %s" % h)

    if prohibited:
        print()
        print("[禁止] 命中以下禁止性失败经验，不得复用旧做法:")
        for p in prohibited:
            print("  ⛔ %s" % p)
        print()
        print("[ACTION] 请先阅读对应失败经验，按正解处理后再尝试；禁止盲试。")
        sys.exit(1)  # 命中禁止项 → 阻断后续盲试

    if failure_hits:
        print()
        print("[失败经验] 以下历史失败经验相关，请规避:")
        for f in failure_hits:
            print("  ! %s" % f)

    print()
    print("[INFO] 查询完成，请依据命中经验调整操作后再继续。")
    sys.exit(0)


if __name__ == "__main__":
    main()
