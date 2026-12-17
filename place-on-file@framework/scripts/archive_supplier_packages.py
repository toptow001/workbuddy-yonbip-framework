# -*- coding: utf-8 -*-
"""archive_supplier_packages.py — 供应商结算包批量归档编排器（place-on-file）
========================================================================
把"解压→删审核表页→移出库单→提取发票元数据→归档发票→批量落库→清理"
合并为一条串行流水线，消除每包重复的零散动作。

关键设计：
- 单一月份源：P0 锁定的 MONTH 同时驱动主附件目录与发票目录，杜绝"发票按开票日期另取月份"。
- 结算单审核表页：先识别后删除。文本层 PDF 自动检测；**纯扫描件文字检测必然失效**
  （SE-20260913-001 / SE-20261012-003）→ 自动渲染到 scripts/.audit_review/ 并打印
  [AUDIT-SCAN] 提示，须视觉定位「计量结算支付审核表」页后用 clean-pages 子命令删。
- 发票获取：默认用压缩包内本地 PDF 正本（SE-20260806-003）；--browser 时改用
  sichuan-invoice-fetch.js 单标签下载（R-POF-001）。
- 发票 XML 落位：下载/包内的 .xml.zip（OFD/ZIP 包）**解压出真 XML**，与 PDF 同前缀
  命名 `¥金额+销方.xml`；归档位不保存压缩包（SE-20261012-005）。
- 附件保留口径（按供应商类型分级 · 用户 2026-10-12 定规）：
    材料供应商（有入库单）   → 只留 结算单.pdf + 入库单.pdf；
    租赁供应商（无出入库单） → 只留 结算单.pdf 一个文件（「设备记录统计及费用」是
                                结算扫描件内页，如义诚结算单 p3，不单独存 xls）；
    专业分包 / 劳务分包      → 只留 结算单.pdf。
  询价资料、支付申请表 docx、考勤记录表、xls/xlsx 等一律移暂存；二维码图/包内发票原件 PDF 移暂存。
- 设备租赁类包（无发票，SE-20260913-001）：打印 [EQUIP-LEASE] 提示——不建 1发票
  目录、不落台账、不制单。
- 台账：收集全部行后【一次】batch 写入；清理：每包移非附件到暂存（一次扫描）。

调用：
  # 试运行（解压到临时目录、仅打印计划，不写台账/不落盘真实归档）
  python archive_supplier_packages.py --zips z1.zip z2.zip --month 八月 --dry-run

  # 正式归档
  python archive_supplier_packages.py --zips z1.zip z2.zip --month 八月 --payer <报销人姓名>
  #   默认 --fill-xml：包内有本地发票 PDF 时，仍按包内二维码图补下载 XML（P4 硬性要求）。
  #   离线/无浏览器时用 --no-fill-xml 关闭；事后补票用 tools/fill_missing_xml.py。

  # 从目录批量（八月/原始zip目录）
  python archive_supplier_packages.py --dir <dir> --month 八月

  # 扫描件审核表页：渲染供视觉定位（自动触发时也会打印此命令）
  python archive_supplier_packages.py audit-pages "<结算单.pdf>" --settle <包名>
  # 视觉确认后删页（1-based，逗号分隔）
  python archive_supplier_packages.py clean-pages "<结算单.pdf>" --settle <包名> --pages 3
依赖：lib/common.py、archive_table.py（同目录）
"""
from runtime_config import cfg_get, cfg_dict
import sys
import os
import json
import re
import glob
import shutil
import tempfile
import subprocess
import argparse
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib.common import (
    unzip_strip_inner, classify_package_files, move_outbound_to_0,
    cleanup_package, extract_invoice_meta, clean_settlement_pdf,
    detect_audit_pages_text, abs_invoice_dir, MATERIALS_BASE,
    resolve_download_method, render_pdf_pages, attach_supplier_root,
)
import archive_table as at

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
TOOLS_DIR = os.path.join(SCRIPTS_DIR, "tools")
PY = sys.executable
QR_DECODE = os.path.join(TOOLS_DIR, "qr-decode.py")
SICHUAN_FETCH = os.path.join(TOOLS_DIR, "sichuan-invoice-fetch.js")
EDGE_FETCH = os.path.join(TOOLS_DIR, "edge_headed_fetch.py")
LEDGER_XLSX = at.XLSX
AUDIT_REVIEW_DIR = os.path.join(SCRIPTS_DIR, ".audit_review")


