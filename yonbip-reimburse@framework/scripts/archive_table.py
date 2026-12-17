# -*- coding: utf-8 -*-
"""
archive_table.py — 归档报告登记表 自适应录入工具（本技能 yonbip-cmjt-reimburse 本地独立副本）
================================================================
核心能力：每次写入时【实时读取 Excel 当前格式】，自动适配，无需用户通知格式变更。

- 列定位：按"规范字段名 + 别名"匹配表头，自动适应列序重排 / 改名 / 新增列。
- 样式模板：每个字段的字体 / 对齐 / 数字格式 / 边框，取自该列"最底部有值的数据行"
  （即用户最近一次手动调整后的样式），新行逐列套用。
- 格式变化检测：维护一份格式基线 JSON，写入时比对并报告变化（供审计，不影响录入）。
- 本文件是【用友制单技能（yonbip-cmjt-reimburse）本地独立副本】，物理位置 skills/yonbip-cmjt-reimburse/scripts/；
  与归档技能（place-on-file）各自维护一份独立副本，互不引用、互不覆盖
  （2026-08-05 撤销"合并为单一源"，恢复两技能各自独立）。
- 关键约束（落实「归档台账填写格式规范」硬性要求，任何触发方式 / 任何阶段都经本脚本）：
  · 写入前检测 Excel 锁文件（~$...），被占用即拒绝写入（归档规则 §二-6，不得另存副本绕过）；
  · K 列「归档路径」写入时强制规范化：绝对路径 + 单反斜杠，相对路径自动补 ARCHIVE_BASE；
  · G/H 列日期经 coerce 转为真正日期类型（非 Excel 序列值）；F 列货币两位。
  **严禁手写 openpyxl 直写《归档报告登记表》**——直写会绕过上述规范化，
  正是此前路径出现 `1发票/...` 相对路径、`C:////` 多斜杠、双反斜杠等不合规的根因。
- 台账列口径一律以 xlsx 实际表头为准，脚本实时读表适配，列变更无需改脚本。

模式（命令行）：
  archive  — 新增一行（发票归档完成；A~E 五列写「（尚未制单）」占位，M 列制单状态=尚未制单）
  batch    — 批量 archive（--data 为 JSON 数组，一次进程写多张）
  yonbip   — 按「关联发票号」定位已有行并回填 A~E（用友制单完成）；
             定位失败即【报错退出】（拒绝静默造 F~L 全空的孤儿行）
  status   — 更新指定发票号的「制单状态」列（制单中 / 已保存待提交 / 已提交）
  audit    — 巡检孤儿行（F~L 全空），只读输出，不写入
  init     — 仅建立/刷新格式基线（不写数据）
  remove   — 按「关联发票号」删除整行（如历史违规的利息行；定位失败即报错，不删任何行）

用法（命令行）：
  python archive_table.py archive --data '{"关联发票号":"...","报销人员":"李钢",...}'
  python archive_table.py batch   --data '[{...},{...}]'
  python archive_table.py yonbip  --invoice 2611... --data '{"用友单据编号":"...","付款状态":"结算成功",...}'
  python archive_table.py status  --invoice 2611... --state 已保存待提交
  python archive_table.py audit
  （可选 --path 指定 xlsx 路径，默认指向知识库登记表；测试请用副本。）
"""
import os, json, re, argparse, sys
from copy import copy
from datetime import date, datetime
from openpyxl.utils import get_column_letter

XLSX = r'<WORKBUDDY_HOME>\knowledge_base\archive_reports.xlsx'
BASELINE = XLSX + '.format_baseline.json'
SHEET = '归档报告登记表'
HEADER_STYLE_REF = 1  # 表头样式参考列（用于新增列时写表头）

# 归档台账合规路径基准（K 列「归档路径」规范化时，相对路径自动补此前缀）
ARCHIVE_BASE = r'<DESKTOP>\<归档根>'

# 制单状态机取值（P0-2，2026-08-03）
STATE_PENDING = '尚未制单'
STATE_IN_PROGRESS = '制单中'
STATE_SAVED = '已保存待提交'
STATE_SUBMITTED = '已提交'
STATES = (STATE_PENDING, STATE_IN_PROGRESS, STATE_SAVED, STATE_SUBMITTED)

