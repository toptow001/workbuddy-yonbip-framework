# -*- coding: utf-8 -*-
"""
batch_qr_download.py — 批量二维码发票下载编排器（归档技能 tool-vault #17）
=============================================================================

【前因 / 为什么要这个工具】
    九月批次"扫码下载 18 张发票"耗时约 2.5 小时。根因（复盘确认）：
      ① 解码与下载耦合：二维码解码连爆 bug，卡在最前端，整条下载链被拖死；
      ② 下载无并发、无续传：18 张散在 5 个平台，每张走"解码→判平台→起工具→
         可见 Edge 登录→导航→下 PDF+XML"全流程，一张一张串行；
      ③ 中途要求"全部补 XML"，等于把 18 张重跑一遍，且无续传=全重下。
    真正的"并行下载"被技能红线 R-POF-001（单标签页 + 必须可见 Edge）卡死，
    所以本工具不追求并行，而是追求"解码前置、按平台分组、已存在就跳过"。

【本工具只做"编排"，不解码、不下载；全部复用现成沉淀工具】
    - 解码：逐张调 `qr-decode.py`（OpenCV，已含门禁自检 + 多档降采样解码链）
    - 下载：调 `sichuan-invoice-fetch.js`（四川税务/17dz，单标签批量）
           诺诺平台不混用本工具，单独列出交现有 `invoice-fetch.js` 单链接流程

【遵守的红线 / 设计本意】
    - R-POF-001（单标签 + 必须可见 Edge）：sichuan-invoice-fetch.js 自身单标签，
      本工具只是把"每张调一次"升级为"每组调一次"，绝不 new_tab / 无头。
    - 经验门（红线 #6 / §3.8 被调方强制）：动手下载前调 flow_engine.verify_gate，
      无门禁状态文件/过期/未通过 → 拒绝（exit 2）。
    - 平台不可混用（tool-vault §二）：诺诺页无 Vuex、四川工具不匹配，故诺诺单列。

【幂等续传】
    下载前若 <发票号>.pdf 与 .xml(.zip) 均已存在且非空 → 跳过该张；
    需求变更只补 XML 时，已完整下载的整张自动跳过（注：本工具本期不做
    "只下 XML 不重复下 PDF" 的精细续传，补 XML 仍会整张重下 PDF+XML，但仍是
    分组单标签批量，远快于逐张串行——见 SKILL.md 提速方案 §二）。

【调用】
    python batch_qr_download.py --qr-dir <二维码图目录> --out <落盘目录> [--month 九月] [--apply] [--max-per-call 5]
    python batch_qr_download.py --manifest <已有清单.json> --out <落盘目录> --apply
    （不加 --apply = 只解码+分组+打印计划，不联网、不下载，安全可反复跑）

【依赖】
    Python 标准库 + subprocess；
    调用 qr-decode.py（需装有 cv2 的解释器，见 CV2_PY 常量）、Node（sichuan-invoice-fetch.js，见 NODE 常量）。
"""
from runtime_config import cfg_get, cfg_dict
import os
import sys
import re
import json
import subprocess

sys.dont_write_bytecode = True  # 不产生 __pycache__

# ---------- 解释器 / 运行时路径（环境实测，2026-09-10 核对）----------
# 注意：SKILL.md R2 旧示例写的 3.13.12.old.26392 已不存在、3.13.12 无 cv2，
# 实际可用的是 default venv（cv2 5.0.0 + fitz）。环境变量可覆盖，便于换机。
CV2_PY = os.environ.get(
    "QR_DECODE_PY",
    cfg_get("wb_home") + "/binaries/python/envs/default/Scripts/python.exe",
)
def _find_node():
    """动态探测 node.exe（版本目录会随升级改名，如 22.22.2-2 → 22.22.2-3）。"""
    import shutil
    for root in (cfg_get("wb_home") + "/binaries/node/versions",
                 cfg_get("wb_home") + "/binaries/node/versions"):
        if os.path.isdir(root):
            for d in sorted(os.listdir(root), reverse=True):
                exe = os.path.join(root, d, "node.exe")
                if os.path.isfile(exe):
                    return exe
    return shutil.which("node") or "node"


NODE = os.environ.get("NODE_EXE") or _find_node()

# ---------- 定位技能根与依赖脚本（与 qr-decode.py 同款稳健逻辑）----------
_HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = None
for _ in range(4):
    if os.path.isfile(os.path.join(_HERE, "scripts", "flow_engine.py")):
        SKILL_DIR = _HERE
        break
    _HERE = os.path.dirname(_HERE)
if SKILL_DIR is None:
    SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 兜底
FLOW_ENGINE = os.path.join(SKILL_DIR, "scripts", "flow_engine.py")
QR_DECODE = os.path.join(SKILL_DIR, "scripts", "tools", "qr-decode.py")
SICHUAN_JS = os.path.join(SKILL_DIR, "scripts", "tools", "sichuan-invoice-fetch.js")


# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------
def _find_inv_no(url):
    """从交付链接提取 20 位发票号（与 sichuan-invoice-fetch.js parseInvNo 同规则）。"""
    m = re.search(r"_(\d{20})_", url)
    return m.group(1) if m else None


def _platform_of(url):
    """按域名判平台 → 选下载工具。平台不可混用。"""
    if "dppt.sichuan.chinatax.gov.cn" in url or "17dz.com" in url:
        return "sichuan"          # sichuan-invoice-fetch.js（单标签批量）
    if "nnfp.jss.com.cn" in url or "of1.cn" in url or "nnfp" in url:
        return "nuonuo"           # 单独交 invoice-fetch.js 单链接流程
    return "unknown"


def _already_done(out_dir, inv_no):
    """续传判定：PDF 与 XML 均已存在且非空 → 视为已完成，可跳过。"""
    if not inv_no:
        return False
    pdf = os.path.join(out_dir, inv_no + ".pdf")
    xmlf = os.path.join(out_dir, inv_no + ".xml")
    xmlz = os.path.join(out_dir, inv_no + ".xml.zip")  # 平台 XML 实为 zip，落盘 .xml.zip
    has_pdf = os.path.isfile(pdf) and os.path.getsize(pdf) > 0
    has_xml = (os.path.isfile(xmlf) and os.path.getsize(xmlf) > 0) or \
              (os.path.isfile(xmlz) and os.path.getsize(xmlz) > 0)
    return has_pdf and has_xml


def _decode_one(img_path):
    """调 qr-decode.py 解一张图，返回 (url, err)。"""
    try:
        r = subprocess.run([CV2_PY, QR_DECODE, img_path],
                            capture_output=True, text=True, timeout=90)
    except Exception as e:
        return None, "调用 qr-decode.py 异常: %s" % e
    if r.returncode != 0:
        return None, (r.stderr.strip() or r.stdout.strip())[:160]
    # qr-decode.py stdout：成功时第一行纯 url，[GATE] 行可能含链接但不是发票 url；
    # [via] 写到 stderr。取 stdout 中第一条 http(s) 链接作为发票 url。
    for line in r.stdout.splitlines():
        s = line.strip()
        if s.startswith("http://") or s.startswith("https://"):
            return s, None
    return None, "stdout 无 url: " + r.stdout.strip()[:120]


def _verify_gate():
    """被调方门禁自检（红线 #6 / §3.8）：只读 wake 写入的 .gate_state.json。"""
    try:
        r = subprocess.run([sys.executable, FLOW_ENGINE, "verify_gate", "--ctx", "{}"],
                            capture_output=True, text=True, timeout=15)
    except Exception as e:
        return False, "门禁调用异常: %s" % e
    out = (r.stdout + r.stderr)
    if '"ok": true' in out.lower() or '"ok":true' in out:
        return True, out.strip()[:200]
    return False, out.strip()[:400]


def _decode_dir(qr_dir):
    """遍历二维码图目录，逐张解码 → 返回 (items, failures)。"""
    exts = (".png", ".jpg", ".jpeg", ".bmp", ".webp")
    imgs = sorted(
        os.path.join(qr_dir, f)
        for f in os.listdir(qr_dir)
        if f.lower().endswith(exts)
    )
    items, failures = [], []
    print("[解码] 目录 %s 共 %d 张图" % (qr_dir, len(imgs)))
    for p in imgs:
        url, err = _decode_one(p)
        if url:
            inv = _find_inv_no(url)
            items.append({
                "file": os.path.basename(p),
                "url": url,
                "invoice_no": inv,
                "platform": _platform_of(url),
            })
            print("  [OK] %s -> %s (平台=%s 发票号=%s)" % (
                os.path.basename(p), url[:60] + ("..." if len(url) > 60 else ""),
                _platform_of(url), inv or "?"))
        else:
            failures.append({"file": os.path.basename(p), "error": err})
            print("  [FAIL] %s : %s" % (os.path.basename(p), err))
    return items, failures


def _group(items):
    """按平台分组。"""
    g = {"sichuan": [], "nuonuo": [], "unknown": []}
    for it in items:
        g[it["platform"]].append(it)
    return g


def _load_manifest(manifest_path):
    """直接吃已有清单（跳过解码）。"""
    with open(manifest_path, encoding="utf-8") as f:
        data = json.load(f)
    items = data.get("invoices", []) if isinstance(data, dict) else data
    for it in items:
        if not it.get("invoice_no"):
            it["invoice_no"] = _find_inv_no(it.get("url", ""))
        if not it.get("platform"):
            it["platform"] = _platform_of(it.get("url", ""))
    return items


