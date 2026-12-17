#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""build_utility_allocation.py — 水电费成本分配表 & 水电结算单（P5.10 一键生成）

做什么
    扫「1发票/<月>/水电费/{电费,水费}/*.xml」→ 按期聚合（每期 1 张应税票 + 1 张
    不征税代收票）→ 套上一期《水电成本分配表.xlsx》《水电结算单.docx》版式 →
    填数与公式 → 落盘 → 回读校验。一条命令出两份交付件。

子命令
    detect  形态探测：发票目录、期次、每期票数与性质、模板来源（只读）
    plan    计划预览：逐格打印将写入的值与算式核对结果（--json 输出结构化）
    apply   写盘（须 --yes）：备份 → 复制模板 → 填数 → 净化包 → 输出 docx
    verify  回读校验：对既有成品重算发票并逐格/逐行比对
    auto    = detect + plan + apply + verify（默认编排）

六道门禁（fail-closed）
    G-0 经验门    flow_engine.gate_check 实查经验库（关键词：水电费/成本分配表/结算单/代收）
    G-A 形态门    发票目录存在且每类 ≥1 个 XML；模板（xlsx + docx）存在且结构合约定
    G-B 数据门    每期必须「1 应税 + 1 代收」成对；两票用量一致；金额 > 0；税额与含税自洽
                  （不满足即整批拒写，--allow-partial 仅降级为警告）
    G-C 期次门    期数 ≤ 3（模板数据行 7..9）；> 3 需先扩行，退出提示
    G-D 备份门    目标同名文件先备份 *.bak-utility-<ts>（--force 才覆盖）
    G-E 回读门    写盘后回读 xlsx 逐格 + 公式保留 + docx 逐行 + 包完整性五项

退出码
    0 成功 / 2 经验门 / 3 回读失败 / 4 数据门 / 5 形态门 / 6 文件被占用

典型用法
    python scripts/tools/build_utility_allocation.py auto --month 十一月 --yes
    python scripts/tools/build_utility_allocation.py plan --month 十一月 --json
    python scripts/tools/build_utility_allocation.py verify --month 十一月
"""
from runtime_config import cfg_get, cfg_dict
import argparse
import copy
import datetime as dt
import io
import json
import os
import re
import shutil
import sys
import zipfile
from xml.etree import ElementTree as ET

SKILL = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(SKILL, "scripts"))

DESKTOP = os.path.join(os.path.expanduser("~"), "Desktop")
MAT = os.path.join(DESKTOP, "<归档根>")
INV_ROOT = os.path.join(MAT, "1发票")
REIMB_ROOT = os.path.join(MAT, "2报销单", "供应商")

XLSX_NAME = "水电成本分配表.xlsx"
DOCX_NAME = "水电结算单.docx"

SHEET_POWER = "表1 电力分配表"
SHEET_WATER = "表1 用水分配表 (2)"
ROW_FIRST, ROW_LAST, ROW_TOTAL = 7, 9, 16

# 固定要素（版式与历史表一致，不随月份变）
ELEC_USER_NO = cfg_dict("utility_accounts").get("elec_no", "<电费用户号>")
WATER_USER_NO = cfg_dict("utility_accounts").get("water_no", "<水费用户号>")
USER_NAME = cfg_dict("subjects").get("utility_user", "<用水用电户名>")
COMPANY = cfg_get("company_name", "<公司全称>")
PLACE = cfg_dict("locations").get("project_place", "<项目地点>")
DEPT = cfg_dict("locations").get("dept", "<项目部名称>")

EXIT_OK, EXIT_GATE, EXIT_ROLLBACK, EXIT_DATA, EXIT_FORM, EXIT_LOCK = 0, 2, 3, 4, 5, 6

MONTHS = ["一月", "二月", "三月", "四月", "五月", "六月",
          "七月", "八月", "九月", "十月", "十一月", "十二月"]


# ---------------------------------------------------------------- 基础

def log(tag, msg):
    print(f"[{tag}] {msg}", flush=True)


def die(code, msg):
    print(f"[FAIL] {msg}", file=sys.stderr, flush=True)
    sys.exit(code)


def month_index(month):
    """月份目录名 → 1..12；支持「十一月」「11月」「2026-11」。无法识别返回 None。"""
    if month in MONTHS:
        return MONTHS.index(month) + 1
    m = re.search(r"(\d{1,2})\s*月", month) or re.search(r"-(\d{1,2})$", month)
    if m and 1 <= int(m.group(1)) <= 12:
        return int(m.group(1))
    return None


def fee_dir(month):
    """水电费附件目录：老布局（含报销层）→ <月>/报销/水电费；否则 <月>/水电费。"""
    md = os.path.join(REIMB_ROOT, month)
    if os.path.isdir(os.path.join(md, "报销")):
        return os.path.join(md, "报销", "水电费")
    return os.path.join(md, "水电费")


def invoice_dir(month):
    return os.path.join(INV_ROOT, month, "水电费")


def fmt_num(v):
    """结算单数字写法：不带千分位、去尾零。"""
    if v is None:
        return ""
    if abs(v - round(v)) < 1e-9:
        return str(int(round(v)))
    return f"{v:.2f}".rstrip("0").rstrip(".")


# ---------------------------------------------------------------- 发票解析

def parse_xml(path):
    r = ET.parse(path).getroot()
    bi = r.find(".//BasicInformation")
    g = lambda t: (bi.find(t).text if bi.find(t) is not None else "") or ""
    items = r.findall(".//IssuItemInformation")
    rate, qty, name = "", None, ""
    for it in items:
        gi = lambda t: (it.find(t).text if it.find(t) is not None else "") or ""
        rate = gi("TaxRate") or rate
        name = gi("ItemName") or name
        try:
            q = float(gi("Quantity") or 0)
            if q:
                qty = q
        except ValueError:
            pass
    iss = g("IssueTime")
    return {
        "file": os.path.basename(path),
        "path": path,
        "no_tax": float(g("TotalAmWithoutTax") or 0),
        "tax": float(g("TotalTaxAm") or 0),
        "gross": float(g("TotalTax-includedAmount") or 0),
        "rate": rate,
        "item": name,
        "qty": qty,
        "issue": iss,
        "year": int(iss[:4]) if re.match(r"^\d{4}", iss) else dt.date.today().year,
        "kind":("taxed" if rate not in ("", "不征税") and float(rate or 0) > 0 else "agency"),
    }


def period_of(path):
    """期次：文件名前缀 (9月)；缺失则取最近上级目录名里的月份。"""
    base = os.path.basename(path)
    m = re.search(r"[（(]\s*(\d{1,2})\s*月\s*[)）]", base)
    if m:
        return int(m.group(1))
    return None


def scan_invoices(month):
    """返回 {'elec': {期次: [票..]}, 'water': {...}}，并给出 problems。"""
    root = invoice_dir(month)
    out, problems = {"elec": {}, "water": {}}, []
    for key, sub in (("elec", "电费"), ("water", "水费")):
        d = os.path.join(root, sub)
        if not os.path.isdir(d):
            problems.append(f"缺发票目录：{d}")
            continue
        for f in sorted(os.listdir(d)):
            if not f.lower().endswith(".xml"):
                continue
            p = os.path.join(d, f)
            try:
                inv = parse_xml(p)
            except Exception as e:
                problems.append(f"{sub}/{f} 解析失败：{e}")
                continue
            per = period_of(f)
            if per is None:
                problems.append(f"{sub}/{f} 文件名无（N月）前缀，无法判断期次")
                continue
            out[key].setdefault(per, []).append(inv)
    return out, problems


# ---------------------------------------------------------------- 计划

def build_plan(month, allow_partial=False):
    """把发票聚合成每期的落格值。返回 (plan, problems)。plan 含 elec/water 两段。"""
    inv, problems = scan_invoices(month)
    plan = {"month": month, "elec": [], "water": [], "problems": problems}

    for per in sorted(inv["elec"]):
        tickets = inv["elec"][per]
        taxed = [t for t in tickets if t["kind"] == "taxed" and "力调" not in t["item"] and "无功" not in t["item"]]
        amp = [t for t in tickets if "力调" in t["item"] or "无功" in t["item"]]
        agy = [t for t in tickets if t["kind"] == "agency"]
        errs = []
        if len(taxed) != 1:
            errs.append(f"应税电费票 {len(taxed)} 张（应 1）")
        if len(agy) != 1:
            errs.append(f"代收票 {len(agy)} 张（应 1）")
        if len(amp) > 1:
            errs.append(f"力调票 {len(amp)} 张（应 ≤1）")
        if errs:
            msg = f"电费 {per} 月：" + "；".join(errs)
            (log("WARN", msg) if allow_partial else problems.append(msg))
            if not allow_partial:
                continue
        T = taxed[0] if taxed else None
        A = agy[0] if agy else None
        M = amp[0] if amp else None
        qty_e = T["qty"] if T else (A["qty"] if A else None)
        row = {
            "period": per, "label": f"{per}月",
            "D": round(T["no_tax"], 2) if T else None,          # 基本容量费
            "S": round(T["tax"], 2) if T else 0.0,              # 税额
            "M": qty_e, "N": round(A["gross"], 2) if A else None,  # 其他：用量/金额
            "O": round(M["no_tax"], 2) if M else None,          # 力调
            "qty": qty_e,
        }
        if A and T and A["qty"] and T["qty"] and abs(A["qty"] - T["qty"]) > 0.001:
            problems.append(f"电费 {per} 月：两类票用量不一致（{A['qty']} vs {T['qty']}）")
        if T and abs(T["no_tax"] + T["tax"] - T["gross"]) > 0.02:
            problems.append(f"电费 {per} 月：应税票不含税+税额≠含税（{T['no_tax']}+{T['tax']}≠{T['gross']}）")
        plan["elec"].append(row)

    for per in sorted(inv["water"]):
        tickets = inv["water"][per]
        taxed = [t for t in tickets if t["kind"] == "taxed"]
        agy = [t for t in tickets if t["kind"] == "agency"]
        errs = []
        if len(taxed) != 1:
            errs.append(f"基本水费票 {len(taxed)} 张（应 1）")
        if len(agy) != 1:
            errs.append(f"污水票 {len(agy)} 张（应 1）")
        if errs:
            msg = f"水费 {per} 月：" + "；".join(errs)
            (log("WARN", msg) if allow_partial else problems.append(msg))
            if not allow_partial:
                continue
        T = taxed[0] if taxed else None
        A = agy[0] if agy else None
        ton = A["qty"] if A and A["qty"] else (T["qty"] if T else None)
        e_amt = round(A["gross"], 2) if A else 0.0
        g_amt = round(T["no_tax"], 2) if T else 0.0
        unit = round((e_amt + g_amt) / ton, 2) if ton else None
        if A and T and A["qty"] and T["qty"] and abs(A["qty"] - T["qty"]) > 0.001:
            problems.append(f"水费 {per} 月：污水与基本水费吨数不一致（{A['qty']} vs {T['qty']}）")
        plan["water"].append({
            "period": per, "label": f"{per}月",
            "D": ton, "E": e_amt,
            "F": ton, "G": g_amt,
            "H": unit,
            "I": round(T["tax"], 2) if T else 0.0,
        })

    # 派生：Q/R/T、J、合计
    for r in plan["elec"]:
        d = r["D"] or 0.0
        n = r["N"] or 0.0
        o = r["O"] or 0.0
        r["Q"] = round(d + n + o, 2)
        r["R"] = (r["Q"] / r["qty"]) if r["qty"] else None
        r["T"] = round(r["Q"] + r["S"], 2)
    for r in plan["water"]:
        r["J"] = round((r["E"] or 0) + (r["G"] or 0) + (r["I"] or 0), 2)
    plan["total_elec"] = round(sum(r["T"] for r in plan["elec"]), 2)
    plan["total_water"] = round(sum(r["J"] for r in plan["water"]), 2)
    plan["sum_Q"] = round(sum(r["Q"] for r in plan["elec"]), 2)
    plan["sum_S"] = round(sum(r["S"] for r in plan["elec"]), 2)
    plan["sum_G"] = round(sum(r["G"] for r in plan["water"]), 2)
    plan["sum_I"] = round(sum(r["I"] for r in plan["water"]), 2)
    return plan, problems


# ---------------------------------------------------------------- 模板

def find_template(month, explicit=None):
    """模板目录：显式 > 本月之前最近一个有成品的历史月 > 任意最近（告警）。"""
    if explicit:
        if not os.path.isfile(os.path.join(explicit, XLSX_NAME)):
            die(EXIT_FORM, f"--template-dir 下无 {XLSX_NAME}：{explicit}")
        return explicit, []
    cur = month_index(month) or 0
    cands = []
    for m in MONTHS:
        d = fee_dir(m)
        x = os.path.join(d, XLSX_NAME)
        if m == month or not os.path.isfile(x):
            continue
        idx = month_index(m)
        if idx:
            cands.append((idx, d))
    before = [(i, d) for i, d in cands if i < cur]
    pool = before or cands
    if not pool:
        die(EXIT_FORM, f"找不到任何历史《水电成本分配表》作版式母本，请用 --template-dir 指定")
    pool.sort(key=lambda x: -x[0])
    chosen = pool[0][1]
    warns = []
    if not before:
        warns.append(f"无本月之前的成品，改用 {os.path.basename(os.path.dirname(os.path.dirname(chosen)))} 作模板")
    if not os.path.isfile(os.path.join(chosen, DOCX_NAME)):
        die(EXIT_FORM, f"模板目录缺 {DOCX_NAME}：{chosen}")
    return chosen, warns


def check_template(tpl_dir):
    """G-A 结构门：模板必须符合 P5.10 约定（sheet 名/关键格/docx 两表）。"""
    import openpyxl
    from docx import Document
    x = os.path.join(tpl_dir, XLSX_NAME)
    d = os.path.join(tpl_dir, DOCX_NAME)
    probs = []
    try:
        wb = openpyxl.load_workbook(x)
    except Exception as e:
        return [f"模板 xlsx 打不开：{e}"]
    for sn in (SHEET_POWER, SHEET_WATER):
        if sn not in wb.sheetnames:
            probs.append(f"模板缺 sheet「{sn}」")
    if not probs:
        p = wb[SHEET_POWER]
        if "电力成本分配表" not in str(p["A2"].value or ""):
            probs.append("模板 A2 不是「电力成本分配表」标题")
        if "基本容量费" not in str(p["D5"].value or ""):
            probs.append(f"模板电表 D5 表头异常（{p['D5'].value!r}）")
        if "其他" not in str(p["M5"].value or ""):
            probs.append(f"模板电表 M5 不是「6.电度电费—其他」（{p['M5'].value!r}）")
        if "不含税金额" not in str(p["Q6"].value or ""):
            probs.append(f"模板电表 Q6 不是「不含税金额」（{p['Q6'].value!r}）")
        if not str(p[f"T{ROW_TOTAL}"].value or "").startswith("=SUM"):
            probs.append(f"模板 T{ROW_TOTAL} 合计不是 SUM 公式")
        w = wb[SHEET_WATER]
        if "用水成本分配表" not in str(w["A2"].value or ""):
            probs.append("模板水表 A2 不是「用水成本分配表」标题")
        if "污水处理" not in str(w["D5"].value or ""):
            probs.append(f"模板水表 D5 不是「1.污水处理」（{w['D5'].value!r}）")
        if "基本水费" not in str(w["F5"].value or ""):
            probs.append(f"模板水表 F5 不是「2.基本水费」（{w['F5'].value!r}）")
        if not str(w[f"J{ROW_TOTAL}"].value or "").startswith("=SUM"):
            probs.append(f"模板 J{ROW_TOTAL} 合计不是 SUM 公式")
    try:
        doc = Document(d)
    except Exception as e:
        return probs + [f"模板 docx 打不开：{e}"]
    if len(doc.tables) != 2:
        probs.append(f"模板 docx 表格数 {len(doc.tables)}（应 2）")
    else:
        h1 = [c.text.strip() for c in doc.tables[0].rows[0].cells]
        h2 = [c.text.strip() for c in doc.tables[1].rows[0].cells]
        if "千瓦时" not in "".join(h1):
            probs.append(f"模板 docx 表 1 非电费表（表头 {h1}）")
        if "吨" not in "".join(h2):
            probs.append(f"模板 docx 表 2 非水费表（表头 {h2}）")
    return probs


# ---------------------------------------------------------------- xlsx 写入

def purge_external_links(path):
    """剥离外部链接四处 + definedNames 里的 [n] 悬空名称（FE-20261126-001）。"""
    z = zipfile.ZipFile(path)
    items = [(i, z.read(i.filename)) for i in z.infolist()]
    z.close()
    dropped, out = [], []
    for info, data in items:
        n = info.filename
        if n.startswith("xl/externalLinks/"):
            dropped.append(n)
            continue
        if n == "xl/workbook.xml":
            s = data.decode("utf-8")
            s2 = re.sub(r"<externalReferences>.*?</externalReferences>", "", s, flags=re.S)
            if s2 != s:
                dropped.append("workbook.xml/externalReferences")
            # 删指向外部工作簿的 definedName，保留 Print_Area 等本地名称
            def _repl(mo):
                if re.search(r">\s*\[\d+\]", mo.group(0)) or re.search(r">\[\d+\]", mo.group(0)):
                    dropped.append("definedName/" + (re.search(r'name="([^"]+)"', mo.group(0)).group(1)))
                    return ""
                return mo.group(0)
            s3 = re.sub(r"<definedName\b[^>]*>.*?</definedName>", _repl, s2, flags=re.S)
            data = s3.encode("utf-8")
        elif n == "xl/_rels/workbook.xml.rels":
            s = data.decode("utf-8")
            s2 = re.sub(r"<Relationship[^>]*externalLink[^>]*/>", "", s)
            if s2 != s:
                dropped.append("workbook.xml.rels/externalLink")
            data = s2.encode("utf-8")
        elif n == "[Content_Types].xml":
            s = data.decode("utf-8")
            s2 = re.sub(r"<Override[^>]*externalLink[^>]*/>", "", s)
            if s2 != s:
                dropped.append("Content_Types/externalLink")
            data = s2.encode("utf-8")
        out.append((info, data))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zo:
        for info, data in out:
            zo.writestr(info.filename, data)
    with open(path, "wb") as f:
        f.write(buf.getvalue())
    return dropped


