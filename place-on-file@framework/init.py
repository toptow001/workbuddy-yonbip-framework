#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""init.py — 框架技能初始化（随包发布，无隐私）

设计原则（2026-12-17）：
  1. 只问最少必要信息：姓名、公司全称、业务系统网址、归档根目录。
  2. 其余全部自动推导：各类路径、node / ego-browser 可执行文件探测。
  3. 业务知识（供应商/地点/科目/账号）不手填——初始为空，由 learn 工具学习生成。
  4. 生成一个 profile.json（含个人信息，被 .gitignore 排除，不随包发布）。

用法：
  python init.py --skill <技能目录绝对路径>
  python init.py --skill . --user-name 张三 --company-name "XX 有限公司" \
      --yonbip-url https://your.domain --archive-root D:/归档 --yes
"""
import sys
import os
import json
import argparse
import shutil


def _strip_jsonc(s):
    """去掉 // 行注释（简单实现，模板里的注释都在整行）。"""
    out = []
    for line in s.splitlines():
        st = line.strip()
        if st.startswith("//") or st.startswith("_"):
            # 保留以 _ 开头的真实键，但注释键的值也无妨；只跳过 // 注释行
            if st.startswith("//"):
                continue
        out.append(line)
    return "\n".join(out)


def ask(prompt, default=""):
    try:
        suffix = " [%s]" % default if default else ""
        v = input("%s%s: " % (prompt, suffix)).strip()
        return v or default
    except EOFError:
        return default


def find_node():
    p = shutil.which("node") or shutil.which("node.exe")
    return p or ""


def find_ego_browser():
    home = os.path.expanduser("~")
    for cand in (
        os.path.join(home, ".local", "share", "ego", "active_version_dir", "ego-browser.exe"),
        os.path.join(home, ".local", "share", "ego", "active_version_dir", "ego-browser"),
    ):
        if os.path.isfile(cand):
            return cand
    exe = shutil.which("ego-browser")
    if exe:
        return exe
    if os.path.isfile(os.path.join(home, ".workbuddy", "skills", "ego-browser", "SKILL.md")):
        return "ego-browser"
    return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill", required=True, help="本技能目录绝对路径")
    ap.add_argument("--user-name", default="", help="你的姓名（报销人/登录判定）")
    ap.add_argument("--company-name", default="", help="公司全称")
    ap.add_argument("--yonbip-url", default="", help="业务系统网址")
    ap.add_argument("--archive-root", default="", help="归档根目录")
    ap.add_argument("--experience-enabled", default=None, help="true/false")
    ap.add_argument("--yes", action="store_true", help="非交互：缺项用空值，不提示")
    args = ap.parse_args()

    sd = os.path.abspath(args.skill)
    example = os.path.join(sd, "profile.example.json")
    target = os.path.join(sd, "profile.json")
    if not os.path.isfile(example):
        raise SystemExit("[E] 找不到 profile.example.json")
    cfg = json.loads(_strip_jsonc(open(example, encoding="utf-8").read()))

    noninteractive = args.yes
    def need(val, prompt, default=""):
        if val:
            return val
        if noninteractive:
            return default
        return ask(prompt, default)

    print("=" * 56)
    print("初始化框架技能（只需告诉技能 4 件必要的事，其余自动推导）")
    print("=" * 56)

    # 1) 四项必要信息
    cfg["user_name"] = need(args.user_name, "① 你的姓名（报销人 / 登录态判定）")
    cfg["company_name"] = need(args.company_name, "② 公司全称")
    cfg["yonbip_url"] = need(args.yonbip_url, "③ 业务系统网址", "https://your.domain")
    cfg["archive_root"] = need(args.archive_root, "④ 归档根目录", os.path.join(os.path.expanduser("~"), "归档"))

    # 2) 自动推导
    home = os.path.expanduser("~")
    cfg["desktop"] = os.path.join(home, "Desktop")
    cfg["wb_home"] = os.path.join(home, ".workbuddy")
    cfg["kb_home"] = os.path.join(cfg["wb_home"], "knowledge_base")
    cfg["ledger_xlsx"] = os.path.join(cfg["archive_root"], "archive_reports.xlsx")
    cfg["log_dir"] = os.path.join(cfg["kb_home"], "logs")
    cfg["node_bin"] = find_node()
    cfg["ego_browser"] = find_ego_browser()
    # 公司简称：去掉常见公司后缀
    import re
    short = re.sub(r"(有限|责任|股份|集团|公司)+$", "", cfg["company_name"]).strip()
    cfg["company_short"] = short or cfg["company_name"]

    # 3) 经验库开关
    if args.experience_enabled is not None:
        cfg["experience_enabled"] = (args.experience_enabled.lower() == "true")
    elif not noninteractive:
        cfg["experience_enabled"] = ask("启用经验库（失败/成功经验沉淀）？[y/N]", "n").lower() == "y"
    if cfg["experience_enabled"]:
        ed = os.path.join(sd, "references", "experiences")
        os.makedirs(ed, exist_ok=True)
        for fn in ("failure-experiences.md", "success-experiences.md", "promoted.md"):
            p = os.path.join(ed, fn)
            if not os.path.isfile(p):
                open(p, "w", encoding="utf-8").write("# %s\n\n" % fn)

    # 4) 写 profile.json（隐私，不随包）
    # 去掉所有 _comment / _derived_comment / _learned_comment 说明键
    clean = {k: v for k, v in cfg.items() if not k.startswith("_")}
    json.dump(clean, open(target, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    # 4b) 写 config.json 兼容层：部分脚本(flow/learn)按旧接口读 config.json，
    #     这里从 profile 派生出它们需要的键，避免这些脚本因找不到配置而报错。
    compat = {
        "experience_enabled": cfg.get("experience_enabled", False),
        "yonbip_url": cfg.get("yonbip_url", ""),
        "ego_browser": cfg.get("ego_browser", ""),
        "ledger_xlsx": cfg.get("ledger_xlsx", ""),
        "log_dir": cfg.get("log_dir", ""),
        "l_format_version": cfg.get("l_format_version", "v1"),
    }
    json.dump(compat, open(os.path.join(sd, "config.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)

    print("\n[OK] 已生成 profile.json（不随包发布）")
    print("  - 姓名: %s" % cfg["user_name"])
    print("  - 公司: %s" % cfg["company_name"])
    print("  - 网址: %s" % cfg["yonbip_url"])
    print("  - 归档根: %s" % cfg["archive_root"])
    print("  - node: %s" % (cfg["node_bin"] or "未探测到（请安装 Node.js >=18）"))
    print("  - ego-browser: %s" % (cfg["ego_browser"] or "未探测到（请按 ego-lite 安装说明注册 ego-browser 技能）"))
    print("\n[下一步] 业务知识（供应商/地点/科目/账号）初始为空，技能会在实际使用中用 learn 工具自动学习补全，无需手填。")
    if not cfg["ego_browser"]:
        print("         若还没装 ego-browser：https://github.com/citrolabs/ego-lite")
    print("\n# 初始化完成。")


if __name__ == "__main__":
    main()
