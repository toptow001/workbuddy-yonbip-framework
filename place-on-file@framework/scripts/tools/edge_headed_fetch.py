# -*- coding: utf-8 -*-
"""edge_headed_fetch.py — Edge 伴随启动 + 发票单标签下载（同进程完成）

立因（2026-09-11 实测）：
  单独一条命令启动 headed Edge 后，该命令结束时 Edge 实例会被回收（FE-20260910-001 旧病复发），
  下一条命令里的 node 下载器连不上 9222 → 报「无法连接 Edge 调试端口」。
  解法：把「启动 Edge」与「调用下载器」放进**同一进程生命周期**内，Edge 无需跨命令常驻。

功能：
  - 按交付链接域名自动选下载器（四川税务/17dz → sichuan-invoice-fetch.js；诺诺 → invoice-fetch.js）
  - 自动选端口（9222 占用/不可用时回退 19222）
  - 独立 profile，避开默认 profile 的“正在现有浏览器会话中打开”
  - 探测 /json/version 时绕过系统代理（本机 http_proxy=127.0.0.1:4069 会劫持 127.0.0.1）

用法：
  python edge_headed_fetch.py --urls "<url1>,<url2>" --dir <落盘目录> [--port 9222] [--tool auto|sichuan|nono]
"""
from runtime_config import cfg_get, cfg_dict
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request

SKILL = cfg_get("wb_home") + "/skills/place-on-file"
def _find_node():
    """动态探测 node.exe：不硬编码版本号（版本目录会随升级改名，如 22.22.2-2 → 22.22.2-3）。"""
    import shutil
    cands = []
    for root in (cfg_get("wb_home") + "/binaries/node/versions",
                 cfg_get("wb_home") + "/binaries/node/versions"):
        if os.path.isdir(root):
            for d in sorted(os.listdir(root), reverse=True):
                exe = os.path.join(root, d, "node.exe")
                if os.path.isfile(exe):
                    cands.append(exe)
    if cands:
        return cands[0]
    return shutil.which("node") or "node"


NODE = _find_node()
NODE_PATH = cfg_get("wb_home") + "/binaries/node/workspace/node_modules"
EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]
PROFILE = cfg_get("wb_home") + "/edge-profile-bh2"
PORTS = (9222, 19222)

_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def probe(port, tries=1):
    for _ in range(tries):
        try:
            with _opener.open(f"http://127.0.0.1:{port}/json/version", timeout=2) as r:
                return json.loads(r.read().decode())
        except Exception:
            time.sleep(1.2)
    return None


def pick_tool(urls, forced):
    if forced and forced != "auto":
        return ("sichuan" if forced == "sichuan" else "nono")
    for u in urls:
        if "nnfp.jss.com.cn" in u or "jss.com.cn" in u:
            return "nono"
    return "sichuan"


def ensure_edge(port, logf):
    if probe(port):
        print(f"[=] 复用已有 Edge {port}")
        return True
    exe = next((p for p in EDGE_CANDIDATES if os.path.isfile(p)), None)
    if not exe:
        print("[E] 未找到 msedge.exe")
        return False
    os.makedirs(PROFILE, exist_ok=True)
    args = [exe, f"--remote-debugging-port={port}", f"--user-data-dir={PROFILE}",
            "--no-first-run", "--no-default-browser-check", "--remote-allow-origins=*",
            "about:blank"]
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen(args, stdout=logf, stderr=logf, stdin=subprocess.DEVNULL,
                     creationflags=flags, close_fds=True)
    info = probe(port, tries=8)
    if info:
        print(f"[OK] Edge 就绪 {port} -> {info.get('Browser')}")
        return True
    print(f"[E] Edge 端口 {port} 未起活")
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--urls", required=True, help="交付链接，逗号分隔")
    ap.add_argument("--dir", required=True, help="落盘目录")
    ap.add_argument("--port", type=int, default=0, help="调试端口（默认自动 9222→19222）")
    ap.add_argument("--tool", default="auto", choices=["auto", "sichuan", "nono"])
    ap.add_argument("--log", default="", help="Edge 日志路径")
    a = ap.parse_args()

    urls = [u.strip() for u in a.urls.split(",") if u.strip()]
    if not urls:
        print("[E] --urls 为空")
        return 2
    os.makedirs(a.dir, exist_ok=True)
    logpath = a.log or os.path.join(os.path.dirname(os.path.abspath(__file__)), "_edge_boot.log")
    logf = open(logpath, "ab")

    ports = (a.port,) if a.port else PORTS
    port = None
    for p in ports:
        if ensure_edge(p, logf):
            port = p
            break
    if not port:
        return 2

    kind = pick_tool(urls, a.tool)
    if kind == "sichuan":
        script = os.path.join(SKILL, "scripts", "tools", "sichuan-invoice-fetch.js")
    else:
        script = os.path.join(SKILL, "scripts", "tools", "invoice-fetch.js")
    cmd = [NODE, script, "--urls", ",".join(urls), "--dir", a.dir, "--port", str(port)]
    env = dict(os.environ)
    env["NODE_PATH"] = NODE_PATH
    env["NO_PROXY"] = "127.0.0.1,localhost"
    env["no_proxy"] = "127.0.0.1,localhost"
    print(f"[run] tool={kind} port={port} n={len(urls)}")
    p = subprocess.run(cmd, cwd=os.path.dirname(script), env=env, capture_output=True, text=True)
    print((p.stdout or "").strip()[-4000:])
    if p.stderr:
        print("---- stderr ----")
        print((p.stderr or "").strip()[-1500:])
    print(f"[exit] {p.returncode}")
    print("---- 落盘 ----")
    n = 0
    for root, _, files in os.walk(a.dir):
        for f in files:
            if f.startswith("_"):
                continue
            fp = os.path.join(root, f)
            print(f"  {f}  ({os.path.getsize(fp)} B)")
            n += 1
    print(f"[合计] {n} 个文件")
    return p.returncode


if __name__ == "__main__":
    sys.exit(main())