def _parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", nargs="?", default=None,
                    help="子命令: audit-pages（渲染扫描件结算单供视觉定位）/ clean-pages（删审核表页）")
    ap.add_argument("pdf", nargs="?", default=None, help="结算单 PDF 路径（子命令用）")
    ap.add_argument("--settle", default=None, help="包名（渲染目录命名用，缺省取 PDF 文件名）")
    ap.add_argument("--pages", default=None, help="clean-pages: 要删的页号（1-based，逗号分隔）")
    ap.add_argument("--zips", nargs="+", help="zip 路径列表")
    ap.add_argument("--dir", help="含 zip 的目录（批量）")
    ap.add_argument("--month", default="八月", help="归档月份（单一来源）")
    ap.add_argument("--payer", default=cfg_get("user_name", "报销人"), help="报销人员")
    ap.add_argument("--dry-run", action="store_true", help="仅生成计划，不写台账/不落盘")
    ap.add_argument("--browser", action="store_true", help="用单标签浏览器下载发票（默认用本地PDF）")
    ap.add_argument("--fill-xml", dest="fill_xml", action="store_true", default=True,
                    help="包内已有发票 PDF 时，仍按包内二维码图补下载 XML（默认开）")
    ap.add_argument("--no-fill-xml", dest="fill_xml", action="store_false",
                    help="关闭补 XML：只归档本地 PDF，不联网")
    ap.add_argument("--submap", help="可选 settle名->发票子文件夹 JSON，缺省用 settle 名")
    ap.add_argument("--subject", default="供应商",
                    help="科目目录名，默认 供应商；同月第二批结算用 供应商2")
    return ap.parse_args()


def _list_zips(args):
    zips = []
    if args.zips:
        zips += args.zips
    if args.dir:
        for n in os.listdir(args.dir):
            if n.lower().endswith(".zip"):
                zips.append(os.path.join(args.dir, n))
    return sorted(zips)


def _subfolder_for(settle, submap):
    if submap and settle in submap:
        return submap[settle]
    return settle


def _is_scanned_pdf(path):
    """纯扫描件（无文字层）判定：全页文字总量 < 50 字符。"""
    import fitz
    try:
        doc = fitz.open(path)
        tl = sum(len(pg.get_text().strip()) for pg in doc)
        doc.close()
        return tl < 50
    except Exception:
        return False


def _render_audit_pages(pdf, settle):
    """渲染扫描件结算单到 scripts/.audit_review/<settle>/，返回目录（供视觉定位审核表页）。"""
    out = os.path.join(AUDIT_REVIEW_DIR, (settle or os.path.splitext(os.path.basename(pdf))[0]))
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out, exist_ok=True)
    render_pdf_pages(pdf, out, dpi=100)
    return out


def _place_invoice_xml(src, dst):
    """发票 XML 落位：.xml.zip（OFD/ZIP 包）解压出内层真 XML 写 dst；.xml 直接复制。
    归档位不保存压缩包（SE-20261012-005）。"""
    if src.lower().endswith(".zip"):
        try:
            z = zipfile.ZipFile(src)
            inner = [n for n in z.namelist() if n.lower().endswith(".xml")]
            if inner:
                with open(dst, "wb") as f:
                    f.write(z.read(sorted(inner)[0]))
                z.close()
                return True
            z.close()
        except Exception as e:
            print("[xml] 解压失败: %s (%s)" % (src, e))
            return False
    else:
        shutil.copy2(src, dst)
        return True


