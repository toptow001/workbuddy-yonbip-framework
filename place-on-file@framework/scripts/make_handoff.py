#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_handoff.py — 归档技能 → 用友制单技能的交接单落盘（2026-12-16 新增）

背景：两技能交接原来靠对话里复述业务数据（费 token、易漏项）。改为落盘 JSON：
      place-on-file/scripts/handoff_to_yonbip.json
      yonbip 技能 §4 A1 开工时优先读本文件；处理完可删除或标记 consumed。

用法：
  python scripts/make_handoff.py --json-file handoff_payload.json
  python scripts/make_handoff.py --doc-type "车辆费报销单" --subject "供应商" --amount 1234.56 \
      --payee "某某公司" --month 十二月 --archived-path "1发票/十二月/供应商/xxx.pdf" --report-row 12 --note ""
输出：打印落盘路径与内容摘要；文件位于 scripts/handoff_to_yonbip.json（可用 --out 覆盖）。
"""
import argparse
import json
import os
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_OUT = os.path.join(HERE, "handoff_to_yonbip.json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json-file", help="整包 JSON 文件（字段见下）；与单字段参数二选一")
    ap.add_argument("--out", default=DEFAULT_OUT)
    for k in ("doc-type", "doc_type"):
        pass
    ap.add_argument("--doc_type", "--doc-type", dest="doc_type", default="")
    ap.add_argument("--subject", default="")
    ap.add_argument("--amount", default="")
    ap.add_argument("--payee", default="")
    ap.add_argument("--month", default="")
    ap.add_argument("--archived_path", "--archived-path", dest="archived_path", default="")
    ap.add_argument("--report_row", "--report-row", dest="report_row", default="")
    ap.add_argument("--note", default="")
    ap.add_argument("--consumed", action="store_true", help="把已有交接单标为 consumed（yonbip 处理后用）")
    args = ap.parse_args()

    if args.consumed:
        if not os.path.isfile(args.out):
            print("no handoff file:", args.out); sys.exit(1)
        d = json.load(open(args.out, encoding="utf-8"))
        d["consumed"] = True; d["consumed_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        json.dump(d, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print("marked consumed:", args.out); return

    if args.json_file:
        payload = json.load(open(args.json_file, encoding="utf-8"))
    else:
        payload = {
            "doc_type": args.doc_type, "subject": args.subject, "amount": args.amount,
            "payee": args.payee, "month": args.month, "archived_path": args.archived_path,
            "report_row": args.report_row, "note": args.note,
        }
    payload.setdefault("source", "place-on-file")
    payload.setdefault("created_at", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    payload["consumed"] = False
    json.dump(payload, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("handoff written:", args.out)
    print(json.dumps(payload, ensure_ascii=False))


if __name__ == "__main__":
    main()
