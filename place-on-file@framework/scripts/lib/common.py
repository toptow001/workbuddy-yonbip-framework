# -*- coding: utf-8 -*-
"""
place-on-file 共享工具库（lib/common.py）
========================================
每次归档中可复用的纯函数集合，供各 CLI 脚本与编排器 import 复用，
避免每次归档临时重写。覆盖：解压去前缀、结算单审核表页删除、
发票元数据提取、附件分类与暂存移动。

设计原则：
- 只做"确定性、可复现"的机械动作；涉及判断（如审核表页号）由调用方
  （助手多模态确认 / 文本检测）传入，本模块不擅自猜页号。
- 所有路径基于 MATERIALS_BASE 常量，跨机需改此处。
依赖：pymupdf(fitz)、标准库。运行解释器须含 fitz（3.13.12 已装）。
"""
from runtime_config import cfg_get, cfg_dict
import os
import re
import json
import shutil
import zipfile

import fitz  # pymupdf

# ===== 路径常量 =====
MATERIALS_BASE = cfg_get("archive_root")
STAGING_DIR = os.path.join(MATERIALS_BASE, "暂存")
SETTLE_BASE = os.path.join(MATERIALS_BASE, "2报销单", "供应商")
INVOICE_BASE = os.path.join(MATERIALS_BASE, "1发票")

# =====================================================================
# 0. 易变业务规则数据化（2026-08-12 改造 · 可扩展性）
# ---------------------------------------------------------------------
# 设计动机：原 classify_package_files / detect_audit_pages_text / _extract_seller
# 中"业务类型关键词 / 审核表页标记 / 销方名后缀 / 链接类型→下载方法"均为写死常量，
# 遇到新单据类型 / 新交付平台需改核心代码。现全部外置到
# references/runtime-config.json，由本模块统一读写，并暴露 REGISTER_* 函数供
# 学习系统在新场景自动追加，无需改核心代码即可扩展。
# =====================================================================
_SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_CONFIG_PATH = os.path.join(_SKILL_ROOT, "references", "runtime-config.json")
_CONFIG_CACHE = None

# 内置兜底（文件缺失/损坏时自修复，永不崩；与文件内容结构一致）
_DEFAULT_CONFIG = {
    "audit_page_markers": [
        "计量结算支付审核表",
        "计量支付审核表",
    ],
    "seller_name_suffixes": [
        "公司", "厂", "商行", "商店", "店", "部", "中心", "事务所",
        "医院", "学校", "农家", "专业合作社", "市场",
    ],
    # 包内文件分类规则（按顺序匹配，首个命中生效；无命中按 ext 落入默认桶）
    "package_classify_rules": [
        {"bucket": "qr", "file_types": [".png", ".jpg", ".jpeg"],
         "keywords": ["二维码", "交付"], "qr_short_name_max": 24,
         "name_regex": "^[0-9a-fA-F]{16,}$"},
        {"bucket": "outbound", "file_types": [".pdf"], "keywords": ["出库", "科研"]},
        {"bucket": "inbound", "file_types": [".pdf"], "keywords": ["入库"]},
        {"bucket": "settlement", "file_types": [".pdf"], "keywords": ["结算", "支付申请"]},
        {"bucket": "pay_apply_docx", "file_types": [".docx"], "keywords": ["支付申请", "申请表"]},
    ],
    "package_default_bucket": {"pdf": "invoice_pdf", "docx": "other",
                              "png": "other", "jpg": "other", "jpeg": "other"},
    # 链接类型 → 下载方法（平台域名模式 → 工具脚本）。未知平台回退到首条（保持原四川默认）
    "download_methods": [
        {"host_pattern": "dppt.sichuan.chinatax.gov.cn",
         "tool": "tools/sichuan-invoice-fetch.js",
         "note": "四川税务数电票交付（R-POF-001 单标签规则）"},
        {"host_pattern": "nnfp.jss.com.cn",
         "tool": "tools/invoice-fetch.js",
         "note": "诺诺平台（读 Vuex 直链，见 tool-vault §一#2）"},
        {"host_pattern": "dppt.",
         "tool": "tools/sichuan-invoice-fetch.js",
         "note": "各省电子税务局数电票交付页（同构，跨省共用）"},
        {"host_pattern": "17dz.com",
         "tool": "tools/sichuan-invoice-fetch.js",
         "note": "17dz 邮件交付页，可能只给 XML"},
        {"host_pattern": "17win.com",
         "tool": "tools/sichuan-invoice-fetch.js",
         "note": "17dz 短链入口，须先跟 302"},
    ],
}

