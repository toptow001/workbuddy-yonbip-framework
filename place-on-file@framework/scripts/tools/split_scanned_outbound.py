# -*- coding: utf-8 -*-
"""P5.8 出库单分支：手签扫描汇总件 → 按原件页序重排 → 拆分 → 原位替换

与入库单分支（split_scanned_inbound.py）的区别：
  · 一包可能有 2 个出库单文件（一般 + 安全文明施工），不是一个包一个文件
  · 扫描件实际堆叠顺序**可能与原件页序不同**（分块逆序/整体颠倒），必须先重排
  · 目标文件可能带只读属性，替换前须补写位（否则被误判为"占用"）

子命令：
  detect   形态门 + 归属判定（入库单 / 出库单），页数对不上或两边都像则拒绝
  map      自动建映射（OCR 编号 → 原件页序），跑 G-A/G-B/G-C，输出映射表 JSON
  apply    备份 → 生成 → 像素回读 → 替换（G-D/G-E）；须 --yes
  verify   替换后自检（页数 / 无文字层 / 备份存在）
  auto     detect + map + apply 一条龙

退出码：0 成功 / 2 参数错 / 3 备份或回滚失败 / 4 数据门（不写盘） / 5 归属不明 / 6 文件锁定
"""
from runtime_config import cfg_get, cfg_dict
import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import stat
import sys

import fitz

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from flow_engine import gate_check
except Exception:                                    # 允许独立运行
    gate_check = None

NO_PAT = re.compile(r"(CKD|RKD)[-—_]?\s*(\d{8})\s*[-—_]?\s*(\d{3,5})", re.I)
OCR_CLIP = (40, 150, 565, 310)                       # 抬头区（含单据编号行）
EXIT_PARAM, EXIT_BACKUP, EXIT_DATA, EXIT_KIND, EXIT_LOCK = 2, 3, 4, 5, 6


def die(code, msg):
    print("FAIL:", msg)
    sys.exit(code)


def log(tag, msg):
    print(f"[{tag}] {msg}")


# ------------------------------------------------------------------ 路径

def month_dirs(reimb_root, month):
    base = os.path.join(reimb_root, month)
    root = os.path.join(base, "报销") if os.path.isdir(os.path.join(base, "报销")) else base
    out = None
    for cand in (os.path.join(root, "供应商", "0出库"), os.path.join(root, "0出库")):
        if os.path.isdir(cand):
            out = cand
            break
    return base, out


# ------------------------------------------------------------------ 形态 / 归属

def scan_form(pdf):
    d = fitz.open(pdf)
    pages = d.page_count
    text_pages = sum(1 for p in d if p.get_text().strip())
    imgs = sum(len(p.get_images(full=True)) for p in d)
    d.close()
    return {"pages": pages, "text_pages": text_pages, "images": imgs,
            "scanned": text_pages == 0 and imgs > 0}


def collect_originals(out_root, kind):
    """kind: inbound / outbound。返回 [(相对路径, npages, [页级编号…])]"""
    key = "入库单" if kind == "inbound" else "出库单"
    out = []
    for pkg in sorted(os.listdir(out_root)):
        pdir = os.path.join(out_root, pkg)
        if not os.path.isdir(pdir) or pkg.startswith(("_", ".")):
            continue
        for f in sorted(os.listdir(pdir)):
            if not f.lower().endswith(".pdf") or key not in f:
                continue
            d = fitz.open(os.path.join(pdir, f))
            seq = []
            for p in d:
                m = NO_PAT.search(p.get_text())
                seq.append(m.group(2) + m.group(3) if m else "")
            n = d.page_count
            d.close()
            out.append({"rel": f"{pkg}/{f}", "npages": n, "seq": seq,
                        "scanned": scan_form(os.path.join(pdir, f))["scanned"]})
    return out


def decide_kind(pdf, out_root):
    """归属判定：用页数匹配唯一性判定，避免走错分支。"""
    form = scan_form(pdf)
    inb = collect_originals(out_root, "inbound")
    outb = collect_originals(out_root, "outbound")
    n = form["pages"]
    hit_i = [x for x in inb if x["npages"] and sum(y["npages"] for y in inb) == n]
    hit_o = [x for x in outb if sum(y["npages"] for y in outb) == n]
    tot_i = sum(x["npages"] for x in inb)
    tot_o = sum(x["npages"] for x in outb)
    ev = f"扫描 {n} 页 | 入库单原件合计 {tot_i} 页 | 出库单原件合计 {tot_o} 页"
    if tot_i == n and tot_o != n:
        return "inbound", ev, form
    if tot_o == n and tot_i != n:
        return "outbound", ev, form
    return "ambiguous", ev, form


