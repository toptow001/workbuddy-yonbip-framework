#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
validate_exp.py —— 经验条目格式校验（wb-skill-engine 通用）
=========================================================
写入经验库（FE/SE）前/后，校验：
  · 【硬违规·阻断】记录像素点 / 截图定位坐标 / click_at_xy(实测值) 等红线写法
    （经验库严禁记录坐标/截图定位信息，只记元素身份：按钮文字、控件类型）；
  · 【软提示·不阻断】缺少 exp-schema.json 里声明的必填结构化字段。

必填字段从调用方 references/exp-schema.json 读取（机器可校验的真相源）；
找不到则回退到内置默认 7 字段。格式锁死、无开放扩展位（按方案 Q19）。

用法：
  python validate_exp.py --skill "调用方技能目录" --file references/experiences/failure-experiences.md
退出码：发现红线硬违规 → 1；仅软提示/全合规 → 0。
"""
import sys, os, argparse, re, json

# 红线：仅匹配“真把坐标当方法写进库”的字面量，不误伤“禁止截图坐标”类说明文字
FORBIDDEN_PATTERNS = [
    (r"click_at_xy\s*\(\s*\d+", "click_at_xy(实测坐标)"),
    (r"坐标\s*[=:]\s*\(?\s*\d+\s*,\s*\d+", "坐标=(数字,数字)"),
    (r"#坐标\b", "标签含 #坐标（像素点定位标签）"),
    (r"#截图\b", "标签含 #截图（截图定位标签）"),
]


def _required_fields(skill_dir):
    """从 exp-schema.json 读必填字段；缺省回退内置 7 字段。"""
    p = os.path.join(skill_dir, "references", "exp-schema.json")
    if os.path.isfile(p):
        try:
            data = json.load(open(p, encoding="utf-8"))
            fields = data.get("required_fields") or data.get("required")
            if isinstance(fields, list) and fields:
                return fields
        except Exception:
            pass
    return ["动作", "动机", "原因", "环境", "结果", "标签", "状态"]


def check_block(head, body, required):
    hard, soft = [], []
    for pat, label in FORBIDDEN_PATTERNS:
        if re.search(pat, body):
            hard.append("红线违规: " + label)
    missing = [f for f in required if ("**%s**" % f) not in body and ("%s：" % f) not in body]
    if missing:
        soft.append("缺结构化字段: " + ", ".join(missing))
    return hard, soft


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill", default="", help="调用方技能目录（用于读 exp-schema.json）")
    ap.add_argument("--file", required=True, help="要校验的经验库 md 路径")
    args = ap.parse_args()
    if not os.path.isfile(args.file):
        print("ERR 文件不存在: %s" % args.file)
        sys.exit(2)
    required = _required_fields(args.skill) if args.skill else ["动作", "动机", "原因", "环境", "结果", "标签", "状态"]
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
        hard, soft = check_block(head, b, required)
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
    print("\n[RESULT] %d/%d 条存在红线违规，须修正后再写入经验库。" % (hard_total, total))
    sys.exit(1)


if __name__ == "__main__":
    main()
