#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
learning_tracker.py —— 学习进度追踪器（硬性约束）
================================================================================
立规原因（2026-08-17）：学习样本卡在一步不切换，浪费大量token

正确流程：
  1. 学完一个样本 → --done <id> → 自动切换到下一个
  2. 连续失败3次 → --next → 自动跳过当前样本
  3. 查看进度 → --list

用法：
  python learning_tracker.py --list              # 查看所有样本进度
  python learning_tracker.py --next 税金计提业务  # 获取下一个待学样本
  python learning_tracker.py --done 001          # 标记样本001完成
  python learning_tracker.py --fail 002          # 标记样本002失败+1次
"""
import sys, os, json, argparse
from datetime import datetime

# 学习样本清单（单一事实源）
SAMPLES = {
    "税金计提业务": [
        {"id": "001", "cmdn": "CMDN017CMYF260605013", "date": "2026-06-05", "status": "done"},
        {"id": "002", "cmdn": "CMDN017CMYF260512004", "date": "2026-06-02", "status": "done"},
        {"id": "003", "cmdn": "CMDN017CMYF260503001", "date": "2026-04-30", "status": "done"},
        {"id": "004", "cmdn": "CMDN017CMYF260312001", "date": "2026-03-12", "status": "done"},
    ],
    "税金支付业务": [
        {"id": "001", "cmdn": "待定", "date": "", "status": "pending"},
    ]
}

# 失败计数器（内存中维护）
fail_counts = {}


def get_next(business: str):
    """获取下一个待学样本"""
    samples = SAMPLES.get(business, [])
    for s in samples:
        if s["status"] == "pending":
            return s
    return None


def mark_done(business: str, sample_id: str):
    """标记样本完成"""
    for s in SAMPLES.get(business, []):
        if s["id"] == sample_id:
            s["status"] = "done"
            return True
    return False


def mark_fail(business: str, sample_id: str):
    """标记样本失败+1次"""
    key = f"{business}:{sample_id}"
    fail_counts[key] = fail_counts.get(key, 0) + 1
    if fail_counts[key] >= 3:
        # 连续失败3次，自动跳过
        for s in SAMPLES.get(business, []):
            if s["id"] == sample_id:
                s["status"] = "skipped"
                return True, "auto_skip"
    return False, "retry"


def list_progress():
    """显示所有样本进度"""
    lines = []
    for business, samples in SAMPLES.items():
        lines.append(f"\n## {business}")
        done_count = sum(1 for s in samples if s["status"] == "done")
        lines.append(f"进度: {done_count}/{len(samples)}")
        for s in samples:
            status_icon = {"done": "[x]", "pending": "[ ]", "skipped": "[~]"}.get(s["status"], "[?]")
            lines.append(f"  {status_icon} {s['id']} {s['cmdn']} ({s['date']})")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="学习进度追踪器")
    parser.add_argument("--list", action="store_true", help="显示所有样本进度")
    parser.add_argument("--next", metavar="BUSINESS", help="获取下一个待学样本")
    parser.add_argument("--done", metavar="ID", help="标记样本完成")
    parser.add_argument("--fail", metavar="ID", help="标记样本失败")
    args = parser.parse_args()

    if args.list:
        print(list_progress())
        return

    if args.next:
        sample = get_next(args.next)
        if sample:
            print(json.dumps(sample, ensure_ascii=False))
        else:
            print(json.dumps({"error": "no_pending", "business": args.next}))
            sys.exit(1)
        return

    if args.done:
        if mark_done("税金计提业务", args.done):
            print(json.dumps({"done": args.done, "status": "ok"}))
        else:
            print(json.dumps({"error": "not_found", "id": args.done}))
            sys.exit(1)
        return

    if args.fail:
        auto_skip, msg = mark_fail("税金计提业务", args.done)
        if auto_skip:
            print(json.dumps({"skipped": args.fail, "reason": "auto_skip_3_fails"}))
        else:
            print(json.dumps({"failed": args.fail, "count": fail_counts.get(f"税金计提业务:{args.fail}", 0)}))
        return

    parser.print_help()
    sys.exit(1)


if __name__ == "__main__":
    main()