_IMAGE_EXTS = (".png", ".jpg", ".jpeg")


def _load_config():
    """读取 runtime-config.json；缺文件/损坏则自修复为内置兜底并落盘。"""
    global _CONFIG_CACHE
    if _CONFIG_CACHE is not None:
        return _CONFIG_CACHE
    try:
        with open(_CONFIG_PATH, encoding="utf-8") as f:
            cfg = json.load(f)
        for k, v in _DEFAULT_CONFIG.items():
            cfg.setdefault(k, v)
    except Exception:
        cfg = dict(_DEFAULT_CONFIG)
        try:
            with open(_CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
    _CONFIG_CACHE = cfg
    return cfg


def _write_config(cfg):
    global _CONFIG_CACHE
    _CONFIG_CACHE = cfg
    try:
        with open(_CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _config_extend(section, item):
    """向某配置列表追加一项并落盘（供 REGISTER_* 调用）。已存在（同字符串/同 host_pattern）则跳过。"""
    cfg = _load_config()
    lst = cfg.setdefault(section, [])
    if section == "download_methods":
        key = item.get("host_pattern")
        if any(m.get("host_pattern") == key for m in lst):
            return cfg
    else:
        if item in lst:
            return cfg
    lst.append(item)
    _write_config(cfg)
    return cfg


def _match_classify_rule(rules, fname, low, ext):
    """按规则序匹配，返回命中 bucket 或 None。"""
    for r in rules:
        fts = r.get("file_types")
        if fts and ext not in fts:
            continue
        kws = r.get("keywords")
        if kws and not any(k in fname for k in kws):
            # 二维码短名规则：文件名(去扩展名)长度 <= 阈值 也视为命中
            if "qr_short_name_max" in r and ext in _IMAGE_EXTS:
                stem = os.path.splitext(fname)[0]
                if len(stem) <= r["qr_short_name_max"]:
                    return r["bucket"]
            # 二维码哈希名规则（2026-12-10 · FE-20261210-001）：供应商交付系统导出的
            # 二维码图是内容哈希名（32 位 hex），既不含关键词又远超短名阈值，须显式认账。
            pat = r.get("name_regex")
            if pat and ext in _IMAGE_EXTS and re.match(pat, os.path.splitext(fname)[0]):
                return r["bucket"]
            continue
        return r["bucket"]
    return None


def REGISTER_PACKAGE_RULE(bucket, keywords, file_types=None, **extra):
    """追加一条包内文件分类规则（业务类型/链接类型易变层自动扩展）。
    例：REGISTER_PACKAGE_RULE("outbound", ["出库单","发料"], [".pdf"])"""
    item = {"bucket": bucket, "keywords": list(keywords)}
    if file_types:
        item["file_types"] = list(file_types)
    item.update(extra)
    _config_extend("package_classify_rules", item)
    return {"ok": True, "rule": item}


def REGISTER_AUDIT_MARKER(marker):
    """追加一个审核表页识别标记（如新结算单模板的页眉文字）。"""
    _config_extend("audit_page_markers", marker)
    return {"ok": True, "marker": marker}


def REGISTER_SELLER_SUFFIX(suffix):
    """追加一个销方名称后缀词（如新出现的单位形态）。"""
    _config_extend("seller_name_suffixes", suffix)
    return {"ok": True, "suffix": suffix}


def REGISTER_DOWNLOAD_METHOD(host_pattern, tool, note=""):
    """追加一条链接类型→下载方法映射（新交付平台自动扩展，无需改核心代码）。
    例：REGISTER_DOWNLOAD_METHOD("invoice.jiangsu.chinatax.gov.cn", "tools/js-invoice-fetch.js", "江苏税务")"""
    _config_extend("download_methods",
                   {"host_pattern": host_pattern, "tool": tool, "note": note})
    return {"ok": True, "method": host_pattern}


def EXTEND_CONFIG(section, item):
    """通用配置追加入口。"""
    _config_extend(section, item)
    return {"ok": True, "section": section}


def resolve_download_method(url):
    """根据链接域名解析下载方法；未知平台返回 None（调用方回退默认）。"""
    cfg = _load_config()
    for m in cfg.get("download_methods", []):
        if m.get("host_pattern") and m["host_pattern"] in (url or ""):
            return m
    return None


# =====================================================================
# 1. 解压（剥离内层单一顶层目录前缀）
# =====================================================================
def unzip_strip_inner(zip_path, dest_dir, flatten=True):
    """解压 zip 到 dest_dir。
    若压缩包内所有条目都位于同一个顶层目录下，则剥离该前缀（flatten）。
    返回解压出的顶层条目名列表。
    """
    os.makedirs(dest_dir, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        names = [n for n in z.namelist() if n]
        strip = False
        prefix = ""
        if flatten and names:
            tops = set(n.split("/")[0] for n in names)
            if len(tops) == 1:
                top = list(tops)[0]
                if all(n.startswith(top + "/") for n in names):
                    strip = True
                    prefix = top + "/"
        if strip:
            for n in names:
                if n.endswith("/"):
                    continue
                data = z.read(n)
                rel = n[len(prefix):]
                if not rel:
                    continue
                out = os.path.join(dest_dir, rel)
                os.makedirs(os.path.dirname(out) or dest_dir, exist_ok=True)
                with open(out, "wb") as f:
                    f.write(data)
        else:
            z.extractall(dest_dir)
    return sorted(os.listdir(dest_dir))


# =====================================================================
# 2. 结算单 PDF —— 审核表页删除（先识别、后删除）
# =====================================================================
def render_pdf_pages(pdf_path, out_dir, dpi=110):
    """逐页渲染为 PNG，返回 PNG 路径列表（便于多模态/人工核对）。"""
    os.makedirs(out_dir, exist_ok=True)
    doc = fitz.open(pdf_path)
    outs = []
    for i, page in enumerate(doc):
        pix = page.get_pixmap(dpi=dpi)
        p = os.path.join(out_dir, "p%02d.png" % (i + 1))
        pix.save(p)
        outs.append(p)
    doc.close()
    return outs


def detect_audit_pages_text(pdf_path):
    """基于文本层检测含审核表页标记的页（0-based）。标记从 runtime-config.json 读取（可扩展）。
    无文本层（纯图片扫描件）返回 []，需调用方用多模态确认页号。
    """
    markers = _load_config().get("audit_page_markers", _DEFAULT_CONFIG["audit_page_markers"])
    doc = fitz.open(pdf_path)
    hits = []
    for i, page in enumerate(doc):
        txt = page.get_text()
        if any(m in txt for m in markers):
            hits.append(i)
    doc.close()
    return hits


def clean_settlement_pdf(pdf_path, pages_to_remove=None, dry_run=False):
    """删除结算单 PDF 中的审核表页。
    pages_to_remove: 1-based 页号列表（由调用方经多模态/文本确认）。
      为 None 时，尝试文本自动检测（仅对含文本层的 PDF 有效）。
    返回实际删除的页号（1-based 列表）。
    """
    if pages_to_remove is None:
        rem0 = detect_audit_pages_text(pdf_path)
        pages_to_remove = [i + 1 for i in rem0]
    pages_to_remove = sorted(set(int(p) for p in pages_to_remove))
    if not pages_to_remove:
        return []
    doc = fitz.open(pdf_path)
    for p in reversed(pages_to_remove):
        if 1 <= p <= doc.page_count:
            doc.delete_page(p - 1)
    if not dry_run:
        tmp = pdf_path + ".tmp"
        doc.save(tmp, deflate=True, garbage=4)
        doc.close()
        shutil.move(tmp, pdf_path)
    else:
        doc.close()
    return pages_to_remove


# =====================================================================
# 3. 发票元数据提取（本地 PDF）
# =====================================================================
_BAD_SELLER_LINE = ("开户银行", "银行账号", "账号", "地址", "电话", "开户行")
_TAXNO_ONLY_RE = re.compile(r"^[0-9A-Z]{15,20}$")
_CORP_RE = re.compile(r"(有限公司|有限责任公司|股份有限公司|有限责任公司分公司|分公司|公司|厂|经营部|商行|商店|中心|事务所|合作社|门市部)$")
_BUYER_HINT = tuple(cfg_dict("subjects").get("buyer_hint", ["<购方简称>"]))


def _extract_seller_by_order(text):
    """行序法：购买方名之后出现的第一个单位名候选 = 销售方。

    立规原因：部分数电票 PDF 文本在销售方税号之后还出现「购方开户银行 / 银行账号」
    等行长数字串，导致原「最后一个税号的上一行」锚点抓错（抓成银行账号行或纯数字，
    见 2026-09-10 九月批次 三齐/成诚/森鑫 三例）。行序法不依赖税号锚点，更稳健。
    """
    lines = [l.strip() for l in text.splitlines()]
    lines = [l for l in lines if l]
    cands = []
    for i, l in enumerate(lines):
        if _TAXNO_ONLY_RE.match(l):
            continue
        if any(b in l for b in _BAD_SELLER_LINE):
            continue
        if any(b in l for b in _BUYER_HINT):
            continue
        if len(l) < 6:
            continue
        if _CORP_RE.search(l):
            cands.append((i, l))
    if not cands:
        return ""
    buyer_idx = [i for i, l in enumerate(lines) if any(b in l for b in _BUYER_HINT)]
    if buyer_idx:
        after = [c for c in cands if c[0] > buyer_idx[0]]
        if after:
            return after[0][1]
    return cands[0][1]


def _extract_seller(text):
    """销售方名称提取（兼容乱序文本）。
    数电发票 pymupdf 文本常因分栏乱序：实际顺序为
    「发票号→开票日期→购买方名→购买方税号→销售方名→销售方税号」。
    优先用行序法（_extract_seller_by_order）；取不到再回退税号锚点/名称标签。
    """
    ordered = _extract_seller_by_order(text)
    if ordered:
        return ordered
    lines = text.splitlines()
    inv_m = re.search(r"\b(\d{20})\b", text)
    inv_no = inv_m.group(1) if inv_m else None
    tids = [m.group(0) for m in re.finditer(r"(?<![0-9A-Z])[0-9A-Z]{15,20}(?![0-9A-Z])", text)]
    tids = [t for t in tids if t != inv_no]
    if tids:
        sell_tid = tids[-1]  # 最后一个税号=销售方
        for i, l in enumerate(lines):
            if sell_tid in l:
                for j in range(i - 1, -1, -1):
                    if lines[j].strip():
                        return lines[j].strip()
    # 回退1：名称：同行
    sm = re.search(r"名称[:：][ \t]*([^\n]+)", text)
    if sm and sm.group(1).strip() and sm.group(1).strip() not in ("名称：", "名称:"):
        return sm.group(1).strip()
    # 回退2：销售方块内首个像公司/单位名的行（后缀词从配置读取，可扩展）
    suffixes = _load_config().get("seller_name_suffixes", _DEFAULT_CONFIG["seller_name_suffixes"])
    suffix_re = "(" + "|".join(re.escape(s) for s in suffixes) + ")"
    m = re.search(r"销售方(.+?)购买方", text, re.S)
    block = m.group(1) if m else text
    for line in block.splitlines():
        s = line.strip()
        if s and re.search(suffix_re, s):
            return s
    return ""


def _extract_total(text):
    """价税合计：先定位竖排大写金额行，取其下一行的 ¥ 金额。
    退化：找『价税合计』下一行 ¥。"""
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    cap_re = re.compile(r"[零壹贰叁肆伍陆柒捌玖拾佰仟万圆角分整]+")
    for i, l in enumerate(lines):
        if cap_re.fullmatch(l):
            for nxt in lines[i + 1:i + 4]:
                tm = re.search(r"¥\s*([\d,]+\.\d{2})", nxt)
                if tm:
                    return float(tm.group(1).replace(",", ""))
    for i, l in enumerate(lines):
        if "价税合计" in l:
            for nxt in lines[i + 1:i + 3]:
                tm = re.search(r"¥\s*([\d,]+\.\d{2})", nxt)
                if tm:
                    return float(tm.group(1).replace(",", ""))
    return None


def _extract_invoice_no(text):
    m = re.search(r"\b(\d{20})\b", text)
    return m.group(1) if m else ""


def _extract_invoice_date(text):
    m = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日", text)
    if m:
        return "%04d-%02d-%02d" % (int(m.group(1)), int(m.group(2)), int(m.group(3)))
    return ""


def extract_invoice_meta(pdf_path):
    """从本地发票 PDF 提取元数据。返回 dict。"""
    doc = fitz.open(pdf_path)
    text = "\n".join(page.get_text() for page in doc)
    doc.close()
    return {
        "seller": _extract_seller(text),
        "total": _extract_total(text),
        "invoice_no": _extract_invoice_no(text),
        "invoice_date": _extract_invoice_date(text),
    }


# =====================================================================
# 4. 附件分类与移动
# =====================================================================
def classify_package_files(dir_path):
    """分类解压目录内文件。返回各桶文件名列表（不含路径）。
    分类关键词/默认桶均从 runtime-config.json 读取（package_classify_rules +
    package_default_bucket），遇到新单据类型可由学习系统 REGISTER_PACKAGE_RULE 追加。

    桶：settlement / inbound / outbound / qr / invoice_pdf / pay_apply_docx / other
    """
    cfg = _load_config()
    rules = cfg.get("package_classify_rules", _DEFAULT_CONFIG["package_classify_rules"])
    defaults = cfg.get("package_default_bucket", _DEFAULT_CONFIG["package_default_bucket"])
    res = {
        "settlement": [], "inbound": [], "outbound": [],
        "qr": [], "invoice_pdf": [], "pay_apply_docx": [], "other": [],
    }
    for f in sorted(os.listdir(dir_path)):
        p = os.path.join(dir_path, f)
        low = f.lower()
        ext = os.path.splitext(low)[1]
        if os.path.isdir(p):
            res["other"].append(f)
            continue
        bucket = _match_classify_rule(rules, f, low, ext)
        if bucket is None:
            bucket = defaults.get(ext.lstrip("."), "other")
        res[bucket].append(f)
    return res


def attach_supplier_root(month, base=MATERIALS_BASE, subject="供应商"):
    """附件（报销单侧）供应商包落位的根目录，自适应两种历史布局。
    subject: 科目目录名，默认「供应商」；同月第二批结算用「供应商2」（四月/五月/十二月已有先例）。

    ① 老布局：`2报销单/供应商/{月}/报销/供应商/`（十月及以前，月内含「报销 / 付款」两层）
    ② 平铺布局：`2报销单/供应商/{月}/供应商/`（十一月起，包直接放该层，月内按科目平铺）

    判定（2026-11-11 修正）：**默认老布局**。月内存在 `报销` 或 `付款` 子层 → ①；
    只有当月内无 `报销`/`付款` 层、且 `{月}/供应商` 下已存在「含 PDF 的包夹」
    （说明该层确实被当作归档层用）时，才用 ②。

    立因：2026-11-11 十一月首跑时月内只有 `{月}/供应商`（供应商 zip 暂存层），
    误判为平铺布局，把 17 包附件放错层级；用户随后按 `付款/ + 报销/供应商/` 重建目录，
    证明**老布局才是主约定**，`{月}/供应商` 只是原始交付暂存层。
    """
    month_dir = os.path.join(base, "2报销单", "供应商", month)
    old = os.path.join(month_dir, "报销", subject)
    flat = os.path.join(month_dir, subject)
    if os.path.isdir(os.path.join(month_dir, "报销")) or os.path.isdir(os.path.join(month_dir, "付款")):
        return old
    if os.path.isdir(flat):
        for d in os.listdir(flat):
            p = os.path.join(flat, d)
            if os.path.isdir(p) and any(x.lower().endswith(".pdf") for x in os.listdir(p)):
                return flat
    return old


def move_outbound_to_0(dir_path, settle_name, month, base=MATERIALS_BASE, subject="供应商"):
    """把 dir_path 内出库单(含科研出库单)移到 0出库/{settle_name}/。
    返回 (目标目录, 移动列表)。"""
    out0 = os.path.join(attach_supplier_root(month, base, subject), "0出库", settle_name)
    os.makedirs(out0, exist_ok=True)
    moved = []
    for f in sorted(os.listdir(dir_path)):
        if "出库" in f and f.lower().endswith(".pdf"):
            src = os.path.join(dir_path, f)
            shutil.move(src, os.path.join(out0, f))
            moved.append(f)
    return out0, moved


def cleanup_package(dir_path, keep_predicate, base=MATERIALS_BASE):
    """把 dir_path 内不满足 keep_predicate 的文件/夹移到 暂存。
    keep_predicate(fname)->bool。返回移走列表。"""
    staging = os.path.join(base, "暂存")
    os.makedirs(staging, exist_ok=True)
    moved = []
    for f in sorted(os.listdir(dir_path)):
        if keep_predicate(f):
            continue
        src = os.path.join(dir_path, f)
        dst = os.path.join(staging, f)
        if os.path.exists(dst):
            dst = os.path.join(staging, "%s_%s" % (os.path.basename(dir_path.rstrip("/\\")), f))
        shutil.move(src, dst)
        moved.append(f)
    return moved


def abs_invoice_dir(month, subfolder, subject="供应商"):
    """归档发票目标目录的绝对路径。subject 默认「供应商」，第二批结算用「供应商2」。"""
    return os.path.join(INVOICE_BASE, month, subject, subfolder)
