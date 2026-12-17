# -*- coding: utf-8 -*-
"""
材料耗用分配表编制（place-on-file · P5.9）

一条命令从「已归档的出库单 + 发票」生成《材料耗用分配表》工作簿：
    一张 sheet = 一个结算包 × 一种去向（一般 / 安全 / 科技）
    sheet 顺序 = 0出库 目录的归档顺序
    sheet 名   = 结算包名去掉结算日期 + 去向后缀

去向与落格（唯一真相，来自母本版式）：
    一般材料  → K6  合同履约成本 / 工程部 / 建工材料       金额取对应发票不含税
    安全文明  → J12 专项储备 / 劳务班组 / 劳保及安全用品   金额取安全文明施工出库单不含税
    科技研发  → K9  研发业务-费用化 / 工程部 / 建工材料    金额取科技研发出库单不含税
    钢筋例外  → K6  不论一般/科技，一律取出库单不含税（用户 2026-11-17 口径）

子命令：
    scan    只扫描分类与金额，打印/输出 JSON，不写盘
    plan    打印将生成的 sheet 清单（表格）
    apply   生成工作簿（五道门禁）
    verify  对已生成工作簿做回读校验
    auto    scan → plan → apply → verify 一条龙

退出码（供调用方 fail-closed 判定）：
    0 成功 / 2 经验门未过 / 3 回滚 / 4 数据门 / 5 形态门
"""
from runtime_config import cfg_get, cfg_dict
import argparse
import json
import os
import re
import sys
import zipfile
import io
import shutil
from datetime import datetime

SKILL = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(SKILL, "scripts"))

DESKTOP = os.path.join(os.path.expanduser("~"), "Desktop")
MAT = os.path.join(DESKTOP, "<归档根>")
INV_ROOT = os.path.join(MAT, "1发票")
REIMB_ROOT = os.path.join(MAT, "2报销单", "供应商")

# 去向 → (落格, 后缀, 说明)
DEST = {
    "normal": ("K6", "", "一般材料"),
    "safe": ("J12", "（安全）", "安全文明施工"),
    "tech": ("K9", "（科技）", "科技研发"),
}
LOC_A = cfg_dict("locations").get("loc_a", "<地点A>")
LOC_B = cfg_dict("locations").get("loc_b", "<地点B>")
# 「结算日期(?:结算)?」+ 可选的尾部状态标注（2026-12 起目录名带「（红圈已录入）」），
# 统一去掉 → sheet 名与十一月同风格（成诚成品防护 / （安全）），不把状态标记写进账名。
DATE_SUFFIX = re.compile(r"\d{4}\.\d{1,2}\.\d{1,2}(?:结算)?\s*(?:（红圈已录入）|\(红圈已录入\))?\s*$")


def explorer_sorted(names):
    """按 Windows 资源管理器（zh-CN）顺序排序，保证 sheet 序与归档目录一致。

    资源管理器用 StrCmpLogicalW 做自然排序（数字按数值比、中文按拼音），
    与 os.listdir / sorted 的码点序不同（如「<供应商前缀>供应链」在「<供应商前缀>贸易」前、
    「2026.8.22」不因 8 < 10 的字符串比较而错位）。非 Windows 退化为码点序。
    """
    try:
        import ctypes
        from functools import cmp_to_key
        _cmp = ctypes.windll.shlwapi.StrCmpLogicalW
        _cmp.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
        _cmp.restype = ctypes.c_int
        return sorted(names, key=cmp_to_key(_cmp))
    except Exception:
        return sorted(names)

EXIT_GATE = 2
EXIT_ROLLBACK = 3
EXIT_DATA = 4
EXIT_FORM = 5
EXIT_LOCK = 6


def die(code, msg):
    print(f"[BLOCK] {msg}")
    sys.exit(code)


def log(tag, msg):
    print(f"[{tag}] {msg}")


# ---------------------------------------------------------------- 路径定位

def supplier_base(month):
    """定位 {月}/ 下的科目根，兼容「老布局（有 报销 层）」与「平铺布局」。"""
    base = os.path.join(REIMB_ROOT, month)
    if not os.path.isdir(base):
        die(EXIT_FORM, f"月份目录不存在：{base}")
    for cand in (os.path.join(base, "报销"), base):
        if os.path.isdir(cand):
            return cand
    return base


