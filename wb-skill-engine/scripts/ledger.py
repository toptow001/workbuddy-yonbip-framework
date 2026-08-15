# -*- coding: utf-8 -*-
"""
ledger.py —— 通用台账写入器（wb-skill-engine 通用）
=================================================
两个框架技能（归档 / 用友制单）共用：把一条记录写进 Excel 台账。
核心能力（与具体业务无关，全部参数化）：
  · 列定位：按 values 的键名实时匹配表头，自动适应列序重排 / 改名 / 新增列；
  · 样式模板：每个字段的字体/对齐/数字格式/边框，取自该列“最底部有值的数据行”
    （即用户最近一次手动调整后的样式），新行逐列套用；
  · 锁文件检测：写入前检测 Excel 锁文件（~$ 前缀），被占用即拒绝写入；
  · 格式基线：维护格式快照 JSON，写入时比对并报告变化（仅提示，不影响录入）。

路径与“状态机取值”由调用方提供（config.ledger_xlsx 或 --path），
本文件不写死任何本机路径、组织名、业务字段。

用法（命令行）：
  python ledger.py --path "台账.xlsx" append   --data '{"列名":"值",...}'
  python ledger.py --path "台账.xlsx" locate   --key "关联发票号" --value "2611..."
  python ledger.py --path "台账.xlsx" update   --key "关联发票号" --value "2611..." --data '{...}'
  python ledger.py --path "台账.xlsx" init
  python ledger.py --path "台账.xlsx" audit
  （--skill 可替代 --path：自动读该技能 config.json 的 ledger_xlsx）
"""
import os, json, re, argparse, sys
from copy import copy
from datetime import datetime

try:
    from openpyxl.utils import get_column_letter
except Exception:
    get_column_letter = None

HEADER_STYLE_REF = 1  # 表头样式参考列（新增列写表头时用）


def _resolve_path(skill_dir, path):
    if path:
        return path
    if skill_dir:
        cfg = {}
        p = os.path.join(skill_dir, "config.json")
        if os.path.isfile(p):
            try:
                cfg = json.load(open(p, encoding="utf-8"))
            except Exception:
                cfg = {}
        if cfg.get("ledger_xlsx"):
            return cfg["ledger_xlsx"]
    raise SystemExit("[E] 未指定台账路径（--path 或 config.ledger_xlsx）")


def _check_lock(path):
    """写入前检测 Excel 锁文件（~$ 前缀）。被占用即拒绝写入。"""
    lock = os.path.join(os.path.dirname(path), "~$" + os.path.basename(path))
    if os.path.exists(lock):
        raise SystemExit(
            "[E] 台账正被 Excel 打开（检测到锁文件 %s）。禁止写入以免丢失尚未保存的改动；"
            "请先在 Excel 中保存并关闭该文件，再重试。" % os.path.basename(lock))


def _is_date_fmt(nf):
    nf = (nf or "").lower()
    return ("y" in nf) or ("d" in nf)


def _is_num_fmt(nf):
    return any(ch in (nf or "") for ch in "#0¥$,￥")


def _parse_date(s):
    s = (s or "").strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y年%m月%d日"):
        try:
            return datetime.strptime(s, fmt).date()
        except Exception:
            pass
    return None


def _parse_num(s):
    s = (s or "").strip().replace("¥", "").replace("￥", "").replace(",", "").replace("，", "")
    try:
        return float(s)
    except Exception:
        return None


def build_index(ws):
    """返回 列名 -> 列号；按表头实时匹配（适应重排/改名）。"""
    idx = {}
    for c in ws[1]:
        h = (c.value or "").strip()
        if h:
            idx.setdefault(h, c.column)
    return idx


def template_for_column(ws, col):
    """取该列“最底部有值的数据行”作样式模板。"""
    for r in range(ws.max_row, 1, -1):
        cell = ws.cell(row=r, column=col)
        if cell.value is not None:
            return cell
    if ws.max_row >= 2:
        return ws.cell(row=2, column=col)
    return ws.cell(row=1, column=col)


def apply_style(target, src):
    target.font = copy(src.font)
    target.alignment = copy(src.alignment)
    target.border = copy(src.border)
    target.fill = copy(src.fill)
    target.number_format = src.number_format
    if src.protection:
        target.protection = copy(src.protection)


def coerce(value, tmpl):
    """按模板列的数字格式，把字符串值转成日期/数值，保证类型与格式一致。"""
    nf = tmpl.number_format or "General"
    if isinstance(value, str):
        if _is_date_fmt(nf):
            d = _parse_date(value)
            if d:
                return d
        if _is_num_fmt(nf):
            n = _parse_num(value)
            if n is not None:
                return n
    return value


def _write_values(ws, row, values, idx, header_style_col=HEADER_STYLE_REF):
    """把 values 写入指定行；未知字段自动追加为新的列（样式从已有列继承）。"""
    existing_cols = list(idx.values())
    inherit_src = ws.cell(row=2, column=existing_cols[0]) if existing_cols else ws.cell(row=1, column=1)
    for name, val in values.items():
        col = idx.get(name)
        if col is None:  # 用户新增的列：追加到末尾并写表头
            col = ws.max_column + 1
            hcell = ws.cell(row=1, column=col)
            hcell.value = name
            apply_style(hcell, ws.cell(row=1, column=header_style_col))
            idx[name] = col
        cell = ws.cell(row=row, column=col)
        tmpl = template_for_column(ws, col) if col in existing_cols else inherit_src
        cell.value = coerce(val, tmpl)
        apply_style(cell, tmpl)


def _baseline_for(path):
    return path + ".format_baseline.json"