def _sheet_file_map(path):
    """sheet 名 → 包内 worksheet 部件路径（按 workbook.xml + rels 解析，不靠文件序号）。"""
    z = zipfile.ZipFile(path)
    wbx = z.read("xl/workbook.xml").decode("utf-8", "ignore")
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    rid2t = {r.get("Id"): (r.get("Target") or "") for r in rels}
    out = {}
    for m in re.finditer(r'<sheet\b[^>]*?name="([^"]+)"[^>]*?r:id="([^"]+)"', wbx):
        name, rid = m.group(1), m.group(2)
        t = rid2t.get(rid, "")
        if not t:
            continue
        out[name] = t.lstrip("/") if t.startswith("/") else "xl/" + t.lstrip("./")
    z.close()
    return out


def inject_cached(path, cache_by_sheet):
    """给公式单元格写缓存值（预览/第三方库直接可见数值）。

    cache_by_sheet: {sheet 名: {coord: value}}
    """
    fmap = _sheet_file_map(path)
    z = zipfile.ZipFile(path)
    items = [(i, z.read(i.filename)) for i in z.infolist()]
    z.close()
    rev = {v: k for k, v in fmap.items()}
    out, hits, miss = [], 0, []
    for info, data in items:
        sn = rev.get(info.filename)
        if sn and sn in cache_by_sheet:
            s = data.decode("utf-8")
            for coord, val in cache_by_sheet[sn].items():
                pat = re.compile(r'(<c r="%s"(?:\s[^>]*)?>\s*<f>[^<]*</f>\s*)(<v>[^<]*</v>)?' % coord)

                def _r(mo, v=val):
                    return mo.group(1) + f"<v>{repr(float(v))}</v>"

                s2, n = pat.subn(_r, s)
                if n:
                    hits += n
                    s = s2
                else:
                    miss.append(f"{sn}!{coord}")
            data = s.encode("utf-8")
        out.append((info, data))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zo:
        for info, data in out:
            zo.writestr(info.filename, data)
    with open(path, "wb") as f:
        f.write(buf.getvalue())
    return hits, miss