def out_root(month):
    root = supplier_base(month)
    for cand in (os.path.join(root, "供应商", "0出库"), os.path.join(root, "0出库")):
        if os.path.isdir(cand):
            return cand
    die(EXIT_FORM, f"未找到 0出库 目录（{root}）")


def inv_dir(month, pkg):
    """发票目录：供应商/备用金采购 两路都找。"""
    for sub in ("供应商", "备用金采购"):
        p = os.path.join(INV_ROOT, month, sub, pkg)
        if os.path.isdir(p):
            return p
    return None


# ---------------------------------------------------------------- 取数

def _open_invoice_xml(xf):
    """解析发票 XML，兼容 OFD/ZIP 误命名 .xml。"""
    import xml.etree.ElementTree as ET
    try:
        return ET.parse(xf).getroot()
    except Exception:
        pass
    try:
        z = zipfile.ZipFile(xf)
        inner = [n for n in z.namelist() if n.lower().endswith(".xml")]
        if not inner:
            return None
        return ET.fromstring(z.read(sorted(inner)[0]))
    except Exception:
        return None


_KIND_CACHE = {}


def invoice_kind(d, fname):
    """判定单张发票票种：专用发票 / 普通发票。看同名 PDF 抬头（XML 里 GeneralOrSpecialVAT 为空）。

    普通发票不能抵扣进项，材料成本按**含税**入账（用户 2026-11-18 口径）。
    """
    stem = os.path.splitext(fname)[0]
    key = (d, stem)
    if key in _KIND_CACHE:
        return _KIND_CACHE[key]
    kind = "专票"
    p = os.path.join(d, stem + ".pdf")
    if os.path.exists(p):
        try:
            import fitz
            t = fitz.open(p)[0].get_text()[:800]
            if "普通发票" in t:
                kind = "普票"
        except Exception:
            pass
    _KIND_CACHE[key] = kind
    return kind


def _fallback_invoice_dir(month, pkg):
    """按金额挑票（2026-12 备用金采购新形态：发票目录按品名合并「连墙件胶套」放两张票
    ¥750 / ¥1500，报销侧按金额拆两个包「连墙件胶套750 / 连墙件胶套1500」）。
    包名尾部数字=金额 → 找同前缀发票目录 + 只取文件名含 `¥{金额}.` 的那张。"""
    m = re.match(r"^(.*?)(\d+(?:\.\d+)?)$", pkg.strip())
    if not m:
        return None, None
    prefix, amt = m.group(1), m.group(2)
    for sub in ("备用金采购", "供应商"):
        d = os.path.join(INV_ROOT, month, sub, prefix)
        if os.path.isdir(d):
            return d, amt
    return None, None


def invoice_no_tax(month, pkg):
    """结算包对应发票**入账金额**：专票取不含税、普票取含税；排除作废票。

    返回 (amount, files, err, basis) —— basis 说明是否含普票。
    """
    d = inv_dir(month, pkg)
    only_amt = None
    if not d:
        d, only_amt = _fallback_invoice_dir(month, pkg)
        if not d:
            return None, [], f"未找到发票目录：{pkg}", ""
    total = 0.0
    used, bad = [], []
    general = 0
    for f in sorted(os.listdir(d)):
        if not f.lower().endswith(".xml") or "作废" in f:
            continue
        if only_amt and ("¥%s." % only_amt) not in f:
            continue
        root = _open_invoice_xml(os.path.join(d, f))
        if root is None:
            bad.append(f)
            continue
        tag = "TotalAmWithoutTax" if invoice_kind(d, f) == "专票" else "TotalTax-includedAmount"
        el = root.find(".//" + tag)
        if el is None or not el.text:
            bad.append(f)
            continue
        total += float(el.text)
        used.append(f)
        if tag != "TotalAmWithoutTax":
            general += 1
    if not used:
        return None, bad, f"{pkg} 无可用发票 XML", ""
    basis = f"普票含税×{general}" if general else ""
    return round(total, 2), used, (f"解析失败 {bad}" if bad else None), basis


FALLBACK_USED = []          # 记录有多少处改从备份原件取数（供汇报）


