# -*- coding: utf-8 -*-
"""
split_allocation_scan.py — 《材料耗用分配表》签字扫描件按结算包拆分归档（P5.9 附加）

用法：
  detect  --pdf <汇总扫描件> --month 十一月            # 形态门 G-A：无文字层 + 页数≥2
  plan    --pdf <汇总扫描件> --month 十一月            # 只读：OCR → 金额匹配 → 打印拆分计划（不写盘）
  apply   --pdf <汇总扫描件> --month 十一月 [--yes]     # 六道门禁全过后写盘
  verify  --pdf <汇总扫描件> --month 十一月            # 回读校验已生成文件（页数 + 像素 MD5）

匹配逻辑：
  扫描页合计金额（OCR） ⇄ 工作簿 sheet 合计（J12+K6+K9）唯一匹配（容差 0.005）
  sheet 名去「（安全）/（科技）」后缀 → 前缀匹配 0出库 下的结算包目录
  同一包出现一般页 + 安全页 → 一般 `{包}材料耗用分配表.pdf`、安全 `{包}材料耗用分配表（安全）.pdf`
  无对应出库目录的 sheet（<项目B>备用金类）→ 记 SKIP，不阻断
"""
import argparse
import datetime
import hashlib
import io
import json
import os
import re
import stat
import sys

import fitz

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
try:
    from flow_engine import gate_check
except Exception:                                            # 门禁模块缺失 → fail-closed
    gate_check = None

EXIT_OK, EXIT_GATE, EXIT_READBACK, EXIT_DATA, EXIT_SHAPE = 0, 2, 3, 4, 5
SUFFIX_TAIL = re.compile(r"（(安全|科技)）$")


# ---------------------------------------------------------------- 基础工具
def die(code, msg):
    print(f"[EXIT {code}] {msg}", file=sys.stderr)
    sys.exit(code)


def ocr_pages(pdf, dpi=220, cache=None):
    """逐页 OCR（旋转 90° 还原横向表），返回 {页码: [文本...]}"""
    if cache and os.path.exists(cache):
        try:
            raw = json.load(open(cache, encoding="utf-8"))
            if raw.get("_sig") == _sig(pdf):
                return {int(k): v for k, v in raw["pages"].items()}
        except Exception:
            pass
    from rapidocr import RapidOCR
    eng = RapidOCR()
    doc = fitz.open(pdf)
    out = {}
    for i, pg in enumerate(doc):
        pg.set_rotation((pg.rotation + 90) % 360)
        pix = pg.get_pixmap(dpi=dpi)
        try:
            import contextlib
            with contextlib.redirect_stdout(io.StringIO()):
                r = eng(pix.tobytes("png"))
            out[i + 1] = list(r.txts) if getattr(r, "txts", None) else []
        except Exception as e:                               # 单页 OCR 失败不阻断，交由匹配门拦
            print(f"[OCR-WARN] p{i+1}: {e}")
            out[i + 1] = []
    doc.close()
    if cache:
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        json.dump({"_sig": _sig(pdf), "pages": {str(k): v for k, v in out.items()}},
                  open(cache, "w", encoding="utf-8"), ensure_ascii=False)
    return out


def _sig(pdf):
    st = os.stat(pdf)
    return f"{st.st_size}-{int(st.st_mtime)}"


def money_cands(texts):
    """从 OCR 文本里抽金额（≥1 元，两位小数）"""
    vals = []
    for t in texts:
        for m in re.findall(r"\d[\d,]*\.\d{2}", t):
            try:
                v = round(float(m.replace(",", "")), 2)
            except ValueError:
                continue
            if v >= 1:
                vals.append(v)
    return vals


def sheet_totals(xlsx):
    import openpyxl
    wb = openpyxl.load_workbook(xlsx, data_only=True)
    res = []
    for ws in wb.worksheets:
        s, parts = 0.0, {}
        for c in ("J12", "K6", "K9"):
            v = ws[c].value
            if isinstance(v, (int, float)):
                s += float(v)
                parts[c] = float(v)
        res.append({"sheet": ws.title, "amt": round(s, 2), "parts": parts, "loc": ws["B2"].value})
    return res


def pkg_dirs(root):
    return sorted([d for d in os.listdir(root)
                   if os.path.isdir(os.path.join(root, d)) and not d.startswith(("_", "~"))])


def pkg_of(sheet, dirs):
    base = SUFFIX_TAIL.sub("", sheet)
    for d in sorted(dirs, key=len, reverse=True):
        if d.startswith(base):
            return d
    return None


def kind_of(sheet):
    m = SUFFIX_TAIL.search(sheet)
    return m.group(1) if m else ""


def px_md5(pdf, page, dpi=90):
    d = fitz.open(pdf)
    pix = d[page].get_pixmap(dpi=dpi)
    h = hashlib.md5(pix.samples).hexdigest()
    d.close()
    return h


