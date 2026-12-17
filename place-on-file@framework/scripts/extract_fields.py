#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
extract_fields.py —— 通用文件字段抽取（R1 实现）
=================================================================
用途：从发票 / 单据 PDF / XML 等文件中抽取**所需字段**并输出精简摘要，
      替代「在对话内 Read 整个大文件」的省 token 做法（见 place-on-file SKILL.md §3.9 规则 R1）。

能力：
  --mode xml    读取 XML，打印含金额/税/价/合计/单价/数量 等关键 tag 的 字段=值（精简）。
  --mode pdf    读取 PDF，打印 页数 + 每页前 N 个词（带坐标样本），用于确认版式/列位置。
  --mode len    仅打印 文件大小 + 文本长度（最快的健康检查）。

用法：
  python extract_fields.py <文件> --mode xml
  python extract_fields.py <文件> --mode pdf --sample 8
  python extract_fields.py <文件> --mode len

输出只给精简摘要，不把整页文字灌进对话上下文。
"""
import sys, os, re, argparse

KEY_TAGS = ("金额", "税", "价", "合计", "单价", "数量", "不含税", "税额", "价税")

def mode_xml(path):
    import xml.etree.ElementTree as ET
    r = ET.parse(path).getroot()
    out = []
    def walk(e, depth=0):
        tag = e.tag.split('}')[-1]
        txt = (e.text or "").strip()
        if any(k in tag for k in KEY_TAGS) and txt:
            out.append(f"{tag} = {txt}")
        for c in e:
            walk(c, depth+1)
    walk(r)
    if not out:
        out.append("(未匹配到金额类 tag，可改用 --mode len 看文本)")
    return out

def mode_pdf(path, sample=8):
    import fitz
    doc = fitz.open(path)
    lines = [f"PAGES={doc.page_count}"]
    for i, p in enumerate(doc):
        words = p.get_text("words")
        lines.append(f"-- page {i+1}: textlen={len(p.get_text())} words={len(words)}")
        for w in words[:sample]:
            lines.append(f"    {w[0]:.0f},{w[1]:.0f}  {w[4]}")
    return lines

def mode_len(path):
    sz = os.path.getsize(path)
    try:
        import fitz
        doc = fitz.open(path)
        tl = sum(len(p.get_text()) for p in doc)
        return [f"SIZE={sz}B  PAGES={doc.page_count}  TEXTLEN={tl}"]
    except Exception:
        with open(path, 'rb') as f:
            data = f.read()
        return [f"SIZE={sz}B  (非 PDF，HEAD={data[:40]!r})"]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--mode", choices=["xml","pdf","len"], default="len")
    ap.add_argument("--sample", type=int, default=8)
    args = ap.parse_args()
    if not os.path.isfile(args.file):
        print(f"ERR 文件不存在: {args.file}")
        sys.exit(2)
    fn = {"xml": mode_xml, "pdf": mode_pdf, "len": mode_len}[args.mode]
    kw = {"sample": args.sample} if args.mode == "pdf" else {}
    for line in fn(args.file, **kw):
        print(line)

if __name__ == "__main__":
    main()
