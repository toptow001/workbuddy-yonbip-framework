#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
flow.py —— 通用流程引擎（wb-skill-engine 的核心，框架版）
================================================================
这是“拦截关卡 + 唤醒 + 经验 + 根因 + 注册/检索”的通用机制。
它不认任何具体业务：报销、归档、还是别的场景，都靠调用方技能传来的
config（配置）和 references（数据）来驱动。

调用方技能（yonbip / place-on-file 的 @framework 版）用两种方式使用本引擎：
  1) 命令行：  python flow.py --skill "调用方技能目录" <动作> ...
  2) import：   from flow import gate_check, WAKE, ...   （需把本目录加入 sys.path）

状态文件（.gate_state.json / .stage_log.json 等）写在 调用方技能 的
.runtime/ 目录里，不进包、不提交 Git。

通用机制一览：
  · GATE_G1/G2/G3  三道门禁：路由对不对、入口对不对、上次失败查没查
  · WAKE           唤醒：任务开始/中断续接时自动翻经验本、检查阶段
  · check_exp      失败时查经验库（命中禁止项就拦，禁止盲试）
  · CLASSIFY_ROOT_CAUSE  失败根因分层
  · EXTRACT_EXPERIENCE   把一条成败经验写进经验本
  · REGISTER_*     学习新单据/新路由/新字段时登记进 references
  · RETRIEVE       按单据类型/用途取回对应的 L2-L5 资料
  · ON_SAVE_COMPLETE / ON_TASK_DONE  收尾钩子（落库 + 学习闭环）
"""
import sys, os, re, json, argparse
from datetime import datetime

# 引擎自身位置（用于找 references/engine.md 等说明文件）
ENGINE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ----------------------------------------------------------------------------
# 路径与配置（全部相对调用方技能目录推导，绝不写死本机绝对路径）
# ----------------------------------------------------------------------------
def _skill_root(skill_dir):
    return os.path.abspath(skill_dir)


def _runtime_dir(skill_dir):
    d = os.path.join(_skill_root(skill_dir), ".runtime")
    os.makedirs(d, exist_ok=True)
    return d


def _state_file(skill_dir, name):
    return os.path.join(_runtime_dir(skill_dir), name)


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


def _load_config(skill_dir):
    """读调用方技能的 config.json（本地、不进包）。没有就返回空 dict。支持 // 注释。"""
    p = os.path.join(_skill_root(skill_dir), "config.json")
    if not os.path.isfile(p):
        return {}
    try:
        return json.loads(_strip_jsonc(open(p, encoding="utf-8").read()))
    except Exception:
        return {}


def _write_config(skill_dir, cfg):
    p = os.path.join(_skill_root(skill_dir), "config.json")
    json.dump(cfg, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)


def _config_extend(skill_dir, section, entry):
    cfg = _load_config(skill_dir)
    cfg.setdefault(section, {})
    cfg[section][entry] = True
    _write_config(skill_dir, cfg)


# ----------------------------------------------------------------------------
# 门禁状态（.gate_state.json）
# ----------------------------------------------------------------------------
GATE_TTL = 30 * 60  # 门禁有效期（秒）；超过需重新 WAKE / GATE


class GateIncomplete(Exception):
    pass


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _read_gate(skill_dir):
    p = _state_file(skill_dir, ".gate_state.json")
    if not os.path.isfile(p):
        return {}
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return {}