def _download_sichuan(group_items, out_dir, apply, max_per_call):
    """四川/17dz 组：单标签批量下载（遵守 R-POF-001）。"""
    todo = [it for it in group_items if not _already_done(out_dir, it["invoice_no"])]
    skip = len(group_items) - len(todo)
    if skip:
        print("  [四川组] 续传：跳过 %d 张已完成，待下载 %d 张" % (skip, len(todo)))
    else:
        print("  [四川组] 待下载 %d 张" % len(todo))
    if not todo:
        return
    if not apply:
        print("  [dry-run] 不联网；计划分 %d 批（每批≤%d）调 sichuan-invoice-fetch.js"
              % ((len(todo) + max_per_call - 1) // max_per_call, max_per_call))
        return
    for i in range(0, len(todo), max_per_call):
        chunk = todo[i:i + max_per_call]
        urls = ",".join(it["url"] for it in chunk)
        print("  [下载] 第 %d/%d 批（%d 张）..." % (
            i // max_per_call + 1,
            (len(todo) + max_per_call - 1) // max_per_call,
            len(chunk)))
        try:
            r = subprocess.run([NODE, SICHUAN_JS, "--urls", urls, "--dir", out_dir],
                                capture_output=True, text=True, timeout=600)
            # 进度同时写在 out_dir/_fetch.log；这里回显关键行
            for ln in (r.stdout + r.stderr).splitlines():
                if any(k in ln for k in ("[GATE", "[done]", "[E]", "saved", "FAIL", "BLOCKED")):
                    print("    " + ln.strip()[:160])
            if r.returncode != 0:
                print("    [WARN] 该批返回码 %d，详见 %s/_fetch.log" % (r.returncode, out_dir))
        except Exception as e:
            print("    [EXC] 第 %d 批异常: %s" % (i // max_per_call + 1, e))


def main():
    args = sys.argv[1:]
    qr_dir = None
    manifest = None
    out_dir = None
    month = None
    apply = False
    max_per_call = 5
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--qr-dir":
            qr_dir = args[i + 1]; i += 2
        elif a == "--manifest":
            manifest = args[i + 1]; i += 2
        elif a == "--out":
            out_dir = args[i + 1]; i += 2
        elif a == "--month":
            month = args[i + 1]; i += 2
        elif a == "--max-per-call":
            max_per_call = int(args[i + 1]); i += 2
        elif a == "--apply":
            apply = True; i += 1
        else:
            i += 1

    if not out_dir:
        print("[E] 必须指定 --out <落盘目录>")
        return 2
    os.makedirs(out_dir, exist_ok=True)

    if not qr_dir and not manifest:
        print("[E] 必须指定 --qr-dir <二维码图目录> 或 --manifest <清单.json>")
        return 2

    # 1) 解码 / 加载清单
    if manifest:
        items = _load_manifest(manifest)
        failures = []
        print("[清单] 直接加载 %s，共 %d 条" % (manifest, len(items)))
    else:
        if not os.path.isdir(qr_dir):
            print("[E] 二维码目录不存在: %s" % qr_dir)
            return 2
        items, failures = _decode_dir(qr_dir)

    if not items:
        print("[E] 无任何可下载发票（解码全失败或被过滤）")
        return 1

    # 2) 分组
    g = _group(items)

    # 3) 打印计划
    print("\n========== 分组计划 ==========")
    print("四川/17dz 组: %d 张" % len(g["sichuan"]))
    print("诺诺组(单列, 交 invoice-fetch.js 单链接): %d 张" % len(g["nuonuo"]))
    if g["unknown"]:
        print("未知平台(需人工处理): %d 张" % len(g["unknown"]))
        for it in g["unknown"]:
            print("    ? %s  %s" % (it["file"], it["url"]))
    print("解码失败: %d 张" % len(failures))
    for f in failures:
        print("    X %s  %s" % (f["file"], f["error"]))
    if month:
        print("归档月份(单一变量 MONTH): %s" % month)

    # 4) 写 manifest（供下游/调试，即使 dry-run 也写）
    manifest_out = os.path.join(out_dir, "_qr_manifest.json")
    with open(manifest_out, "w", encoding="utf-8") as f:
        json.dump({
            "month": month,
            "invoices": items,
            "grouped": {k: [x["file"] for x in v] for k, v in g.items()},
            "failures": failures,
        }, f, ensure_ascii=False, indent=2)
    print("[manifest] 已写 %s" % manifest_out)

    # 5) 下载（仅 --apply 联网；诺诺组单列不自动下）
    if apply:
        ok, msg = _verify_gate()
        if not ok:
            print("[GATE BLOCKED] 经验门未通过，拒绝下载：\n  " + msg)
            return 2
        print("[GATE] 通过，开始下载")
        if g["sichuan"]:
            _download_sichuan(g["sichuan"], out_dir, apply=True, max_per_call=max_per_call)
        else:
            print("  [四川组] 无")
        if g["nuonuo"]:
            print("\n  [诺诺组] 本工具不自动下载（平台不可混用），请用 invoice-fetch.js 逐张处理：")
            for it in g["nuonuo"]:
                print("    node %s \"%s\" --dir %s" % (os.path.basename(SICHUAN_JS).replace("sichuan-invoice-fetch.js", "invoice-fetch.js"), it["url"], out_dir))
        if g["unknown"]:
            print("\n  [未知平台] 需人工确认下载方式，未处理。")
    else:
        print("\n[dry-run] 未加 --apply，仅解码+分组+计划，未联网。确认无误后加 --apply 执行下载。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
