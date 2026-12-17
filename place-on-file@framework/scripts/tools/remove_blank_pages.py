# -*- coding: utf-8 -*-
"""
remove_blank_pages.py — 出入库单空白页清理（P5.7 · 2026-10-12 用户定规）
====================================================================
删除入库单/出库单 PDF 中的空白页。**安全判定三重**（任一不满足即不删）：
  1. 无文字层（get_text 去空白后长度为 0）
  2. 无嵌入图片（page.get_images 为空）
  3. 渲染墨迹率 < 0.5%（非白像素占比，防"无文字的淡印/签章/水印页"误删）

「疑似空白页」（无文字但有图片或有墨迹）→ **只报告不删**，交人工确认
（用户 2026-10-12：删除前要保障该页无任何有效内容，疑似页先报告再处理）。

用法：
  python remove_blank_pages.py <PDF或目录> [--apply]
    --apply  实际删除（自动逐个备份 <pdf>.bak-blank-<时间戳>）；不加只报告
  目录模式递归扫 *.pdf（调用方可用 --kind inbound|outbound 限定，
  缺省对所有 *入库单*.pdf / *出库单*.pdf 生效）。

幂等：删过再跑无空白页；备份文件(.bak-blank-)不重复处理。
模块函数（供 archive_supplier_packages 调用）：clean_blank_pages(pdf, apply=True) → dict
"""
import os, sys, shutil, datetime
import fitz

INK_THRESHOLD = 0.005  # 非白像素占比阈值


def page_stats(pg):
    """返回 (textlen, n_img, ink_ratio)"""
    txt = pg.get_text().strip()
    n_img = len(pg.get_images(full=True))
    pix = pg.get_pixmap(dpi=36)
    s = pix.samples
    n = max(len(s) // pix.n, 1)
    nonwhite = 0
    for i in range(0, n * pix.n, pix.n):
        if s[i] < 245 or s[i + 1] < 245 or s[i + 2] < 245:
            nonwhite += 1
    return len(txt), n_img, nonwhite / n


def scan_pdf(pdf):
    """扫描单 PDF，返回 (blank_pages, suspected_pages)，页号 1-based"""
    doc = fitz.open(pdf)
    blank, suspected = [], []
    try:
        for i, pg in enumerate(doc):
            tl, nimg, ink = page_stats(pg)
            if tl > 0:
                continue
            if nimg == 0 and ink < INK_THRESHOLD:
                blank.append(i + 1)
            else:
                suspected.append((i + 1, nimg, round(ink, 4)))
    finally:
        doc.close()
    return blank, suspected


def clean_blank_pages(pdf, apply=True):
    """清理单 PDF 空白页。返回 {'blank':[...], 'removed':[...], 'suspected':[...], 'backup':str|None}"""
    blank, suspected = scan_pdf(pdf)
    out = {"blank": blank, "removed": [], "suspected": suspected, "backup": None}
    if blank and apply:
        ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        bak = pdf + ".bak-blank-" + ts
        shutil.copy2(pdf, bak)
        out["backup"] = bak
        doc = fitz.open(pdf)
        for p in sorted(blank, reverse=True):
            doc.delete_page(p - 1)
        tmp = pdf + ".tmp"
        doc.save(tmp, deflate=True, garbage=4)
        doc.close()
        shutil.move(tmp, pdf)
        out["removed"] = blank
    return out


def iter_targets(path):
    if os.path.isfile(path):
        yield path
        return
    for dp, _, fs in os.walk(path):
        for f in sorted(fs):
            fl = f.lower()
            if fl.endswith(".pdf") and (".bak-blank-" not in fl) and (
                    "入库单" in f or "出库单" in f):
                yield os.path.join(dp, f)


def process(path, apply=False):
    n_blank = n_removed = n_susp = 0
    for pdf in iter_targets(path):
        r = clean_blank_pages(pdf, apply=apply)
        if r["blank"]:
            tag = "已删" if apply else "待删"
            print("  [%s] %s 空白页%s%s" % (
                tag, os.path.basename(pdf), r["blank"],
                ("（备份 %s）" % os.path.basename(r["backup"])) if r["backup"] else ""))
            n_blank += len(r["blank"]); n_removed += len(r["removed"])
        for no, nimg, ink in r["suspected"]:
            print("  [疑似-未动] %s 第%d页 无文字但 图=%d 墨迹率=%.4f → 请人工确认后再处理" % (
                os.path.basename(pdf), no, nimg, ink))
            n_susp += 1
    print("\n空白页 %d 处（%s）、疑似 %d 处（未动，待人工确认）" % (
        n_blank, "已删除" if apply else "预览，加 --apply 执行", n_susp))
    return n_blank, n_susp


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(1)
    process(sys.argv[1], apply="--apply" in sys.argv)
