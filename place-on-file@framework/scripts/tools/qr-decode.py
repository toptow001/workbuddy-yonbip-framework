#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""qr-decode.py — 二维码解码工具（归档技能 tool-vault #1）

用途：从二维码交付图片（含微信 JPEG 压缩糊化图）解码出短链/交付链接。
调用：python qr-decode.py <图片路径>
依赖：opencv-python + numpy —— 注意需用**装有 cv2 的解释器**：
      ✅ <WORKBUDDY_HOME>/binaries/python/envs/default/Scripts/python.exe（cv2 5.0.0 + numpy 2.5.1，实测可用）
      ❌ binaries/python/versions/3.13.12/python.exe 无 cv2（2026-09-10 实测 ModuleNotFoundError）
参考：FE-20260803-001 — jsqr / BarcodeDetector 对 JPEG 糊化图失效，OpenCV QRCodeDetector 最稳。
"""
import sys, os, subprocess

sys.dont_write_bytecode = True  # 不产生 __pycache__

# 门禁自检：只读 verify_gate（读 wake 已写入的 .gate_state.json，不重复 grep 经验库）
# 定位技能根：本文件位于 <skill>/scripts/tools/，向上逐级找含 scripts/flow_engine.py 的目录
# （2026-09-10 修复：原写死两级 dirname，脚本从 scripts/ 移入 scripts/tools/ 后
#   skill_dir 变成 scripts，拼出不存在的 scripts/scripts/flow_engine.py → verify_gate 静默
#   returncode=2、stdout 空 → 全部门禁误判 BLOCKED，18 张二维码全部解码失败）
_here = os.path.dirname(os.path.abspath(__file__))
skill_dir = None
for _ in range(4):
    if os.path.isfile(os.path.join(_here, "scripts", "flow_engine.py")):
        skill_dir = _here
        break
    _here = os.path.dirname(_here)
if skill_dir is None:
    skill_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 兜底（旧布局）
gate_cmd = [sys.executable, os.path.join(skill_dir, "scripts", "flow_engine.py"), "verify_gate",
            "--ctx", "{}"]
try:
    r = subprocess.run(gate_cmd, capture_output=True, text=True, timeout=10)
    if r.returncode != 0 or '"ok": false' in r.stdout:
        print(f"[GATE BLOCKED] rc={r.returncode} out={r.stdout.strip()} err={r.stderr.strip()[:200]}")
        sys.exit(2)
    print(f"[GATE] {r.stdout.strip()[:80]}")
except Exception as e:
    print(f"[GATE WARN] {e}", file=sys.stderr)

import cv2
import numpy as np


def _imread(path):
    """读图（兼容中文/含空格路径）。

    2026-09-10 修复：cv2 5.x 在 Windows 上 `imread` 对非 ASCII 路径直接返回 None
    （报 can't open/read file），导致中文文件名的二维码图 100% 解码失败。
    改用 np.fromfile 读字节 + cv2.imdecode 绕开路径编码问题。
    """
    try:
        buf = np.fromfile(path, dtype=np.uint8)
        img = cv2.imdecode(buf, cv2.IMREAD_COLOR)
        if img is not None:
            return img
    except Exception:
        pass
    return cv2.imread(path)


def _try(img):
    det = cv2.QRCodeDetector()
    data, _, _ = det.detectAndDecode(img)
    return data


def _shrink(im, target):
    """按最长边缩到 target（不放大）。大图保护用。"""
    h, w = im.shape[:2]
    s = target / max(h, w)
    if s >= 1.0:
        return im
    return cv2.resize(im, (max(1, int(w * s)), max(1, int(h * s))), interpolation=cv2.INTER_AREA)


def decode(path):
    img = _imread(path)
    if img is None:
        return None, "无法读取图片: " + path

    # 0) 大图保护：微信原图常为 3840x2160，直接读进来再放大 3x 会 OOM
    #    （cv2 抛 Insufficient memory），且超大图本身也解不出码。
    #    先准备多档降采样候选，从大到小依次尝试（2026-09-10：<供应商Y> 4K 图在 1200 档解出）。
    base = _shrink(img, 1600) if max(img.shape[:2]) > 2000 else img
    cands = [("原图", base)]
    for t in (1200, 900, 700, 500):
        sm = _shrink(img, t)
        if sm.shape[:2] != base.shape[:2]:
            cands.append((f"降采样{t}", sm))

    for name, im in cands:
        # 1) 直接
        data = _try(im)
        if data:
            return data, name

        gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY) if im.ndim == 3 else im

        # 2) 灰度
        data = _try(gray)
        if data:
            return data, name + "+灰度"

        # 3) 多尺度放大 + CLAHE 增强 + Otsu 二值化（基于已降采样的小图，不会 OOM）
        h, w = gray.shape
        for scale in (1.5, 2.0, 3.0):
            big = cv2.resize(gray, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_CUBIC)
            clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
            en = clahe.apply(big)
            _, th = cv2.threshold(en, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            data = _try(th)
            if data:
                return data, f"{name}+scale{scale}x+CLAHE+Otsu"

        # 4) 反色
        data = _try(cv2.bitwise_not(gray))
        if data:
            return data, name + "+反色"

    return None, "全链失败（多档降采样/灰度/CLAHE+Otsu/反色）"


def main():
    if len(sys.argv) < 2:
        print("[E] 用法: python qr-decode.py <图片路径>")
        return 2
    data, via = decode(sys.argv[1])
    if data:
        print(data)
        print("[via] " + via, file=sys.stderr)
        return 0
    print("[E] 解码失败：" + via, file=sys.stderr)
    # 失败时自动查经验（红线 #9）
    try:
        subprocess.run(
            [sys.executable, os.path.join(skill_dir, "scripts", "on_failure_check.py"),
             "--keywords", "QR,二维码,qr-decode", "--error", "decode failed"],
            capture_output=True, text=True
        )
    except Exception:
        pass
    return 1


if __name__ == "__main__":
    sys.exit(main())
