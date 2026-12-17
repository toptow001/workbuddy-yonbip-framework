#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""on_failure_check.py — 失败时自动经验查询（place-on-file 归档技能）
==============================================================
任何工具/脚本失败后自动调用，查询经验库并输出命中项，禁止凭印象盲试。

触发条件：
  - 下载工具（invoice-fetch.js / sichuan-invoice-fetch.js）返回非 0 退出码
  - 二维码解码（qr-decode.py）返回 0 结果
  - 文件操作（archive_op.py）返回 2（门禁拒绝）
  - 任何归档相关脚本 exit code != 0

用法：
  python on_failure_check.py --keywords "四川税务,sichuan,QR,download" --error "exit code 1"
"""
import sys, os, argparse, json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import flow_engine


def _load_cache(keywords):
    """优先读 .gate_state.json 缓存（wake 已实查的命中），仅当本次关键词是缓存子集时复用，避免重复 grep。"""
    state_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".gate_state.json")
    if not os.path.isfile(state_file):
        return None
    try:
        st = json.load(open(state_file, encoding="utf-8"))
    except Exception:
        return None
    cached_kw = set(st.get("keywords", []))
    if cached_kw.issuperset(set(keywords)):
        return st
    return None


def main():
    ap = argparse.ArgumentParser(description="失败时自动经验查询（禁止盲试）")
    ap.add_argument("--keywords", required=True, help="本次失败的关键词（逗号分隔，如 四川税务,sichuan,QR）")
    ap.add_argument("--error", default="", help="错误描述（可选，用于日志）")
    args = ap.parse_args()

    keywords = [k.strip() for k in args.keywords.split(",") if k.strip()]
    if not keywords:
        print("[E] 未提供关键词，无法查询经验库")
        sys.exit(2)

    print("=" * 60)
    print("# 失败经验查询（禁止盲试，先查经验库）")
    print("=" * 60)
    if args.error:
        print(f"# 错误描述: {args.error}")
    print(f"# 查询关键词: {', '.join(keywords)}")
    print()

    # 优先复用 wake 已实查的缓存；命中不到再真实 grep（正常失败路径 0 次额外检索）
    cached = _load_cache(keywords)
    if cached is not None:
        hits = cached.get("hits", []) or []
        prohibited = cached.get("prohibited", []) or []
        failure_hits = [h for h in hits if h.startswith("failure")]
        print("[缓存] 复用 wake 经验门命中，未重复检索")
    else:
        result = flow_engine.check_exp({"keywords": keywords})
        if not result.get("ok"):
            print("[E] 经验查询失败: " + result.get("reason", "未知错误"))
            sys.exit(2)
        hits = result.get("hits", [])
        failure_hits = result.get("failure_hits", [])
        prohibited = result.get("prohibited", [])

    if not hits:
        print("[INFO] 无命中经验（本次为新问题，请谨慎操作）")
        sys.exit(0)

    print(f"[命中] 共 {len(hits)} 条经验:")
    for h in hits:
        print(f"  - {h}")

    if prohibited:
        print()
        print("[禁止] 命中以下禁止性失败经验，不得复用:")
        for p in prohibited:
            print(f"  ⛔ {p}")
        print()
        print("[ACTION] 请先阅读对应失败经验，按正解处理后再尝试。")
        sys.exit(1)

    if failure_hits:
        print()
        print("[失败经验] 以下历史失败经验相关，请规避:")
        for f in failure_hits:
            print(f"  ! {f}")

    print()
    print("[INFO] 查询完成，请根据命中经验调整操作。")
    sys.exit(0)


if __name__ == "__main__":
    main()