# 规范字段名 -> 别名（用于匹配用户可能改过的表头文字 / 重排）
FIELD_ALIASES = {
    '用友单据编号': ['用友单据编号', '单据编号'],
    '用友制单日期': ['用友制单日期', '制单日期'],
    '报告内容摘要': ['报告内容摘要', '摘要'],
    '用友单据类型': ['用友单据类型', '单据类型'],
    '付款状态':     ['付款状态'],
    '价税合计':     ['价税合计', '价税'],
    '归档日期':     ['归档日期'],
    '发票日期':     ['发票日期'],
    '报销人员':     ['报销人员', '报销人'],
    '关联发票号':   ['关联发票号', '发票号'],
    '归档路径':     ['归档路径'],
    '备注':         ['备注'],
    '制单状态':     ['制单状态'],
}

# 归档时，用友侧字段先填占位符（待制单后回填）
YONBIP_PLACEHOLDER = '（尚未制单）'

# 归档侧字段（F~L）—— audit 孤儿行判据：这些字段全空即为孤儿行
ARCHIVE_SIDE_FIELDS = ('价税合计', '归档日期', '发票日期', '报销人员', '关联发票号', '归档路径', '备注')


def _is_date_fmt(nf):
    nf = (nf or '').lower()
    return ('y' in nf) or ('d' in nf)

def _is_num_fmt(nf):
    return any(ch in (nf or '') for ch in '#0¥$,')

def _parse_date(s):
    s = (s or '').strip()
    for fmt in ('%Y-%m-%d', '%Y/%m/%d', '%Y年%m月%d日'):
        try:
            return datetime.strptime(s, fmt).date()
        except Exception:
            pass
    return None

def _parse_num(s):
    s = (s or '').strip().replace('¥', '').replace('￥', '').replace(',', '').replace('，', '')
    try:
        return float(s)
    except Exception:
        return None


def normalize_archive_path(v):
    """归档路径规范化（强制符合《归档报告登记表》首行格式）。

    - 统一为 Windows 反斜杠、折叠多余连续斜杠；
    - 相对路径（以 1发票/2报销单/<归档根> 等开头，或无盘符）自动补前缀 ARCHIVE_BASE；
    - 已为 ARCHIVE_BASE 下的绝对路径则保持原样（仅折叠斜杠）。
    任何阶段、任何触发方式写入台账，K 列都必须经此规范化，杜绝不合规路径。
    """
    if not isinstance(v, str):
        return v
    s = v.strip().replace('/', '\\')
    s = re.sub(r'\\+', lambda m: '\\', s)  # 折叠多斜杠（含 C://// 四斜杠 → 单斜杠）
    if re.match(r'^[A-Za-z]:\\', s):
        return s  # 已是绝对路径
    s = re.sub(r'^(<归档根>\\+)?', '', s)  # 去掉可能的「<归档根>\」前缀
    return ARCHIVE_BASE + '\\' + s


def _check_lock(path):
    """写入前检测 Excel 锁文件（~$ 前缀）。被占用即拒绝写入，避免丢失用户改动。"""
    lock = os.path.join(os.path.dirname(path), '~$' + os.path.basename(path))
    if os.path.exists(lock):
        raise SystemExit(
            '[E] 登记表正被 Excel 打开（检测到锁文件 %s）。按归档规则 §二-6，'
            '禁止写入以免丢失尚未保存的改动；请先在 Excel 中保存并关闭该文件，再重试。'
            % os.path.basename(lock))


def build_index(ws):
    """返回 规范字段名 -> 列号；按表头实时匹配（适应重排/改名）。"""
    headers = {c.column: (ws.cell(row=1, column=c.column).value or '') for c in ws[1]}
    idx = {}
    for canon, aliases in FIELD_ALIASES.items():
        found = None
        for col, h in headers.items():
            if h == canon:
                found = col
                break
        if found is None:
            for col, h in headers.items():
                if any(a in str(h) for a in aliases):
                    found = col
                    break
        if found is not None:
            idx[canon] = found
    return idx


def template_for_column(ws, col):
    """取该列"最底部有值的数据行"作为样式模板（反映用户最近一次手动格式）。"""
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
    nf = tmpl.number_format or 'General'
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


