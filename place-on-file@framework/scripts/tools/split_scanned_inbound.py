# -*- coding: utf-8 -*-
"""split_scanned_inbound.py — P5.8 手签扫描汇总件按入库单原件拆分归档
=====================================================================
场景：系统导出的入库单无人手签，用户打印签字后扫描成一个汇总 PDF 交付，
需按目录里既有的入库单（一份/包）拆分、同名原位替换，扫描件成为归档正式件。

单一入口 + 五道门禁（fail-closed，任一不过即拒绝写盘）：

  G-A 经验门  apply/auto 前调 flow_engine.verify_gate 只读 .gate_state.json，
              无状态/过期/未通过 → exit 2（与 archive_op 同机制，不可绕过）
  G-B 形态门  detect：全部页无文字层 + 页数≥2（纯图片汇总件）
  G-C 数据门  plan：每包「扫描页数 == 原件页数」、单据编号集合一致、总页数一致
  G-D 幂等门  目标已无文字层且页数一致 → SKIP（已替换过），--force 才重做
  G-E 回滚门  apply 自动备份 → 自动 verify（逐页 OCR 编号 vs 原件）→
              任一差异即从备份整体恢复并 exit 3

子命令：
  detect  --pdf <汇总件>                              形态门判定
  ocr     --pdf <汇总件> [--out <json>]               逐页 OCR 取单据编号/分供方
  plan    --pdf <汇总件> --month <月> [--ocr <json>]   数据门预检（不写盘）
  apply   --pdf <汇总件> --month <月> [--force]        备份→拆分→替换→校验→失败回滚
  verify  --month <月> --backup <备份目录>             存量校验（逐页编号比对）
  auto    --pdf <汇总件> --month <月>                  detect→ocr→plan→apply 一条龙

退出码：0 成功/无需处理；2 门禁拒绝；3 校验失败已回滚；4 数据门不通过
依赖：PyMuPDF(fitz)；OCR 需 rapidocr（缺失时只影响 ocr 系命令，detect/plan 仍可用）
"""
from __future__ import annotations

import argparse
import contextlib
import datetime
import io
import json
import os
import re
import shutil
import sys
from pathlib import Path

import fitz

SKILL_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(SKILL_DIR / "scripts"))

NO_RX = re.compile(r"(RKD|CKD)[-—_]?\s*(\d{8})\s*[-—_]?\s*(\d{3,5})")
AGG_RX = re.compile(r"^\d{4}-\d{2}-\d{2}_\d{3,4}\.pdf$", re.I)
DEFAULT_CLIP = (40, 170, 565, 370)      # 抬头区（单据编号 ~ 分供方）
BACKUP_ROOT = SKILL_DIR / "scripts" / ".p5_8_backup"


# ---------------------------------------------------------------- 基础

def _load_common():
    try:
        from lib import common  # type: ignore
        return common
    except Exception as e:
        sys.exit(f"[GATE-BLOCK] 无法导入 lib.common（{e}），拒绝执行")


def attach_root(month: str, override: str | None = None) -> Path:
    if override:
        return Path(override)
    common = _load_common()
    return Path(common.attach_supplier_root(month))


def _gate(required: list[str]) -> None:
    """G-A 经验门：与被调方门禁同机制；不通过直接退出。"""
    try:
        import flow_engine  # type: ignore
    except Exception as e:
        print(f"[GATE-BLOCK] flow_engine 不可用（{e}），拒绝执行")
        sys.exit(2)
    g = flow_engine.verify_gate({"required_keywords": required})
    if not g.get("ok"):
        print(f"[GATE-BLOCK] {g.get('reason')}（先执行 flow_engine.py wake）")
        sys.exit(2)
    print(f"[GATE-A] 经验门通过 age={g.get('age_s')}s")


def _load_ocr():
    for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
        os.environ.pop(k, None)
    try:
        from rapidocr import RapidOCR  # type: ignore
    except ImportError:
        sys.exit("[ERROR] 未安装 rapidocr，无法 OCR。安装：python -m pip install rapidocr onnxruntime")
    with contextlib.redirect_stdout(io.StringIO()):
        return RapidOCR()


