# -*- coding: utf-8 -*-
"""
separate_safety_outbound.py — 出库单"安全文明施工"与一般材料**按内容拆分**工具
================================================================================
背景（关联 SE-20261012-004，覆盖旧 SE-20260806-016 整单改名规则）：
    出库单里混有"安全文明施工"用途的记录。按用户 2026-10-12 定规：
    **不是把整单改名**，而是按内容拆成两个文件——
      - 含"安全文明施工"字样的页 → `{包名}安全文明施工出库单.pdf`
      - 其余页（一般材料，含空白页——保守不丢页）→ `{包名}出库单.pdf`
    最终效果：一般材料出库一个文件，安全材料出库一个文件，供《材料耗用分配表》
    分别归类（安全 → J12「供应商（安全）」表；一般 → K6）。

判定口径（逐页）：
    - 逐页抽取文本（fitz），CLEAR 关键词命中 → 该页判 safety。
      CLEAR：安全文明施工 / 安全文明 / 文明施工 / 安全施工 / 安全费 /
             安全防护 / 临边防护 / 文明施工费 / 安全用品
    - 无 CLEAR 但有笼统词（BORDERLINE：安全/防护/安全帽/劳保/临边/消防）→
      该页保守归入一般文件，同时记入 uncertain 清单交人工确认（不阻塞拆分）。
    - 空白页（无文字层/无内容）→ 归入一般文件（保守不丢页）。

组合决策（按包）：
    - 无 safety 页            → 纯一般：不动
    - 全部为 safety 页(±空白)  → 纯安全：单文件 `{base}安全文明施工出库单.pdf`
                                （原 `{base}出库单.pdf` 改名；旧命名 `{base}安全出库单.pdf`
                                 统一改名为 `{base}安全文明施工出库单.pdf`）
    - safety + 一般 混合       → 拆两文件，删除原混合文件

幂等：目标 `{base}安全文明施工出库单.pdf` 已存在 → 该包视为已处理，跳过
      （历史旧命名 `{base}安全出库单.pdf` 会被统一转正，非幂等跳过对象）；
      --force 可强制重处理（先删旧目标再拆）。
备份：同根目录仅首次 --apply 备一份（.safety-bak-done 标记）；dry-run 不备份。

用法：
    python separate_safety_outbound.py <0出库根目录> [--no-backup] [--force-backup] [--apply] [--force]
    --apply        实际拆分/改名；不加则只报告（dry-run）
    --force        对已拆分过的包强制重处理
"""
import os, sys, shutil, datetime, re
import fitz  # PyMuPDF

CLEAR = ["安全文明施工", "安全文明", "文明施工", "安全施工", "安全费",
         "安全防护", "临边防护", "文明施工费", "安全用品"]
BORDERLINE = ["安全", "防护", "安全帽", "劳保", "临边", "消防"]

SAFETY_SUFFIX = "安全文明施工出库单"
OLD_SAFETY_SUFFIX = "安全出库单"  # 历史命名（整单改名时代），遇到则转正


def page_texts(path):
    """逐页抽取文本，返回 [(page_no_1based, text)]；顺带返回是否扫描件。"""
    doc = fitz.open(path)
    out = []
    try:
        for i, pg in enumerate(doc):
            out.append((i + 1, pg.get_text("text")))
    finally:
        doc.close()
    return out


def classify_page(text):
    """单页判定：'safety' | 'uncertain' | 'normal' | 'blank'"""
    if not text.strip():
        return "blank", []
    for k in CLEAR:
        if k in text:
            return "safety", [k]
    hit = [k for k in BORDERLINE if k in text]
    if hit:
        return "uncertain", hit
    return "normal", []


def base_name(filename):
    """从出库单文件名提取包名 base：去掉 出库单/安全文明施工出库单/安全出库单 后缀。"""
    stem = os.path.splitext(filename)[0]
    stem = re.sub(r"安全文明施工出库单$", "", stem)
    stem = re.sub(r"安全出库单$", "", stem)
    stem = re.sub(r"出库单$", "", stem)
    return stem