def backup_candidate(pdf):
    """出库单已换成手签扫描件（无文字层）时，回退到 _backup_出库单原件文字层_* 下的同名原件。

    归档路径：<月>/报销/供应商/0出库/<结算包>/<文件>.pdf
    备份路径：<月>/_backup_出库单原件文字层_YYYYMMDD/<结算包>/<文件>.pdf
    """
    parts = os.path.normpath(pdf).split(os.sep)
    if "0出库" not in parts:
        return None
    i = parts.index("0出库")
    rel = parts[i + 1:]
    out_dir = os.sep.join(parts[: i + 1])          # .../供应商/0出库
    # 备份目录可能在 0出库 之上任意一层（如 <月>/_backup_出库单原件文字层_YYYYMMDD）
    probe = out_dir
    for _ in range(4):
        probe = os.path.dirname(probe)
        if not probe or probe == os.path.dirname(probe):
            break
        try:
            cands = [d for d in os.listdir(probe) if d.startswith("_backup_出库单原件")]
        except OSError:
            cands = []
        for d in sorted(cands, reverse=True):
            c = os.path.join(probe, d, *rel)
            if os.path.exists(c):
                return c
    return None


def receipt_no_tax(pdf):
    """出库单无税金额（复用核对脚本的成熟抽取器；扫描件自动回退备份原件）。"""
    try:
        from verify_material_receipts import extract_receipt
    except Exception as e:
        die(EXIT_FORM, f"无法加载抽取器 verify_material_receipts：{e}")
    r = extract_receipt(pdf)
    if r.get("scanned"):
        alt = backup_candidate(pdf)
        if not alt:
            return None, "扫描件无文字层（且找不到备份原件）"
        r2 = extract_receipt(alt)
        if r2.get("total_exact") is None:
            return None, f"扫描件无文字层，备份原件也取不到合计（{os.path.basename(alt)}）"
        FALLBACK_USED.append((os.path.basename(pdf), os.path.basename(os.path.dirname(alt))))
        log("FALLBACK", f"{os.path.basename(pdf)} 为扫描件，改取备份原件 {os.path.basename(alt)}")
        return round(r2["total_exact"], 2), None
    if r.get("total_exact") is None:
        return None, "未抽到合计"
    return round(r["total_exact"], 2), None


def receipt_gross(pdf):
    """出库单**含税**金额（普票包口径）：逐行含税列加总；扫描件同样回退备份原件。

    普票不得抵扣，出入库单与分配表都按含税入账（用户 2026-11-23 口径）。
    """
    try:
        from verify_material_receipts import extract_receipt
    except Exception as e:
        die(EXIT_FORM, f"无法加载抽取器 verify_material_receipts：{e}")
    r = extract_receipt(pdf)
    if r.get("scanned"):
        alt = backup_candidate(pdf)
        if not alt:
            return None, "扫描件无文字层（且找不到备份原件）"
        r2 = extract_receipt(alt)
        if r2.get("scanned"):
            return None, "备份原件仍无文字层"
        FALLBACK_USED.append((os.path.basename(pdf), os.path.basename(os.path.dirname(alt))))
        r = r2
    g = 0.0
    miss = 0
    for pg in r["pages"]:
        for ln in pg["lines"]:
            h = ln.get("hansui")
            if h is None:
                if ln.get("wuxui"):
                    miss += 1
                continue
            g += h
    if g <= 0:
        return None, "未抽到含税金额"
    if miss:
        return None, f"有 {miss} 行缺含税金额，无法按含税口径取数"
    return round(g, 2), None


def receipt_amount(pdf, gross=False):
    """按票种取出库单金额：普票取含税、专票取不含税。"""
    return receipt_gross(pdf) if gross else receipt_no_tax(pdf)


def classify(fname):
    n = fname
    if "安全文明施工" in n or "安全出库" in n:
        return "safe"
    if "科技研发" in n or "研发" in n:
        return "tech"
    if "出库单" in n:
        return "normal"
    return None


def is_steel(pkg):
    return ("钢筋" in pkg) or ("钢材" in pkg)