def _ocr_page(ocr, doc, i, clip) -> tuple[str, str]:
    pm = doc[i].get_pixmap(dpi=170, clip=fitz.Rect(*clip))
    with contextlib.redirect_stdout(io.StringIO()):
        res = ocr(pm.tobytes("png"))
    txts = list(getattr(res, "txts", ()) or ())
    joined = " ".join(txts)
    m = NO_RX.search(joined)
    no = ""
    if m:
        no = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    vendor = ""
    for i2, t in enumerate(txts):
        if "分供方" in t or "供应商" in t:
            cand = txts[i2 + 1] if i2 + 1 < len(txts) else ""
            if cand and "合同" not in cand and len(cand) > 3:
                vendor = cand
            break
    return no, vendor


def is_scanned(pdf: Path) -> bool:
    d = fitz.open(str(pdf))
    try:
        return all(not pg.get_text().strip() for pg in d)
    finally:
        d.close()


def page_has_text(pdf: Path) -> bool:
    return not is_scanned(pdf)


# ---------------------------------------------------------------- 形态门

def cmd_detect(args) -> int:
    pdf = Path(args.pdf)
    if not pdf.exists():
        sys.exit(f"[GATE-B] 文件不存在：{pdf}")
    d = fitz.open(str(pdf))
    n = d.page_count
    texts = [len(pg.get_text().strip()) for pg in d]
    d.close()
    scanned = all(t == 0 for t in texts)
    named = bool(AGG_RX.match(pdf.name))
    ok = scanned and n >= 2
    print(f"[GATE-B] 页数={n} 有文字层页={sum(1 for t in texts if t)} 命名匹配汇总件={named}")
    print(f"[GATE-B] {'PASS' if ok else 'FAIL'}  判定={'手签扫描汇总件' if ok else '非汇总件（不进入 P5.8）'}")
    return 0 if ok else 4


# ---------------------------------------------------------------- OCR

def cmd_ocr(args) -> int:
    pdf = Path(args.pdf)
    out = Path(args.out) if args.out else pdf.with_suffix(".ocr.json")
    ocr = _load_ocr()
    d = fitz.open(str(pdf))
    rows, cur = [], None
    try:
        for i in range(d.page_count):
            no, vendor = _ocr_page(ocr, d, i, tuple(args.clip))
            if no:
                cur = no
            rows.append({"page": i + 1, "no": no, "vendor": vendor})
            print(f"  P{i+1:>3} {no or '(无编号/续页)':<20} {vendor[:24]}")
    finally:
        d.close()
    uniq = {r["no"] for r in rows if r["no"]}
    cont = sum(1 for r in rows if not r["no"])
    if rows and not rows[0]["no"]:
        print("[GATE-B] 第1页无编号（无法归属），请检查裁剪区或扫描质量")
        return 4
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n[OCR] 共 {len(rows)} 页，识别 {len(uniq)} 张单据，续页 {cont} 页 → {out}")
    return 0


# ---------------------------------------------------------------- 数据门

def build_scan_map(rows) -> dict[str, list[int]]:
    out, cur = {}, None
    for r in rows:
        if r["no"]:
            cur = r["no"]
            out.setdefault(cur, []).append(r["page"])
        elif cur:
            out[cur].append(r["page"])
        else:
            raise ValueError(f"第{r['page']}页无编号且无前置单据，无法归属")
    return out


def orig_seq(pdf: Path) -> list[tuple[str, int]]:
    """原件逐页取编号 → [(编号, 该单据页数)]，无编号页归上一单据。"""
    d = fitz.open(str(pdf))
    seq: list[list] = []
    try:
        for pg in d:
            m = NO_RX.search(pg.get_text())
            if m:
                seq.append([m.group(0), 1])
            elif seq:
                seq[-1][1] += 1
    finally:
        d.close()
    return [(a, b) for a, b in seq]