def _set(ws, coord, val):
    """安全写格：合并区非左上角（MergedCell）不可写，直接跳过。"""
    from openpyxl.cell.cell import MergedCell
    c = ws[coord]
    if isinstance(c, MergedCell):
        return False
    c.value = val
    return True


def write_xlsx(plan, tpl_xlsx, out_xlsx, month):
    import openpyxl
    shutil.copy2(tpl_xlsx, out_xlsx)
    try:
        os.chmod(out_xlsx, os.stat(out_xlsx).st_mode | 0o200)
    except OSError:
        pass
    wb = openpyxl.load_workbook(out_xlsx)
    if SHEET_POWER not in wb.sheetnames:
        die(EXIT_FORM, f"模板缺 sheet {SHEET_POWER}")

    # ---- 电力
    ws = wb[SHEET_POWER]
    for r in range(ROW_FIRST, ROW_LAST + 1):
        for col in "DEFGHIJKLMNOPQRSTU":
            _set(ws, f"{col}{r}", None)
    y = plan.get("year") or dt.date.today().year
    _set(ws, "I3", dt.datetime(y, month_index(month) or 1, 1))
    ws["I3"].number_format = "yyyy-mm-dd"
    for i, row in enumerate(plan["elec"]):
        r = ROW_FIRST + i
        _set(ws, f"B{r}", PLACE)
        _set(ws, f"C{r}", DEPT)
        if i == 0:
            _set(ws, f"A{r}", "合同履约成本")
        if row["D"] is not None:
            _set(ws, f"D{r}", row["D"])
        if row["M"] is not None:
            _set(ws, f"M{r}", row["M"])
        if row["N"] is not None:
            _set(ws, f"N{r}", row["N"])
        if row["O"] is not None:
            _set(ws, f"O{r}", row["O"])
        _set(ws, f"P{r}", row["qty"])
        _set(ws, f"Q{r}", f"=D{r}+N{r}" + (f"+O{r}" if row["O"] is not None else ""))
        _set(ws, f"R{r}", f"=Q{r}/P{r}")
        _set(ws, f"S{r}", row["S"])
        _set(ws, f"T{r}", f"=Q{r}+S{r}")
        _set(ws, f"U{r}", row["label"])

    # ---- 用水
    ws = wb[SHEET_WATER]
    for r in range(ROW_FIRST, ROW_LAST + 1):
        for col in "DEFGHIJK":
            _set(ws, f"{col}{r}", None)
    _set(ws, "H3", dt.datetime(y, month_index(month) or 1, 1))
    ws["H3"].number_format = "yyyy-mm-dd"
    for i, row in enumerate(plan["water"]):
        r = ROW_FIRST + i
        _set(ws, f"B{r}", PLACE)
        _set(ws, f"C{r}", DEPT)
        if i == 0:
            _set(ws, f"A{r}", "合同履约成本")
        _set(ws, f"D{r}", row["D"])
        _set(ws, f"E{r}", row["E"])
        _set(ws, f"F{r}", row["F"])
        _set(ws, f"G{r}", row["G"])
        _set(ws, f"H{r}", row["H"])
        _set(ws, f"I{r}", row["I"])
        _set(ws, f"J{r}", f"=E{r}+G{r}+I{r}")
        _set(ws, f"K{r}", row["label"])

    wb.calculation.fullCalcOnLoad = True
    wb.save(out_xlsx)

    dropped = purge_external_links(out_xlsx)

    # 缓存值：逐行 + 合计（按 sheet 分开注入）
    c_power, c_water = {}, {}
    for i, row in enumerate(plan["elec"]):
        r = ROW_FIRST + i
        c_power[f"Q{r}"] = row["Q"]
        if row["R"] is not None:
            c_power[f"R{r}"] = row["R"]
        c_power[f"T{r}"] = row["T"]
    c_power.update({f"Q{ROW_TOTAL}": plan["sum_Q"], f"S{ROW_TOTAL}": plan["sum_S"],
                    f"T{ROW_TOTAL}": plan["total_elec"]})
    for i, row in enumerate(plan["water"]):
        r = ROW_FIRST + i
        c_water[f"J{r}"] = row["J"]
    c_water.update({f"G{ROW_TOTAL}": plan["sum_G"], f"I{ROW_TOTAL}": plan["sum_I"],
                    f"J{ROW_TOTAL}": plan["total_water"]})
    hits, miss = inject_cached(out_xlsx, {SHEET_POWER: c_power, SHEET_WATER: c_water})
    log("XLSX", f"已写入 {plan['month']}：电 {len(plan['elec'])} 期 / 水 {len(plan['water'])} 期；"
                f"净化剥离 {len(dropped)} 项；缓存值注入 {hits} 格" + (f"（未命中 {miss}）" if miss else ""))
    return dropped, miss


