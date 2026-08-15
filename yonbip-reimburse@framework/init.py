#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
init.py —— 初始化（yonbip-reimburse@framework）
=============================================
首次安装后运行，做三件事：
  1) 复制 config.example.json → config.json（本地、不进包、不提交 Git）；
  2) 问是否启用经验库 → 写 config.experience_enabled；启用则建空 experiences/ 目录；
  3) 关联 browser-harness 依赖：未安装则提示安装，装好后自动探测路径写入
     config.browser_harness（接收方自己环境，不泄露他人数据）。

依赖声明见 SKILL.md 的“## 依赖”。手工指定路径可用 --browser_harness。

用法：
  python init.py --skill "本技能目录"
  python init.py --skill "本技能目录" --browser_harness "D:/wb-bh/bh.sh"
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




def _find_browser_harness():
    """在用户级技能目录里探测 browser-harness 是否已安装。"""
    base = os.path.expanduser("~/.workbuddy/skills")
    cand = os.path.join(base, "browser-harness")
    if os.path.isdir(cand):
        sk = os.path.join(cand, "SKILL.md")
        return cand if os.path.isfile(sk) else cand
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill", required=True, help="本技能目录绝对路径")
    ap.add_argument("--browser_harness", default="", help="手工指定 browser-harness 路径")
    ap.add_argument("--experience_enabled", default=None, help="true/false（免交互）")
    args = ap.parse_args()
    sd = os.path.abspath(args.skill)
    example = os.path.join(sd, "config.example.json")
    target = os.path.join(sd, "config.json")
    if not os.path.isfile(example):
        raise SystemExit("[E] 找不到 config.example.json")

    cfg = json.loads(_strip_jsonc(open(example, encoding="utf-8").read()))

    # 1) 复制配置
    if os.path.isfile(target):
        print("[提示] config.json 已存在，跳过复制（如需重置请先删除）。")
    else:
        shutil.copyfile(example, target)
        print("[OK] 已生成 config.json（请按需修改其中的网址/路径）。")

    # 2) 经验库开关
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
        print("[OK] 经验库已启用，建好空本（规范见 references/exp-schema.md）。")
    else:
        print("[OK] 经验库关闭（触发逻辑读开关后干净跳过，不报错）。")

    # 3) 关联 browser-harness
    bh = args.browser_harness
    if not bh:
        bh = _find_browser_harness() or ""
    if bh:
        cfg["browser_harness"] = bh
        print("[OK] 已关联 browser-harness：%s" % bh)
    else:
        print("[依赖] 未检测到 browser-harness。请安装该标准技能后重跑 init.py（会自动关联），")
        print("       或在 config.json 手动填 browser_harness 路径。缺它时 learn 动作降级为手动填模板。")

    json.dump(cfg, open(target, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("\n# 初始化完成。可运行 scaffold.py 建单据骨架，或 learn.py 从页面抓真实值。")


if __name__ == "__main__":
    main()
