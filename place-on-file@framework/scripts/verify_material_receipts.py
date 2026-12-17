#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
材料供应商入库单/出库单 不含税金额 三方交叉核对
================================================
针对某月「<归档根>」下所有含入库单的材料供应商归档，抽取：
  - 发票 XML 不含税金额 (TotalAmWithoutTax)
  - 入库单 PDF 无税金额合计 (各页 合计 行求和，以合计行为准)
  - 出库单 PDF 无税金额合计 (0出库/<结算>/ 下全部 *出库单*.pdf 求和)
并做三者交叉比对 + 抽取质量自检。

用法:
  python verify_material_receipts.py --month 八月 [--root <<归档根>根>] [--supplier <结算名>] [--out <报告.md>]
"""
from runtime_config import cfg_get, cfg_dict
import fitz, glob, os, re, xml.etree.ElementTree as ET, argparse, sys

def parse_num(s):
    if s is None: return None
    s = s.replace(",","").replace(" ","").strip()
    if s=="": return None
    try: return float(s)
    except: return None
def rate_of(t):
    t=t.replace("%","").strip()
    try: return float(t)/100 if float(t)>1 else float(t)
    except: return None
def col_centers(words, headers):
    hits={h:[] for h in headers}
    for w in words:
        t=w[4].strip()
        if t in headers: hits[t].append((w[0]+w[2])/2)
    return {h:sum(xs)/len(xs) for h,xs in hits.items() if xs}
def cluster_rows(words, tol=9):
    ws=sorted(words,key=lambda w:(w[1],w[0])); rows=[]; cur=[]; cy=None
    for w in ws:
        if cy is None or abs(w[1]-cy)<=tol: cur.append(w); cy=w[1] if cy is None else (cy*0.5+w[1]*0.5)
        else: rows.append(cur); cur=[w]; cy=w[1]
    if cur: rows.append(cur)
    return rows
def colval(rw, cx, tol=55):
    if cx is None: return None
    best=None; bd=1e9
    for x in rw:
        d=abs((x[0]+x[2])/2-cx)
        if d<bd: bd=d; best=x
    if best is None or bd>tol: return None
    return parse_num(best[4])

def extract_receipt(pdf):
    doc=fitz.open(pdf); HEADS=["入库数量","出库数量","含税单价","含税金额","税率","无税金额"]
    res={"pages":[],"supplier":None,"textlen":0,"scanned":False}; last=None
    for pi,page in enumerate(doc):
        words=page.get_text("words"); txt="".join(w[4] for w in words); res["textlen"]+=len(txt)
        cols=col_centers(words,HEADS)
        if cols: last=cols
        cols=last or {}
        cxw=cols.get("无税金额"); cxh=cols.get("含税金额")
        if pi==0:
            for w in words:
                if w[4].strip()=="分供方":
                    yr=round(w[1]); right=sorted([x for x in words if round(x[1]) in (yr,yr+1,yr-1) and x[0]>w[2] and x[4].strip()],key=lambda x:x[0])
                    if right: res["supplier"]="".join(x[4].strip() for x in right)
                    break
        pr={"wuxui_total":None,"lines":[],"has_total":False,"has_total_row":False,"page_no":pi+1}
        # 页首表头特征（**仅诊断用，不作续表判据**）：系统导出的续表页同样带表头，
        # 而独立页也可能合计行留空，单看表头判不出来。2026-12-10 <供应商前缀>出库 P5/P8/P12 实证。
        pr["has_header"] = any(w[4].strip() in ("单据编号", "物资名称", "序号") for w in words)
        for rw in cluster_rows(words):
            t=[x[4].strip() for x in rw]
            if "合计" in t:
                # has_total_row = 本页**确实有**合计行（不论无税列是否有值）；
                # has_total     = 且取到了无税金额。二者必须分开：用户改单常把
                # 「无税」列清空只留含税（<供应商Z> P1 合计 8,514.00 / 无税空），此时
                # 仍是完整单据，不能因取不到值就退化成"可能续表"。
                pr["has_total_row"]=True
                v=colval(rw,cxw)
                if v is not None: pr["wuxui_total"]=v; pr["has_total"]=True
                continue
            seq=[x for x in rw if re.fullmatch(r"\d{1,4}",x[4].strip()) and (x[0]+x[2])/2<(cxw or 9999)-50]
            if not seq: continue
            wuxui=colval(rw,cxw); hansui=colval(rw,cxh)
            if wuxui is not None: pr["lines"].append({"hansui":hansui,"wuxui":wuxui})
        res["pages"].append(pr)
    res["scanned"] = (res["textlen"] < 50)
    pages = res["pages"]
    total=0.0; suml=0.0; qflags=[]
    for idx, p in enumerate(pages):
        s=sum(l["wuxui"] for l in p["lines"]); suml+=s
        # 「无税」列空白但「含税」有值的行（常见版式：只填含税、无税留空，如北新防水 P1）
        missing=[l for l in p["lines"] if not l["wuxui"] and l["hansui"]]
        if p["wuxui_total"] is not None:
            total+=p["wuxui_total"]
        elif p["lines"]:
            # 合计行漏抽 → 按明细行求和兜底。但**跨页续表**例外：本页无合计行、
            # 紧邻下一页有合计行，说明本页明细已并入下一页的合计，再按行求和就是
            # 重复计入（2026-11-11 明锦实证：入库 P5 已被 P6 合计包含、出库 P1 已被
            # P2 合计包含，重复后分别多算 65884.56 / 22481.95，导致与发票虚假差异）。
            #
            # 判据（2026-12-10 定稿，两案并证）：
            #   ① **本页有合计行、只是「无税」列留空** → 完整单据，明细行完整，
            #      行求和即可（<供应商Z>入库 P1：合计含税 8,514.00、无税列空、行求和 7534.52）。
            #      注意：此时**不能**再看下一页金额，否则被"下一页更大"误杀。
            #   ② **本页无合计行** + 下一页有合计且 ≥ 本页行求和 → 真跨页续表，跳过本页
            #      （<供应商前缀>出库 P5/P8/P12：P5 行求和 383977.84 + P6 行 36910.35 = P6 合计
            #       420888.19，逐分吻合；P8+36910.35… 同构）。
            #      续表页的"表头"往往仍在（系统导出每页带表头），故**表头不能作判据**。
            nxt = pages[idx+1] if idx+1 < len(pages) else None
            if p.get("has_total_row"):
                total+=s
                qflags.append("P%d页合计行「无税」列为空，按明细行求和%.4f计入" % (p["page_no"], s))
            elif (nxt is not None and nxt["has_total"] and nxt["wuxui_total"] is not None
                  and nxt["wuxui_total"] >= s - 0.01):
                qflags.append("P%d页为跨页续表（本页无合计行、合计并入P%d），不单独计入"
                              % (p["page_no"], nxt["page_no"]))
            else:
                total+=s
                qflags.append("P%d页合计行未抽到，按行求和%.4f计入" % (p["page_no"], s))
        if p["has_total"] and p["wuxui_total"] is not None:
            if missing:
                # 有行缺「无税」值 → 行求和必然偏小，据此报差额是**假警报**
                # （北新防水 P1：合计241995.00、行求和65490.00，实际只差版式留空）。
                # 合计行是系统权威值，直接采信，不做行校验。
                qflags.append("P%d页有%d行无税列空白，以系统合计%.2f为准（不按行校验）"
                              % (p["page_no"], len(missing), p["wuxui_total"]))
            elif abs(p["wuxui_total"]-s) > 0.01 and abs(p["wuxui_total"]-s) <= p["wuxui_total"]*0.05:
                # 仅小幅偏差（≤5%）才提示抽取质量（多为列定位轻微偏移）；
                # 大幅偏差说明明细行未逐行落地（版式差异），合计行仍是权威值，
                # 不报警以免误导（北新入库 P1 属后者：行只落地 2 行，差 73%）。
                qflags.append("P%d页合计%.2f≠行求和%.2f(抽取质量)"
                              % (p["page_no"], p["wuxui_total"], s))
            elif abs(p["wuxui_total"]-s) > p["wuxui_total"]*0.05:
                qflags.append("P%d页明细未逐行落地(行求和%.2f)，以系统合计%.2f为准"
                              % (p["page_no"], s, p["wuxui_total"]))
    res["total_wuxui"]=round(total,2); res["total_exact"]=round(total,4); res["sum_lines"]=round(suml,2); res["qflags"]=qflags
    return res

def norm(s): return re.sub(r"[\s]","",s or "").lstrip("0123456789")


def _open_invoice_xml(xf):
    """解析发票 .xml：兼容『真 XML』与『OFD/ZIP 包误命名 .xml』两种形态。

    四川数电发票二维码交付常把 OFD(ZIP) 存成 .xml（魔数 PK），直接 ET.parse 会
    not well-formed 失败 → 发票不含税抽空（报告显示「—」）。此处先解包取内层
    dzfp_*.xml 再解析；非 ZIP 的真 XML 走原路径。"""
    try:
        return ET.parse(xf).getroot()
    except Exception:
        pass
    try:
        import zipfile
        z = zipfile.ZipFile(xf)
        inner = [n for n in z.namelist() if n.lower().endswith(".xml")]
        if not inner:
            return None
        return ET.fromstring(z.read(sorted(inner)[0]))
    except Exception:
        return None


def _wtax_from_invoice_pdf(pdf_path):
    """发票 PDF 回退抽取「合计（不含税）」：取第一个大写金额行之后的首个 ¥ 数值。

    立规原因：2026-09 批次供应商只交付 PDF 发票（无 XML），get_invoices 直接跳过导致
    报告「发票不含税」全空、发票 vs 入库/出库无法比对。此处补 PDF 回退。
    """
    try:
        doc = fitz.open(pdf_path)
        text = "\n".join(p.get_text() for p in doc)
        doc.close()
    except Exception:
        return None
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    vals = []
    for i, l in enumerate(lines):
        m = re.search(r"¥\s*([\d,]+\.\d{2})", l)
        if m:
            vals.append((i, float(m.group(1).replace(",", ""))))
    if not vals:
        return None
    # 价税合计 total：优先取归档文件名中的 ¥金额（命名约定 `¥金额+销方.pdf`）；
    # 回退取文本中最后一个非零 ¥。大写金额行在部分票里不落地为整行（竖排拆散），
    # 因此不再依赖「圆整/元整」锚点（成诚/东铭/南通/晓康 四例因此全空）。
    fname = os.path.basename(pdf_path)
    fm = re.search(r"¥\s*([\d,]+\.\d{2})", fname)
    total = float(fm.group(1).replace(",", "")) if fm else None
    idx = None
    if total is not None:
        cand = [i for i, v in vals if abs(v - total) <= 0.01]
        idx = cand[-1] if cand else None
    if idx is None:
        nz = [(i, v) for i, v in vals if v > 0]
        if not nz:
            return None
        idx, total = nz[-1][0], nz[-1][1]
    before = [(i, v) for i, v in vals if i < idx]
    if len(before) < 2:
        return None
    # 从后向前找相邻对 (不含税, 税额) 满足「不含税 + 税额 = 价税合计」。
    # 扩大搜索范围是因为明细行也可能带 ¥ 金额，只取末尾两个容易抓错（成诚案例）。
    for k in range(len(before) - 2, -1, -1):
        w, tax = before[k][1], before[k + 1][1]
        if abs(w + tax - total) <= 0.05:
            return round(w, 2)
    return None


def get_invoices(inv_root):
    out={}
    if not os.path.isdir(inv_root): return out
    for fol in sorted(os.listdir(inv_root)):
        fd=os.path.join(inv_root,fol)
        if not os.path.isdir(fd): continue
        # 兼容两种 XML 落盘形态：真 XML（*.xml）与 OFD/ZIP 包（*.xml.zip，四川数电票
        # 二维码交付特性）。原 glob 只匹配 *.xml，导致 .xml.zip 全部漏读、退回 PDF 抽取。
        # 换票留证的旧票（文件名含「作废」，如 `[作废-20261111]¥89830.40…`）必须排除，
        # 否则新旧两张票被累加（2026-11-11 晓康：旧票 79495.93 + 新票 75716.63 = 155212.56）。
        xmls = [x for x in (glob.glob(os.path.join(fd, "*.xml"))
                            + glob.glob(os.path.join(fd, "*.xml.zip")))
                if "作废" not in os.path.basename(x)]
        if not xmls:
            # 无 XML：回退 PDF 抽取；同文件夹多张发票累加（如南通木材两张）
            tot=None; seller=""
            for pf in sorted(glob.glob(os.path.join(fd,"*.pdf"))):
                if "作废" in os.path.basename(pf):
                    continue
                w=_wtax_from_invoice_pdf(pf)
                if w is None: continue
                tot=(tot or 0.0)+w
                seller=re.sub(r"^¥[\d,\.]+","",os.path.splitext(os.path.basename(pf))[0])
            if tot is None: continue
            out[fol]={"seller":seller,"wtax":round(tot,2),"wtax_exact":round(tot,4),"tax":None,
                      "incl":None,"folder":fol,"src":"pdf"}
            continue
        # XML 路径同样要支持同文件夹多张发票累加（2026-09-10 修复：
        # 原只解析 xmls[0]，南通木材两张票被算成一张，与入库单差 51431.42）
        tot_w = 0.0; tot_i = 0.0; tot_t = 0.0; seller = ""
        got = False
        for xf in sorted(xmls):
            r = _open_invoice_xml(xf)
            if r is None:
                continue

            def ft(tag, _r=r):
                for c in _r.iter():
                    if c.tag.split('}')[-1] == tag:
                        return (c.text or "").strip()
                return None

            w = parse_num(ft("TotalAmWithoutTax"))
            if w is None:
                continue
            tot_w += w
            tot_i += parse_num(ft("TotalTax-includedAmount")) or 0.0
            tot_t += parse_num(ft("TotalTaxAm")) or 0.0
            seller = ft("SellerName") or seller
            got = True
        if not got:
            continue
        out[fol] = {"seller": seller, "wtax": round(tot_w, 2), "wtax_exact": round(tot_w, 4),
                    "tax": round(tot_t, 2), "incl": round(tot_i, 2), "folder": fol,
                    "n_invoice": len(xmls)}
    return out

def supplier_subject_dirs(parent):
    """同级「供应商」批次目录：供应商、供应商2、供应商3…（同月第二批结算起用 供应商2；
    四月/五月/十二月已有先例）。返回绝对路径列表，按名称排序。"""
    out=[]
    if os.path.isdir(parent):
        for d in sorted(os.listdir(parent)):
            if re.match(r"^供应商\d*$", d) and os.path.isdir(os.path.join(parent,d)):
                out.append(os.path.join(parent,d))
    return out

def get_material_receipts(month_root):
    # 附件供应商包根目录：自适应两种历史布局（老：{月}/报销/供应商；平铺：{月}/供应商）
    # 2026-12-16 扩展：同月多批次（供应商 + 供应商2 …）全部扫描，不再只认「供应商」。
    fu = os.path.join(month_root, "报销")
    roots = supplier_subject_dirs(fu)
    if not roots:
        roots = supplier_subject_dirs(month_root)
    res=[]
    for root in roots:
        if not os.path.isdir(root): continue
        for fol in sorted(os.listdir(root)):
            fd=os.path.join(root,fol)
            if not os.path.isdir(fd) or fol in ("0出库","差旅费"): continue
            rks=glob.glob(os.path.join(fd,"*入库单*.pdf"))
            if not rks: continue
            if len(rks) > 1:
                # 同包多份入库单（用户"修改版"与旧件并存，如 `2xxx入库单.pdf` + `xxx入库单.pdf`）：
                # 取修改时间最新的一份，并明确告警——旧件应由 P5.8 替换流程留证/移暂存，
                # 不能让 glob 顺序决定用哪一份（2026-12-10 <供应商Z>：两份并存，选谁纯看文件名排序）。
                rks.sort(key=lambda f: os.path.getmtime(f), reverse=True)
                print("[WARN] %s 存在 %d 份入库单，取最新：%s（旧件请按替换流程留证）"
                      % (fol, len(rks), os.path.basename(rks[0])))
            cks=glob.glob(os.path.join(root,"0出库",fol,"*出库单*.pdf"))
            res.append({"name":fol,"入库单":rks[0],"出库单":sorted(cks),"subject":os.path.basename(root)})
    return res

def fmt2(x):
    """显示格式化：统一 2 位小数（仅金额列呈现用）。判定与差异金额一律用精确值
    （2026-10-12 用户定：统计差异全部计算精确值、不 round；差额 ≤¥0.01 仍记「一致」；
    差异金额显示精确数）。"""
    if x is None: return "—"
    return f"{x:.2f}"

def fmt_diff(d):
    """差异金额显示：**精确值**（用户 2026-10-12 定规）——不四舍五入到分位，
    仅去除 IEEE754 浮点噪声（round 到 6 位后去尾零）。判定阈值仍是 ≤0.01 记一致。"""
    r = round(d, 6)
    if r == 0:
        r = 0.0
    return f"{r:+.6f}".rstrip("0").rstrip(".")

def diff_cell(a,b):
    """发票不含税 vs 入库/出库无税 的单格结论。
    判定用**精确差**（不 round）：abs(a-b)≤¥0.01 记「一致」；否则差异金额显示精确值
    （带正负号，完整精度——如 -0.0148 不会因显示 round 到 -0.01 而造成"≤0.01 却判差异"的困惑）。"""
    if a is None or b is None: return "—"
    d=a-b  # 精确差，不做 round
    if abs(d)<=0.01: return "一致"
    return "差¥"+fmt_diff(d)

def match_invoice(rec, invs):
    if rec["name"] in invs: return invs[rec["name"]], "文件夹名精确匹配"
    for fol,iv in invs.items():
        ns=norm(iv["seller"]); nr=norm(rec.get("supplier"))
        if iv["seller"] and rec.get("supplier") and (ns==nr or ns in nr or nr in ns):
            return iv, f"销售方名称匹配({iv['seller']})"
    return None, "未找到对应发票"

def build_report(month, root, supplier_filter=None, out=None):
    inv_month=os.path.join(root,"1发票",month)
    month_root=os.path.join(root,"2报销单","供应商",month)
    invs={}
    for _sd in supplier_subject_dirs(inv_month):
        invs.update(get_invoices(_sd))
    recs=get_material_receipts(month_root)
    if supplier_filter:
        recs=[r for r in recs if supplier_filter in r["name"]]
    rows=[]; matched=set()
    for rec in recs:
        ri=extract_receipt(rec["入库单"])
        rec["supplier"]=ri["supplier"]
        ro=None; ow=None; oq=[]
        if rec["出库单"]:
            ow=0.0
            for ck in rec["出库单"]:
                r=extract_receipt(ck); ow+=r.get("total_exact", r["total_wuxui"]); oq+=r["qflags"]
            # ow 保持精确累加值（不 round），判定用精确差；显示时 fmt2 格式化
        inv,how=match_invoice(rec,invs)
        if inv: matched.add(inv["folder"])
        iw=inv.get("wtax_exact", inv["wtax"]) if inv else None
        rw=ri.get("total_exact", ri["total_wuxui"])
        rows.append({"name":rec["name"],"supplier":ri["supplier"],"how":how,
                     "iw":iw,"rw":rw,"ow":ow,
                     "iw_rw":diff_cell(iw,rw),"iw_ow":diff_cell(iw,ow),
                     "rq":ri["qflags"],"oq":oq,
                     "r_scanned":ri["scanned"],"n_ck":len(rec["出库单"]),
                     "inv_seller":inv["seller"] if inv else None,
                     "isrc":inv.get("src") if inv else None})
    unmatched=[fol for fol in invs if fol not in matched]
    # render
    L=[]
    L.append(f"# {month}供应商 入库单/出库单 不含税金额核对报告")
    L.append("")
    L.append(f"> 生成时间口径：归档月份 `{month}`　|　数据根：`<归档根>`　|　核对基准：发票不含税 vs 入库单无税、发票不含税 vs 出库单无税（两方比对，差额标注到分）")
    L.append("")
    n_rw_ok=sum(1 for r in rows if r["iw_rw"]=="一致")
    n_rw_diff=sum(1 for r in rows if r["iw_rw"] not in ("一致","—"))
    n_rw_na=sum(1 for r in rows if r["iw_rw"]=="—")
    n_ow_ok=sum(1 for r in rows if r["iw_ow"]=="一致")
    n_ow_diff=sum(1 for r in rows if r["iw_ow"] not in ("一致","—"))
    n_ow_na=sum(1 for r in rows if r["iw_ow"]=="—")
    n_ck_none=sum(1 for r in rows if r["n_ck"]==0)
    L.append(f"## 一、总览")
    L.append(f"- 材料供应商（含入库单）共 **{len(rows)}** 家")
    L.append(f"- 发票 vs 入库单：**一致 {n_rw_ok}　差异 {n_rw_diff}　无法比对 {n_rw_na}**")
    L.append(f"- 发票 vs 出库单：**一致 {n_ow_ok}　差异 {n_ow_diff}　无法比对 {n_ow_na}**（其中无出库单 {n_ck_none} 家）")
    L.append(f"- 无入库单的发票（非材料供应商，已排除）：{len(unmatched)} 家 → {', '.join(unmatched) if unmatched else '无'}")
    L.append("")
    L.append("## 二、逐户核对明细")
    L.append("")
    L.append("| 结算(供应商) | 分供方 | 发票不含税 | 入库单无税合计 | 出库单无税合计 | 发票vs入库 | 发票vs出库 | 备注 |")
    L.append("|---|---|---:|---:|---:|---|---|---|")
    for r in rows:
        note=[]
        if r["n_ck"]>1: note.append(f"出库含{r['n_ck']}张(可能跨期/科研)，待核")
        if r["rq"]: note.append("入库"+";".join(r["rq"][:1]))
        if r["oq"]: note.append("出库"+";".join(r["oq"][:1]))
        if r.get("isrc")=="pdf": note.append("发票不含税取自PDF(无XML)")
        if r["r_scanned"]: note.append("入库单为扫描件需OCR")
        L.append(f"| {r['name']} | {r['supplier'] or '—'} | {fmt2(r['iw'])} | {fmt2(r['rw'])} | {fmt2(r['ow'])} | {r['iw_rw']} | {r['iw_ow']} | {'；'.join(note) if note else '—'} |")
    L.append("")
    L.append("## 三、待人工核对事项")
    L.append("")
    any_flag=False
    for r in rows:
        flags=[]
        if r["iw_rw"] not in ("一致","—"): flags.append(f"发票不含税({fmt2(r['iw'])}) 与 入库单无税({fmt2(r['rw'])}) 差异 {r['iw_rw']}")
        if r["iw_ow"] not in ("一致","—"): flags.append(f"发票不含税({fmt2(r['iw'])}) 与 出库单无税({fmt2(r['ow'])}) 差异 {r['iw_ow']}")
        if flags:
            any_flag=True
            L.append(f"- **{r['name']}**（{r['supplier']}）：{'；'.join(flags)}")
    if not any_flag:
        L.append("- 无（发票与入库/出库无税金额均一致或仅四舍五入差异）")
    L.append("")
    L.append("## 四、说明与方法")
    L.append("- 仅做两方比对：**发票不含税 vs 入库单无税**、**发票不含税 vs 出库单无税**（不再比对入库 vs 出库）。")
    L.append("- 单元格结论：**判定与差异金额一律用精确值（不 round）**——差额 ≤¥0.01 记「一致」；否则标注差异金额 `差¥±X`（带正负号、**显示完整精度**、仅去浮点噪声，如 `差¥-0.0148`；＝发票不含税 − 入库/出库无税）。正号表示发票金额大于对方，负号相反。三个金额列显示保留 2 位（呈现便利），差异金额不随其 round——故「差异列精确值」与「金额列 2 位相减」可能差一个尾零，以差异列精确值为准。")
    L.append("- **为什么两个 2 位小数相同的金额，一个判「一致」、一个判「差¥+0.01xx」**：判定比的是**精确值**，2 位只是显示。同月实证（侨佳凡）：发票不含税 106061.9500；入库逐页合计精确相加 106061.9440 → 差 0.0060（≤1 分，判一致）；出库逐页合计精确相加 106061.9381 → 差 0.0119（超 1 分，判差异）。两个金额显示同为 106061.94，但精确值差 0.0059，正好跨过 1 分门槛。成因是入库单与出库单**逐行无税金额各自四舍五入**后累加（逐页差 0.0007~0.0037，6 页累到 0.0119），属系统算法尾差，不是错账；发票金额为开票系统按含税/1.13 一次算定，故与之必有分位差。")
    L.append("- 发票不含税金额取自发票 XML `BasicInformation/TotalAmWithoutTax`（无 XML 时回退 PDF 抽取）。")
    L.append("- 入库单/出库单无税金额 = 各页「合计」行「无税金额」求和（以系统合计行为准，不依赖逐行加总）。")
    L.append("- 出库单取 `2报销单/供应商/{月}/报销/供应商/0出库/{结算}/` 下**全部** `*出库单*.pdf` 求和（安全文明施工出库单与一般出库单分文件存放后仍全量计入，按内容拆分不改变合计）。")
    L.append("- 入库单/出库单为文字版 PDF 可直接抽取；若为扫描件（无文字层）需 OCR，本报告会标注。\n- 同月多批次（供应商 / 供应商2 …）会一并扫描合并核对；「供应商2」用于同月第二批结算。")
    L.append("- 配对规则：优先按结算文件夹名精确匹配；失败则按「发票销售方 = 入库单分供方」名称匹配（解决如「2<供应商前缀>供应链7月」↔「<供应商前缀>供应链采购钢材…」的命名差异）。")
    md="\n".join(L)
    if out:
        with open(out,"w",encoding="utf-8") as f: f.write(md)
    return md, rows, unmatched

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--month",default="八月")
    ap.add_argument("--root",default=cfg_get("archive_root"))
    ap.add_argument("--supplier",default=None)
    ap.add_argument("--out",default=None)
    a=ap.parse_args()
    md,rows,unmatched=build_report(a.month,a.root,a.supplier,a.out)
    print(md)
    print("\n[DEBUG] 未匹配发票:", unmatched, file=sys.stderr)
