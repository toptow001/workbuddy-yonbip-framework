#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
scaffold.py —— L1-L5 骨架生成器（yonbip-reimburse@framework）
============================================================
输入单据名，按 layers.v1.json 的层级定义，生成空的 L1-L5 骨架目录，
保证格式对。这是“未来能按正确格式新建数据”的保证机制之一（另一是 example.md）。

用法：
  python scaffold.py --skill "本技能目录" --doc_type 通用报销单
"""
import sys, os, json, argparse

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                                "wb-skill-engine", "scripts"))


def _refs(skill_dir):
    return os.path.join(skill_dir, "references")


def _load_layers(skill_dir):
    p = os.path.join(_refs(skill_dir), "layers.v1.json")
    if not os.path.isfile(p):
        raise SystemExit("[E] 找不到 layers.v1.json：%s" % p)
    return json.load(open(p, encoding="utf-8"))


def _write(path, body):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.isfile(path):
        print("  (已存在，跳过) %s" % os.path.relpath(path, skill_dir_root))
        return
    open(path, "w", encoding="utf-8").write(body)
    print("  + 生成 %s" % os.path.relpath(path, skill_dir_root))


skill_dir_root = ""


def main():
    global skill_dir_root
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill", required=True, help="本技能目录绝对路径")
    ap.add_argument("--doc_type", required=True, help="单据类型名（用作文件名）")
    args = ap.parse_args()
    skill_dir_root = os.path.abspath(args.skill)
    layers = _load_layers(skill_dir_root)
    refs = _refs(skill_dir_root)
    doc = args.doc_type

    print("# 生成 L1-L5 骨架：%s" % doc)
    # L1 路由索引（全局一份，不覆盖已有）
    _write(os.path.join(refs, "L1-routing", "architecture-routing.md"),
           "# L1 路由索引\n\n> 由各单据 REGISTER_DOC_TYPE 自动维护。\n")
    # 公共库 UI 零件表（learn 去重写入；初始空骨架）
    _write(os.path.join(refs, "common", "ui.md"),
           "# 公共库 UI 零件（L3/L4 通用，全单据共享）\n\n"
           "| part_id | type | identity | click_hint |\n"
           "| ---------- | ---- | ------- | ------ |\n")
    # L2 逻辑
    _write(os.path.join(refs, "L2-logic", "%s.md" % doc),
           "# L2 逻辑：%s\n\n## 规则（CAE 三段式）\n- 条件（C）：\n- 动作（A）：\n- 预期结果（E）：\n\n## 异常\n\n" % doc)
    # L3 界面
    _write(os.path.join(refs, "L3-ui", "%s.md" % doc),
           "# L3 界面：%s\n\n| control_id | name | identity | region |\n| ---------- | ---- | ------- | ------ |\n" % doc)
    # L4 交互
    _write(os.path.join(refs, "L4-interaction", "playbook.md"),
           "# L4 交互 playbook\n\n| title | trigger | steps | expected |\n| ----- | ------- | ----- | ------- |\n")
    # L5 差异库
    _write(os.path.join(refs, "forms", "%s.md" % doc),
           "# L5 内容差异：%s\n\n| field | default_value | org_specific | dropdown_options | used_common |\n| ----- | ----------- | ------------ | --------------- | ---------- |\n" % doc)
    # 登记到 routes.json
    routes = os.path.join(refs, "routes.json")
    data = {}
    if os.path.isfile(routes):
        try:
            data = json.load(open(routes, encoding="utf-8"))
        except Exception:
            data = {}
    data[doc] = {"system": "yonbip", "l3": "references/L3-ui/%s.md" % doc,
                 "l5": "references/forms/%s.md" % doc, "status": "★待补", "module": "（新增）"}
    json.dump(data, open(routes, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("  + 登记 routes.json: %s" % doc)
    print("\n# 骨架生成完成。可手动填，或运行 learn.py 从页面抓真实值。")


if __name__ == "__main__":
    main()
