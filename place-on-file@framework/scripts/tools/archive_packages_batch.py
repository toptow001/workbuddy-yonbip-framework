# -*- coding: utf-8 -*-
"""批量归档供应商结算压缩包（可按关键词排除部分包）。

立规原因：2026-09-10 九月批次 17 个包里有 2 家（兴顺搅拌机、<供应商前缀>供应链采购钢材）
包内只有二维码图、无发票 PDF，用户选择「先归档其余 15 家、两家挂起」。
archive_supplier_packages.py 只有 --dir（整目录全量）和 --zips（逐个列路径）两种
入口，没有「排除」能力，故封装本工具。

用法：
  python scripts/tools/archive_packages_batch.py --src <含zip的目录> --month 九月 \
      [--exclude 关键词1,关键词2] [--payer <报销人姓名>] [--dry-run]

依赖：与 archive_supplier_packages.py 相同（须用装有 pymupdf 的解释器，
如 <WORKBUDDY_HOME>/binaries/python/envs/default/Scripts/python.exe）。
"""
from runtime_config import cfg_get, cfg_dict
import argparse
import os
import subprocess
import sys

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN = os.path.join(SCRIPTS, "archive_supplier_packages.py")


def main():
    ap = argparse.ArgumentParser(description="批量归档供应商结算包（可排除）")
    ap.add_argument("--src", required=True, help="含 zip 的目录")
    ap.add_argument("--month", required=True, help="归档月份（单一来源，如 九月）")
    ap.add_argument("--exclude", default="", help="排除关键词，逗号分隔（匹配文件名）")
    ap.add_argument("--payer", default=cfg_get("user_name", "报销人"), help="报销人员")
    ap.add_argument("--dry-run", action="store_true", help="仅生成计划")
    ap.add_argument("--py", default=sys.executable, help="运行主脚本的解释器（须含 pymupdf）")
    a = ap.parse_args()

    keys = [k for k in a.exclude.split(",") if k]
    zips, skipped = [], []
    for f in sorted(os.listdir(a.src)):
        if not f.lower().endswith(".zip"):
            continue
        (skipped if any(k in f for k in keys) else zips).append(os.path.join(a.src, f))

    print("待归档包数: %d" % len(zips))
    for z in zips:
        print("  -", os.path.basename(z))
    if skipped:
        print("已排除包数: %d" % len(skipped))
        for z in skipped:
            print("  x", os.path.basename(z))
    if not zips:
        print("无待归档包，退出")
        return 0

    cmd = [a.py, MAIN, "--month", a.month, "--payer", a.payer, "--zips"] + zips
    if a.dry_run:
        cmd.append("--dry-run")
    r = subprocess.run(cmd, cwd=SCRIPTS, capture_output=True, text=True)
    sys.stdout.write(r.stdout)
    if r.stderr.strip():
        sys.stderr.write(r.stderr)
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())
