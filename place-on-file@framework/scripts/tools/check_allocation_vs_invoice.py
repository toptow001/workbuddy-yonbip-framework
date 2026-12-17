# -*- coding: utf-8 -*-
"""
材料耗用分配表 × 发票金额 多维度核对
口径（用户 2026-11-18 确立）：
    增值税专用发票 -> 不含税金额
    增值税普通发票 -> 含税金额
维度：① 逐 sheet  ② 逐结算包（一般+安全合并）  ③ 按票种  ④ 全表合计
"""
from runtime_config import cfg_get, cfg_dict
import argparse
import glob
import os
import sys
import xml.etree.ElementTree as ET
import fitz

sys.path.insert(0, cfg_get("wb_home") + "/skills/place-on-file/scripts/tools")
import build_material_allocation as B

MONTH = "十一月"
OUT = cfg_get("archive_root") + "/报表/十一月材料耗用分配表与发票金额核对报告.md"


def invoice_info(pkg):
    """返回 dict(no_tax, tax_incl, kinds, files, note)"""
    d = B.inv_dir(MONTH, pkg)
    if not d:
        return {"ok": False, "note": "未找到发票目录"}
    no_tax = tax = 0.0
    kinds, files, rates = set(), [], set()
    for f in sorted(os.listdir(d)):
        if not f.lower().endswith(".xml") or "作废" in f:
            continue
        root = B._open_invoice_xml(os.path.join(d, f))
        if root is None:
            continue
        a = root.find(".//TotalAmWithoutTax")
        b = root.find(".//TotalTax-includedAmount")
        if a is None or b is None or not a.text or not b.text:
            continue
        no_tax += float(a.text)
        tax += float(b.text)
        for r in root.iter("TaxRate"):
            if r.text:
                rates.add(f"{float(r.text)*100:g}%")
        files.append(f)
    if not files:
        return {"ok": False, "note": "无可用发票 XML"}
    # 票种：看 PDF 抬头（"专用发票" / "普通发票"）
    for p in glob.glob(os.path.join(d, "*.pdf")):
        if "作废" in os.path.basename(p):
            continue
        try:
            t = fitz.open(p)[0].get_text()[:800]
        except Exception:
            continue
        if "专用发票" in t:
            kinds.add("专票")
        elif "普通发票" in t:
            kinds.add("普票")
    if not kinds:
        kinds.add("未识别")
    return {"ok": True, "no_tax": round(no_tax, 2), "tax": round(tax, 2),
            "kinds": kinds, "files": files, "note": "",
            "rates": sorted(rates), "n_inv": len(files)}