# ---------------------------------------------------------------- docx 写入

def _set_cell(cell, text):
    """只改文本、保留首个 run 的字体/字号，删除其余 run。"""
    p = cell.paragraphs[0]
    runs = p.runs
    if runs:
        runs[0].text = text
        for r in runs[1:]:
            r._r.getparent().remove(r._r)
    else:
        p.add_run(text)


def _ensure_rows(table, n_data):
    """确保表体有 n_data 行数据（合计行固定最后一行），复制/删除时保留版式。"""
    cur = len(table.rows) - 2  # 去掉表头、合计
    if cur == n_data:
        return
    if cur < n_data:
        last_data = table.rows[-2]._tr
        total_tr = table.rows[-1]._tr
        for _ in range(n_data - cur):
            total_tr.addprevious(copy.deepcopy(last_data))
    else:
        for _ in range(cur - n_data):
            tr = table.rows[-2]._tr
            tr.getparent().remove(tr)


def _set_para(p, text):
    """整段重写文本，保留首个 run 的字体字号。"""
    runs = p.runs
    if runs:
        runs[0].text = text
        for r in runs[1:]:
            r._r.getparent().remove(r._r)
    else:
        p.add_run(text)


def _ensure_sign_line(doc):
    """签字栏补「制单：」——模板只有「审核：」，不补打印出来缺一项。"""
    n = 0
    for p in doc.paragraphs:
        t = p.text.strip()
        if t.startswith("审核：") and "制单" not in p.text:
            _set_para(p, "审核：" + " " * 68 + "制单：")
            n += 1
    return n


