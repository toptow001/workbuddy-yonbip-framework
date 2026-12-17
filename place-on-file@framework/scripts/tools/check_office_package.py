#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""check_office_package.py — Office 包完整性门禁（xlsx / docx / pptx）

用途
    Excel 弹「发现 XXX 中的部分内容有问题，是否尝试恢复？」时，根因几乎都在
    包内引用不闭合。本工具在**落盘后**做一次结构与引用闭合校验，把这类问题
    挡在交付之前。只读，不修改文件。

为什么需要
    手工用 zipfile 改包（剥离外部链接、注入公式缓存值、替换 sheet XML）时，
    很容易只删「部件」而漏删「指向它的引用」。最典型的是：
        删掉 xl/externalLinks/* 与 <externalReferences>，
        但 workbook.xml 的 <definedNames> 里仍留着 [1]importDropDownContent!$B$2:$B$3
    → Excel 判定外部引用索引 1 不存在 → 弹修复。

五道检查（任一失败即 exit 1）
    C-1  XML 全部 well-formed（含 .rels）
    C-2  definedName 中的外部引用前缀 [n] 必须有对应的 externalLinks 部件
         且 workbook.xml 的 externalReferences 条目数 ≥ n
    C-3  所有 .rels 的非 External Target 必须指向包内实际存在的部件
    C-4  [Content_Types].xml 的每个 Override PartName 必须存在
    C-5  workbook.xml 中每个 <sheet r:id> 必须在 workbook.xml.rels 中有定义

用法
    python check_office_package.py check <文件1> [文件2 ...]
    python check_office_package.py check "dir/*.xlsx"      # 支持通配
    退出码：0 全部通过 / 1 存在问题 / 2 参数或读取错误

实测
    2026-11-26 十一月水电成本分配表：修复前 C-2 报 3 条悬空名称（enum_aa_boolean /
    enum_DeductTaxTypeEnum / enum_DirectionEnum），修复后五项全过，Excel 打开无提示。
"""
import os
import re
import sys
import zipfile
import glob
from xml.etree import ElementTree as ET

EXIT_OK, EXIT_BAD, EXIT_ERR = 0, 1, 2


def _parts(z):
    return set(z.namelist())


def audit(path):
    """返回 (problems:list[str], notes:list[str])"""
    problems, notes = [], []
    try:
        z = zipfile.ZipFile(path)
    except Exception as e:
        return [f"无法作为 zip 打开：{e}"], notes

    names = _parts(z)

    # C-1 XML well-formed
    for n in names:
        if n.endswith((".xml", ".rels")):
            try:
                ET.fromstring(z.read(n))
            except Exception as e:
                problems.append(f"C-1 {n} 不是合法 XML：{e}")

    if "xl/workbook.xml" not in names:
        notes.append("非 Excel 包，仅做 C-1/C-3/C-4 检查")
        wbx = ""
    else:
        wbx = z.read("xl/workbook.xml").decode("utf-8", "ignore")

    # C-2 外部引用闭合
    if wbx:
        ext_parts = [n for n in names if re.match(r"xl/externalLinks/externalLink\d+\.xml$", n)]
        ref_block = re.search(r"<externalReferences>(.*?)</externalReferences>", wbx, re.S)
        n_ref = len(re.findall(r"<externalReference\b", ref_block.group(1))) if ref_block else 0
        dangling = []
        for m in re.findall(r"<definedName\b[^>]*>(.*?)</definedName>", wbx, re.S):
            hit = re.match(r"\s*\[(\d+)\]", m)
            if hit and int(hit.group(1)) > n_ref:
                dangling.append(m.strip()[:80])
        if dangling:
            problems.append(
                f"C-2 definedName 引用了不存在的外部链接（部件 {len(ext_parts)} 个 / externalReferences {n_ref} 条）："
                + "；".join(dangling)
            )
        for i in range(1, n_ref + 1):
            if not any(p.endswith(f"externalLink{i}.xml") for p in ext_parts):
                problems.append(f"C-2 externalReferences 第 {i} 条无对应部件 externalLink{i}.xml")

    # C-3 rels 目标存在
    for rels in [n for n in names if n.endswith(".rels")]:
        base = os.path.dirname(os.path.dirname(rels))
        try:
            root = ET.fromstring(z.read(rels))
        except Exception:
            continue
        for r in root:
            t, mode = r.get("Target") or "", r.get("TargetMode")
            if mode == "External" or not t:
                continue
            tp = t.lstrip("/") if t.startswith("/") else os.path.normpath(os.path.join(base, t)).replace("\\", "/")
            if tp not in names:
                problems.append(f"C-3 {rels} 指向缺失部件：{t}")

    # C-4 Content_Types 覆盖存在
    ct_name = "[Content_Types].xml"
    if ct_name in names:
        ct = z.read(ct_name).decode("utf-8", "ignore")
        for pn in re.findall(r'PartName="/([^"]+)"', ct):
            if pn not in names:
                problems.append(f"C-4 [Content_Types].xml 声明了缺失部件：{pn}")

    # C-5 sheet r:id 有定义
    if wbx and "xl/_rels/workbook.xml.rels" in names:
        ids = {r.get("Id") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
        for rid in re.findall(r'<sheet\b[^>]*r:id="([^"]+)"', wbx):
            if rid not in ids:
                problems.append(f"C-5 sheet 的 r:id={rid} 在 workbook.xml.rels 中无定义")
    return problems, notes


def check_one(path):
    problems, notes = audit(path)
    tag = "PASS" if not problems else "FAIL"
    print(f"[{tag}] {os.path.basename(path)}")
    for n in notes:
        print(f"        · {n}")
    for p in problems:
        print(f"        ✗ {p}")
    return not problems


def main(argv):
    if len(argv) < 3 or argv[1] != "check":
        print(__doc__)
        return EXIT_ERR
    targets = []
    for a in argv[2:]:
        g = glob.glob(a)
        targets.extend(g if g else [a])
    if not targets:
        print("没有匹配的文件")
        return EXIT_ERR
    ok = True
    for t in targets:
        if not os.path.exists(t):
            print(f"[ERR ] 文件不存在：{t}")
            ok = False
            continue
        ok = check_one(t) and ok
    print(f"\n合计 {len(targets)} 个文件，{'全部通过' if ok else '存在问题'}")
    return EXIT_OK if ok else EXIT_BAD


if __name__ == "__main__":
    sys.exit(main(sys.argv))