def _write_values(ws, row, values, idx):
    """把 values 写入指定行；未知字段自动追加为新的列。"""
    # 新增列时，数据样式从已有列继承（避免掉回默认样式）
    existing_cols = [c for c in idx.values()]
    inherit_src = ws.cell(row=2, column=existing_cols[0]) if existing_cols else ws.cell(row=1, column=1)
    for canon, val in values.items():
        col = idx.get(canon)
        if col is None:  # 用户新增的列：追加到末尾并写表头
            col = ws.max_column + 1
            hcell = ws.cell(row=1, column=col)
            hcell.value = canon
            apply_style(hcell, ws.cell(row=1, column=HEADER_STYLE_REF))
            idx[canon] = col
        cell = ws.cell(row=row, column=col)
        tmpl = template_for_column(ws, col) if col in existing_cols else inherit_src
        if canon == '归档路径':
            val = normalize_archive_path(val)
        cell.value = coerce(val, tmpl)
        apply_style(cell, tmpl)


def _baseline_for(path):
    """格式基线文件跟随 xlsx 路径（副本测试不污染真实基线）。"""
    return path + '.format_baseline.json'


def detect_changes(ws, idx, baseline=None):
    """比对当前格式与基线，返回变化清单（仅提示，不影响写入）。
    baseline 缺省指向全局 BASELINE；副本路径请传 _baseline_for(path)。
    对 s/o 任一为 None（删列/新增列）做空安全处理（2026-08-03 修复原 bug）。"""
    if baseline is None:
        baseline = BASELINE
    sig = {}
    for canon, col in idx.items():
        hc = ws.cell(row=1, column=col)
        tmpl = template_for_column(ws, col)
        sig[canon] = {
            'header': hc.value,
            'col': col,
            'numfmt': tmpl.number_format,
            'halign': tmpl.alignment.horizontal,
            'font': '%s/%s/%s' % (tmpl.font.name, tmpl.font.size, 'B' if tmpl.font.bold else ''),
            'fill': tmpl.fill.fgColor.rgb if (tmpl.fill and tmpl.fill.patternType) else None,
        }
    changes = []
    if os.path.exists(baseline):
        old = json.load(open(baseline, encoding='utf-8'))
        for canon in set(sig) | set(old):
            s, o = sig.get(canon), old.get(canon)
            if o is None:
                changes.append('[新增列] %s -> %s (col %s)' % (canon, s['header'], s['col']))
            elif s is None:
                changes.append('[删列] %s 已不在当前表头' % canon)
            elif s != o:
                diffs = [k for k in ('header', 'col', 'numfmt', 'halign', 'font', 'fill') if s.get(k) != o.get(k)]
                changes.append('[格式变化] %s: %s' % (canon, ', '.join(diffs)))
    else:
        changes.append('[初始化基线] 首次记录格式基线')
    json.dump(sig, open(baseline, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    return changes


def _locate_row(ws, idx, invoice_no):
    """按关联发票号定位行号；找不到返回 None。"""
    jcol = idx.get('关联发票号')
    if not jcol:
        return None
    for r in range(2, ws.max_row + 1):
        if str(ws.cell(row=r, column=jcol).value or '') == str(invoice_no):
            return r
    return None


def record_archive(values, path=XLSX):
    """新增一行（发票归档完成）。用友侧字段默认占位符，制单状态=尚未制单。"""
    _check_lock(path)
    import openpyxl
    wb = openpyxl.load_workbook(path)
    ws = wb[SHEET]
    idx = build_index(ws)
    changes = detect_changes(ws, idx, _baseline_for(path))
    row = ws.max_row + 1
    # 用友侧占位
    for k in ('用友单据编号', '用友制单日期', '报告内容摘要', '用友单据类型', '付款状态'):
        values.setdefault(k, YONBIP_PLACEHOLDER)
    values.setdefault('制单状态', STATE_PENDING)
    _write_values(ws, row, values, idx)
    wb.save(path)
    return {'row': row, 'changes': changes}


def record_batch(data_list, path=XLSX):
    """批量新增多行（一次进程写多张，减少进程启动与读写次数）。"""
    _check_lock(path)
    import openpyxl
    wb = openpyxl.load_workbook(path)
    ws = wb[SHEET]
    idx = build_index(ws)
    changes = detect_changes(ws, idx, _baseline_for(path))
    rows = []
    for values in data_list:
        row = ws.max_row + 1
        for k in ('用友单据编号', '用友制单日期', '报告内容摘要', '用友单据类型', '付款状态'):
            values.setdefault(k, YONBIP_PLACEHOLDER)
        values.setdefault('制单状态', STATE_PENDING)
        _write_values(ws, row, values, idx)
        rows.append(row)
    wb.save(path)
    return {'rows': rows, 'changes': changes}


def record_yonbip(invoice_no, values, path=XLSX):
    """按关联发票号定位已有行并回填（用友制单完成）。
    定位失败 → 抛错退出（拒绝静默造 F~L 全空的孤儿行，2026-08-03 改进）。"""
    _check_lock(path)
    import openpyxl
    wb = openpyxl.load_workbook(path)
    ws = wb[SHEET]
    idx = build_index(ws)
    changes = detect_changes(ws, idx, _baseline_for(path))
    row = _locate_row(ws, idx, invoice_no)
    if row is None:
        raise SystemExit(
            '[E] 关联发票号 %s 在登记表中无归档行（J 列定位失败）。'
            '禁止静默新建骨架行——请先确认归档流程已完成 P5 落库，'
            '或人工核对发票号后再回填。' % invoice_no)
    _write_values(ws, row, values, idx)
    wb.save(path)
    return {'row': row, 'changes': changes}


def set_status(invoice_no, state, path=XLSX):
    """更新指定发票号的「制单状态」列（制单中/已保存待提交/已提交）。"""
    _check_lock(path)
    if state not in STATES:
        raise SystemExit('[E] 非法制单状态: %s（允许值: %s）' % (state, '/'.join(STATES)))
    import openpyxl
    wb = openpyxl.load_workbook(path)
    ws = wb[SHEET]
    idx = build_index(ws)
    changes = detect_changes(ws, idx, _baseline_for(path))
    row = _locate_row(ws, idx, invoice_no)
    if row is None:
        raise SystemExit('[E] 关联发票号 %s 无归档行，无法更新制单状态。' % invoice_no)
    _write_values(ws, row, {'制单状态': state}, idx)
    wb.save(path)
    return {'row': row, 'changes': changes}


def remove_by_invoice(invoice_no, path=XLSX):
    """按关联发票号删除整行（如按新规则清理历史违规的利息行）。
    定位失败即报错退出，绝不静默删错/多删。"""
    _check_lock(path)
    import openpyxl
    wb = openpyxl.load_workbook(path)
    ws = wb[SHEET]
    idx = build_index(ws)
    row = _locate_row(ws, idx, invoice_no)
    if row is None:
        raise SystemExit('[E] 关联发票号 %s 无归档行，未删除任何行。' % invoice_no)
    ws.delete_rows(row, 1)
    wb.save(path)
    return {'row': row}


def query_pending(path=XLSX):
    """待制单清单（B 兜底）：A 列=占位 且 M 列=尚未制单 且 备注不含「不制单」的行。只读输出。"""
    import openpyxl
    wb = openpyxl.load_workbook(path)
    ws = wb[SHEET]
    idx = build_index(ws)
    a_col = idx.get('用友单据编号')
    m_col = idx.get('制单状态')
    j_col = idx.get('关联发票号')
    note_col = idx.get('备注')
    p = []
    for r in range(2, ws.max_row + 1):
        a = ws.cell(row=r, column=a_col).value if a_col else None
        m = ws.cell(row=r, column=m_col).value if m_col else None
        note = str(ws.cell(row=r, column=note_col).value or '') if note_col else ''
        if str(a or '') == YONBIP_PLACEHOLDER and str(m or '') == STATE_PENDING and '不制单' not in note:
            p.append({'row': r, 'J': ws.cell(row=r, column=j_col).value if j_col else None})
    return p


def audit_orphans(path=XLSX):
    """巡检孤儿行：F~L（归档侧字段）全空的行。只读输出，不写入。"""
    import openpyxl
    wb = openpyxl.load_workbook(path)
    ws = wb[SHEET]
    idx = build_index(ws)
    cols = {f: idx.get(f) for f in ARCHIVE_SIDE_FIELDS if idx.get(f)}
    orphans = []
    for r in range(2, ws.max_row + 1):
        non_empty = any(ws.cell(row=r, column=c).value not in (None, '') for c in cols.values())
        if not non_empty:
            a = ws.cell(row=r, column=idx.get('用友单据编号', 1)).value
            j = ws.cell(row=r, column=idx.get('关联发票号', 1)).value
            orphans.append({'row': r, 'A': a, 'J': j})
    return orphans


def _load_data(arg):
    if os.path.exists(arg):
        return json.load(open(arg, encoding='utf-8'))
    return json.loads(arg)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='mode', required=True)
    a = sub.add_parser('archive')
    a.add_argument('--data', required=True, help='JSON 字符串或文件路径')
    a.add_argument('--path', default=XLSX)
    b = sub.add_parser('batch')
    b.add_argument('--data', required=True, help='JSON 数组字符串或文件路径')
    b.add_argument('--path', default=XLSX)
    y = sub.add_parser('yonbip')
    y.add_argument('--invoice', required=True)
    y.add_argument('--data', required=True)
    y.add_argument('--path', default=XLSX)
    s = sub.add_parser('status')
    s.add_argument('--invoice', required=True)
    s.add_argument('--state', required=True, choices=list(STATES))
    s.add_argument('--path', default=XLSX)
    u = sub.add_parser('audit')
    u.add_argument('--path', default=XLSX)
    pp = sub.add_parser('pending')
    pp.add_argument('--path', default=XLSX)
    i = sub.add_parser('init')
    i.add_argument('--path', default=XLSX)
    rm = sub.add_parser('remove')
    rm.add_argument('--invoice', required=True)
    rm.add_argument('--path', default=XLSX)
    args = ap.parse_args()

    if args.mode == 'archive':
        res = record_archive(_load_data(args.data), args.path)
        print('写入行号:', res['row'])
    elif args.mode == 'batch':
        data = _load_data(args.data)
        if not isinstance(data, list):
            raise SystemExit('[E] batch 模式 --data 必须是 JSON 数组')
        res = record_batch(data, args.path)
        print('批量写入行号:', res['rows'])
    elif args.mode == 'yonbip':
        res = record_yonbip(args.invoice, _load_data(args.data), args.path)
        print('写入行号:', res['row'])
    elif args.mode == 'status':
        res = set_status(args.invoice, args.state, args.path)
        print('状态更新行号:', res['row'], '->', args.state)
    elif args.mode == 'audit':
        orphans = audit_orphans(args.path)
        if orphans:
            print('发现孤儿行 %d 条（F~L 归档侧字段全空）:' % len(orphans))
            for o in orphans:
                print('  row %s | A=%s | J=%s' % (o['row'], o['A'], o['J']))
        else:
            print('未发现孤儿行。')
        return
    elif args.mode == 'pending':
        pend = query_pending(args.path)
        if pend:
            print('待制单 %d 条（A=尚未制单 且 M=尚未制单 且 备注无「不制单」）:' % len(pend))
            for o in pend:
                print('  row %s | J=%s' % (o['row'], o['J']))
        else:
            print('无待制单（所有归档行已制单或标记不制单）。')
        return
    elif args.mode == 'remove':
        res = remove_by_invoice(args.invoice, args.path)
        print('已删除行号:', res['row'], '（发票号 %s）' % args.invoice)
        return
    else:  # init：仅建立/刷新格式基线，不写入数据
        import openpyxl as _ox
        wb = _ox.load_workbook(args.path)
        ws = wb[SHEET]
        idx = build_index(ws)
        changes = detect_changes(ws, idx, _baseline_for(args.path))
        print('格式基线已建立/刷新。当前列序与格式快照:')
        for canon, col in idx.items():
            tmpl = template_for_column(ws, col)
            print(f'  {get_column_letter(col)} {canon:12} fmt={tmpl.number_format!r:16} h={tmpl.alignment.horizontal}')
        if changes:
            print('变化:')
            for c in changes:
                print('  -', c)
        return
    if res['changes']:
        print('格式检测:')
        for c in res['changes']:
            print('  -', c)
    else:
        print('格式检测: 无变化')


if __name__ == '__main__':
    main()
