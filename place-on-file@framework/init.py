#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
init.py —— 初始化（place-on-file@framework）
============================================
首次安装后运行：
  1) 复制 config.example.json → config.json（本地、不进包）；
  2) 问是否启用经验库 → 写 config.experience_enabled；启用则建空 experiences/ 目录。

本技能不依赖浏览器（归档是文件操作），无需关联 ego-browser（ego lite）。

用法：
  python init.py --skill "本技能目录"
  python init.py --skill "本技能目录" --experience_enabled true
"""
import sys, os, json, argparse, shutil


def _strip_jsonc(text):
    """去掉 JSON 里的 // 行注释，但保留字符串内的 //（如 https:// 网址）。"""
    out, in_str, esc = [], False, False
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if esc:
            out.append(c); esc = False; i += 1; continue
        if c == "\\" and in_str:
            out.append(c); esc = True; i += 1; continue
        if c == '"':
            in_str = not in_str; out.append(c); i += 1; continue
        if not in_str and c == "/" and i + 1 < n and text[i + 1] == "/":
            while i < n and text[i] != "\n":
                i += 1
            continue
        out.append(c); i += 1
    return "".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill", required=True)
    ap.add_argument("--experience_enabled", default=None)
    args = ap.parse_args()
    sd = os.path.abspath(args.skill)
    example = os.path.join(sd, "config.example.json")
    target = os.path.join(sd, "config.json")
    if not os.path.isfile(example):
        raise SystemExit("[E] 找不到 config.example.json")

    cfg = json.loads(_strip_jsonc(open(example, encoding="utf-8").read()))
    if os.path.isfile(target):
        print("[提示] config.json 已存在，跳过复制。")
    else:
        shutil.copyfile(example, target)
        print("[OK] 已生成 config.json。")

    if args.experience_enabled is not None:
        cfg["experience_enabled"] = (args.experience_enabled.lower() == "true")
    else:
        ans = input("是否启用经验库（记录踩坑/成功经验）？[y/N]：").strip().lower()
        cfg["experience_enabled"] = (ans == "y")
    if cfg["experience_enabled"]:
        exp_dir = os.path.join(sd, "references", "experiences")
        os.makedirs(exp_dir, exist_ok=True)
        for fn in ("failure-experiences.md", "success-experiences.md", "promoted.md"):
            p = os.path.join(exp_dir, fn)
            if not os.path.isfile(p):
                open(p, "w", encoding="utf-8").write("# %s\n\n" % fn)
        print("[OK] 经验库已启用。")
    else:
        print("[OK] 经验库关闭（触发逻辑读开关后干净跳过）。")

    json.dump(cfg, open(target, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("\n# 初始化完成。")


if __name__ == "__main__":
    main()