def find_packages(root: Path) -> list[Path]:
    if not root.is_dir():
        sys.exit(f"[GATE-C] 附件根目录不存在：{root}")
    pkgs = []
    for p in sorted(root.iterdir()):
        if not p.is_dir() or p.name.startswith("0出库") or p.name.startswith("."):
            continue
        if any(f.name.endswith("入库单.pdf") for f in p.glob("*入库单.pdf")):
            pkgs.append(p)
    return pkgs


def load_rows(args) -> list[dict]:
    pdf = Path(args.pdf)
    ocr_path = Path(args.ocr) if getattr(args, "ocr", None) else pdf.with_suffix(".ocr.json")
    if not ocr_path.exists():
        print(f"[GATE-C] 缺少 OCR 结果 {ocr_path}，先跑 `ocr` 子命令")
        raise SystemExit(4)
    rows = json.loads(ocr_path.read_text(encoding="utf-8"))
    d = fitz.open(str(pdf))
    n = d.page_count
    d.close()
    if len(rows) != n:
        print(f"[GATE-C] OCR 结果页数 {len(rows)} ≠ 汇总件页数 {n}（文件被替换？重跑 ocr）")
        raise SystemExit(4)
    return rows


def build_plan(args) -> tuple[list[dict], list[str]]:
    rows = load_rows(args)
    try:
        smap = build_scan_map(rows)
    except ValueError as e:
        print(f"[GATE-C] {e}")
        raise SystemExit(4)
    root = attach_root(args.month, getattr(args, "root", None))
    pkgs = find_packages(root)
    if not pkgs:
        print(f"[GATE-C] {root} 下未找到含「*入库单.pdf」的包目录")
        raise SystemExit(4)

    tasks, errs = [], []
    seen_nos: set[str] = set()
    for pkg in pkgs:
        cand = list(pkg.glob("*入库单.pdf"))
        if len(cand) > 1:
            errs.append(f"{pkg.name}: 入库单.pdf 多于 1 个（{len(cand)}），无法确定替换目标")
            continue
        target = cand[0]
        d = fitz.open(str(target))
        npages = d.page_count
        d.close()
        if not page_has_text(target) and not getattr(args, "force", False):
            # G-D 幂等门前置：目标已是扫描件 → 直接跳过，不再尝试读原件文字层
            tasks.append({"pkg": pkg.name, "target": str(target), "pages": [],
                          "npages": npages, "need": npages, "state": "SKIP(已是扫描件)"})
            continue
        seq = orig_seq(target)
        pages, need = [], 0
        for no, npg in seq:
            got = smap.get(no)
            if not got:
                errs.append(f"{pkg.name}: 扫描件缺 {no}")
                continue
            if len(got) != npg:
                errs.append(f"{pkg.name}: {no} 原件{npg}页/扫描{len(got)}页")
            pages += got
            need += npg
            seen_nos.add(no)
        state = "SKIP(已是扫描件)" if (not page_has_text(target) and len(pages) == npages) else ""
        tasks.append({"pkg": pkg.name, "target": str(target), "pages": pages,
                      "npages": npages, "need": need, "state": state})
    extra = sorted(set(smap) - seen_nos)
    any_skip = any(t["state"] for t in tasks)
    if extra and not getattr(args, "allow_extra", False) and not any_skip:
        errs.append(f"扫描件存在原件没有的编号 {len(extra)} 张：{extra[:6]}{'...' if len(extra) > 6 else ''}")
    elif extra and any_skip:
        print(f"[GATE-C] 提示：{len(extra)} 张编号未参与比对（部分包已跳过，无法判定归属）")

    print(f"{'包':<30}{'原件页':>6}{'扫描页':>6}  状态")
    print("-" * 62)
    for t in tasks:
        flag = t["state"] or ("通过" if len(t["pages"]) == t["npages"] == t["need"] else "★不符")
        print(f"{t['pkg'][:28]:<30}{t['npages']:>6}{len(t['pages']):>6}  {flag}")
    print("-" * 62)
    print(f"包 {len(tasks)} 个 / 原件页 {sum(t['npages'] for t in tasks)} / 映射页 {sum(len(t['pages']) for t in tasks)}")
    return tasks, errs


