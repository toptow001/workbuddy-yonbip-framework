#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
validate_layers.py —— L 层格式校验（yonbip-reimburse@framework）
==============================================================
按 layers.v1.json 校验：公共库（common/ui.md）与差异库（forms/<doc>.md）
结构合规。不合就拦，保证提交的数据格式正确。

用法：
  python validate_layers.py --skill "本技能目录" [--doc_type 通用报销单]
不传 --doc_type 则校验全部已生成单据。
"""
import sys, os, json, argparse, re

TABLE_RE = re.compile(r"^\|.*\|$", re.M)


def _load_layers(skill_dir):
    p = os.path.join(skill_dir, "references", "layers.v1.json")
    if not os.path.isfile(p):
        raise SystemExit("[E] 找不到 layers.v1.json")
    return json.load(open(p, encoding="utf-8"))


def _check_table(path, layer_fields, label):
    if not os.path.isfile(path):
        return ["[缺失] %s 不存在: %s" % (label, path)]
    text = open(path, encoding="utf-8").read()
    rows = [l for l in text.splitlines() if TABLE_RE.match(l.strip())]
    if len(rows) < 2:
        return ["[%s] %s 未含数据表" % (label, path)]
    header = [h.strip() for h in rows[0].strip().strip("|").split("|")]
    missing = [f for f in layer_fields if f not in header]
    if missing:
        return ["[%s] %s 缺列: %s" % (label, path, ", ".join(missing))]
    return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill", required=True)
    ap.add_argument("--doc_type", default="")
    args = ap.parse_args()
    refs = os.path.join(args.skill, "references")
    layers = _load_layers(args.skill)
    errors = []

    # 公共库
    common_fields = layers["common"]["fields"]
    errors += _check_table(os.path.join(refs, "common", "ui.md"), common_fields, "公共库")

    # 差异库
    doc_fields = layers["doc"]["fields"]
    forms_dir = os.path.join(refs, "forms")
    docs = [args.doc_type] if args.doc_type else [
        f[:-3] for f in os.listdir(forms_dir) if f.endswith(".md") and f != ".gitkeep"
    ] if os.path.isdir(forms_dir) else []
    if not docs:
        print("[提示] 差异库为空（尚未 scaffold/learn 任何单据），仅校验公共库。")
    for d in docs:
        errors += _check_table(os.path.join(forms_dir, "%s.md" % d), doc_fields, "差异库:%s" % d)

    if errors:
        print("=== 校验失败 ===")
        for e in errors:
            print("  " + e)
        sys.exit(1)
    print("=== 校验通过：公共库 + %d 张差异库 格式均符合 layers.v1.json ✓" % len(docs))
    sys.exit(0)


if __name__ == "__main__":
    main()