# ------------------------------------------------------------------ OCR

def ocr_pages(pdf, dpi=300, cache=None):
    if cache and os.path.exists(cache):
        raw = json.load(open(cache, encoding="utf-8"))
        return {int(k): v for k, v in raw.items()}
    for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
        os.environ.pop(k, None)
    import io
    import contextlib
    from rapidocr import RapidOCR
    with contextlib.redirect_stdout(io.StringIO()):
        engine = RapidOCR()
    d = fitz.open(pdf)
    clip = fitz.Rect(*OCR_CLIP)
    res = {}
    for i in range(d.page_count):
        pm = d[i].get_pixmap(dpi=dpi, clip=clip)
        with contextlib.redirect_stdout(io.StringIO()):
            r = engine(pm.tobytes("png"))
        txt = " ".join(list(getattr(r, "txts", ()) or ()))
        m = NO_PAT.search(txt)
        res[i + 1] = (m.group(2) + m.group(3)) if m else ""
        if (i + 1) % 20 == 0:
            print(f"  OCR {i+1}/{d.page_count}", flush=True)
    d.close()
    if cache:
        json.dump(res, open(cache, "w", encoding="utf-8"), ensure_ascii=False)
    return res


def date_gap(a, b):
    try:
        da = datetime.datetime.strptime(a[:8], "%Y%m%d")
        db = datetime.datetime.strptime(b[:8], "%Y%m%d")
        return abs((da - db).days)
    except Exception:
        return 999


def build_map(originals, ocr):
    """页级自动映射。返回 ({rel: [扫描页码…]}, 例外列表, 未解列表)"""
    total = sum(x["npages"] for x in originals)
    pool = dict(ocr)                              # scanpage -> digits
    assign = {}                                   # rel -> {pageidx: scanpage}
    excuses = []

    # 1) 按编号强匹配（精确 > 日期±1 > 日期±7）
    cand = []
    for o in originals:
        for i, no in enumerate(o["seq"]):
            if not no:
                continue
            for sp, got in pool.items():
                if not got or got[-4:] != no[-4:]:
                    continue
                g = date_gap(got, no)
                if got == no:
                    cand.append((0, o["rel"], i, sp))
                elif g <= 1:
                    cand.append((1, o["rel"], i, sp))
                elif g <= 7:
                    cand.append((2, o["rel"], i, sp))
    cand.sort()
    used_pages, used_slots = set(), set()
    for sc, rel, i, sp in cand:
        if sp in used_pages or (rel, i) in used_slots:
            continue
        assign.setdefault(rel, {})[i] = sp
        used_pages.add(sp)
        used_slots.add((rel, i))
        if sc > 0:
            excuses.append({"page": sp, "file": rel, "want": None,
                            "got": pool.get(sp, ""), "kind": "日期偏差"})

    # 2) 整包按块补齐：块 = 该包已匹配页的最小~最大跨度；不足则向两侧扩
    for o in originals:
        rel, n = o["rel"], o["npages"]
        got = assign.get(rel, {})
        if len(got) == n:
            continue
        if got:
            lo, hi = min(got.values()), max(got.values())
            have = set(got.values())
            need = n - len(have)
            best = None
            for start in range(max(1, lo - need), lo + 1):
                end = start + n - 1
                if end > total:
                    continue
                block = set(range(start, end + 1))
                if not have <= block:
                    continue
                conflict = len([p for p in block if p in used_pages and p not in have])
                if best is None or conflict < best[0]:
                    best = (conflict, start, end)
            if not best or best[0] > 0:
                continue                               # 找不到干净窗口，留给人工
            _, start, end = best
        else:
            continue                                   # 完全没锚点，交给下一步
        block = list(range(start, end + 1))
        free = [p for p in block if p not in got.values()]
        hole = [i for i in range(n) if i not in got]
        if len(free) != len(hole):
            continue
        for i, p in zip(hole, free):
            got[i] = p
        assign[rel] = got

    # 3) 全局校验
    full = {}
    for rel, got in assign.items():
        n = next(x["npages"] for x in originals if x["rel"] == rel)
        if len(got) != n:
            continue
        full[rel] = [got[i] for i in range(n)]
    return full, excuses