def clear_readonly(path):
    try:
        st = os.stat(path)
        if not (st.st_mode & stat.S_IWRITE):
            os.chmod(path, st.st_mode | stat.S_IWRITE)
            return True
    except FileNotFoundError:
        pass
    return False


# ---------------------------------------------------------------- 门禁
def gate_exp(keywords):
    if gate_check is None:
        die(EXIT_GATE, "G-0 经验门：flow_engine 不可用，拒绝执行（fail-closed）")
    r = gate_check({"keywords": keywords})
    if not r.get("ok"):
        die(EXIT_GATE, f"G-0 经验门 BLOCK：{r.get('prohibited') or r.get('reason') or r}")
    print(f"GATE-G0-经验 [PASS] keywords={keywords}")


def gate_shape(pdf):
    d = fitz.open(pdf)
    n = d.page_count
    tl = sum(1 for p in d if p.get_text().strip())
    d.close()
    if n < 2:
        die(EXIT_SHAPE, f"G-A 形态门：页数 {n} < 2，可能不是汇总扫描件")
    if tl > 0:
        die(EXIT_SHAPE, f"G-A 形态门：有 {tl} 页含文字层，不是纯扫描件（勿用本工具）")
    print(f"GATE-GA-形态 [PASS] pages={n} 文字层=0")


def build_plan(pdf, root, xlsx, dpi):
    dirs = pkg_dirs(root)
    sheets = sheet_totals(xlsx)
    ocr = ocr_pages(pdf, dpi=dpi, cache=os.path.join(root, "_build", "alloc_scan_ocr_cache.json"))

    rows, unmatched = [], []
    for pno in sorted(ocr):
        cands = money_cands(ocr[pno])
        hit = [s for s in sheets if any(abs(s["amt"] - v) < 0.005 for v in cands)]
        if len(hit) != 1:
            unmatched.append({"page": pno, "why": f"匹配 {len(hit)} 张", "cands": sorted(set(cands))})
            continue
        s = hit[0]
        rows.append({"page": pno, "sheet": s["sheet"], "amt": s["amt"],
                     "pkg": pkg_of(s["sheet"], dirs), "kind": kind_of(s["sheet"])})

    # G-B 金额唯一匹配门
    if unmatched:
        for u in unmatched:
            print(f"[G-B] p{u['page']:02d} {u['why']} cands={u['cands'][:8]}", file=sys.stderr)
        die(EXIT_DATA, f"G-B 匹配门：{len(unmatched)} 页无法唯一匹配 sheet，整批不写盘")

    used = [r["sheet"] for r in rows]
    if len(used) != len(set(used)):
        die(EXIT_DATA, "G-B 匹配门：有 sheet 被多页争抢（金额重复），需人工指定")

    # G-C 覆盖门：页 1..N 全用、归属目录存在
    if [r["page"] for r in rows] != list(range(1, max(ocr) + 1)):
        die(EXIT_DATA, "G-C 覆盖门：扫描页不连续/有页未分配")
    for r in rows:
        if not r["pkg"]:
            die(EXIT_DATA, f"G-C 覆盖门：sheet「{r['sheet']}」找不到对应结算包目录")
        if not os.path.isdir(os.path.join(root, r["pkg"])):
            die(EXIT_DATA, f"G-C 覆盖门：目录不存在 {r['pkg']}")

    # 分组 → 目标文件
    groups = {}
    for r in rows:
        groups.setdefault((r["pkg"], r["kind"]), []).append(r)

    out = []
    for (pkg, kind), items in groups.items():
        name = f"{pkg}材料耗用分配表{('（'+kind+'）') if kind else ''}.pdf"
        out.append({"pkg": pkg, "kind": kind, "file": name,
                    "path": os.path.join(root, pkg, name),
                    "pages": [i["page"] for i in items],
                    "sheets": [i["sheet"] for i in items],
                    "amt": round(sum(i["amt"] for i in items), 2)})
    out.sort(key=lambda x: (dirs.index(x["pkg"]), x["kind"] != ""))

    skipped = [s for s in sheets if s["sheet"] not in used]
    return out, rows, skipped, dirs


def print_plan(plan, rows, skipped, dirs):
    print(f"== 拆分计划（{len(rows)} 页 → {len(plan)} 个文件，覆盖 {len({p['pkg'] for p in plan})}/{len(dirs)} 个结算包）")
    for i, p in enumerate(plan, 1):
        print(f"{i:02d} | p{','.join(str(x) for x in p['pages']):<7} | {p['amt']:>14,.2f} | {p['file']}")
    if skipped:
        print("\n== 无出库目录、不归档的 sheet（备用金类，正常跳过）")
        for s in skipped:
            print(f"   {s['sheet']:<24} {s['amt']:>12,.2f} loc={s['loc']}")
    miss = [d for d in dirs if d not in {p["pkg"] for p in plan}]
    if miss:
        print(f"\n[WARN] 以下目录未分到分配表：{miss}")