def main():
    global MONTH, OUT
    ap = argparse.ArgumentParser()
    ap.add_argument("--month", default=MONTH)
    ap.add_argument("--out", default=None)
    ap.add_argument("--xlsx", default=None, help="分配表工作簿（默认自动找 0出库/材料耗用分配表*.xlsx）")
    a = ap.parse_args()
    MONTH = a.month
    if a.out:
        OUT = a.out
    plans, problems = B.scan(MONTH)

    # 金额一律以**磁盘上工作簿的实际数值**为准（不能用 scan 重算值，否则改了口径就会自证一致）
    import openpyxl
    out_dir = B.out_root(MONTH)
    if a.xlsx:
        xlsx = a.xlsx
    else:
        cands = [f for f in glob.glob(os.path.join(out_dir, "材料耗用分配表*.xlsx"))
                 if not os.path.basename(f).startswith("~$")]
        xlsx = cands[0] if cands else None
    if not xlsx or not os.path.exists(xlsx):
        raise SystemExit(f"未找到分配表工作簿：{xlsx}")
    wb = openpyxl.load_workbook(xlsx, data_only=True)
    print(f"核对对象: {xlsx}")
    missing = []
    for p in plans:
        ws = wb[p["sheet"]] if p["sheet"] in wb.sheetnames else None
        if ws is None:
            missing.append(p["sheet"])
            p["amount"] = 0.0
            continue
        v = ws[p["cell"]].value
        p["amount"] = round(float(v), 2) if v not in (None, "") else 0.0
    if missing:
        print(f"[警告] 工作簿缺 sheet: {missing}（该包按 0 计入）")

    pkgs = {}
    for p in plans:
        pkgs.setdefault(p["pkg"], []).append(p)

    rows, pkg_rows = [], []
    for pkg, ps in pkgs.items():
        info = invoice_info(pkg)
        sheet_sum = round(sum(x["amount"] for x in ps), 2)
        # 口径金额
        if info["ok"]:
            basis_txt = "+".join(sorted(info["kinds"]))
            base = info["tax"] if info["kinds"] == {"普票"} else info["no_tax"]
        else:
            basis_txt, base = "无票", None
        # 包级差额（一般+安全 合计 vs 发票口径）
        pkg_diff = None if base is None else round(sheet_sum - base, 2)
        pkg_rows.append({"pkg": pkg, "sheets": ps, "sum": sheet_sum, "base": base,
                         "kind": basis_txt, "diff": pkg_diff, "info": info})
        for p in ps:
            solo = None if base is None else round(p["amount"] - base, 2)
            rows.append({"pkg": pkg, "sheet": p["sheet"], "dest": p["dest"],
                         "amount": p["amount"], "base": base, "kind": basis_txt,
                         "solo": solo, "n": len(ps), "basis": p["basis"]})

    # ---------------- 维度①：逐 sheet
    print("=" * 108)
    print("维度① 逐 sheet（仅对「一包一张表」且非钢筋例外的可直接逐张比对）")
    print(f"{'sheet':<26}{'去向':<6}{'分配额':>14}{'发票口径':>14}{'差额':>12}  判定")
    for r in sorted(rows, key=lambda x: x["sheet"]):
        if r["n"] > 1:
            verdict = "同包拆分，见维度②"
        elif r["dest"] in ("steel",):
            verdict = "出库单例外"
        elif r["base"] is None:
            verdict = "无发票，不可比"
        elif abs(r["solo"]) < 0.005:
            verdict = "一致"
        else:
            verdict = f"不一致 {r['solo']:+,.2f}"
        b = "—" if r["base"] is None else f"{r['base']:,.2f}"
        d = "—" if r["solo"] is None else f"{r['solo']:+,.2f}"
        print(f"{r['sheet']:<26}{r['dest']:<6}{r['amount']:>14,.2f}{b:>14}{d:>12}  {verdict}")

    # ---------------- 维度②：逐结算包
    print("\n" + "=" * 108)
    print("维度② 逐结算包（一般+安全 合计 vs 发票口径；同包拆分必须在这里归零）")
    print(f"{'结算包':<26}{'张':<3}{'分配合计':>14}{'发票口径':>14}{'差额':>12}  票种")
    for r in sorted(pkg_rows, key=lambda x: x["pkg"]):
        b = "—" if r["base"] is None else f"{r['base']:,.2f}"
        d = "—" if r["diff"] is None else f"{r['diff']:+,.2f}"
        print(f"{r['pkg'][:24]:<26}{len(r['sheets']):<3}{r['sum']:>14,.2f}{b:>14}{d:>12}  {r['kind']}")

    # ---------------- 维度③：按票种
    print("\n" + "=" * 108)
    print("维度③ 按发票类型分组")
    for k in ("专票", "普票", "无票"):
        sub = [r for r in pkg_rows if (r["kind"] == k if k != "无票" else r["base"] is None)]
        if not sub:
            continue
        s = round(sum(x["sum"] for x in sub), 2)
        b = round(sum(x["base"] or 0 for x in sub), 2)
        d = round(s - b, 2) if k != "无票" else None
        print(f"  {k}: {len(sub)} 包 | 分配 {s:,.2f} | 发票 {b:,.2f} | 差 {('—' if d is None else format(d,'+,.2f'))}")

    # ---------------- 维度④：合计
    tot = round(sum(r["amount"] for r in rows), 2)
    print("\n" + "=" * 108)
    print(f"维度④ 全表合计: {tot:,.2f}（{len(rows)} 张）")
    print("=" * 108)

    # ---------------- 报告
    issues = []
    for r in pkg_rows:
        if r["base"] is None:
            issues.append((r["pkg"], "无发票", r["sum"], None))
        elif r["diff"] and abs(r["diff"]) >= 0.005:
            issues.append((r["pkg"], "包级差额", r["sum"], r["diff"]))

    with open(OUT, "w", encoding="utf-8") as f:
        w = f.write
        w(f"# {MONTH}《材料耗用分配表》金额与发票核对报告\n\n")
        w("**核对口径**（2026-11-18 确立）：增值税**专用发票**取「不含税金额」，增值税**普通发票**取「含税金额」。\n\n")
        w(f"分配表：`0出库/材料耗用分配表2026.11.xlsx`（{len(rows)} 张）　合计 **{tot:,.2f}**\n\n")
        w("## 一、逐结算包核对（一般 + 安全 合并后与发票比对）\n\n")
        w("| 结算包 | 张数 | 分配合计 | 发票口径 | 差额 | 票种 | 结论 |\n|---|---:|---:|---:|---:|---|---|\n")
        for r in sorted(pkg_rows, key=lambda x: x["pkg"]):
            if r["base"] is None:
                b, d, v = "—", "—", "无发票，不可比"
            else:
                b, d = f"{r['base']:,.2f}", f"{r['diff']:+,.2f}"
                v = "✅ 一致" if abs(r["diff"]) < 0.005 else ("⚠️ 出库单例外" if r["pkg"].startswith(("<供应商前缀>供应链钢筋", "<供应商前缀>贸易")) else "❌ 不一致")
            w(f"| {r['pkg']} | {len(r['sheets'])} | {r['sum']:,.2f} | {b} | {d} | {r['kind']} | {v} |\n")
        w("\n## 二、逐张 sheet 明细\n\n")
        w("| sheet | 去向 | 分配额 | 发票口径 | 差额 | 说明 |\n|---|---|---:|---:|---:|---|\n")
        for r in sorted(rows, key=lambda x: x["sheet"]):
            if r["n"] > 1:
                note = "同包拆分，与同包另一张合并后归零（见上表）"
            elif r["dest"] == "steel":
                note = "钢筋/钢材例外：取出库单不含税"
            elif r["base"] is None:
                note = "无发票"
            elif abs(r["solo"]) < 0.005:
                note = "一致"
            else:
                note = f"**差 {r['solo']:+,.2f}**"
            b = "—" if r["base"] is None else f"{r['base']:,.2f}"
            d = "—" if r["solo"] is None else f"{r['solo']:+,.2f}"
            w(f"| {r['sheet']} | {r['dest']} | {r['amount']:,.2f} | {b} | {d} | {note} |\n")
        w("\n## 三、按票种汇总\n\n| 票种 | 包数 | 分配合计 | 发票合计 | 差额 |\n|---|---:|---:|---:|---:|\n")
        for k in ("专票", "普票", "无票"):
            sub = [r for r in pkg_rows if (r["kind"] == k if k != "无票" else r["base"] is None)]
            if not sub:
                continue
            s = round(sum(x["sum"] for x in sub), 2)
            b = round(sum(x["base"] or 0 for x in sub), 2)
            d = "—" if k == "无票" else f"{s-b:+,.2f}"
            w(f"| {k} | {len(sub)} | {s:,.2f} | {b:,.2f} | {d} |\n")
        w(f"\n## 四、合计\n\n分配表 {len(rows)} 张，合计 **{tot:,.2f}**。\n")
        w("\n## 五、发票要素明细\n\n| 结算包 | 票种 | 税率 | 张数 | 不含税 | 税额 | 含税 | 本次采用 |\n|---|---|---|---:|---:|---:|---:|---:|\n")
        for r in sorted(pkg_rows, key=lambda x: x["pkg"]):
            i = r["info"]
            if not i["ok"]:
                w(f"| {r['pkg']} | 无票 | — | 0 | — | — | — | — |\n")
                continue
            use = i["tax"] if i["kinds"] == {"普票"} else i["no_tax"]
            w(f"| {r['pkg']} | {'/'.join(sorted(i['kinds']))} | {'/'.join(i['rates']) or '—'} | {i['n_inv']} | "
              f"{i['no_tax']:,.2f} | {round(i['tax']-i['no_tax'],2):,.2f} | {i['tax']:,.2f} | {use:,.2f} |\n")
        w("\n## 六、需处理事项\n\n")
        REASON = {
            "<供应商前缀>供应链钢筋": "**出库单口径例外**：钢筋/钢材按出库单不含税入账（跨期领料），与发票差额属正常，不判错、不改写。",
            "<供应商前缀>贸易": "**无票**：九月/十月/十一月发票目录下均无对应发票，分配额取出库单，无法与发票核对；需确认是否漏开票或后续补票。",
            "鑫钰智达": "**已闭环（2026-11-23）**：整包仅安全表时改按发票入账额取数（18,956.82），与发票逐分一致；出库单逐张舍入会低 0.01。",
            "<项目B>": "**已闭环（2026-11-23）**：1% 普票按**含税**入账（1,390.00 / 950.00），出入库单与分配表同口径；表已改。",
        }
        if issues:
            for pkg, kind, amt, diff in issues:
                why = next((v for k, v in REASON.items() if pkg.startswith(k)), "")
                if kind == "无发票":
                    w(f"- **{pkg}**：分配 {amt:,.2f}。{why}\n")
                else:
                    w(f"- **{pkg}**：分配 {amt:,.2f}，与发票口径差 **{diff:+,.2f}**。{why}\n")
        else:
            w("- 无\n")
        w("\n---\n\n*由 `scripts/tools/check_allocation_vs_invoice.py` 生成；金额取自工作簿单元格实际值*\n")
    print(f"\n报告已写入: {OUT}")


if __name__ == "__main__":
    main()
