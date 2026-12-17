# -*- coding: utf-8 -*-
"""classify_cleanup.py — 分类解压目录内文件，移出库单到 0出库，清理非附件到暂存。
调用：python classify_cleanup.py <解压目录> --month 八月 --settle <结算名称>
动作：
  1) 分类：结算单/入库单/出库单/二维码/本地发票PDF/支付申请表/其他
  2) 出库单(含科研出库单) -> 2报销单/供应商/{month}/报销/供应商/0出库/{settle}/
  3) 清理：主附件夹仅保留 结算单PDF + 入库单PDF，其余(二维码/支付申请表/重复发票PDF/原zip等) -> <归档根>/暂存/
输出 JSON 汇总。依赖：lib/common.py。
"""
import sys
import os
import json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib.common import classify_package_files, move_outbound_to_0, cleanup_package


def main():
    if len(sys.argv) < 2:
        print("[E] 用法: python classify_cleanup.py <解压目录> --month 八月 --settle <结算名称>")
        return 2
    dir_path = sys.argv[1]
    month = sys.argv[sys.argv.index("--month") + 1] if "--month" in sys.argv else "八月"
    settle = (sys.argv[sys.argv.index("--settle") + 1]
              if "--settle" in sys.argv else os.path.basename(dir_path.rstrip("/\\")))

    cl = classify_package_files(dir_path)
    out0, moved_out = move_outbound_to_0(dir_path, settle, month)
    keep = lambda f: (("结算" in f or "支付申请" in f or "入库" in f)
                      and f.lower().endswith(".pdf"))
    moved_other = cleanup_package(dir_path, keep)

    print(json.dumps({
        "classify": cl,
        "outbound_dir": out0,
        "moved_outbound": moved_out,
        "moved_to_staging": moved_other,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