def scan(month, root=None):
    """扫描所有结算包，产出 sheet 计划。"""
    root = root or out_root(month)
    pkgs = explorer_sorted([d for d in os.listdir(root)
                            if os.path.isdir(os.path.join(root, d)) and not d.startswith(("_", "."))])
    if not pkgs:
        die(EXIT_FORM, f"0出库 下没有任何结算包：{root}")

    plans, problems = [], []
    for pkg in pkgs:
        pdir = os.path.join(root, pkg)
        pdfs = [f for f in os.listdir(pdir) if f.lower().endswith(".pdf")]
        if not pdfs:
            problems.append(f"{pkg}: 包内无 PDF")
            continue
        buckets = {}
        for f in pdfs:
            kind = classify(f)
            if kind:
                buckets.setdefault(kind, []).append(f)
        if not buckets:
            problems.append(f"{pkg}: 未识别到出库单（PDF 均不含『出库单』字样）")
            continue

        base = DATE_SUFFIX.sub("", pkg).strip()
        inv_amt, inv_files, inv_err, inv_kind_note = invoice_no_tax(month, pkg)
        # 含普票的包：出库单侧也按含税口径（普票不得抵扣，出入库单与分配表都走含税）
        is_gpt = "普票" in (inv_kind_note or "")

        # 先预取出库单金额（安全 / 科技），供一般材料做差额扣减，避免重复抽取
        pre = {}
        for kind, files in buckets.items():
            if kind not in ("safe", "tech"):
                continue
            t, det = 0.0, []
            for f in sorted(files):
                v, err = receipt_amount(os.path.join(pdir, f), gross=is_gpt)
                if v is None:
                    problems.append(f"{pkg}/{f}: 出库单取数失败（{err}）")
                    continue
                t += v
                det.append(f"{f}={v:,.2f}")
            pre[kind] = (round(t, 2), det)

        for kind, files in sorted(buckets.items()):
            cell, suffix, label = DEST[kind]
            amt = 0.0
            src = []
            if kind in ("safe", "tech") or is_steel(pkg):
                # 取出库单金额（钢筋 / 钢材例外：整包取出库单，不看发票）
                # 普票包取出库单**含税**，专票包取不含税
                only_kind = (kind == "safe") and ("normal" not in buckets)
                if only_kind and inv_amt is not None:
                    # 整包只有安全出库单 → 发票入账额即安全金额，直接取发票，
                    # 消除「多张出库单逐张舍入」与「发票按品名合并后舍入」的分位差
                    # （2026-11 鑫钰：出库单 7 张 18,956.8143→18,956.81，发票 18,956.82）
                    amt = round(inv_amt, 2)
                    basis = ("发票" + ("含税" if is_gpt else "不含税")
                             + "（整包仅安全表，按发票口径）")
                    _pre = pre.get(kind, (None, []))[0]
                    src = [f"{len(inv_files)}张发票合计={inv_amt:,.2f}"
                           + (f"（{inv_kind_note}）" if inv_kind_note else "")]
                    if _pre is not None:
                        src.append(f"安全出库单合计={_pre:,.2f}（差 {round(_pre - inv_amt, 2):+.2f}，以发票为准）")
                elif kind in pre:
                    amt, src = pre[kind]
                else:
                    for f in sorted(files):
                        v, err = receipt_amount(os.path.join(pdir, f), gross=is_gpt)
                        if v is None:
                            problems.append(f"{pkg}/{f}: 出库单取数失败（{err}）")
                            continue
                        amt += v
                        src.append(f"{f}={v:,.2f}")
                if not (only_kind and inv_amt is not None):
                    basis = ("出库单" + ("含税（普票口径）" if is_gpt else "不含税")
                             + ("（钢筋例外）" if is_steel(pkg) and kind != "safe" else ""))
            else:
                if inv_amt is None:
                    problems.append(f"{pkg}: 一般材料缺发票入账额（{inv_err}）")
                    continue
                # 差额法：同一结算包内安全文明施工已单独计入 J12，须从发票中扣减，否则重复
                deduct = pre.get("safe", (0.0, []))[0]
                amt = round(inv_amt - deduct, 2)
                basis = ("发票" + ("含税" if is_gpt else "不含税")
                         + (f" + {inv_kind_note}" if inv_kind_note else ""))
                src = [f"{len(inv_files)}张发票合计={inv_amt:,.2f}"]
                if deduct:
                    basis += f" − 安全出库单 {deduct:,.2f}"
                    src.append(f"扣减安全文明施工 {deduct:,.2f}")
            amt = round(amt, 2)
            if amt <= 0:
                problems.append(f"{pkg}/{kind}: 金额为 0")
                continue
            plans.append({
                "pkg": pkg,
                "sheet": base + suffix,
                "dest": kind,
                "label": label,
                "cell": cell,
                "amount": amt,
                "basis": basis,
                "location": LOC_B if pkg.startswith("<项目B>") else LOC_A,
                "source": src,
                "invoice_check": ({**{"inv": inv_amt,
                                      # 一般材料的校验口径是「一般 + 同包安全 = 发票」，
                                      # 差额法扣减过的包 diff 应归零，否则会被误判为不一致
                                      "diff": round(amt + (pre.get("safe", (0.0, []))[0]
                                                           if kind == "normal" else 0.0) - inv_amt, 2)},
                                   **({"err": inv_err} if inv_err else {})}
                                  if (inv_amt is not None and kind != "safe") else None),
            })
    # 备用金采购（<项目B>等）：出库单在「申请单 出入库单.xlsx」内，不走供应商结算，
    # 金额仍取对应发票不含税；无票的（如<项目B>消防属内部调拨）记入 skip 不生成 sheet。
    bk_root = os.path.join(supplier_base(month), "备用金采购")
    if os.path.isdir(bk_root):
        for pkg in explorer_sorted([d for d in os.listdir(bk_root)
                                    if os.path.isdir(os.path.join(bk_root, d))]):
            inv_amt, inv_files, inv_err, inv_kind_note = invoice_no_tax(month, pkg)
            if inv_amt is None:
                problems.append(f"备用金采购/{pkg}: 无发票不含税（{inv_err}），未生成 sheet")
                continue
            sheet = DATE_SUFFIX.sub("", pkg).strip()
            plans.append({
                "pkg": pkg,
                "sheet": sheet,
                "dest": "normal",
                "label": DEST["normal"][2],
                "cell": "K6",
                "amount": round(inv_amt, 2),
                "basis": "发票" + ("含税" if "普票" in (inv_kind_note or "") else "不含税")
                         + "（备用金采购）" + (f" + {inv_kind_note}" if inv_kind_note else ""),
                "location": LOC_B,
                "source": [f"{len(inv_files)}张发票合计={inv_amt:,.2f}"],
                "invoice_check": None,
            })

    return plans, problems