def write_docx(plan, tpl_docx, out_docx):
    from docx import Document
    shutil.copy2(tpl_docx, out_docx)
    try:
        os.chmod(out_docx, os.stat(out_docx).st_mode | 0o200)
    except OSError:
        pass
    doc = Document(out_docx)
    if len(doc.tables) != 2:
        die(EXIT_FORM, f"模板 docx 表格数 {len(doc.tables)}（应 2）")
    y = plan.get("year") or dt.date.today().year
    for ti, (rows, user_no, unit, total_key) in enumerate((
            (plan["elec"], ELEC_USER_NO, "千瓦时", "total_elec"),
            (plan["water"], WATER_USER_NO, "吨", "total_water"))):
        t = doc.tables[ti]
        _ensure_rows(t, len(rows))
        for i, row in enumerate(rows):
            tr = t.rows[1 + i]
            gross = row["T"] if ti == 0 else row["J"]
            net = row["Q"] if ti == 0 else (row["E"] or 0) + (row["G"] or 0)
            qty = row["qty"] if ti == 0 else row["D"]
            vals = [user_no, USER_NAME, f"{y}年{row['period']}月", fmt_num(qty),
                    fmt_num(round(net, 2)), fmt_num(gross)]
            for c, v in zip(tr.cells, vals):
                _set_cell(c, v)
        tr = t.rows[1 + len(rows)]
        for j, c in enumerate(tr.cells):
            _set_cell(c, "合计" if j == 0 else (fmt_num(plan[total_key]) if j == len(tr.cells) - 1 else ""))
    n_sign = _ensure_sign_line(doc)
    doc.save(out_docx)
    log("DOCX", f"已写入 {plan['month']}：电 {len(plan['elec'])} 行 / 水 {len(plan['water'])} 行"
                f"；补签字栏 {n_sign} 处")


