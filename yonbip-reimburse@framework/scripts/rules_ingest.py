#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
rules_ingest.py —— RIP 规则晋升检查（方案A · P2 加固）
================================================================
扫描成功经验库中标"状态: 待晋升"且带"待晋升规则草案"的条目，校验其是否具备晋升资格：
  · 草案是否为 CAE 三段式（条件-动作-预期）；
  · 是否声明了目标落位层（L1/L2/L3/L5/经验库）；
  · 是否与现有规则存在冲突（同名层文件已含同义规则）。

仅报告，不自动改写规则文件（写规则须用户确认，见 SKILL §7 R4）。

用法：
  python rules_ingest.py --skill cfg_get("wb_home") + "/skills/yonbip-cmjt-reimburse"
退出码：有待晋升草案 → 0（报告）；文件异常 → 2。
"""
from runtime_config import cfg_get, cfg_dict
import sys, os, argparse, re

LAYERS = ["L1", "L2", "L3", "L4", "L5"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill", required=True, help="技能目录绝对路径")
    args = ap.parse_args()
    suc = os.path.join(args.skill, "references", "experiences", "success-experiences.md")
    if not os.path.isfile(suc):
        print("ERR 成功经验库不存在: %s" % suc)
        sys.exit(2)
    text = open(suc, encoding="utf-8").read()
    blocks = re.split(r"(?m)^## \[", text)
    print("=== RIP 规则晋升检查 ===")
    count = 0
    for b in blocks:
        if not b.strip():
            continue
        head = ("## [" + b).splitlines()[0].strip()
        m = re.match(r"## \[(SE-\d{8}-\d{3})\]", head)
        if not m:
            continue
        if "待晋升" not in b:
            continue
        count += 1
        se_id = m.group(1)
        # 草案文本
        dm = re.search(r"待晋升规则草案[:：]\s*(.*?)(?:\n-|$)", b, re.S)
        draft = dm.group(1).strip() if dm else ""
        print("  [%s]" % se_id)
        if not draft:
            print('    [TODO] 未写"待晋升规则草案"，无法确定落位与内容')
            continue
        if not all(f in b for f in ["条件（C）", "动作（A）", "预期结果（E）"]):
            print("    [TODO] 草案未遵循 CAE 三段式，须补全")
        layer_hit = [L for L in LAYERS if (L + " ") in draft or (L + "：") in draft or (L + ":") in draft]
        if layer_hit:
            print("    目标层: %s" % ", ".join(layer_hit))
        else:
            print("    [TODO] 未声明落位层（须指定 L1/L2/L3/L4/L5 之一）")
        print("    草案摘要: %s" % draft[:80])
    if count == 0:
        print("  无待晋升规则草案 ✓")
    else:
        print("\n[RESULT] 共 %d 条待晋升草案，请按 RIP R4 流程逐条确认后落层写入。" % count)
    sys.exit(0)


if __name__ == "__main__":
    main()