def _meta_from_xml(xml_path):
    """从发票 XML（含 .xml.zip 内层）取票面：销方 / 价税合计 / 发票号 / 开票日期。
    用于「交付页只给 XML、没给 PDF」的场景，避免整包被判无票（FE-20261210-001 姊妹修复）。"""
    try:
        if xml_path.lower().endswith(".zip"):
            z = zipfile.ZipFile(xml_path)
            inner = [n for n in z.namelist() if n.lower().endswith(".xml")]
            if not inner:
                z.close(); return None
            raw = z.read(sorted(inner)[0]); z.close()
        else:
            raw = open(xml_path, "rb").read()
    except Exception as e:
        print("[xml] 读取失败: %s (%s)" % (xml_path, e)); return None
    txt = raw.decode("utf-8", "ignore")

    def _pick(*pats):
        for p in pats:
            m = re.search(p, txt, re.S)
            if m:
                return m.group(1).strip()
        return None

    seller = _pick(r"<SellerName>(.*?)</SellerName>") or ""
    no = _pick(r"<EIid>(.*?)</EIid>", r"<InvoiceNo>(.*?)</InvoiceNo>")
    total_s = _pick(r"TotalTax[-_]?[Ii]ncludedAmount>([\d.]+)<", r"<TotalTaxIncludedAmount>([\d.]+)<")
    date_s = _pick(r"<IssueTime>(.*?)</IssueTime>", r"<RequestTime>(.*?)</RequestTime>")
    total = float(total_s) if total_s else None
    date = date_s[:10].replace("/", "-") if date_s else None
    if not seller and total is None:
        return None
    return {"seller": seller, "total": total, "invoice_no": no, "invoice_date": date}