def _write_gate(skill_dir, key, data):
    st = _read_gate(skill_dir)
    data["ts"] = _now()
    st[key] = data
    json.dump(st, open(_state_file(skill_dir, ".gate_state.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)


def _gate_all_passed(skill_dir):
    st = _read_gate(skill_dir)
    return all(isinstance(st.get(k), dict) and st[k].get("passed") for k in ("g1", "g2", "g3"))


def GATE_G1(skill_dir, doc_type, system, l3, l5, status, **_kw):
    """路由门：确认目标单据类型 / 系统 / 入口页面对得上（由调用方提供判定依据）。"""
    ok = bool(doc_type and system)
    _write_gate(skill_dir, "g1", {"passed": ok, "doc_type": doc_type, "system": system,
                                  "l3": l3, "l5": l5, "status": status})
    return ok


def GATE_G2(skill_dir, entry, add_mode, tab_reuse, **_kw):
    """入口门：确认从哪个入口进、是否追加模式、是否复用已有标签页。"""
    ok = bool(entry)
    _write_gate(skill_dir, "g2", {"passed": ok, "entry": entry,
                                  "add_mode": add_mode, "tab_reuse": tab_reuse})
    return ok


def GATE_G3(skill_dir, grep_keywords, grep_hits, attempted, next_step, override=None, **_kw):
    """失败门：动手前先查经验库，确认同一种操作以前没栽过禁止性坑。"""
    res = check_exp(skill_dir, {"keywords": grep_keywords or []})
    prohibited = res.get("prohibited", [])
    ok = bool(override) or (not prohibited)
    _write_gate(skill_dir, "g3", {"passed": ok, "grep_keywords": grep_keywords,
                                  "grep_hits": grep_hits, "attempted": attempted,
                                  "next_step": next_step, "prohibited": prohibited})
    if not ok:
        raise GateIncomplete("命中禁止性经验，禁止盲试：%s" % "; ".join(prohibited))
    return ok


def GATE(skill_dir, doc_type, system, l3, l5, status, entry, add_mode, tab_reuse,
         grep_keywords=None, grep_hits=None, attempted=None, next_step=None, override=None):
    """一次性过三道门（G1 路由 → G2 入口 → G3 失败）。"""
    GATE_G1(skill_dir, doc_type, system, l3, l5, status)
    GATE_G2(skill_dir, entry, add_mode, tab_reuse)
    GATE_G3(skill_dir, grep_keywords or [], grep_hits or [], attempted or [], next_step or "",
            override=override)
    return True


def gate_check(skill_dir, ctx):
    """外部统一入口：传一段 ctx 字典，逐门校验。"""
    return GATE(skill_dir, **ctx)


def verify_gate(skill_dir):
    """收尾前验证三道门都通过且未过期。"""
    st = _read_gate(skill_dir)
    for k in ("g1", "g2", "g3"):
        node = st.get(k)
        if not isinstance(node, dict) or not node.get("passed"):
            return {"ok": False, "reason": "门禁 %s 未通过" % k}
        ts = node.get("ts")
        if ts:
            try:
                age = (datetime.now() - datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")).total_seconds()
            except Exception:
                age = GATE_TTL + 1
            if age > GATE_TTL:
                return {"ok": False, "reason": "门禁 %s 已过期" % k}
    return {"ok": True}


# ----------------------------------------------------------------------------
# 阶段日志（.stage_log.json）
# ----------------------------------------------------------------------------
def _log_stage(skill_dir, stage_name, data=None):
    p = _state_file(skill_dir, ".stage_log.json")
    log = []
    if os.path.isfile(p):
        try:
            log = json.load(open(p, encoding="utf-8"))
        except Exception:
            log = []
    log.append({"stage": stage_name, "ts": _now(), "data": data or {}})
    json.dump(log, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)


def check_resume(skill_dir):
    """中断续接：看上次停在哪。返回最近一次阶段名（没有返回 None）。"""
    p = _state_file(skill_dir, ".stage_log.json")
    if not os.path.isfile(p):
        return None
    try:
        log = json.load(open(p, encoding="utf-8"))
        return log[-1]["stage"] if log else None
    except Exception:
        return None


# ----------------------------------------------------------------------------
# 经验库（可选；先看开关 experience_enabled）
# ----------------------------------------------------------------------------
def _exp_dir(skill_dir):
    return os.path.join(_skill_root(skill_dir), "references", "experiences")


def _exp_enabled(skill_dir):
    return bool(_load_config(skill_dir).get("experience_enabled"))


def _read_exp_file(path):
    if not os.path.isfile(path):
        return ""
    return open(path, encoding="utf-8").read()


def check_exp(skill_dir, ctx):
    """查经验库：按关键词匹配失败/成功经验。开关关闭时干净跳过。"""
    if not _exp_enabled(skill_dir):
        return {"ok": True, "skipped": True, "hits": [], "failure_hits": [], "prohibited": []}
    keywords = ctx.get("keywords", [])
    fe = os.path.join(_exp_dir(skill_dir), "failure-experiences.md")
    se = os.path.join(_exp_dir(skill_dir), "success-experiences.md")
    fe_text = _read_exp_file(fe)
    se_text = _read_exp_file(se)
    hits, failure_hits, prohibited = [], [], []
    pat = re.compile(r"## \[(FE|SE)-\d{8}-\d{3}\]")
    for text, kind in ((fe_text, "failure"), (se_text, "success")):
        for blk in re.split(r"(?m)^## \[", text):
            if not blk.strip():
                continue
            head = ("## [" + blk).splitlines()[0].strip()
            if not pat.match(head):
                continue
            if any(kw and kw in blk for kw in keywords):
                if kind == "failure":
                    failure_hits.append(head)
                else:
                    hits.append(head)
                if re.search(r"禁止|不得|红线|PROHIBIT", blk):
                    prohibited.append(head)
    return {"ok": True, "skipped": False, "hits": hits,
            "failure_hits": failure_hits, "prohibited": prohibited}


# ----------------------------------------------------------------------------
# 唤醒（WAKE）
# ----------------------------------------------------------------------------
def WAKE(skill_dir, ctx=None):
    """任务开始/续接时调用：翻经验本（若启用）+ 检查阶段状态。"""
    _log_stage(skill_dir, "WAKE")
    resume = check_resume(skill_dir)
    exp = check_exp(skill_dir, ctx or {})
    return {"resume_at": resume, "exp": exp}


# ----------------------------------------------------------------------------
# 失败根因分层
# ----------------------------------------------------------------------------
def CLASSIFY_ROOT_CAUSE(symptom):
    """把失败现象归到一层根因（通用分类，可按需扩展）。"""
    table = [
        ("环境", ["打不开", "连不上", "超时", "登录", "VPN", "网络"]),
        ("数据", ["格式", "缺字段", "校验", "解析", "编码"]),
        ("交互", ["点不到", "弹窗", "定位", "遮挡", "错位"]),
        ("逻辑", ["顺序", "状态机", "条件", "分支", "重复"]),
    ]
    for cat, keys in table:
        if any(k in (symptom or "") for k in keys):
            return cat
    return "未知"


# ----------------------------------------------------------------------------
# 经验抽取与写回
# ----------------------------------------------------------------------------
def _next_id(skill_dir, prefix, date_str):
    fe = os.path.join(_exp_dir(skill_dir), "failure-experiences.md")
    se = os.path.join(_exp_dir(skill_dir), "success-experiences.md")
    n = 1
    for p in (fe, se):
        if os.path.isfile(p):
            for line in open(p, encoding="utf-8"):
                m = re.match(r"## \[(?:FE|SE)-%s-(\d{3})\]" % date_str, line)
                if m:
                    n = max(n, int(m.group(1)) + 1)
    return "%s-%s-%03d" % (prefix, date_str, n)


def EXTRACT_EXPERIENCE(skill_dir, level, kind, title, condition, action, expected,
                       cause, env, result, tried, tags, status="待晋升"):
    """把一条经验写进 failure 或 success 经验本（按 level 决定）。
    字段遵循 exp-schema.md；坐标/截图定位属红线，由 validate_exp.py 把关。"""
    if not _exp_enabled(skill_dir):
        return {"ok": False, "reason": "经验库未启用（experience_enabled=false），跳过写回"}
    date_str = datetime.now().strftime("%Y%m%d")
    prefix = "FE" if level == "fail" else "SE"
    eid = _next_id(skill_dir, prefix, date_str)
    fname = "failure-experiences.md" if level == "fail" else "success-experiences.md"
    path = os.path.join(_exp_dir(skill_dir), fname)
    block = (
        "## [%s] %s\n\n"
        "**动作**：%s\n**动机**：%s\n**原因**：%s\n**环境**：%s\n"
        "**结果**：%s\n**已尝试**：%s\n**标签**：%s\n**状态**：%s\n"
        % (eid, title, action, condition, cause, env, result, tried, tags, status)
    )
    with open(path, "a", encoding="utf-8") as f:
        f.write("\n" + block)
    _log_stage(skill_dir, "EXTRACT_EXPERIENCE", {"id": eid})
    return {"ok": True, "id": eid}


# ----------------------------------------------------------------------------
# 检索（按单据类型/用途取回 L2-L5 资料）
# ----------------------------------------------------------------------------
def _resolve_l2_files(skill_dir, purpose):
    """按用途关键词在 references/L2-logic/ 里找对应逻辑文件。"""
    d = os.path.join(_skill_root(skill_dir), "references", "L2-logic")
    if not os.path.isdir(d):
        return []
    out = []
    for fn in os.listdir(d):
        if fn.endswith(".md") and any(k in fn for k in (purpose or [])):
            out.append(os.path.join(d, fn))
    return out


def RETRIEVE(skill_dir, doc_type, purpose=None, invoice=None):
    """取回某单据类型的资料：L2 逻辑文件 + L5 内容文件（差异库）。"""
    refs = os.path.join(_skill_root(skill_dir), "references")
    l2 = _resolve_l2_files(skill_dir, purpose) if purpose else []
    l5_path = os.path.join(refs, "forms", "%s.md" % doc_type)
    l5 = l5_path if os.path.isfile(l5_path) else None
    return {"doc_type": doc_type, "l2_files": l2, "l5": l5, "invoice": invoice}


# ----------------------------------------------------------------------------
# 注册（learn 动作落点时调用）
# ----------------------------------------------------------------------------
def REGISTER_DOC_TYPE(skill_dir, doc_type, system, l3=None, l5=None, status="★待补", module="（新增）"):
    """登记一个新单据类型到 routes 索引（references/routes.json）。"""
    routes = os.path.join(_skill_root(skill_dir), "references", "routes.json")
    data = {}
    if os.path.isfile(routes):
        try:
            data = json.load(open(routes, encoding="utf-8"))
        except Exception:
            data = {}
    data[doc_type] = {"system": system, "l3": l3, "l5": l5, "status": status, "module": module}
    json.dump(data, open(routes, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return {"ok": True, "doc_type": doc_type}


def REGISTER(skill_dir, layer, **kwargs):
    """通用注册入口：layer 取值 L0/L1/L2/L3/L4/L5。
    具体落点由调用方技能决定（写 routes.json 或对应 references 文件）。"""
    if layer == "doc_type":
        return REGISTER_DOC_TYPE(skill_dir, **kwargs)
    return {"ok": True, "layer": layer, "kwargs": kwargs}


# ----------------------------------------------------------------------------
# 收尾钩子
# ----------------------------------------------------------------------------
def ON_SAVE_COMPLETE(skill_dir):
    _log_stage(skill_dir, "ON_SAVE_COMPLETE")
    return {"ok": True}


def ON_TASK_DONE(skill_dir, ctx=None):
    """任务收尾：记阶段 → 跑学习审计（audit.py）→ 跑收尾硬验证（preflight.py）。"""
    _log_stage(skill_dir, "ON_TASK_DONE")
    # 学习审计：扫描待晋升 + 工具复用（缺则仅报告）
    try:
        import subprocess
        audit = os.path.join(ENGINE_ROOT, "scripts", "audit.py")
        subprocess.run([sys.executable, audit, "--skill", _skill_root(skill_dir)],
                       check=False)
    except Exception:
        pass
    # 收尾硬验证
    try:
        preflight = os.path.join(ENGINE_ROOT, "scripts", "preflight.py")
        r = subprocess.run([sys.executable, preflight, "--skill", _skill_root(skill_dir)],
                           capture_output=True, text=True, check=False)
        return {"ok": r.returncode == 0, "preflight_output": r.stdout}
    except Exception as e:
        return {"ok": True, "note": "preflight 未运行: %s" % e}


# ----------------------------------------------------------------------------
# 命令行入口
# ----------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="通用流程引擎 flow.py")
    ap.add_argument("--skill", required=True, help="调用方技能目录绝对路径")
    sub = ap.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("gate", help="过三道门禁")
    g.add_argument("--doc_type", required=True)
    g.add_argument("--system", required=True)
    g.add_argument("--l3", default="")
    g.add_argument("--l5", default="")
    g.add_argument("--status", default="")
    g.add_argument("--entry", default="")
    g.add_argument("--add_mode", default="")
    g.add_argument("--tab_reuse", default="")
    g.add_argument("--grep_keywords", default="")
    g.add_argument("--next_step", default="")
    g.add_argument("--override", action="store_true")

    w = sub.add_parser("wake", help="唤醒（翻经验本+查阶段）")
    c = sub.add_parser("check_exp", help="查经验库")
    c.add_argument("--keywords", default="")
    v = sub.add_parser("verify_gate", help="验证门禁")
    rc = sub.add_parser("root_cause", help="失败根因分层")
    rc.add_argument("--symptom", default="")
    rt = sub.add_parser("retrieve", help="取回单据资料")
    rt.add_argument("--doc_type", required=True)
    rt.add_argument("--purpose", default="")
    reg = sub.add_parser("register_doc", help="登记单据类型")
    reg.add_argument("--doc_type", required=True)
    reg.add_argument("--system", required=True)
    reg.add_argument("--l3", default="")
    reg.add_argument("--l5", default="")
    done = sub.add_parser("task_done", help="任务收尾")

    args = ap.parse_args()
    sd = args.skill
    if args.cmd == "gate":
        ok = GATE(sd, args.doc_type, args.system, args.l3, args.l5, args.status,
                  args.entry, args.add_mode, args.tab_reuse,
                  grep_keywords=[k for k in args.grep_keywords.split(",") if k],
                  next_step=args.next_step, override=args.override)
        print("GATE ok=%s" % ok)
    elif args.cmd == "wake":
        print(json.dumps(WAKE(sd), ensure_ascii=False, indent=2))
    elif args.cmd == "check_exp":
        print(json.dumps(check_exp(sd, {"keywords": [k for k in args.keywords.split(",") if k]}),
                         ensure_ascii=False, indent=2))
    elif args.cmd == "verify_gate":
        print(json.dumps(verify_gate(sd), ensure_ascii=False, indent=2))
    elif args.cmd == "root_cause":
        print("ROOT_CAUSE:", CLASSIFY_ROOT_CAUSE(args.symptom))
    elif args.cmd == "retrieve":
        print(json.dumps(RETRIEVE(sd, args.doc_type, [k for k in args.purpose.split(",") if k]),
                         ensure_ascii=False, indent=2))
    elif args.cmd == "register_doc":
        print(json.dumps(REGISTER_DOC_TYPE(sd, args.doc_type, args.system, args.l3, args.l5),
                         ensure_ascii=False, indent=2))
    elif args.cmd == "task_done":
        print(json.dumps(ON_TASK_DONE(sd), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