def cmd_plan(args) -> int:
    tasks, errs = build_plan(args)
    bad = [t for t in tasks if not t["state"] and not (len(t["pages"]) == t["npages"] == t["need"])]
    if errs:
        print("\n[GATE-C] 数据门不通过：")
        for e in errs:
            print("  " + e)
        return 4
    if bad:
        print(f"\n[GATE-C] {len(bad)} 个包页数不符")
        return 4
    print("\n[GATE-C] 数据门通过，可执行 apply")
    return 0


# ---------------------------------------------------------------- 执行

def _backup(tasks, ts: str) -> Path:
    bdir = BACKUP_ROOT / ts
    bdir.mkdir(parents=True, exist_ok=True)
    for t in tasks:
        src = Path(t["target"])
        shutil.copy2(src, bdir / f"{t['pkg']}__{src.name}")
    print(f"[BACKUP] 原件 {len(tasks)} 个 → {bdir}")
    return bdir


def _restore(tasks, bdir: Path) -> None:
    for t in tasks:
        src = bdir / f"{t['pkg']}__{Path(t['target']).name}"
        if src.exists():
            shutil.copy2(src, t["target"])
    print(f"[ROLLBACK] 已从 {bdir} 恢复 {len(tasks)} 个原件")


def _verify(tasks, bdir: Path, ocr) -> list[str]:
    """逐页 OCR 编号 vs 备份原件编号序列。"""
    diffs = []
    for t in tasks:
        bak = bdir / f"{t['pkg']}__{Path(t['target']).name}"
        exp = []
        d0 = fitz.open(str(bak))
        for pg in d0:
            m = NO_RX.search(pg.get_text())
            exp.append(m.group(0) if m else "")
        d0.close()
        d = fitz.open(t["target"])
        got = [_ocr_page(ocr, d, i, DEFAULT_CLIP)[0] for i in range(d.page_count)]
        d.close()
        if len(got) != len(exp):
            diffs.append(f"{t['pkg']}: 页数 {len(got)} ≠ 原件 {len(exp)}")
        for i, (e, g) in enumerate(zip(exp, got)):
            if e != g:
                diffs.append(f"{t['pkg']} p{i+1}: 原件={e or '(续页)'} 现件={g or '(无编号)'}")
    return diffs


def cmd_apply(args) -> int:
    _gate([k.strip() for k in (args.required_keywords or "").split(",") if k.strip()])
    tasks, errs = build_plan(args)
    if errs:
        print("\n[GATE-C] 数据门不通过，拒绝写盘：")
        for e in errs:
            print("  " + e)
        return 4
    todo = [t for t in tasks if not t["state"] or args.force]
    skip = len(tasks) - len(todo)
    if skip:
        print(f"[GATE-D] {skip} 个包已是扫描件，跳过（--force 可强制重做）")
    if not todo:
        print("[DONE] 无需处理")
        return 0

    ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    bdir = _backup(todo, ts)
    src = fitz.open(str(Path(args.pdf)))
    try:
        for t in todo:
            out = fitz.open()
            for pg in t["pages"]:
                out.insert_pdf(src, from_page=pg - 1, to_page=pg - 1)
            tmp = t["target"] + ".tmp"
            out.save(tmp, deflate=True, garbage=4)
            out.close()
            os.replace(tmp, t["target"])
            print(f"  ✓ {t['pkg'][:30]:<32} {len(t['pages'])}页")
    finally:
        src.close()

    print("[VERIFY] 逐页 OCR 校验中…")
    ocr = _load_ocr()
    diffs = _verify(todo, bdir, ocr)
    if diffs:
        print(f"[GATE-E] 校验发现 {len(diffs)} 处差异：")
        for d in diffs[:10]:
            print("  " + d)
        _restore(todo, bdir)
        return 3
    print(f"[GATE-E] 校验通过：{len(todo)} 个文件 0 差异")
    print(f"[DONE] 已替换 {len(todo)} 个，备份 {bdir}")
    return 0