def build_plan(zips, month, payer, browser, submap, dry_run, fill_xml=True, subject="供应商"):
    """对每个 zip 生成归档计划。dry_run 时解压到临时目录并清理。"""
    plans = []
    for z in zips:
        settle = os.path.splitext(os.path.basename(z))[0]
        # 解压目标：正式=真实主目录；dry_run=临时
        if dry_run:
            work = tempfile.mkdtemp(prefix="arc_dry_")
        else:
            work = os.path.join(attach_supplier_root(month, subject=subject), settle)
            os.makedirs(work, exist_ok=True)
        unzip_strip_inner(z, work)
        cl = classify_package_files(work)

        # 结算单审核表页检测（先识别后删）
        audit_pages = []
        scan_review = []
        for sp in cl["settlement"]:
            p = os.path.join(work, sp)
            rem0 = detect_audit_pages_text(p)
            if rem0:
                audit_pages.append((sp, [i + 1 for i in rem0]))
            elif _is_scanned_pdf(p):
                # 扫描件：文字检测必然失效（audit_pages=[] 不代表无审核表页）→
                # 渲染供视觉定位（SE-20260913-001 / SE-20261012-003），不擅自删
                review_dir = _render_audit_pages(p, settle)
                scan_review.append((sp, review_dir))
                print("[AUDIT-SCAN] %s 结算单为扫描件（无文字层），文字检测不适用；已渲染至 %s" % (sp, review_dir))
                print("             须视觉定位「计量结算支付审核表」页后执行: python archive_supplier_packages.py clean-pages \"%s\" --settle %s --pages <页号>" % (p, settle))
        if not dry_run:
            for sp, pages in audit_pages:
                clean_settlement_pdf(os.path.join(work, sp), pages)

        # 发票获取（2026-12-10 修复 FE-20261210-001/002：PDF 与 XML **不互斥**）
        #   ① 本地 PDF 正本优先（票面数据来源）；
        #   ② 只要包内有二维码图，就再走一次下载**补 XML**——即便 PDF 已存在。
        #      原实现是 if/elif 互斥，有 PDF 就永不进下载分支，导致「PDF 已归档、
        #      XML 长期缺失」，而 P4 命名规范与 P5.9/P5.10 都要求同名 XML。
        invoice_src = None
        invoice_xml = None
        meta = None
        if cl["invoice_pdf"]:
            invoice_src = os.path.join(work, cl["invoice_pdf"][0])
            meta = extract_invoice_meta(invoice_src)
        want_xml = fill_xml and bool(cl["qr"])
        if (browser or want_xml) and cl["qr"]:
            # 解码二维码并单标签下载（真实运行才执行；dry_run 仅占位）
            if not dry_run:
                if meta is not None:
                    print("[XML-FILL] %s 已有本地发票 PDF，按包内二维码补下载 XML" % settle)
                m2, pdf2, xml2 = _browser_download(cl["qr"], work, month, settle)
                if meta is None and m2:
                    meta, invoice_src = m2, pdf2
                if xml2:
                    invoice_xml = xml2
                elif meta is not None:
                    print("[XML-FILL][WARN] %s 未取到 XML（下载器无返回），仅落 PDF" % settle)
        # 交付页只给 XML（无 PDF）时，从 XML 反推票面，保证仍能命名/落库
        if meta is None and invoice_xml:
            meta = _meta_from_xml(invoice_xml)
            if meta:
                print("[xml] %s 票面取自 XML（交付页无 PDF）：销方=%s 价税合计=%s"
                      % (settle, meta.get("seller"), meta.get("total")))
        if meta is None:
            # 设备租赁类包（无发票，SE-20260913-001）：不建发票目录、不落台账、不制单
            print("[EQUIP-LEASE] %s 无发票（设备租赁类口径）：不建 1发票 目录、不落台账、不待制单；附件按分级口径保留" % settle)
        # 供应商类型判定（附件保留分级 · 用户 2026-10-12 定规）：
        #   有入库单 → 材料供应商；无入库单但含设备记录统计/租赁/汇总 → 租赁供应商；
        #   其余（无出入库单、无设备记录统计）→ 专业分包/劳务分包。
        other_files = cl.get("other", []) + cl.get("pay_apply_docx", [])
        if cl.get("inbound"):
            vendor_type = "材料供应商"
        elif any(("设备记录统计" in f or "租赁" in f or "汇总" in f) for f in other_files):
            vendor_type = "租赁供应商"
        else:
            vendor_type = "专业/劳务分包"
        sub = _subfolder_for(settle, submap)
        dest_dir = abs_invoice_dir(month, sub, subject=subject)
        if meta and meta.get("total"):
            fname = "¥%.2f%s.pdf" % (meta["total"], meta.get("seller", ""))
        else:
            fname = None

        plans.append({
            "settle": settle, "zip": z, "work": work, "vendor_type": vendor_type,
            "classify": cl, "audit_pages": audit_pages, "scan_review": scan_review,
            "invoice_meta": meta, "invoice_src": invoice_src, "invoice_xml": invoice_xml,
            "invoice_dest_dir": dest_dir, "invoice_filename": fname,
            "payer": payer, "month": month, "subject": subject,
            "ledger_row": _ledger_row(meta, month, sub, settle, payer, subject) if meta else None,
        })
        if dry_run:
            shutil.rmtree(work, ignore_errors=True)
    return plans


def _ledger_row(meta, month, sub, settle, payer, subject="供应商"):
    return {
        "价税合计": meta.get("total"),
        "归档日期": _today(),
        "发票日期": meta.get("invoice_date"),
        "报销人员": payer,
        "关联发票号": meta.get("invoice_no"),
        "归档路径": "1发票\\%s\\%s\\%s\\" % (month, subject, sub),
        "备注": "数电专票 销方=%s 购方=<公司全称> %s" % (meta.get("seller", ""), settle),
    }


def _today():
    import datetime
    return datetime.date.today().strftime("%Y-%m-%d")