def split_pdf(src, keep_pages, dst):
    """把 src 的 keep_pages（1-based 列表）抽出存为 dst。
    若 dst 与 src 同路径（混合单的一般页要占用原文件名），先写临时文件、
    再删源、最后改名——直接 save 到正被读取的源文件会报
    `FzErrorSystem: cannot remove file ... Permission denied`（FE-20261111-002）。"""
    same = os.path.abspath(src) == os.path.abspath(dst)
    tmp = dst + ".tmp-split.pdf" if same else dst
    doc = fitz.open(src)
    out = fitz.open()
    for p in keep_pages:
        out.insert_pdf(doc, from_page=p - 1, to_page=p - 1)
    out.save(tmp, deflate=True, garbage=4)
    out.close()
    doc.close()
    if same:
        force_del(src)
        os.rename(tmp, dst)


def force_del(p):
    import ctypes, time
    for _ in range(3):
        if ctypes.windll.kernel32.DeleteFileW(str(p)):
            return True
        time.sleep(0.3)
    return False


def process_one(path, apply=False, force=False, uncertain_out=None):
    """处理单个出库单 PDF。返回 (action, detail)。
    action: 'split' | 'to_safety' | 'normal' | 'skip' | 'already_safety'
    uncertain_out: 可选 list，收集「疑似安全词」页（供调用方报告，避免 apply 后二次读文件）。"""
    d, f = os.path.split(path)
    base = base_name(f)
    safety_dst = os.path.join(d, base + SAFETY_SUFFIX + ".pdf")
    normal_dst = os.path.join(d, base + "出库单.pdf")
    rel_safety = os.path.basename(safety_dst)

    # 幂等：本身已是安全命名 → 无需处理（避免同路径 rename 与半成品误判）
    if os.path.abspath(path) == os.path.abspath(safety_dst):
        return "already_safety", "已是安全文明施工命名，无需处理"

    # 幂等：安全目标已存在 → 已处理过
    # 例外：源混合单仍在（上次拆到一半，安全页已写、一般页/删源未完成）→ 继续续做
    if os.path.exists(safety_dst) and not force and not os.path.exists(normal_dst):
        return "skip", "已存在 %s（幂等跳过，--force 可重处理）" % rel_safety

    pages = page_texts(path)
    safety_p, normal_p, blank_p, uncertain_p = [], [], [], []
    scanned = all(not t.strip() for _, t in pages)
    for no, t in pages:
        kind, hits = classify_page(t)
        if kind == "safety":
            safety_p.append(no)
        elif kind == "blank":
            blank_p.append(no)
        elif kind == "uncertain":
            normal_p.append(no)  # 保守归一般
            uncertain_p.append(no)
            if uncertain_out is not None:
                uncertain_out.append((no, hits))
        else:
            normal_p.append(no)

    if scanned:
        return "skip", "扫描件（无文字层）——无法自动按内容拆分，需人工视觉定位后手动拆"

    if not safety_p:
        # 纯一般：不动；但若当前是历史旧命名（安全出库单.pdf）且实际无安全页 → 转正为一般名单名
        if OLD_SAFETY_SUFFIX + ".pdf" in f or SAFETY_SUFFIX + ".pdf" in f:
            if apply:
                if os.path.exists(normal_dst) and normal_dst != path:
                    return "skip", "一般文件已存在，旧命名文件保留待人工处理"
                os.rename(path, normal_dst)
                return "to_normal", "旧命名转正为 %s（内容无安全页）" % os.path.basename(normal_dst)
            return "to_normal", "将转正为 %s（内容无安全页）" % os.path.basename(normal_dst)
        return "normal", "无安全文明施工页，不动"

    if not normal_p and not blank_p:
        # 纯安全：单文件改名（出库单.pdf / 安全出库单.pdf → 安全文明施工出库单.pdf）
        if apply:
            if os.path.exists(safety_dst) and safety_dst != path:
                return "skip", "目标已存在"
            os.rename(path, safety_dst)
            return "to_safety", "纯安全单 → %s" % rel_safety
        return "to_safety", "纯安全单 → %s" % rel_safety

    # 混合：拆两文件
    detail = "混合单：安全页%s + 一般页%s（空白页%s并入一般）" % (
        safety_p, normal_p, blank_p or "无")
    if apply:
        if force and os.path.exists(safety_dst):
            force_del(safety_dst)
        # 安全页文件已存在（上次拆到一半）→ 不重写，只补一般页
        resumed = os.path.exists(safety_dst)
        if not resumed:
            split_pdf(path, safety_p, safety_dst)
        split_pdf(path, normal_p + blank_p, normal_dst)
        if os.path.abspath(path) != os.path.abspath(normal_dst) and os.path.exists(path):
            force_del(path)
        return "split", detail + (" → 续做完成（安全页沿用上次结果）" if resumed
                                 else " → 已拆分并删除原混合文件")
    return "split", detail + " → 预览（--apply 执行）"