def cmd_verify(args) -> int:
    _gate([k.strip() for k in (args.required_keywords or "").split(",") if k.strip()])
    bdir = Path(args.backup) if args.backup else None
    if not bdir or not bdir.is_dir():
        sys.exit("[GATE-E] 须提供 --backup（apply 生成的备份目录）")
    root = attach_root(args.month, getattr(args, "root", None))
    ocr = _load_ocr()
    bad = 0
    for bak in sorted(bdir.glob("*入库单.pdf")):
        pkg = bak.name.split("__", 1)[0]
        target = next(iter((root / pkg).glob("*入库单.pdf")), None)
        if not target:
            print(f"  ✗ {pkg}: 目标不存在")
            bad += 1
            continue
        d0 = fitz.open(str(bak))
        exp = [(NO_RX.search(pg.get_text()).group(0) if NO_RX.search(pg.get_text()) else "") for pg in d0]
        d0.close()
        d = fitz.open(str(target))
        got = [_ocr_page(ocr, d, i, DEFAULT_CLIP)[0] for i in range(d.page_count)]
        d.close()
        diffs = [(i + 1, e, g) for i, (e, g) in enumerate(zip(exp, got)) if e != g]
        if len(got) != len(exp):
            diffs.append((0, f"页{len(exp)}", f"页{len(got)}"))
        bad += 1 if diffs else 0
        print(f"  {'✓' if not diffs else '✗'} {pkg[:30]:<32} 页{len(got):>3} 差异{len(diffs)}")
    print(f"\n{'全部一致' if bad == 0 else str(bad) + ' 个包不一致'}")
    return 0 if bad == 0 else 3


def cmd_auto(args) -> int:
    pdf = Path(args.pdf)
    rc = cmd_detect(argparse.Namespace(pdf=str(pdf)))
    if rc != 0:
        print("[AUTO] 形态门未通过，P5.8 不触发")
        return 0
    rc = cmd_ocr(argparse.Namespace(pdf=str(pdf), out=args.ocr, clip=args.clip))
    if rc != 0:
        return rc
    return cmd_apply(args)


# ---------------------------------------------------------------- CLI

def main() -> int:
    ap = argparse.ArgumentParser(description="P5.8 手签扫描汇总件按入库单原件拆分归档")
    sub = ap.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("detect", help="形态门判定")
    d.add_argument("--pdf", required=True)
    d.set_defaults(func=cmd_detect)

    o = sub.add_parser("ocr", help="逐页 OCR 取单据编号")
    o.add_argument("--pdf", required=True)
    o.add_argument("--out")
    o.add_argument("--clip", nargs=4, type=int, default=list(DEFAULT_CLIP))
    o.set_defaults(func=cmd_ocr)

    for name, func, helptext in (("plan", cmd_plan, "数据门预检"), ("apply", cmd_apply, "执行拆分替换")):
        p = sub.add_parser(name, help=helptext)
        p.add_argument("--pdf", required=True)
        p.add_argument("--month", required=True)
        p.add_argument("--root", help="附件根目录（默认按 attach_supplier_root 自动判定；测试/非标布局用）")
        p.add_argument("--ocr")
        p.add_argument("--clip", nargs=4, type=int, default=list(DEFAULT_CLIP))
        p.add_argument("--force", action="store_true")
        p.add_argument("--allow-extra", action="store_true")
        p.add_argument("--required-keywords", default="")
        p.set_defaults(func=func)

    v = sub.add_parser("verify", help="存量校验")
    v.add_argument("--month", required=True)
    v.add_argument("--root")
    v.add_argument("--backup")
    v.add_argument("--required-keywords", default="")
    v.set_defaults(func=cmd_verify)

    a = sub.add_parser("auto", help="detect→ocr→plan→apply")
    a.add_argument("--pdf", required=True)
    a.add_argument("--month", required=True)
    a.add_argument("--root")
    a.add_argument("--ocr")
    a.add_argument("--clip", nargs=4, type=int, default=list(DEFAULT_CLIP))
    a.add_argument("--force", action="store_true")
    a.add_argument("--allow-extra", action="store_true")
    a.add_argument("--required-keywords", default="")
    a.set_defaults(func=cmd_auto)

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
