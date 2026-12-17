# -*- coding: utf-8 -*-
"""
archive_op.py — 归档文件操作的被调方门禁封装
====================================================
所有文件移动/改名都必须经过本脚本，而非裸 bash `mv`/`ren`。
本脚本在执行前调用 flow_engine.verify_gate：未通过门禁（未 gate / 过期 / 关键词不足）
则拒绝执行（fail-closed），从而把"归档动作前必须先过经验门"的强制逻辑
从「agent 记得调 wake」变成「动作工具自身拒绝」。

用法：
  python archive_op.py --op move --src <s> --dst <d> [--required-keywords 四川税务,sichuan]
  python archive_op.py --op rename --src <s> --dst <d>
退出码：0=成功 2=门禁拒绝 1=其他错误
"""
import argparse
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import flow_engine


def main():
    ap = argparse.ArgumentParser(description="归档文件操作（被调方门禁封装）")
    ap.add_argument("--op", choices=["move", "rename"], required=True)
    ap.add_argument("--src", required=True)
    ap.add_argument("--dst", required=True)
    ap.add_argument("--required-keywords", default="", help="门禁须覆盖的关键词（逗号分隔）")
    args = ap.parse_args()

    req = [k.strip() for k in args.required_keywords.split(",") if k.strip()]
    g = flow_engine.verify_gate({"required_keywords": req})
    if not g.get("ok"):
        print("GATE BLOCKED:", g.get("reason"))
        return 2

    if args.op == "move":
        shutil.move(args.src, args.dst)
        print("OK moved", args.src, "->", args.dst)
    else:
        os.rename(args.src, args.dst)
        print("OK renamed", args.src, "->", args.dst)
    return 0


if __name__ == "__main__":
    sys.exit(main())
