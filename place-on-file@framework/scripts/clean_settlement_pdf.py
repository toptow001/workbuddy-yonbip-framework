# -*- coding: utf-8 -*-
"""clean_settlement_pdf.py — 删除结算单 PDF 中的『计量结算支付审核表』页。
调用：
  python clean_settlement_pdf.py <结算单pdf>                  # 文本自动检测并删除
  python clean_settlement_pdf.py <结算单pdf> --pages 3,4      # 显式指定 1-based 页号
  python clean_settlement_pdf.py <结算单pdf> --dry            # 仅检测不匹配删除
  python clean_settlement_pdf.py <结算单pdf> --pages 3,4 --dry
原则：先识别、后删除。无文本层或需精确判断时，用 --pages 由调用方（多模态确认）传入。
依赖：lib/common.py（pymupdf）。
"""
import sys
import os
import json
import subprocess

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib.common import clean_settlement_pdf, detect_audit_pages_text


def strip_payment_app_rename(pdf):
    """结算单清理配套：删除文件名里的『及支付申请』后缀（...及支付申请.pdf -> ....pdf）。
    走 archive_op.py 门禁封装执行改名（被调方强制门禁，禁止裸 mv）。
    返回 (old, new) 或 None（无变化 / 门禁拒绝 / 目标已存在）。
    """
    if not pdf.lower().endswith(".pdf") or "及支付申请" not in pdf:
        return None
    new = pdf.replace("及支付申请", "")
    if new == pdf or os.path.exists(new):
        return None
    op = os.path.join(os.path.dirname(os.path.abspath(__file__)), "archive_op.py")
    r = subprocess.run(
        [sys.executable, op, "--op", "rename", "--src", pdf, "--dst", new],
        capture_output=True, text=True,
    )
    if r.returncode == 0:
        return (pdf, new)
    print("[rename-skip] gate或错误: " + (r.stdout or r.stderr).strip()[:160], file=sys.stderr)
    return None


def main():
    if len(sys.argv) < 2:
        print("[E] 用法: python clean_settlement_pdf.py <结算单pdf> [--pages 3,4] [--dry]")
        return 2
    pdf = sys.argv[1]
    pages = None
    if "--pages" in sys.argv:
        idx = sys.argv.index("--pages")
        pages = [int(x) for x in sys.argv[idx + 1].split(",") if x.strip()]
    dry = "--dry" in sys.argv

    if pages is None and not dry:
        rem0 = detect_audit_pages_text(pdf)
        pages = [i + 1 for i in rem0]
        print("[detect] 文本层自动识别审核表页:", pages or "无", file=sys.stderr)

    removed = clean_settlement_pdf(pdf, pages, dry_run=dry)
    renamed = None
    if not dry:
        renamed = strip_payment_app_rename(pdf)
    print(json.dumps({
        "pdf": pdf,
        "pages_removed": removed,
        "renamed": renamed,
        "dry": dry,
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