def gate_map(originals, mapping, excuses, expect_excuse=None):
    total = sum(x["npages"] for x in originals)
    if set(mapping) != {x["rel"] for x in originals}:
        miss = sorted({x["rel"] for x in originals} - set(mapping))
        die(EXIT_DATA, f"G-B 覆盖门：未能成图的文件 {miss}")
    used = [p for v in mapping.values() for p in v]
    if sorted(used) != list(range(1, total + 1)):
        dup = sorted({p for p in used if used.count(p) > 1})
        lack = sorted(set(range(1, total + 1)) - set(used))
        die(EXIT_DATA, f"G-B 覆盖门：页未一一对应 重复={dup[:8]} 缺失={lack[:8]}")
    for o in originals:
        if len(mapping[o["rel"]]) != o["npages"]:
            die(EXIT_DATA, f"G-B 覆盖门：{o['rel']} 页数不符")
    bad = [e for e in excuses if e["kind"] not in ("日期偏差", "OCR未读出", "OCR误读")]
    if bad:
        die(EXIT_DATA, f"G-C 编号门：{bad[:3]}")
    log("G-B", f"覆盖门 PASS  {len(originals)} 文件 / {total} 页 / 不重不漏")
    log("G-C", f"编号门 PASS  容差例外 {len(excuses)} 处")
    return True


# ------------------------------------------------------------------ 执行

def backup_originals(base, out_root, mapping):
    stamp = datetime.datetime.now().strftime("%Y%m%d")
    dst_root = os.path.join(base, f"_backup_出库单原件文字层_{stamp}")
    if os.path.isdir(dst_root):
        shutil.rmtree(dst_root)
    os.makedirs(dst_root)
    for rel in mapping:
        src = os.path.join(out_root, rel)
        dst = os.path.join(dst_root, *rel.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
        if os.path.getsize(dst) != os.path.getsize(src):
            die(EXIT_BACKUP, f"G-D 备份门：{rel} 校验失败")
    with open(os.path.join(dst_root, "_MANIFEST.txt"), "w", encoding="utf-8") as f:
        f.write(f"备份时间: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}\n来源: {out_root}\n")
        f.write("用途: 出库单原件（含文字层）留底，供 P5.5 核对 / P5.9 分配表回退取数\n\n")
        for rel in sorted(mapping):
            f.write(f"{os.path.getsize(os.path.join(out_root, rel)):>10}  {rel}\n")
    log("G-D", f"备份门 PASS  {len(mapping)} 文件 -> {dst_root}")
    return dst_root


def page_hash(pg, dpi=40):
    pm = pg.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY)
    return hashlib.md5(pm.samples).hexdigest()


def apply(pdf, out_root, mapping, backup_root, yes=False):
    if not yes:
        die(EXIT_PARAM, "apply 需 --yes 确认（会覆盖原件）")
    # 只读预检
    for rel in mapping:
        p = os.path.join(out_root, rel)
        if not (os.stat(p).st_mode & stat.S_IWRITE):
            os.chmod(p, stat.S_IWRITE | stat.S_IREAD)
            log("PREFLIGHT", f"清除只读属性 {rel}")
    src = fitz.open(pdf)
    tmp = []
    for rel, pages in mapping.items():
        out = fitz.open()
        for sp in pages:
            out.insert_pdf(src, from_page=sp - 1, to_page=sp - 1)
        t = os.path.join(out_root, rel) + ".tmp-p58o.pdf"
        out.save(t, garbage=4, deflate=True)
        out.close()
        tmp.append((rel, t, pages))
    src.close()
    # 临时件自检
    for rel, t, pages in tmp:
        d = fitz.open(t)
        if d.page_count != len(pages) or any(p.get_text().strip() for p in d):
            d.close()
            for _, x, _ in tmp:
                os.path.exists(x) and os.remove(x)
            die(EXIT_DATA, f"临时件自检失败 {rel}")
        d.close()
    log("G-E1", f"临时件自检 PASS（{len(tmp)} 个）")

    done = []
    try:
        for rel, t, _ in tmp:
            os.replace(t, os.path.join(out_root, rel))
            done.append(rel)
    except PermissionError as e:
        for rel in done:
            shutil.copy2(os.path.join(backup_root, *rel.split("/")), os.path.join(out_root, rel))
        die(EXIT_LOCK, f"替换被拒（非只读即占用），已回滚：{e}")

    # 像素回读
    src = fitz.open(pdf)
    bad = []
    for rel, pages in mapping.items():
        d = fitz.open(os.path.join(out_root, rel))
        for i, sp in enumerate(pages):
            if page_hash(d[i]) != page_hash(src[sp - 1]):
                bad.append(f"{rel}#{i+1}")
        d.close()
    src.close()
    if bad:
        for rel in mapping:
            shutil.copy2(os.path.join(backup_root, *rel.split("/")), os.path.join(out_root, rel))
        die(EXIT_BACKUP, f"G-E 回读门失败已回滚：{bad[:5]}")
    log("G-E", f"回读门 PASS  {len(mapping)} 文件 / {sum(len(v) for v in mapping.values())} 页 / 像素全等")