# ---------------------------------------------------------------- 版式母本

def pick_template(explicit=None):
    """挑选版式母本：优先显式指定；否则取历史月份最近修改的分配表。"""
    if explicit:
        if not os.path.isfile(explicit):
            die(EXIT_FORM, f"模板不存在：{explicit}")
        return explicit
    cands = []
    for root, dirs, files in os.walk(REIMB_ROOT):
        for f in files:
            if f.startswith("材料耗用分配表") and f.lower().endswith(".xlsx") and not f.startswith("~$"):
                p = os.path.join(root, f)
                try:
                    cands.append((os.path.getmtime(p), p))
                except OSError:
                    pass
    if not cands:
        die(EXIT_FORM, "找不到任何历史《材料耗用分配表》作版式母本，请用 --template 指定")
    cands.sort(reverse=True)
    return cands[0][1]


# ---------------------------------------------------------------- 写盘

def purge_package(path):
    """剥离 calcChain 与外部链接，消除 Excel「发现不可读取的内容」修复提示。"""
    with zipfile.ZipFile(path) as zin:
        entries = [(i, zin.read(i.filename)) for i in zin.infolist()]
    buf = io.BytesIO()
    dropped = []
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zout:
        for item, data in entries:
            name = item.filename
            if name.startswith("xl/externalLinks/") or name == "xl/calcChain.xml":
                dropped.append(name)
                continue
            if name == "xl/workbook.xml":
                s = data.decode("utf-8")
                s = re.sub(r"<externalReferences>.*?</externalReferences>", "", s, flags=re.S)
                s = re.sub(r'<definedName name="enum_[^"]*">.*?</definedName>', "", s, flags=re.S)
                data = s.encode("utf-8")
            elif name == "xl/_rels/workbook.xml.rels":
                s = data.decode("utf-8")
                s = re.sub(r'<Relationship [^>]*?(externalLink|calcChain)[^>]*/>', "", s)
                data = s.encode("utf-8")
            elif name == "[Content_Types].xml":
                s = data.decode("utf-8")
                s = re.sub(r'<Override [^>]*?(externalLink|calcChain)[^>]*/>', "", s)
                data = s.encode("utf-8")
            zout.writestr(item, data)
    with open(path, "wb") as f:
        f.write(buf.getvalue())
    return dropped