def _resolve_short_url(u):
    """短链（如 t.17win.com/xxx、诺诺短链）不含发票号，直接交给下载器会报
    「Cannot navigate to invalid URL」，须先跟随 302 拿到带 token 的真实交付页。"""
    if re.search(r"2_\d{20}_", u):
        return u
    try:
        import urllib.request
        req = urllib.request.Request(u, method="HEAD")
        final = urllib.request.urlopen(req, timeout=20).geturl()
        if final and final != u:
            print("[browser] 短链解析 -> %s" % final[:90])
            return final
    except Exception as e:
        print("[browser] 短链解析失败(%s)，沿用原链接" % e)
    return u


def _browser_download(qr_files, work, month, settle):
    """解码二维码 -> 按链接类型解析下载工具 -> 单标签下载 -> 返回 (meta, pdf_path, xml_path)。
    xml_path 为下载的 .xml 或 .xml.zip（OFD/ZIP 包），落位时解压重命名（SE-20261012-005）。

    2026-12-10 加固（FE-20261210-001 / SE-20261210-001）：
      ① qr-decode.py 先打印 [via]/[GATE] 诊断行，URL 不在首行 → 逐行找 http；
      ② 短链先跟随 302 解析真实地址；
      ③ node 下载器依赖常驻 9222 端口，失败时回退 edge_headed_fetch.py（自带启 Edge、单标签）；
      ④ 允许「只有 XML 无 PDF」的交付页（17dz 类），不再整包丢弃。
    """
    urls = []
    for q in qr_files:
        out = subprocess.run([PY, QR_DECODE, os.path.join(work, q)], capture_output=True, text=True)
        for line in (out.stdout or "").splitlines():
            line = line.strip()
            if line.startswith("http"):
                urls.append(_resolve_short_url(line))
                break
    if not urls:
        return None, None, None
    # 解析下载工具（取首个可识别平台；多平台混包罕见，按首 URL 决定工具）
    method = resolve_download_method(urls[0])
    if method:
        tool = os.path.join(SCRIPTS_DIR, method["tool"])
        print("[browser] 链接类型=%s 工具=%s" % (method["host_pattern"], method["tool"]))
    else:
        tool = SICHUAN_FETCH  # 回退默认（保持原行为）
        print("[browser] 未识别平台，回退默认工具=%s" % os.path.basename(tool))
    dl_dir = os.path.join(work, "_dl")
    os.makedirs(dl_dir, exist_ok=True)
    js = subprocess.run(["node", tool, "--urls", ",".join(urls), "--dir", dl_dir],
                        capture_output=True, text=True)

    def _produced():
        return [f for f in os.listdir(dl_dir)
                if f.lower().endswith((".pdf", ".xml", ".xml.zip"))]

    if js.returncode != 0 or not _produced():
        print("[browser] node 下载器未产出（rc=%s），回退 edge_headed_fetch" % js.returncode)
        if os.path.isfile(EDGE_FETCH):
            fb = subprocess.run([PY, EDGE_FETCH, "--urls", ",".join(urls),
                                 "--dir", dl_dir, "--tool", "auto"],
                                capture_output=True, text=True, encoding="utf-8", errors="ignore")
            if fb.returncode != 0:
                print("[browser] 下载失败:", (fb.stderr or fb.stdout or "")[-400:])
                return None, None, None
        else:
            print("[browser] 下载失败:", (js.stderr or "")[-400:])
            return None, None, None
    pdfs = [f for f in os.listdir(dl_dir) if f.lower().endswith(".pdf")]
    xmls = [f for f in os.listdir(dl_dir) if f.lower().endswith((".xml", ".xml.zip"))]
    if not pdfs and not xmls:
        return None, None, None
    pdf_path = os.path.join(dl_dir, pdfs[0]) if pdfs else None
    xml_path = os.path.join(dl_dir, xmls[0]) if xmls else None
    meta = extract_invoice_meta(pdf_path) if pdf_path else None
    return meta, pdf_path, xml_path


