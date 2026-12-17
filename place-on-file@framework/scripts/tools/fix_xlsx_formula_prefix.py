#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fix_xlsx_formula_prefix.py — 修复 editor_sdk(save_file) 保存 xlsx 后公式被写成 <f>=SUM(...)</f> 的问题

背景（FE-20260806-010）：
    腾讯本地 editor_sdk 的 save_file 把公式写入 xlsx 时，在 <f> 元素内多保留了一个前导 '='。
    OOXML 规范要求 <f> 内容**不带**前导 '='（正确：<f>SUM(D6:M6)</f>）。
    结果：openpyxl 读出 '==SUM(D6:M6)'，Excel/WPS 打开时公式失效（显示为错误或文本）。
    只要用 editor_sdk 保存过含公式的 xlsx，就必须跑本脚本修一次。

用法：
    python fix_xlsx_formula_prefix.py <xlsx路径> [更多xlsx路径...]
    python fix_xlsx_formula_prefix.py --check <xlsx路径>     # 只检测不修改

特点：
    - zip 级逐条复制，只改 xl/worksheets/*.xml 内的 <f> 前导 '='，其余字节原样保留（不丢格式/样式/合并单元格）
    - 幂等：已正确的文件不会被改坏
依赖：Python 标准库（zipfile / re），无第三方依赖
"""
import sys, re, zipfile, shutil, os

PAT = re.compile(r'(<f\b[^>]*>)=')


def scan(path):
    """返回 (受影响文件数, 前导'='公式总数)"""
    files, total = 0, 0
    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            if not (n.startswith('xl/worksheets/') and n.endswith('.xml')):
                continue
            txt = z.read(n).decode('utf-8', 'ignore')
            c = len(PAT.findall(txt))
            if c:
                files += 1
                total += c
    return files, total


def fix(path, verbose=True):
    tmp = path + '.fixtmp'
    total = 0
    with zipfile.ZipFile(path, 'r') as zin, \
         zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename.startswith('xl/worksheets/') and item.filename.endswith('.xml'):
                txt = data.decode('utf-8')
                new, n = PAT.subn(r'\1', txt)
                if n:
                    total += n
                    if verbose:
                        print(f"  {item.filename}: 修复 {n} 处")
                    data = new.encode('utf-8')
            zout.writestr(item, data)
    if total:
        shutil.move(tmp, path)
    else:
        os.remove(tmp)
    return total


def main(argv):
    if not argv:
        print(__doc__)
        return 1
    check_only = argv[0] == '--check'
    paths = argv[1:] if check_only else argv
    if not paths:
        print("error: 缺少 xlsx 路径")
        return 1
    for p in paths:
        if not os.path.isfile(p):
            print(f"[SKIP] 文件不存在: {p}")
            continue
        f, t = scan(p)
        print(f"=== {os.path.basename(p)} ===")
        if t == 0:
            print("  公式格式正常，无需修复")
            continue
        print(f"  检测到 {f} 个工作表、共 {t} 处前导 '=' 公式")
        if check_only:
            continue
        n = fix(p)
        f2, t2 = scan(p)
        print(f"  已修复 {n} 处；复检残留 {t2} 处 -> {'OK' if t2 == 0 else '仍有问题'}")
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