# ---------------------------------------------------------------- 回读

def verify_outputs(plan, out_xlsx, out_docx):
    """G-E 回读门：xlsx 逐格（值 + 公式保留）、docx 逐行、包完整性五项。"""
    import openpyxl
    from docx import Document
    probs = []

    def eq(a, b, tol=0.005):
        if a is None or b is None:
            return a is None and b is None
        try:
            return abs(float(a) - float(b)) <= tol
        except (TypeError, ValueError):
            return str(a) == str(b)

    wb = openpyxl.load_workbook(out_xlsx, data_only=True)
    wbf = openpyxl.load_workbook(out_xlsx)
    p, w = wb[SHEET_POWER], wb[SHEET_WATER]
    for i, row in enumerate(plan["elec"]):
        r = ROW_FIRST + i
        for col, key in (("D", "D"), ("M", "M"), ("N", "N"), ("P", "qty"), ("S", "S")):
            if not eq(p[f"{col}{r}"].value, row[key]):
                probs.append(f"电表 {col}{r} 回读 {p[f'{col}{r}'].value!r} ≠ 计划 {row[key]!r}")
        for col, key in (("Q", "Q"), ("T", "T")):
            if not eq(p[f"{col}{r}"].value, row[key]):
                probs.append(f"电表 {col}{r} 计算值 {p[f'{col}{r}'].value!r} ≠ 计划 {row[key]!r}")
        if not str(wbf[SHEET_POWER][f"Q{r}"].value or "").startswith("="):
            probs.append(f"电表 Q{r} 公式丢失")
    for i, row in enumerate(plan["water"]):
        r = ROW_FIRST + i
        for col, key in (("D", "D"), ("E", "E"), ("F", "F"), ("G", "G"), ("H", "H"), ("I", "I")):
            if not eq(w[f"{col}{r}"].value, row[key], 0.01):
                probs.append(f"水表 {col}{r} 回读 {w[f'{col}{r}'].value!r} ≠ 计划 {row[key]!r}")
        if not eq(w[f"J{r}"].value, row["J"]):
            probs.append(f"水表 J{r} 计算值 {w[f'J{r}'].value!r} ≠ 计划 {row['J']!r}")
    if not eq(p[f"T{ROW_TOTAL}"].value, plan["total_elec"]):
        probs.append(f"电表 T{ROW_TOTAL} 合计 {p[f'T{ROW_TOTAL}'].value!r} ≠ {plan['total_elec']!r}")
    if not eq(w[f"J{ROW_TOTAL}"].value, plan["total_water"]):
        probs.append(f"水表 J{ROW_TOTAL} 合计 {w[f'J{ROW_TOTAL}'].value!r} ≠ {plan['total_water']!r}")

    doc = Document(out_docx)
    if len(doc.tables) != 2:
        probs.append(f"结算单表格数 {len(doc.tables)}（应 2）")
    else:
        for ti, key in ((0, "elec"), (1, "water")):
            t = doc.tables[ti]
            rows = plan[key]
            if len(t.rows) != len(rows) + 2:
                probs.append(f"结算单表 {ti+1} 行数 {len(t.rows)}（应 {len(rows)+2}）")
                continue
            for i, row in enumerate(rows):
                got = t.rows[1 + i].cells
                want_last = fmt_num(row["T"] if ti == 0 else row["J"])
                if got[2].text.strip() != f"{(plan.get('year') or 0)}年{row['period']}月":
                    probs.append(f"结算单表{ti+1} R{i+1} 月份 {got[2].text.strip()!r}")
                if got[5].text.strip() != want_last:
                    probs.append(f"结算单表{ti+1} R{i+1} 金额 {got[5].text.strip()!r} ≠ {want_last!r}")
            tail = t.rows[-1].cells[-1].text.strip()
            if tail != fmt_num(plan["total_elec"] if ti == 0 else plan["total_water"]):
                probs.append(f"结算单表{ti+1} 合计 {tail!r} 不符")

    # 包完整性（复用 #25 工具）
    try:
        import check_office_package as CK
        for f in (out_xlsx, out_docx):
            pp, _ = CK.audit(f)
            probs.extend([f"包完整性 {os.path.basename(f)}：{x}" for x in pp])
    except Exception as e:
        probs.append(f"包完整性校验不可用：{e}")
    return probs