def _already_in_ledger(invoice_no):
    import openpyxl
    if not os.path.exists(LEDGER_XLSX):
        return False
    wb = openpyxl.load_workbook(LEDGER_XLSX, read_only=True)
    ws = wb[at.SHEET]
    idx = at.build_index(ws)
    col = idx.get("关联发票号")
    for r in range(2, ws.max_row + 1):
        if ws.cell(r, col).value == invoice_no:
            return True
    return False


def apply_plan(plans, dry_run):
    """执行归档：移出库单、落发票、批量落库、清理。dry_run 仅打印。"""
    rows = []
    for p in plans:
        if dry_run:
            print(json.dumps({
                "settle": p["settle"], "month": p["month"],
                "vendor_type": p.get("vendor_type"),
                "audit_pages": p["audit_pages"],
                "invoice": p["invoice_meta"], "file": p["invoice_filename"],
                "dest": p["invoice_dest_dir"], "row": p["ledger_row"],
            }, ensure_ascii=False, indent=2))
            continue
        # 移出库单
        move_outbound_to_0(p["work"], p["settle"], p["month"], subject=p["subject"])
        # P5.7 空白页清理（用户 2026-10-12 定规）：入库单 + 已分离出库单的空白页。
        # 三重安全判定（无文字+无图+墨迹率<0.5%）才删；疑似页只报告不删（交人工确认）；
        # 删前自动备份 <pdf>.bak-blank-<ts>。
        out_root = os.path.join(attach_supplier_root(p["month"], subject=p["subject"]), "0出库", p["settle"])
        _rbp_sys_path_added = TOOLS_DIR not in sys.path
        if _rbp_sys_path_added:
            sys.path.insert(0, TOOLS_DIR)
        try:
            import remove_blank_pages as _rbp
            for pdf in (glob.glob(os.path.join(p["work"], "*入库单*.pdf"))
                        + glob.glob(os.path.join(out_root, "*出库单*.pdf"))):
                rb = _rbp.clean_blank_pages(pdf, apply=True)
                if rb["removed"]:
                    print("[BLANK-PAGE] %s 删除空白页 %s" % (os.path.basename(pdf), rb["removed"]))
                for no, nimg, ink in rb["suspected"]:
                    print("[BLANK-PAGE][疑似-未动] %s 第%d页 无文字但 图=%d 墨迹率=%.4f → 请人工确认后再处理"
                          % (os.path.basename(pdf), no, nimg, ink))
        finally:
            if _rbp_sys_path_added and TOOLS_DIR in sys.path:
                sys.path.remove(TOOLS_DIR)
        # 落发票：PDF 正本与 XML 各自独立落位（只有 XML 的交付页也要能落 XML）
        xsrc = p.get("invoice_xml")
        if p["invoice_filename"] and (p["invoice_src"] or xsrc):
            os.makedirs(p["invoice_dest_dir"], exist_ok=True)
            if p["invoice_src"]:
                shutil.copy2(p["invoice_src"],
                             os.path.join(p["invoice_dest_dir"], p["invoice_filename"]))
            if xsrc and os.path.isfile(xsrc):
                xml_name = os.path.splitext(p["invoice_filename"])[0] + ".xml"
                xml_dst = os.path.join(p["invoice_dest_dir"], xml_name)
                if _place_invoice_xml(xsrc, xml_dst):
                    print("[xml] %s -> %s" % (os.path.basename(xsrc), xml_name))
        # 收集台账行（去重）
        if p["ledger_row"] and not _already_in_ledger(p["ledger_row"]["关联发票号"]):
            rows.append(p["ledger_row"])
        # 清理非附件到暂存（附件保留口径 · 用户 2026-10-12 定规，按供应商类型分级）：
        #   材料供应商（有入库单）      ：只留 结算单.pdf + 入库单.pdf（出库单已移 0出库/）
        #   租赁供应商（无出入库单）    ：只留 结算单.pdf 一个文件——「设备记录统计及费用」
        #                                 是结算扫描件内页（如义诚结算单 p3），不单独存 xls
        #   专业分包 / 劳务分包         ：只留 结算单.pdf
        # 询价资料、支付申请表 docx、考勤记录表、xls/xlsx 表格等一律移暂存。
        vendor_type = p.get("vendor_type", "材料供应商")
        def keep(f, _vt=vendor_type):
            fl = f.lower()
            if _vt == "材料供应商":
                return fl.endswith(".pdf") and ("结算" in f or "入库" in f)
            # 租赁 / 专业分包 / 劳务分包：只保存结算单 PDF
            return fl.endswith(".pdf") and "结算" in f
        print("[ATTACH-KEEP] %s 判定为 %s：附件只保留 %s" % (
            p["settle"], vendor_type,
            "结算单+入库单" if vendor_type == "材料供应商"
            else ("结算单PDF（设备记录统计及费用为结算扫描件内页，不单独存xls）" if vendor_type == "租赁供应商"
                  else "结算单")))
        cleanup_package(p["work"], keep)

    if not dry_run and rows:
        # 一次批量写入
        cmd = [PY, os.path.join(SCRIPTS_DIR, "archive_table.py"), "batch", "--data", json.dumps(rows, ensure_ascii=False)]
        r = subprocess.run(cmd, capture_output=True, text=True)
        print("[ledger] batch 写入 %d 行：%s" % (len(rows), r.stdout[-400:] + r.stderr[-400:]))
    return rows


