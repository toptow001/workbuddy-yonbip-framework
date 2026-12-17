# -*- coding: utf-8 -*-
"""extract_invoice_meta.py — 从本地发票 PDF 提取元数据（销售方/价税合计/发票号/开票日期）。
调用：python extract_invoice_meta.py <发票pdf>
依赖：lib/common.py（pymupdf）。输出 JSON。
"""
import sys
import os
import json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib.common import extract_invoice_meta


def main():
    if len(sys.argv) < 2:
        print("[E] 用法: python extract_invoice_meta.py <发票pdf>")
        return 2
    meta = extract_invoice_meta(sys.argv[1])
    print(json.dumps(meta, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