def process(root, apply=False, backup=True, force_backup=False, force=False, ask_callback=None):
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        raise SystemExit("目录不存在: %s" % root)

    # 整树备份（改前，幂等：同根已备过则跳过）
    if backup:
        marker = os.path.join(root, ".safety-bak-done")
        if os.path.exists(marker) and not force_backup:
            print("已存在备份标记 %s，跳过整树备份（如需强制重备加 --force-backup）" % marker)
        else:
            ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
            bak = root + ".bak-safety-" + ts
            while os.path.exists(bak):
                ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
                bak = root + ".bak-safety-" + ts
            shutil.copytree(root, bak)
            try:
                with open(marker, "w", encoding="utf-8") as mf:
                    mf.write("backup at " + ts + "\n")
            except Exception:
                pass
            print("已备份 0出库 目录 -> %s" % bak)

    pdfs = sorted(
        os.path.join(dp, f)
        for dp, _, fs in os.walk(root)
        for f in fs if f.lower().endswith(".pdf") and "出库单" in f
    )
    results = {"split": [], "to_safety": [], "to_normal": [], "normal": [], "skip": []}
    uncertain = []
    for p in pdfs:
        rel = os.path.relpath(p, root)
        _uq = []
        action, detail = process_one(p, apply=apply, force=force, uncertain_out=_uq)
        results.setdefault(action, []).append((rel, detail))
        # uncertain 提示：页级疑似词保守归一般文件，仅报告不阻塞。
        # 注意：apply 模式下 process_one 可能已改名/拆分/删除原文件，
        # 故疑似页由 process_one 内部回传，**禁止**在此再次 page_texts(旧路径)
        # （FE-20261111-002：曾因二次读旧路径抛 pymupdf.FileNotFoundError 中断整批）。
        for no, hits in _uq:
            uncertain.append((rel, no, hits))

    print("\n========== 扫描结果（按内容拆分模式） ==========")
    print("混合单已/将拆分: %d" % len(results["split"]))
    for rel, detail in results["split"]:
        print("  [拆分] %s\n         %s" % (rel, detail))
    print("\n纯安全单改名: %d" % len(results["to_safety"]))
    for rel, detail in results["to_safety"]:
        print("  [纯安全] %s → %s" % (rel, detail))
    print("\n旧命名转正为一般名: %d" % len(results["to_normal"]))
    for rel, detail in results["to_normal"]:
        print("  [转正] %s → %s" % (rel, detail))
    print("\n纯一般单(不动): %d" % len(results["normal"]))
    for rel, detail in results["normal"]:
        print("  [一般] %s" % rel)
    if results["skip"]:
        print("\n跳过: %d" % len(results["skip"]))
        for rel, detail in results["skip"]:
            print("  [跳过] %s — %s" % (rel, detail))
    print("\n需人工确认(疑似安全页，已保守归一般文件): %d" % len(uncertain))
    for rel, no, hits in uncertain:
        print("  [待确认] %s 第%d页 词:%s" % (rel, no, hits))
    print("\n模式: %s" % ("实际拆分(--apply)" if apply else "预览(dry-run，加 --apply 执行)"))
    return results, uncertain


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(1)
    root = sys.argv[1]
    apply = "--apply" in sys.argv
    nobak = "--no-backup" in sys.argv
    force_bak = "--force-backup" in sys.argv
    force = "--force" in sys.argv
    backup = apply and not nobak
    process(root, apply=apply, backup=backup, force_backup=force_bak, force=force)
