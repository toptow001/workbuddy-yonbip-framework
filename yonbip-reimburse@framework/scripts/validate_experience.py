#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
validate_experience.py —— 经验条目 schema 校验（yonbip-cmjt-reimburse · 方案A P2 加固）
====================================================================================
写入经验库（FE/SE）前/后，按本技能 experience-schema.md 校验：
  · 【硬违规·阻断】记录像素点 / 截图定位坐标 / click_at_xy(实测值) 等红线写法
    （SKILL §7 / experience-schema §三：经验库严禁记录坐标/截图定位信息）；
  · 【软提示·不阻断】缺少 动作/动机/原因/环境/结果/标签/状态 等结构化字段
    （历史条目可能早于现行严格 schema，仅作提示，不视为阻断）。

用法：
  python validate_experience.py --file references/experiences/failure-experiences.md
  python validate_experience.py --file references/experiences/success-experiences.md
退出码：发现红线硬违规 → 1；仅软提示/全合规 → 0。
"""
import sys, os, argparse, re

# 红线：仅匹配"真把坐标当方法写进库"的字面量，不误伤"禁止截图坐标"类说明文字
FORBIDDEN_PATTERNS = [
    (r"click_at_xy\s*\(\s*\d+", "click_at_xy(实测坐标)"),
    (r"坐标\s*[=:]\s*\(?\s*\d+\s*,\s*\d+", "坐标=(数字,数字)"),
    (r"#坐标\b", "标签含 #坐标（像素点定位标签）"),
    (r"#截图\b", "标签含 #截图（截图定位标签）"),
]
# 现行 schema 必填字段（软检查，缺失仅提示）
REQUIRED_FIELDS = ["动作", "动机", "原因", "环境", "结果", "标签", "状态"]


def check_block(head, body):
    """返回 (hard_violations, soft_warnings)。"""
    hard, soft = [], []
    for pat, label in FORBIDDEN_PATTERNS:
        if re.search(pat, body):
            hard.append("红线违规: " + label)
    # 软检查：结构化字段是否齐备（历史条目可能缺）
    missing = [f for f in REQUIRED_FIELDS if ("**%s**" % f) not in body and ("%s：" % f) not in body]
    if missing:
        soft.append("缺结构化字段: " + ", ".join(missing))
    return hard, soft


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True, help="要校验的经验库 md 路径")
    args = ap.parse_args()
    if not os.path.isfile(args.file):
        print("ERR 文件不存在: %s" % args.file)
        sys.exit(2)
    text = open(args.file, encoding="utf-8").read()
    blocks = re.split(r"(?m)^## \[", text)
    total, hard_total = 0, 0
    print("=== 经验 schema 校验：%s ===" % args.file)
    for b in blocks:
        if not b.strip():
            continue
        head = ("## [" + b).splitlines()[0].strip()
        if not re.search(r"## \[(?:FE|SE)-\d{8}-\d{3}\]", head):
            continue
        total += 1
        hard, soft = check_block(head, b)
        if hard:
            hard_total += 1
            print("  [红线] %s" % head)
            for x in hard:
                print("    - %s" % x)
        if soft:
            print("  [提示] %s → %s" % (head, soft[0]))
    if hard_total == 0:
        print("  红线校验通过：%d 条均无坐标/截图定位违规 ✓（[提示] 为历史条目字段差异，不阻断）" % total)
        sys.exit(0)
    else:
        print("\n[RESULT] %d/%d 条存在红线违规，须修正后再写入经验库。" % (hard_total, total))
        sys.exit(1)


if __name__ == "__main__":
    main()
