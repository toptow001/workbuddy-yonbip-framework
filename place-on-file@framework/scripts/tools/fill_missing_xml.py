#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fill_missing_xml.py — 为「已归档但缺 XML」的发票补下载 XML（归档技能 tool-vault）

背景（FE-20261210-001 / SE-20261210-001）：
    archive_supplier_packages.py 的发票获取是 if/elif 互斥分支——包内有本地发票 PDF 时
    直接复用 PDF，**永不进入二维码下载分支**；因此「PDF 已归档、XML 缺失」这一常态
    不会被自动补全。本工具把「补 XML」独立成一步，不依赖整包重跑（整包重跑会二次搬
    0出库、覆盖附件，不安全）。

配对原理：
    zip 内二维码图 → 解码出交付链接 → 从链接取 20 位发票号 → 台账「关联发票号」列
    反查归档路径（SE-20260910-006 的「用 XML 反查归档命名」）→ 只认与目标目录一致的，
    错配一律跳过。绝不靠哈希名 png 猜测归属。

调用：
    # 预览（只解码+核对+打印计划，不联网）
    python fill_missing_xml.py --month 十二月
    # 正式补（下载 → 解压 XML → 落位 → 校验）
    python fill_missing_xml.py --month 十二月 --apply
    # 指定其他分期目录
    python fill_missing_xml.py --month 十二月 --invoice-root "C:/.../1发票/十二月"

依赖：lib/common.py（台账路径/落位规则）、tools/qr-decode.py（cv2 解释器）、
      tools/edge_headed_fetch.py（自带启动 headed Edge 的单标签下载器）。