# ---------------------------------------------------------------- 写盘
def apply_plan(pdf, plan, root):
    # G-D 备份门
    ts = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
    backed = []
    for p in plan:
        if os.path.exists(p["path"]) and os.path.getsize(p["path"]) > 0:
            bak = p["path"] + f".bak-alloc-{ts}"
            clear_readonly(p["path"])
            os.replace(p["path"], bak)
            backed.append(bak)
    if backed:
        print(f"GATE-GD-备份 [PASS] 覆盖前置备份 {len(backed)} 个 → *.bak-alloc-{ts}")

    src = fitz.open(pdf)
    written = []
    for p in plan:
        new = fitz.open()
        for pno in p["pages"]:
            new.insert_pdf(src, from_page=pno - 1, to_page=pno - 1)
        tmp = p["path"] + ".tmp"
        clear_readonly(tmp)
        new.save(tmp, garbage=1, deflate=True)
        n_new = new.page_count
        new.close()
        if n_new != len(p["pages"]):
            os.remove(tmp)
            die(EXIT_READBACK, f"G-E 回读门：{p['file']} 页数 {n_new} ≠ {len(p['pages'])}")
        os.replace(tmp, p["path"])
        written.append(p)
        print(f"[WRITE] {p['file']}  pages={n_new}  amt={p['amt']:,.2f}")

    # G-E 回读门：页数 + 像素 MD5
    bad = []
    for p in written:
        d = fitz.open(p["path"])
        if d.page_count != len(p["pages"]):
            bad.append((p["file"], "页数不符"))
        else:
            for k, pno in enumerate(p["pages"]):
                if px_md5(p["path"], k) != px_md5(pdf, pno - 1):
                    bad.append((p["file"], f"第 {k+1} 页像素与原 p{pno} 不一致"))
                    break
        d.close()
    src.close()
    if bad:
        die(EXIT_READBACK, f"G-E 回读门失败：{bad}")
    print(f"GATE-GE-回读 [PASS] {len(written)} 个文件页数+像素全等")
    return written


def verify(pdf, root, xlsx, dpi):
    plan, rows, skipped, dirs = build_plan(pdf, root, xlsx, dpi)
    bad = 0
    for p in plan:
        if not os.path.exists(p["path"]):
            print(f"[MISS] {p['file']}")
            bad += 1
            continue
        d = fitz.open(p["path"])
        ok = d.page_count == len(p["pages"]) and all(
            px_md5(p["path"], k) == px_md5(pdf, pno - 1) for k, pno in enumerate(p["pages"]))
        d.close()
        print(f"[{'OK ' if ok else 'BAD'}] {p['file']} pages={len(p['pages'])}")
        bad += 0 if ok else 1
    return EXIT_OK if bad == 0 else EXIT_READBACK


# ---------------------------------------------------------------- CLI
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["detect", "plan", "apply", "verify"])
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--month", required=True, help="月份目录名，如 十一月")
    ap.add_argument("--root", help="0出库 目录（默认取 pdf 所在目录）")
    ap.add_argument("--xlsx", help="材料耗用分配表路径（默认 root/材料耗用分配表YYYY.MM.xlsx）")
    ap.add_argument("--dpi", type=int, default=220)
    ap.add_argument("--yes", action="store_true")
    a = ap.parse_args()

    root = a.root or os.path.dirname(os.path.abspath(a.pdf))
    xlsx = a.xlsx
    if not xlsx:
        cand = [f for f in os.listdir(root) if f.startswith("材料耗用分配表") and f.endswith(".xlsx")
                and not f.startswith("~$")]
        if not cand:
            die(EXIT_DATA, f"{root} 下找不到《材料耗用分配表*.xlsx》")
        xlsx = os.path.join(root, sorted(cand)[-1])
    for f in (a.pdf, xlsx):
        if not os.path.exists(f):
            die(EXIT_DATA, f"文件不存在：{f}")

    gate_exp(["耗用分配表", "扫描件", "拆分", a.month, "出库单"])
    gate_shape(a.pdf)

    plan, rows, skipped, dirs = build_plan(a.pdf, root, xlsx, a.dpi)
    print_plan(plan, rows, skipped, dirs)

    if a.cmd in ("detect", "plan"):
        return EXIT_OK
    if a.cmd == "verify":
        return verify(a.pdf, root, xlsx, a.dpi)
    if not a.yes:
        print("\n[DRY-RUN] 加 --yes 执行写盘", file=sys.stderr)
        return EXIT_OK
    apply_plan(a.pdf, plan, root)
    print("\nDONE")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