def detect_changes(ws, idx, baseline=None, path=None):
    """比对当前格式与基线，返回变化清单（仅提示，不影响写入）。"""
    baseline = baseline or _baseline_for(path or "")
    sig = {}
    for name, col in idx.items():
        hc = ws.cell(row=1, column=col)
        tmpl = template_for_column(ws, col)
        sig[name] = {
            "header": hc.value,
            "col": col,
            "numfmt": tmpl.number_format,
            "halign": tmpl.alignment.horizontal,
            "font": "%s/%s/%s" % (tmpl.font.name, tmpl.font.size, "B" if tmpl.font.bold else ""),
            "fill": tmpl.fill.fgColor.rgb if (tmpl.fill and tmpl.fill.patternType) else None,
        }
    changes = []
    if os.path.exists(baseline):
        old = json.load(open(baseline, encoding="utf-8"))
        for name in set(sig) | set(old):
            s, o = sig.get(name), old.get(name)
            if o is None:
                changes.append("[新增列] %s" % name)
            elif s is None:
                changes.append("[删列] %s 已不在当前表头" % name)
            elif s != o:
                diffs = [k for k in ("header", "col", "numfmt", "halign", "font", "fill") if s.get(k) != o.get(k)]
                changes.append("[格式变化] %s: %s" % (name, ", ".join(diffs)))
    else:
        changes.append("[初始化基线] 首次记录格式基线")
    json.dump(sig, open(baseline, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return changes


def _locate_row(ws, idx, key, value):
    kcol = idx.get(key)
    if not kcol:
        return None
    for r in range(2, ws.max_row + 1):
        if str(ws.cell(row=r, column=kcol).value or "") == str(value):
            return r
    return None


def record_append(path, values):
    """新增一行。列按 values 键名实时匹配；未知列自动追加。"""
    _check_lock(path)
    import openpyxl
    wb = openpyxl.load_workbook(path)
    ws = wb[wb.sheetnames[0]]
    idx = build_index(ws)
    changes = detect_changes(ws, idx, _baseline_for(path), path)
    row = ws.max_row + 1
    _write_values(ws, row, values, idx)
    wb.save(path)
    return {"row": row, "changes": changes}


def record_update(path, key, value, values):
    """按关键列定位已有行并回填（定位失败 → 报错退出，拒绝造空行）。"""
    _check_lock(path)
    import openpyxl
    wb = openpyxl.load_workbook(path)
    ws = wb[wb.sheetnames[0]]
    idx = build_index(ws)
    changes = detect_changes(ws, idx, _baseline_for(path), path)
    row = _locate_row(ws, idx, key, value)
    if row is None:
        raise SystemExit("[E] 关键列 %s=%s 在台账中无对应行，禁止静默新建空行。" % (key, value))
    _write_values(ws, row, values, idx)
    wb.save(path)
    return {"row": row, "changes": changes}


def audit_orphans(path, side_fields):
    """巡检孤儿行：side_fields 全空的行。只读输出，不写入。"""
    import openpyxl
    wb = openpyxl.load_workbook(path)
    ws = wb[wb.sheetnames[0]]
    idx = build_index(ws)
    cols = {f: idx.get(f) for f in side_fields if idx.get(f)}
    orphans = []
    for r in range(2, ws.max_row + 1):
        non_empty = any(ws.cell(row=r, column=c).value not in (None, "") for c in cols.values())
        if not non_empty:
            orphans.append({"row": r})
    return orphans


def _load_data(arg):
    if os.path.exists(arg):
        return json.load(open(arg, encoding="utf-8"))
    return json.loads(arg)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill", default="", help="调用方技能目录（用于读 config.ledger_xlsx）")
    ap.add_argument("--path", default="")
    sub = ap.add_subparsers(dest="mode", required=True)

    a = sub.add_parser("append")
    a.add_argument("--data", required=True)
    u = sub.add_parser("update")
    u.add_argument("--key", required=True)
    u.add_argument("--value", required=True)
    u.add_argument("--data", required=True)
    i = sub.add_parser("init")
    au = sub.add_parser("audit")
    au.add_argument("--side_fields", default="", help="逗号分隔的“归档侧”字段，全空即孤儿")

    args = ap.parse_args()
    path = _resolve_path(args.skill, args.path)

    if args.mode == "append":
        res = record_append(path, _load_data(args.data))
        print("写入行号:", res["row"])
    elif args.mode == "update":
        res = record_update(path, args.key, args.value, _load_data(args.data))
        print("写入行号:", res["row"])
    elif args.mode == "init":
        import openpyxl
        wb = openpyxl.load_workbook(path)
        ws = wb[wb.sheetnames[0]]
        idx = build_index(ws)
        changes = detect_changes(ws, idx, _baseline_for(path), path)
        print("格式基线已建立/刷新：")
        for name, col in idx.items():
            tmpl = template_for_column(ws, col)
            print("  %s %s fmt=%r" % (get_column_letter(col) if get_column_letter else col, name, tmpl.number_format))
        if changes:
            print("变化:", *changes, sep="\n  - ")
        return
    elif args.mode == "audit":
        fields = [f for f in args.side_fields.split(",") if f]
        orphans = audit_orphans(path, fields)
        if orphans:
            print("发现孤儿行 %d 条：" % len(orphans))
            for o in orphans:
                print("  row %s" % o["row"])
        else:
            print("未发现孤儿行。")
        return
    # append/update 的变更提示
    print("格式检测:", *(["无变化"] if not res.get("changes") else res["changes"]), sep="\n  - ")


if __name__ == "__main__":
    main()