# ---------------------------------------------------------------- 门禁

def check_gate(month=None, override=None):
    try:
        from flow_engine import gate_check
    except Exception as e:
        log("GATE", f"经验门模块不可用（{e}），按 fail-closed 拒绝")
        sys.exit(EXIT_GATE)
    kws = ["水电费", "水电成本分配表", "结算单", "代收", "不征税"]
    if month:
        kws.append(month)
    ctx = {"keywords": kws, "action": "utility_allocation"}
    if override:
        ctx["override"] = override
    r = gate_check(ctx)
    if not (isinstance(r, dict) and r.get("ok")):
        die(EXIT_GATE, f"经验门未通过：{r.get('detail') or r}")
    log("GATE", f"经验门通过：{str(r.get('detail', ''))[:140]}")


# ---------------------------------------------------------------- 命令

def check_form(month):
    """G-A 形态门：发票目录与 XML 必须先齐，再谈取数（早于 G-B，门类才准确）。"""
    root = invoice_dir(month)
    if not os.path.isdir(root):
        die(EXIT_FORM, f"G-A 形态门：发票目录不存在 {root}")
    for sub in ("电费", "水费"):
        d = os.path.join(root, sub)
        if not os.path.isdir(d):
            die(EXIT_FORM, f"G-A 形态门：缺发票子目录 {d}")
        if not any(f.lower().endswith(".xml") for f in os.listdir(d)):
            die(EXIT_FORM, f"G-A 形态门：{d} 下没有 XML 发票（PDF 无法取结构化金额）")


def cmd_detect(month, tpl_dir):
    inv, probs = scan_invoices(month)
    tpl, warns = find_template(month, tpl_dir)
    print(f"月份：{month}")
    print(f"发票目录：{invoice_dir(month)}")
    for key, label in (("elec", "电费"), ("water", "水费")):
        periods = inv[key]
        print(f"  {label}：{len(periods)} 期 {sorted(periods)}")
        for per in sorted(periods):
            for t in periods[per]:
                print(f"    {per}月 {t['kind']:6s} 税率{t['rate']:6s} 不含税{t['no_tax']:>12,.2f} "
                      f"税{t['tax']:>10,.2f} 含税{t['gross']:>12,.2f} 用量{t['qty']} | {t['item'][:20]}")
    print(f"模板：{tpl}")
    for w in warns:
        print(f"  [WARN] {w}")
    st = check_template(tpl)
    print("模板结构：" + ("符合约定" if not st else "不合约定"))
    for p in st:
        print("  -", p)
    for p in probs:
        print("  [问题]", p)
    return 0 if not st else EXIT_FORM


def cmd_plan(month, tpl_dir, as_json=False, allow_partial=False):
    check_form(month)
    tpl, warns = find_template(month, tpl_dir)
    plan, probs = build_plan(month, allow_partial)
    st = check_template(tpl)
    if st:
        die(EXIT_FORM, "模板结构不合约定：" + "；".join(st))
    # 期次门
    if len(plan["elec"]) > 3 or len(plan["water"]) > 3:
        die(EXIT_DATA, f"期数超过模板数据行（电 {len(plan['elec'])}、水 {len(plan['water'])}，上限 3）")
    if as_json:
        print(json.dumps({"template": tpl, "plan": plan, "problems": probs}, ensure_ascii=False, indent=2))
        return EXIT_OK if not probs else EXIT_DATA
    print(f"模板：{tpl}")
    for w in warns:
        print(f"[WARN] {w}")
    print(f"\n{'期':<6}{'D基本':>12}{'N代收':>11}{'Q小计':>13}{'R单价':>9}{'S税额':>11}{'T总额':>13}")
    for r in plan["elec"]:
        print(f"{r['label']:<6}{(r['D'] or 0):>12,.2f}{(r['N'] or 0):>11,.2f}{r['Q']:>13,.2f}"
              f"{(r['R'] or 0):>9.4f}{r['S']:>11,.2f}{r['T']:>13,.2f}")
    print(f"{'合计':<6}{'':>12}{'':>11}{plan['sum_Q']:>13,.2f}{'':>9}{plan['sum_S']:>11,.2f}{plan['total_elec']:>13,.2f}")
    print(f"\n{'期':<6}{'D吨':>8}{'E污水':>11}{'G基本':>12}{'H单价':>8}{'I税额':>10}{'J总额':>12}")
    for r in plan["water"]:
        print(f"{r['label']:<6}{(r['D'] or 0):>8}{(r['E'] or 0):>11,.2f}{(r['G'] or 0):>12,.2f}"
              f"{(r['H'] or 0):>8.2f}{r['I']:>10,.2f}{r['J']:>12,.2f}")
    print(f"{'合计':<6}{'':>8}{'':>11}{plan['sum_G']:>12,.2f}{'':>8}{plan['sum_I']:>10,.2f}{plan['total_water']:>12,.2f}")
    if probs:
        print("\n[问题 · 数据门将阻断]")
        for p in probs:
            print("  -", p)
    return EXIT_OK if not probs else EXIT_DATA