def _cmd_audit(args):
    """audit-pages / clean-pages 子命令：扫描件结算单审核表页视觉定位与删除
    （SE-20260913-001 / SE-20261012-003 固化为代码入口）。"""
    if not args.pdf or not os.path.isfile(args.pdf):
        print("[E] 请提供结算单 PDF 路径")
        return 2
    settle = args.settle or os.path.splitext(os.path.basename(args.pdf))[0]
    if args.command == "audit-pages":
        review_dir = _render_audit_pages(args.pdf, settle)
        print("已渲染 %d 页 -> %s" % (
            len([f for f in os.listdir(review_dir) if f.endswith(".png")]), review_dir))
        print("请逐页目视定位「计量结算支付审核表」页（注意：审核表不一定在末尾，勿机械删末页），")
        print("确认后执行: python archive_supplier_packages.py clean-pages \"%s\" --settle %s --pages <页号>" % (args.pdf, settle))
        return 0
    if args.command == "clean-pages":
        if not args.pages:
            print("[E] clean-pages 需要 --pages <页号，逗号分隔>")
            return 2
        try:
            pages = [int(x) for x in re.split(r"[,，]", args.pages) if x.strip()]
        except ValueError:
            print("[E] --pages 解析失败，应为 1-based 页号，逗号分隔")
            return 2
        # 删前备份到审查目录（可回退）
        review_dir = os.path.join(AUDIT_REVIEW_DIR, settle)
        os.makedirs(review_dir, exist_ok=True)
        shutil.copy2(args.pdf, os.path.join(review_dir, os.path.basename(args.pdf) + ".bak"))
        removed = clean_settlement_pdf(args.pdf, pages_to_remove=pages)
        print("已删除页 %s（备份: %s）" % (removed, os.path.join(review_dir, os.path.basename(args.pdf) + ".bak")))
        shutil.rmtree(review_dir, ignore_errors=True)
        return 0
    print("[E] 未知子命令: %s" % args.command)
    return 2


def main():
    args = _parse_args()
    if args.command in ("audit-pages", "clean-pages"):
        return _cmd_audit(args)
    zips = _list_zips(args)
    if not zips:
        print("[E] 未找到任何 zip"); return 2
    submap = json.load(open(args.submap, encoding="utf-8")) if args.submap else {}
    plans = build_plan(zips, args.month, args.payer, args.browser, submap, args.dry_run, args.fill_xml, args.subject)
    print("=== 计划 %d 个包（month=%s, dry_run=%s）===" % (len(plans), args.month, args.dry_run))
    apply_plan(plans, args.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