def build(month, plans, template, out_path, force=False):
    import openpyxl

    # G-D 幂等门
    if os.path.exists(out_path) and not force:
        try:
            wb0 = openpyxl.load_workbook(out_path)
            if set(wb0.sheetnames) == {p["sheet"] for p in plans}:
                log("SKIP", f"目标已存在且 sheet 集合一致，跳过（--force 重做）：{out_path}")
                return "skip"
        except Exception:
            pass

    # G-E 回滚门：先备份
    backup = None
    if os.path.exists(out_path):
        backup = out_path + ".bak-p59-" + datetime.now().strftime("%Y%m%d%H%M%S")
        shutil.copy2(out_path, backup)
        log("BACKUP", backup)

    wb = openpyxl.load_workbook(template)
    tpl = wb.worksheets[0]
    for ws in wb.worksheets[1:]:
        wb.remove(ws)

    def clean(ws):
        ws["K6"] = None
        ws["J12"] = None
        ws["K9"] = None

    clean(tpl)
    freeze = tpl.freeze_panes or "C6"
    area = (tpl.print_area or "").split("!")[-1] or "$A$1:$O$17"

    shells = [tpl] + [wb.copy_worksheet(tpl) for _ in range(len(plans) - 1)]
    for ws, p in zip(shells, plans):
        ws.title = p["sheet"]
        clean(ws)
        ws["B2"] = p["location"]
        ws["G2"] = month_label(month)
        ws[p["cell"]] = p["amount"]
        ws.print_area = f"'{p['sheet']}'!{area}"
        ws.freeze_panes = freeze

    # 先写临时件：Excel 常驻打开目标文件时 os.replace/直接 save 会 PermissionError，
    # 写临时件可保证「校验不过不污染原文件」，校验通过再整体替换。
    tmp = out_path + ".tmp-p59.xlsx"
    wb.save(tmp)
    dropped = purge_package(tmp)
    log("PURGE", f"已剥离 {len(dropped)} 个历史残留部件")

    # 写后回读校验（G-E）
    wb2 = openpyxl.load_workbook(tmp)
    got = {ws.title: ws for ws in wb2.worksheets}
    bad = []
    for p in plans:
        ws = got.get(p["sheet"])
        if ws is None:
            bad.append(f"缺 sheet {p['sheet']}")
            continue
        v = ws[p["cell"]].value
        if v is None or abs(float(v) - p["amount"]) > 0.005:
            bad.append(f"{p['sheet']} 期望 {p['amount']} 实得 {v}")
    if bad:
        # 只写坏临时件，原文件从未被改动，删掉临时件即完成回滚
        try:
            os.remove(tmp)
        except OSError:
            pass
        log("ROLLBACK", f"回读校验失败，临时件已删除，原文件未改动：{bad}")
        die(EXIT_ROLLBACK, f"写盘校验失败：{bad}")

    try:
        os.replace(tmp, out_path)
    except PermissionError:
        log("LOCK", f"目标被 Excel 占用，成品已写至：{tmp}")
        log("LOCK", f"关闭 Excel 后重跑本命令即可替换；或手工把 .tmp-p59.xlsx 改名覆盖")
        die(EXIT_LOCK, "目标文件被占用（未替换原文件）")
    return "ok"


def month_label(month):
    m = re.search(r"([一二三四五六七八九十]+)月", month)
    cn = m.group(1) if m else month
    num = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6,
           "七": 7, "八": 8, "九": 9, "十": 10, "十一": 11, "十二": 12}.get(cn)
    return f"2026 年 {num} 月" if num else month


# ---------------------------------------------------------------- 主流程

def check_gate(month=None):
    """G-A 经验门：实查经验库（fail-closed），命中禁止性失败经验即拒绝。

    不使用缓存的门禁状态——分配表编制属于"按单据出账"的高风险动作，
    每次都要用本次输入特征（月份 + 单据类型）重新检索失败经验，
    避免沿用上一任务的 30 分钟门禁窗口。
    """
    try:
        from flow_engine import gate_check
    except Exception as e:
        log("GATE", f"经验门模块不可用（{e}），按 fail-closed 拒绝")
        sys.exit(EXIT_GATE)
    kws = ["材料耗用分配表", "出库单", "不含税", "安全文明施工", "钢筋"]
    if month:
        kws.append(month)
    r = gate_check({"keywords": kws, "action": "material_allocation"})
    if not (isinstance(r, dict) and r.get("ok")):
        log("GATE", f"经验门未通过：{r}")
        sys.exit(EXIT_GATE)
    log("GATE", f"经验门通过：{r.get('detail', '')[:160]}")