"""
from runtime_config import cfg_get, cfg_dict
import os
import re
import sys
import json
import shutil
import zipfile
import tempfile
import subprocess

sys.dont_write_bytecode = True

_HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = None
for _ in range(4):
    if os.path.isfile(os.path.join(_HERE, "scripts", "flow_engine.py")):
        SKILL_DIR = _HERE
        break
    _HERE = os.path.dirname(_HERE)
if SKILL_DIR is None:
    print("[E] 无法定位技能根目录"); sys.exit(2)

SCRIPTS_DIR = os.path.join(SKILL_DIR, "scripts")
sys.path.insert(0, SCRIPTS_DIR)

from lib import common as C            # noqa: E402
import archive_table as at             # noqa: E402

MATERIALS_BASE = C.MATERIALS_BASE
QR_DECODE = os.path.join(SCRIPTS_DIR, "tools", "qr-decode.py")
EDGE_FETCH = os.path.join(SCRIPTS_DIR, "tools", "edge_headed_fetch.py")
CV2_PY = os.environ.get(
    "QR_DECODE_PY",
    cfg_get("wb_home") + "/binaries/python/envs/default/Scripts/python.exe",
)
PY = os.environ.get("FILL_XML_PY", sys.executable)
IMG_EXTS = (".png", ".jpg", ".jpeg")
INVOICE_NO_RE = re.compile(r"2_(\d{20})_")


def invoice_root(month, explicit_root=None, subject="供应商"):
    """发票归档根：{1发票}/{月}/{科目}（可 --invoice-root 覆盖，或 --subject 换科目）。
    默认只扫「供应商」科目——避免把 差旅费/办公费 等其它科目的包目录当作补票目标。"""
    if explicit_root:
        return explicit_root
    return os.path.join(C.INVOICE_BASE, month, subject)


def scan_missing(root):
    """扫 root 下「包目录」层（一层或两层），返回「有 PDF 无 XML」的目录清单。
    两层是为了兼容 1发票/{月}/供应商/{包名}/ 与 1发票/{月}/{包名}/ 两种布局。"""
    out = []

    def _collect(d, settle):
        pdfs = [f for f in os.listdir(d) if f.lower().endswith(".pdf")]
        xmls = [f for f in os.listdir(d) if f.lower().endswith(".xml")]
        if pdfs and not xmls:
            out.append({"settle": settle, "dir": d,
                        "pdf": os.path.join(d, sorted(pdfs)[0])})
            return True
        return False

    for d in sorted(os.listdir(root)):
        p = os.path.join(root, d)
        if not os.path.isdir(p):
            continue
        if _collect(p, d):
            continue
        for dd in sorted(os.listdir(p)):
            q = os.path.join(p, dd)
            if os.path.isdir(q):
                _collect(q, dd)
    return out


def find_zip(settle, month, subject="供应商"):
    """按包名找交付 zip：优先 报销/{subject}，其次 {月}/{subject}（平铺暂存）。"""
    root = C.attach_supplier_root(month, subject=subject)
    cands = [
        os.path.join(root, settle + ".zip"),
        os.path.join(os.path.dirname(root), settle + ".zip"),
    ]
    for c in cands:
        if os.path.isfile(c):
            return c
    return None


def ledger_invoice_map():
    """台账：发票号 → 归档路径末段目录名。"""
    import openpyxl
    if not os.path.exists(at.XLSX):
        return {}
    wb = openpyxl.load_workbook(at.XLSX, read_only=True)
    ws = wb[at.SHEET]
    idx = at.build_index(ws)
    c_no, c_path = idx.get("关联发票号"), idx.get("归档路径")
    if c_no is None or c_path is None:
        return {}
    m = {}
    for r in range(2, ws.max_row + 1):
        no = ws.cell(r, c_no).value
        path = ws.cell(r, c_path).value
        if not no or not path:
            continue
        seg = [s for s in re.split(r"[\\/]+", str(path).strip()) if s]
        if seg:
            m[str(no).strip()] = seg[-1]
    wb.close()
    return m


def decode_qr(img_path):
    """qr-decode.py 会先打印 [via]/[GATE] 两行诊断，URL 不在首行——必须逐行找 http。"""
    r = subprocess.run([CV2_PY, QR_DECODE, img_path], capture_output=True, text=True)
    out = (r.stdout or "").strip()
    for line in out.splitlines():
        line = line.strip()
        if line.startswith("http"):
            return line, ""
    return None, (out or r.stderr or "")[-160:]


def _decode_image(img_path):
    url, err = decode_qr(img_path)
    if not url:
        return None, None, err
    mm = INVOICE_NO_RE.search(url)
    if not mm:
        return None, None, "链接无发票号: %s" % url[:60]
    return mm.group(1), url, ""


def _scan_staging_pool(errors):
    """暂存池：把 暂存/ 下所有图片解码成 {发票号: url}。归属由台账反查，不靠文件名。
    zip 已被清理时这是唯一入口（哈希名图片无法从文件名判断属于哪包）。"""
    pool = {}
    if not os.path.isdir(C.STAGING_DIR):
        return pool
    for f in sorted(os.listdir(C.STAGING_DIR)):
        if not f.lower().endswith(IMG_EXTS):
            continue
        no, url, err = _decode_image(os.path.join(C.STAGING_DIR, f))
        if no:
            pool[no] = url
        else:
            errors.append(("暂存/" + f, err))
    return pool


def build_plan(missing, month, errors, subject="供应商"):
    ledger = ledger_invoice_map()
    plan = []
    pool = None
    for item in missing:
        settle = item["settle"]
        z = find_zip(settle, month, subject)
        no_url = []
        if z:
            tmp = tempfile.mkdtemp(prefix="fillxml_")
            try:
                with zipfile.ZipFile(z) as zf:
                    imgs = [n for n in zf.namelist()
                            if n.lower().endswith(IMG_EXTS) and not n.endswith("/")]
                    if not imgs:
                        errors.append((settle, "zip 内无二维码图片"))
                        continue
                    for n in imgs:
                        dst = os.path.join(tmp, os.path.basename(n))
                        with zf.open(n) as src, open(dst, "wb") as f:
                            shutil.copyfileobj(src, f)
                        no, url, err = _decode_image(dst)
                        if no:
                            no_url.append((no, url))
                        else:
                            errors.append((settle, "二维码解码失败: %s" % err))
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
        else:
            if pool is None:
                pool = _scan_staging_pool(errors)
            no_url = list(pool.items())

        hit = False
        for no, url in no_url:
            owner = ledger.get(no)
            if owner is None:
                # 台账无此号：可能未落库或已作废，不猜
                if z:
                    errors.append((settle, "发票号 %s 台账无记录，跳过" % no))
                continue
            if owner != settle:
                continue          # 该图属于别的包，静默跳过（池里本来就有别包的图）
            plan.append({"invoice_no": no, "url": url, "settle": settle,
                         "dir": item["dir"], "pdf": item["pdf"]})
            print("  [计划] %-34s %s  (来源=%s)" % (settle[:32], no, "zip" if z else "暂存池"))
            hit = True
        if not hit and not z:
            errors.append((settle, "暂存池中无归属该包的二维码图（或未落台账）"))
    return plan


def xml_facts(xml_bytes):
    """从真 XML 松取 销方 / 含税合计（字段名各平台略有差异，宽松匹配）。"""
    txt = xml_bytes.decode("utf-8", "ignore")
    seller = ""
    m = re.search(r"<SellerName>(.*?)</SellerName>", txt, re.S)
    if m:
        seller = m.group(1).strip()
    total = None
    for pat in (r"TotalTax[-_]?[Ii]ncludedAmount>([\d.]+)<", r"TotalTaxIncludedAmount>([\d.]+)<"):
        m = re.search(pat, txt)
        if m:
            total = float(m.group(1)); break
    return seller, total


def apply_plan(plan, batch=5):
    ok, fail = [], []
    for i in range(0, len(plan), batch):
        chunk = plan[i:i + batch]
        dl = tempfile.mkdtemp(prefix="fillxml_dl_")
        urls = [c["url"] for c in chunk]
        r = subprocess.run([PY, EDGE_FETCH, "--urls", ",".join(urls), "--dir", dl, "--tool", "auto"],
                           capture_output=True, text=True, encoding="utf-8", errors="ignore")
        if r.returncode != 0:
            for c in chunk:
                fail.append((c["settle"], "下载失败: " + ((r.stdout or r.stderr or "")[-160:])))
            shutil.rmtree(dl, ignore_errors=True); continue
        for c in chunk:
            xmls = [f for f in os.listdir(dl) if f.lower().endswith((".xml.zip", ".xml"))]
            hit = None
            for f in xmls:
                p = os.path.join(dl, f)
                if f.lower().endswith(".zip"):
                    try:
                        z = zipfile.ZipFile(p)
                        inner = [n for n in z.namelist() if n.lower().endswith(".xml")]
                        if inner:
                            raw = z.read(sorted(inner)[0]); z.close()
                            if c["invoice_no"] in raw.decode("utf-8", "ignore"):
                                hit = (raw, f); break
                        z.close()
                    except Exception:
                        pass
                else:
                    raw = open(p, "rb").read()
                    if c["invoice_no"] in raw.decode("utf-8", "ignore"):
                        hit = (raw, f); break
            if not hit:
                fail.append((c["settle"], "已下载但未取到该发票号对应 XML")); continue
            stem = os.path.splitext(os.path.basename(c["pdf"]))[0]
            dst = os.path.join(c["dir"], stem + ".xml")
            seller, total = xml_facts(hit[0])
            # 顺带校验：XML 与已归档 PDF 文件名（¥金额+销方）一致才落位
            amt = re.search(r"¥([\d.]+)", stem)
            if amt and total is not None and abs(float(amt.group(1)) - total) > 0.01:
                fail.append((c["settle"], "金额不符：PDF名 ¥%s vs XML %.2f，未覆盖" % (amt.group(1), total))); continue
            if seller and seller not in stem:
                fail.append((c["settle"], "销方不符：PDF名%s vs XML %s，未覆盖" % (stem, seller))); continue
            with open(dst, "wb") as f:
                f.write(hit[0])
            ok.append((c["settle"], os.path.basename(dst), seller, total))
        shutil.rmtree(dl, ignore_errors=True)
    return ok, fail


def main():
    args = sys.argv[1:]
    month = None
    explicit, do_apply, batch, subject = None, False, 5, "供应商"
    for i, a in enumerate(args):
        if a == "--month":
            month = args[i + 1]
        elif a == "--invoice-root":
            explicit = args[i + 1]
        elif a == "--subject":
            subject = args[i + 1]
        elif a == "--apply":
            do_apply = True
        elif a == "--batch":
            batch = int(args[i + 1])
    if not month:
        print("[E] 需要 --month <月份>"); return 2

    root = invoice_root(month, explicit, subject)
    if not os.path.isdir(root):
        print("[E] 发票科目目录不存在: %s" % root); return 2
    missing = scan_missing(root)

    print("=== 缺 XML 的目标目录 %d 个（科目=%s 根=%s）===" % (len(missing), subject, root))
    for m in missing:
        print("  - %s" % m["settle"])
    if not missing:
        return 0

    print("=== 解码 + 台账核对 ===")
    errors = []
    plan = build_plan(missing, month, errors, subject)
    for s, e in errors:
        print("  [跳过] %-30s %s" % (s[:28], e))
    print("=== 可补 %d 张；模式=%s ===" % (len(plan), "APPLY" if do_apply else "PREVIEW"))
    if not do_apply:
        print("\n[dry-run] 未联网。确认后加 --apply 执行下载与落位。")
        return 0 if plan else 1

    ok, fail = apply_plan(plan, batch)
    print("=== 结果 ===")
    for s, name, seller, total in ok:
        print("  [OK]   %-32s %s  (销方=%s 含税=%.2f)" % (s[:30], name, seller, total))
    for s, e in fail:
        print("  [FAIL] %-32s %s" % (s[:30], e))
    print("补成 %d / 失败 %d / 计划 %d" % (len(ok), len(fail), len(plan)))
    return 0 if not fail else 1


if __name__ == "__main__":
    sys.exit(main())
