#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
learn.py —— 学习单据页动作（yonbip-reimburse@framework）
=========================================================
按方案 Q21 / Q23：从业务系统页面抓“结构 + 真实值”，按 L1-L5 层定义**针对性学习**，
并自动分流写回：
  · UI 类（L3/L4）→ 公共库 references/common/ui.md（去重，全单据共享）
  · 内容类（L5）  → 差异库 references/forms/<doc_type>.md（含真实值）

硬性顺序（先走引擎流程，绝不直连浏览器）：
  ① 读路由（GATE_G1）：确认目标单据 / 系统 / 入口对（从 config + 参数来）
  ② 读逻辑（读 layers.v1.json）：确认这次抓哪几层、每层抓哪些字段
  ③ 依赖自检：ego_browser 路径是否为空 → 空则提示先初始化关联，不报错中断
  ④ 驱动 ego-browser 抓页面（结构 + 真实值）
  ⑤ 分流写回：UI→公共库去重、内容→差异库；真实值只存在本地，不进包
  ⑥ 跑 validate_layers 校验格式

浏览器通道（2026-12-16 迭代）：统一走 ego-browser（ego lite）——把抓取脚本写到
`.runtime/ego_capture.mjs`，用 `ego-browser nodejs -e "await import(<file url>)"` 执行。
ego lite 必须经桌面快捷方式 / 桌面进程启动；操作前先读 ego-browser 技能并运行
`ego-browser skill` 取最新使用指南。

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


# 抓到页面后注入执行的抓取脚本（ego-browser nodejs 环境；用 EGO_TARGET_URL 传网址）
_EGO_CAPTURE_JS = r'''
const url = __EGO_TARGET_URL__;   // 由 learn.py 替换为 JSON 字符串
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const task = await createTaskSpace("framework-learn-capture");
const page = task.page("p1");
try {
  await page.goto(url);
  await sleep(3000);
  const raw = await page.evaluate(`(function(){
    function txt(el){ return String((el.innerText || el.value || el.getAttribute("aria-label") || "").trim()).slice(0, 60); }
    var ui = [], fields = [], seen = {};
    document.querySelectorAll("input, textarea, select").forEach(function(el){
      var r = el.getBoundingClientRect();
      if (!(r.width > 0 && r.height > 0)) return;
      var label = "";
      if (el.id) { var l = document.querySelector('label[for="' + el.id + '"]'); if (l) label = txt(l); }
      if (!label && el.closest) { var lc = el.closest("label"); if (lc) label = txt(lc); }
      var name = label || el.getAttribute("placeholder") || el.getAttribute("aria-label") || el.getAttribute("name") || el.id || "";
      if (!name) return;
      var kind = el.tagName === "SELECT" ? "下拉框" : (el.tagName === "TEXTAREA" ? "多行文本" : "文本框");
      var pid = ("el-" + el.tagName + "-" + (el.type || "text")).toLowerCase().replace(/[^a-z0-9]+/g, "-");
      if (!seen[pid]) { seen[pid] = 1; ui.push({kind:"ui", part_id: pid, type: kind, identity: name, click_hint: "点击聚焦"}); }
      var opts = [];
      if (el.tagName === "SELECT") { for (var i = 0; i < el.options.length; i++) opts.push(el.options[i].text.trim()); }
      fields.push({kind:"field", field: name, default_value: String(el.value || "").slice(0, 120), org_specific: true, dropdown_options: opts, used_common: kind});
    });
    document.querySelectorAll("button, a[role=button], input[type=submit], input[type=button]").forEach(function(el){
      var r = el.getBoundingClientRect();
      if (!(r.width > 0 && r.height > 0)) return;
      var t = txt(el);
      if (!t) return;
      var pid = ("btn-" + t.slice(0, 20)).replace(/\s+/g, "-");
      if (!seen[pid]) { seen[pid] = 1; ui.push({kind:"ui", part_id: pid, type:"按钮", identity:t, click_hint:"点击"}); }
    });
    return JSON.stringify({ ui: ui, fields: fields });
  })()`);
  const out = typeof raw === "string" ? JSON.parse(raw) : raw;
  console.log("EGO_CAPTURE_JSON=" + JSON.stringify([].concat(out.ui || [], out.fields || [])));
} finally {
  await task.finish({ keep: [] });
}
'''


def _capture_via_ego(ego_path, url, skill_dir):
    """调 ego-browser（ego lite）抓页面，期望输出一份元素 JSON（contract 见文件头）。
    这是与 ego-browser 的集成点；若你的安装命令不同，改这里即可。
    ego_path 可以是 ego-browser 可执行文件路径，也可以是命令名 ego-browser。"""
    try:
        rt = os.path.join(skill_dir, ".runtime")
        os.makedirs(rt, exist_ok=True)
        script = os.path.join(rt, "ego_capture.mjs")
        js = _EGO_CAPTURE_JS.replace("__EGO_TARGET_URL__", json.dumps(url or ""))
        open(script, "w", encoding="utf-8").write(js)
        file_url = "file:///" + script.replace("\\", "/")   # 如 D:\x\a.mjs → file:///D:/x/a.mjs
        r = subprocess.run([ego_path, "nodejs", "-e", "await import(%s)" % json.dumps(file_url)],
                           capture_output=True, text=True, check=False, timeout=180)
        # 注意：ego-browser nodejs 的 console.log 走 stderr，所以两路都要找
        for line in ((r.stdout or "") + "\n" + (r.stderr or "")).splitlines():
            if line.startswith("EGO_CAPTURE_JSON="):
                return json.loads(line[len("EGO_CAPTURE_JSON="):])
        if r.returncode != 0:
            print("[提示] ego-browser 调用失败（exit %s）：%s" % (r.returncode, (r.stderr or "").strip()[:300]))
    except Exception as e:
        print("[提示] ego-browser 调用失败：%s" % e)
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

    # ③ 依赖自检（ego_browser；兼容旧字段 browser_harness）
    ego = cfg.get("ego_browser") or cfg.get("browser_harness") or ""
    if not ego and not args.from_json:
        print("[依赖] ego_browser 未关联。请先安装 ego lite 并注册 ego-browser 技能，再运行 init.py 自动关联；")
        print("       或手动提供抓到的元素：python learn.py --skill . --doc_type %s --from-json elements.json" % doc_type)
        tpl = _manual_template(doc_type)
        print("       已生成模板 %s，填好真实值后传入。" % tpl)
        sys.exit(0)

    # ④ 抓页面（结构 + 真实值）
    elements = None
    if args.from_json:
        elements = json.load(open(args.from_json, encoding="utf-8"))
    else:
        elements = _capture_via_ego(ego, url, sd)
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
    val = os.path.join(sd, "scripts", "validate_layers.py")
    subprocess.run([sys.executable, val, "--skill", sd, "--doc_type", doc_type], check=False)


if __name__ == "__main__":
    main()