def report(plans, problems):
    print(f"\n{'序':<3}{'sheet':<30}{'格':<5}{'金额':>15}  {'去向':<12}{'取数依据'}")
    tot = 0.0
    for i, p in enumerate(plans, 1):
        tot += p["amount"]
        print(f"{i:<3}{p['sheet']:<30}{p['cell']:<5}{p['amount']:>15,.2f}  {p['label']:<12}{p['basis']}")
    print(f"\n合计 {tot:,.2f}（{len(plans)} 张）")
    for p in plans:
        c = p.get("invoice_check")
        if c and c.get("inv") is not None and abs(c.get("diff", 0)) > 0.01:
            print(f"  [DIFF] {p['sheet']}: 分配 {p['amount']:,.2f} vs 发票 {c['inv']:,.2f} 差 {c['diff']:+,.2f}（{p['basis']}）")
    if problems:
        print("\n[问题]")
        for x in problems:
            print("  -", x)


def main():
    ap = argparse.ArgumentParser(description="材料耗用分配表编制（P5.9）")
    ap.add_argument("cmd", choices=["scan", "plan", "apply", "verify", "auto"])
    ap.add_argument("--month", required=True, help="归档月份，如 十一月")
    ap.add_argument("--root", help="直接指定 0出库 目录（默认按月份推导）")
    ap.add_argument("--template", help="版式母本 xlsx（默认自动取历史最近一个）")
    ap.add_argument("--out", help="输出工作簿路径（默认 0出库/材料耗用分配表{年}.{月}.xlsx）")
    ap.add_argument("--force", action="store_true", help="覆盖幂等跳过")
    ap.add_argument("--json", help="scan 结果输出到该文件")
    ap.add_argument("--allow-diff", action="store_true", help="允许发票与出库单差异（默认数据门阻断）")
    args = ap.parse_args()

    root = args.root or out_root(args.month)
    ym = re.findall(r"\d+", month_label(args.month)) or ["2026", "1"]
    out_path = args.out or os.path.join(root, f"材料耗用分配表{ym[0]}.{ym[1]}.xlsx")

    if args.cmd == "scan":
        plans, problems = scan(args.month, root)
        report(plans, problems)
        if args.json:
            with open(args.json, "w", encoding="utf-8") as f:
                json.dump({"plans": plans, "problems": problems}, f, ensure_ascii=False, indent=1)
            log("OUT", args.json)
        return

    if args.cmd == "plan":
        plans, problems = scan(args.month, root)
        report(plans, problems)
        print("\n版式母本:", pick_template(args.template))
        print("输出路径:", out_path)
        return

    # apply / auto / verify 都需过经验门
    check_gate(args.month)
    plans, problems = scan(args.month, root)

    # G-B 形态门
    if not plans:
        die(EXIT_FORM, "没有任何可生成的 sheet（所有结算包均取数失败）")

    # G-C 数据门
    hard = [x for x in problems if "取数失败" in x or "缺发票" in x or "金额为 0" in x]
    diffs = [p for p in plans
             if p.get("invoice_check") and p["invoice_check"].get("inv") is not None
             and abs(p["invoice_check"].get("diff", 0)) > 0.01
             and not is_steel(p["pkg"])]
    if hard:
        report(plans, problems)
        die(EXIT_DATA, f"数据门未过，整批不写盘：{hard}")
    if diffs and not args.allow_diff:
        report(plans, problems)
        die(EXIT_DATA, "非钢筋包的发票与出库单金额不一致，整批不写盘（确认可用 --allow-diff）："
                       + ", ".join(p["sheet"] for p in diffs))

    if args.cmd == "verify":
        import openpyxl
        wb = openpyxl.load_workbook(out_path)
        got = {ws.title: ws for ws in wb.worksheets}
        bad = [p["sheet"] for p in plans
               if p["sheet"] not in got
               or abs(float(got[p["sheet"]][p["cell"]].value or 0) - p["amount"]) > 0.005]
        print("校验:", "通过" if not bad else f"不一致 {bad}")
        sys.exit(0 if not bad else EXIT_DATA)

    tpl = pick_template(args.template)
    log("TEMPLATE", tpl)
    st = build(args.month, plans, tpl, out_path, args.force)
    report(plans, problems)
    log("DONE", f"{st} -> {out_path}")


if __name__ == "__main__":
    main()
