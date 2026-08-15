#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
learn.py —— 学习单据页动作（yonbip-reimburse@framework）
=========================================================
按方案 Q21 / Q23：从 YonBIP 页面抓“结构 + 真实值”，按 L1-L5 层定义**针对性学习**，
并自动分流写回：
  · UI 类（L3/L4）→ 公共库 references/common/ui.md（去重，全单据共享）
  · 内容类（L5）  → 差异库 references/forms/<doc_type>.md（含真实值）

硬性顺序（先走引擎流程，绝不直连浏览器）：
  ① 读路由（GATE_G1）：确认目标单据 / 系统 / 入口对（从 config + 参数来）
  ② 读逻辑（读 layers.v1.json）：确认这次抓哪几层、每层抓哪些字段
  ③ 依赖自检：browser_harness 路径是否为空 → 空则提示先初始化关联，不报错中断
  ④ 驱动 browser-harness 抓页面（结构 + 真实值）
  ⑤ 分流写回：UI→公共库去重、内容→差异库；真实值只存在本地，不进包
  ⑥ 跑 validate_layers 校验格式

隐私：抓的是接收方自己公司的数据，写进本地 references/forms 与 common/，**不进包、不提交 Git**。

用法：
  python learn.py --skill "本技能目录" --doc_type 通用报销单
  python learn.py --skill "本技能目录" --doc_type 通用报销单 --from-json elements.json   # 由 agent/operator 提供抓到的元素