def verify(out_root, mapping):
    tot = 0
    bad = []
    for rel, pages in mapping.items():
        d = fitz.open(os.path.join(out_root, rel))
        tot += d.page_count
        if d.page_count != len(pages):
            bad.append(rel + ":页数")
        if any(p.get_text().strip() for p in d):
            bad.append(rel + ":有文字层")
        if not d[0].get_images(full=True):
            bad.append(rel + ":首页无图")
        d.close()
    print(f"verify: {len(mapping)} 文件 / {tot} 页 / 异常 {bad if bad else '无'}")
    return not bad


# ------------------------------------------------------------------ 主流程

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["detect", "map", "apply", "verify", "auto"])
    ap.add_argument("--pdf", help="手签扫描汇总件")
    ap.add_argument("--month", default="十一月")
    ap.add_argument("--reimb-root", default=cfg_get("archive_root") + "/2报销单/供应商")
    ap.add_argument("--out-root", help="直接指定 0出库 目录（测试/回放用，绕过月份推导）")
    ap.add_argument("--map", help="映射 JSON（跳过自动建图）")
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--yes", action="store_true", help="确认覆盖原件")
    ap.add_argument("--force", action="store_true", help="跳过经验门（不推荐）")
    ap.add_argument("--kind", choices=["inbound", "outbound", "auto"], default="auto")
    a = ap.parse_args()

    base, out_root = month_dirs(a.reimb_root, a.month)
    if a.out_root:
        out_root = a.out_root
        base = os.path.dirname(os.path.dirname(os.path.dirname(out_root)))
    if not out_root or not os.path.isdir(out_root):
        die(EXIT_PARAM, f"未找到 0出库：{out_root or base}")

    # G-0 触发正确性：先判归属，走错分支一律拒绝
    kind, ev, form = ("outbound", "已指定", {"pages": 0}) if a.kind == "outbound" else (None, None, None)
    if kind is None:
        kind, ev, form = decide_kind(a.pdf, out_root)
        if kind == "ambiguous" and a.kind == "auto":
            die(EXIT_KIND, f"归属不明（{ev}），请用 --kind 指定")
        if kind == "inbound":
            die(EXIT_KIND, f"判定为入库单（{ev}），请走 split_scanned_inbound.py")
    print(f"[G-0] 归属={kind} | {ev}")

    if a.cmd == "detect":
        f = scan_form(a.pdf)
        print(f"形态: {f['pages']} 页 / 文字页 {f['text_pages']} / 图片 {f['images']} / 扫描件={f['scanned']}")
        if not f["scanned"]:
            die(EXIT_DATA, "G-A 形态门：不是纯图扫描件（请检查是否已合并/是否原件）")
        log("G-A", "形态门 PASS（纯图、无文字层）")
        return

    originals = collect_originals(out_root, "outbound")
    mapping_load = json.load(open(a.map, encoding="utf-8")) if a.map else None
    if not mapping_load:
        cache = os.path.join(os.path.dirname(a.pdf) or ".", "_build", "scan_ocr_cache.json")
        ocr = ocr_pages(a.pdf, dpi=a.dpi, cache=cache)
        mapping, excuses = build_map(originals, ocr)
        gate_map(originals, mapping, excuses)
    else:
        mapping, excuses = mapping_load, []

    print("\n--- 映射（原件页序 <- 扫描页）---")
    for rel in sorted(mapping):
        print(f"  {rel.split('/')[-1][:40]:<42}{mapping[rel]}")
    if a.cmd == "map":
        p = os.path.join(os.path.dirname(a.pdf), "_build", "outbound_map.json")
        json.dump(mapping, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"\n映射已保存: {p}")
        return

    if a.cmd == "verify":
        sys.exit(0 if verify(out_root, mapping) else EXIT_DATA)

    # 经验门（G-A'）：实查经验库，不复用缓存
    if gate_check and not a.force:
        r = gate_check({"keywords": ["出库单", "扫描件", "重排", "替换", "P5.8"]})
        ok = r.get("passed") if isinstance(r, dict) else bool(r)
        if not ok:
            die(EXIT_DATA, f"经验门未通过：{r}")
        log("GATE", "经验门 PASS")

    backup_root = backup_originals(base, out_root, mapping)
    apply(a.pdf, out_root, mapping, backup_root, yes=a.yes)
    log("DONE", f"完成：{len(mapping)} 文件 / {sum(len(v) for v in mapping.values())} 页")


if __name__ == "__main__":
    main()