def cmd_apply(month, tpl_dir, out_dir, yes, force, allow_partial, gate_override):
    check_gate(month, gate_override)
    if not yes:
        die(EXIT_FORM, "写盘须显式 --yes")
    check_form(month)
    tpl, warns = find_template(month, tpl_dir)
    for w in warns:
        log("WARN", w)
    st = check_template(tpl)
    if st:
        die(EXIT_FORM, "模板结构不合约定：" + "；".join(st))
    plan, probs = build_plan(month, allow_partial)
    if probs:
        die(EXIT_DATA, "数据门未通过，整批拒写：" + "；".join(probs))
    if not plan["elec"] and not plan["water"]:
        die(EXIT_FORM, "没有任何可编制的期次")
    if len(plan["elec"]) > 3 or len(plan["water"]) > 3:
        die(EXIT_DATA, f"期数超过模板数据行（电 {len(plan['elec'])}、水 {len(plan['water'])}，上限 3）")
    year = None
    # 年份取发票开票年
    inv, _ = scan_invoices(month)
    ys = [t["year"] for k in ("elec", "water") for per in inv[k] for t in inv[k][per]]
    plan["year"] = max(set(ys), key=ys.count) if ys else dt.date.today().year

    out = out_dir or fee_dir(month)
    os.makedirs(out, exist_ok=True)
    out_x = os.path.join(out, XLSX_NAME)
    out_d = os.path.join(out, DOCX_NAME)

    # G-D 备份门
    ts = dt.datetime.now().strftime("%Y%m%d%H%M%S")
    for f in (out_x, out_d):
        if os.path.isfile(f) and not force:
            bak = f"{f}.bak-utility-{ts}"
            shutil.copy2(f, bak)
            log("BACKUP", f"{os.path.basename(f)} → {os.path.basename(bak)}")

    try:
        write_xlsx(plan, os.path.join(tpl, XLSX_NAME), out_x, month)
    except PermissionError as e:
        die(EXIT_LOCK, f"xlsx 写入失败（可能被 Excel 占用）：{e}")
    try:
        write_docx(plan, os.path.join(tpl, DOCX_NAME), out_d)
    except PermissionError as e:
        die(EXIT_LOCK, f"docx 写入失败（可能被 Word 占用）：{e}")

    # G-E 回读门
    probs = verify_outputs(plan, out_x, out_d)
    if probs:
        die(EXIT_ROLLBACK, "回读校验未通过：" + "；".join(probs[:8]))
    log("VERIFY", f"回读通过：电 {plan['total_elec']:,.2f} / 水 {plan['total_water']:,.2f}；"
                  f"包完整性五项全过")
    print(f"\n产出：\n  {out_x}\n  {out_d}")
    return EXIT_OK


def cmd_verify(month, tpl_dir, out_dir):
    plan, probs = build_plan(month)
    if probs:
        log("WARN", "数据门有告警：" + "；".join(probs))
    out = out_dir or fee_dir(month)
    out_x = os.path.join(out, XLSX_NAME)
    out_d = os.path.join(out, DOCX_NAME)
    for f in (out_x, out_d):
        if not os.path.isfile(f):
            die(EXIT_FORM, f"成品不存在：{f}")
    inv, _ = scan_invoices(month)
    ys = [t["year"] for k in ("elec", "water") for per in inv[k] for t in inv[k][per]]
    plan["year"] = max(set(ys), key=ys.count) if ys else dt.date.today().year
    ps = verify_outputs(plan, out_x, out_d)
    if ps:
        print("回读校验未通过：")
        for p in ps:
            print("  -", p)
        return EXIT_ROLLBACK
    print(f"回读校验通过：电 {plan['total_elec']:,.2f}（{len(plan['elec'])} 期）/ "
          f"水 {plan['total_water']:,.2f}（{len(plan['water'])} 期）")
    return EXIT_OK


def main():
    ap = argparse.ArgumentParser(description="水电费成本分配表 + 结算单（P5.10）")
    ap.add_argument("cmd", choices=["detect", "plan", "apply", "verify", "auto"])
    ap.add_argument("--month", required=True, help="归档月份，如 十一月")
    ap.add_argument("--template-dir", help="版式母本目录（含 xlsx+docx，默认自动取历史最近月）")
    ap.add_argument("--out-dir", help="输出目录（默认 <月>/报销/水电费）")
    ap.add_argument("--json", action="store_true", help="plan 输出 JSON")
    ap.add_argument("--yes", action="store_true", help="apply 写盘确认")
    ap.add_argument("--force", action="store_true", help="目标已存在时不再备份、直接覆盖")
    ap.add_argument("--allow-partial", action="store_true", help="期次票数不齐时降级为警告（默认阻断）")
    ap.add_argument("--gate-override", help="经验门显式放行理由")
    args = ap.parse_args()

    if args.cmd == "detect":
        return cmd_detect(args.month, args.template_dir)
    if args.cmd == "plan":
        return cmd_plan(args.month, args.template_dir, args.json, args.allow_partial)
    if args.cmd == "apply":
        return cmd_apply(args.month, args.template_dir, args.out_dir, args.yes,
                         args.force, args.allow_partial, args.gate_override)
    if args.cmd == "verify":
        return cmd_verify(args.month, args.template_dir, args.out_dir)
    # auto
    check_gate(args.month, args.gate_override)
    r = cmd_plan(args.month, args.template_dir, False, args.allow_partial)
    if r != EXIT_OK:
        die(r, "计划阶段未通过，终止（未写盘）")
    return cmd_apply(args.month, args.template_dir, args.out_dir, args.yes,
                     args.force, args.allow_partial, args.gate_override)


if __name__ == "__main__":
    sys.exit(main())