"""
import sys, os, json, argparse, subprocess, re

ENGINE_SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                              "wb-skill-engine", "scripts")
sys.path.insert(0, os.path.abspath(ENGINE_SCRIPTS))
import flow as _flow


def _load_config(skill_dir):
    p = os.path.join(skill_dir, "config.json")
    if not os.path.isfile(p):
        raise SystemExit("[E] 未找到 config.json，请先运行 init.py 初始化")
    return json.load(open(p, encoding="utf-8"))


def _capture_via_harness(harness_path, url):
    """调 browser-harness 抓页面，期望其输出一份元素 JSON（contract 见文件头）。
    这是与 browser-harness 的集成点；若你的安装命令不同，改这里即可。"""
    try:
        r = subprocess.run([sys.executable, harness_path, "capture", "--url", url, "--format", "json"],
                           capture_output=True, text=True, check=False, timeout=120)
        if r.returncode == 0 and r.stdout.strip():
            return json.loads(r.stdout)
    except Exception as e:
        print("[提示] browser-harness 调用失败：%s" % e)
    return None


def _manual_template(doc_type):
    """降级：返回一份空元素模板，供 operator/agent 填真实值后 --from-json 传入。"""
    tpl = [
        {"kind": "ui", "part_id": "textbox", "type": "文本框", "identity": "输入框", "click_hint": "点击聚焦"},
        {"kind": "field", "field": "报销人", "default_value": "{{报销人}}",
         "org_specific": True, "dropdown_options": [], "used_common": "文本框"},
        {"kind": "field", "field": "报销类型", "default_value": "通用费用",
         "org_specific": False, "dropdown_options": ["差旅费", "办公费", "通用费用"], "used_common": "下拉框"},
    ]
    path = "learn_%s_template.json" % doc_type
    json.dump(tpl, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return path


def _dedup_common(skill_dir, ui_parts):
    """写公共库 ui.md，按 part_id 去重（已存在相同零件不重复写）。"""
    common_md = os.path.join(skill_dir, "references", "common", "ui.md")
    existing = set()
    if not os.path.isfile(common_md):
        os.makedirs(os.path.dirname(common_md), exist_ok=True)
        open(common_md, "w", encoding="utf-8").write(
            "# 公共库 UI 零件（L3/L4 通用，全单据共享）\n\n"
            "| part_id | type | identity | click_hint |\n"
            "| ---------- | ---- | ------- | ------ |\n")
    else:
        for line in open(common_md, encoding="utf-8"):
            m = re.search(r"part_id[:=]\s*(\S+)", line)
            if m:
                existing.add(m.group(1))
    rows = []
    added = 0
    for p in ui_parts:
        if p.get("part_id") in existing:
            continue
        rows.append("| %s | %s | %s | %s |" % (
            p.get("part_id", ""), p.get("type", ""), p.get("identity", ""), p.get("click_hint", "")))
        existing.add(p.get("part_id"))
        added += 1
    if rows:
        with open(common_md, "a", encoding="utf-8") as f:
            f.write("\n" + "\n".join(rows) + "\n")
    return added


def _write_doc(skill_dir, doc_type, fields):
    """写差异库 forms/<doc_type>.md，真实值直接落盘。"""
    path = os.path.join(skill_dir, "references", "forms", "%s.md" % doc_type)
    rows = ["# L5 内容差异：%s\n" % doc_type,
            "| field | default_value | org_specific | dropdown_options | used_common |"]
    for fld in fields:
        rows.append("| %s | %s | %s | %s | %s |" % (
            fld.get("field", ""), fld.get("default_value", ""),
            str(bool(fld.get("org_specific"))), ", ".join(fld.get("dropdown_options", []) or []),
            fld.get("used_common", "")))
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(rows) + "\n")
    return len(rows) - 2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill", required=True)
    ap.add_argument("--doc_type", required=True)
    ap.add_argument("--from-json", default="", help="由 agent/operator 提供的元素 JSON（跳过浏览器）")
    args = ap.parse_args()
    sd = os.path.abspath(args.skill)
    cfg = _load_config(sd)
    doc_type = args.doc_type

    # ① 读路由（GATE_G1）
    url = cfg.get("yonbip_url", "")
    g1 = _flow.GATE_G1(sd, doc_type, "yonbip", "references/L3-ui/%s.md" % doc_type,
                       "references/forms/%s.md" % doc_type, "★待补")
    if not g1:
        raise SystemExit("[E] 路由门未过：doc_type/system 缺失")

    # ② 读逻辑（读 layers.v1.json 确认抓哪几层/字段）
    layers = json.load(open(os.path.join(sd, "references", "layers.v1.json"), encoding="utf-8"))
    capture_fields = layers["doc"]["fields"]
    print("# 读逻辑：本次抓取层 = L3/L4(公共库) + L5(差异库)；字段 = %s" % ", ".join(capture_fields))

    # ③ 依赖自检
    harness = cfg.get("browser_harness", "")
    if not harness and not args.from_json:
        print("[依赖] browser_harness 未关联。请先在初始化时安装 browser-harness 并运行 init.py 自动关联；")
        print("       或手动提供抓到的元素：python learn.py --skill . --doc_type %s --from-json elements.json" % doc_type)
        tpl = _manual_template(doc_type)
        print("       已生成模板 %s，填好真实值后传入。" % tpl)
        sys.exit(0)

    # ④ 抓页面（结构 + 真实值）
    elements = None
    if args.from_json:
        elements = json.load(open(args.from_json, encoding="utf-8"))
    else:
        elements = _capture_via_harness(harness, url)
        if elements is None:
            tpl = _manual_template(doc_type)
            print("[降级] 浏览器抓取失败，已生成模板 %s，填好真实值后 --from-json 传入。" % tpl)
            sys.exit(0)

    # ⑤ 分流写回
    ui_parts = [e for e in elements if e.get("kind") == "ui"]
    fields = [e for e in elements if e.get("kind") == "field"]
    added_common = _dedup_common(sd, ui_parts)
    wrote_doc = _write_doc(sd, doc_type, fields)
    # 登记路由
    _flow.REGISTER_DOC_TYPE(sd, doc_type, "yonbip",
                            l3="references/L3-ui/%s.md" % doc_type, l5="references/forms/%s.md" % doc_type)
    print("# 写回：公共库新增 %d 个 UI 零件，差异库写入 %d 个字段（含真实值，仅本地）" % (added_common, wrote_doc))

    # ⑥ 校验
    vf = os.path.join(os.path.abspath(ENGINE_SCRIPTS), "..", "..", "..")  # not used
    val = os.path.join(sd, "scripts", "validate_layers.py")
    subprocess.run([sys.executable, val, "--skill", sd, "--doc_type", doc_type], check=False)


if __name__ == "__main__":
    main()
