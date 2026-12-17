# -*- coding: utf-8 -*-
"""
place-on-file flow_engine — 归档流程阶段触发锚点
====================================================
作用：把「某阶段必须做什么」从执行者的内心记忆变成可核验的函数调用。
本脚本仅供 place-on-file 技能内部使用，与 yonbip-cmjt-reimburse 的 flow_engine
机制同名但独立实现，两技能互不引用。

调用点由 SKILL.md 定义：
- §3.5 流程唤醒协议（0 号动作）：wake / wake_g1 / wake_g2 / wake_g3
- §3.6 归档阶段触发锚点：on_input_locked / on_data_extracted /
  on_classification_locked / on_files_placed / on_ledger_written /
  on_cleanup / on_task_done

设计原则：
1. 每个函数只做「核验 + 输出 + 返回结构化结果」，不写业务数据；
2. 返回 dict 必须含 "ok": bool，便于调用方判定是否继续；
3. 输出必须逐行打印，作为给用户的可核验记录（与 yonbip 三门同 spirit）。
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime

# 门禁状态持久化（被调方自检后写入，供 verify_gate 校验）
GATE_STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".gate_state.json")
GATE_TTL = 30 * 60  # 门禁有效期 30 分钟
PROHIBIT_MARKERS = ["⛔", "状态: 禁止", "[BLOCK]", "禁止复用"]

# 阶段触发器记录（供前置检查验证流程完整性）
STAGE_LOG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".stage_log.json")
# 学习审计标记 / 前置检查上下文（收尾闭环凭证）
LEARNING_AUDIT_DONE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".learning_audit_done")
PRE_FLIGHT_CTX = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".pre_flight_ctx.json")


# ----------------------------------------------------------------------------
# 运行时缓存主动清场（防跨任务污染 · 2026-08-12 新增，对齐 yonbip 技能）
# ----------------------------------------------------------------------------
# 原机制只靠"读取时按 TTL 判定"清理缓存；同一会话连做两笔归档时，上一笔遗留的
# .gate_state/.stage_log/.learning_audit_done 会被误读，导致门禁误判已过、阶段误判已走。
# 现：wake 判定为"全新/过期任务"或 on_task_done 收尾通过后，主动作废全部运行时缓存。
def _reset_runtime_caches():
    """作废上一任务遗留的全部运行时缓存，确保本任务从干净状态开始。"""
    for p in (GATE_STATE_FILE, STAGE_LOG_FILE, LEARNING_AUDIT_DONE, PRE_FLIGHT_CTX):
        try:
            if os.path.isfile(p):
                os.remove(p)
        except Exception:
            pass


def RESET_STATE():
    """显式作废全部运行时缓存。切换单据/任务时手动清场用。"""
    _reset_runtime_caches()
    print("[RESET] 运行时缓存已清空（门禁/阶段/审计标记）")
    return {"ok": True}


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _gate(label, status, detail=""):
    line = f"GATE-{label} [{status}] {detail}".strip()
    print(line)
    return line


def _stage(name, detail=""):
    line = f"[flow_engine] {name} {_now()} {detail}".strip()
    print(line)
    return line


def _log_stage(stage_name, data=None):
    """记录阶段触发器执行到 .stage_log.json（供前置检查验证）。"""
    # 过期清理：超过 30 分钟的记录清空（跨会话污染）
    if os.path.isfile(STAGE_LOG_FILE):
        try:
            with open(STAGE_LOG_FILE, encoding="utf-8") as f:
                log = json.load(f)
            if log:
                last_ts = log[-1].get("ts", "")
                try:
                    last_dt = datetime.strptime(last_ts, "%Y-%m-%d %H:%M:%S")
                    age = (datetime.now() - last_dt).total_seconds()
                    if age > GATE_TTL:
                        log = []  # 过期清空
                except Exception:
                    pass
        except Exception:
            log = []
    else:
        log = []
    entry = {"ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "stage": stage_name}
    if data:
        entry.update(data)
    log.append(entry)
    try:
        with open(STAGE_LOG_FILE, "w", encoding="utf-8") as f:
            json.dump(log, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def check_resume():
    """检查是否有未完成任务（供会话开始时调用）。

    返回：
      {"ok": True}                        — 无残留记录
      {"ok": False, "last_stage": ..., "ts": ...}  — 有残留记录，提示恢复
    """
    if not os.path.isfile(STAGE_LOG_FILE):
        return {"ok": True}
    try:
        with open(STAGE_LOG_FILE, encoding="utf-8") as f:
            log = json.load(f)
    except Exception:
        return {"ok": True}
    if not log:
        return {"ok": True}
    # 检查最后一条记录是否超过 30 分钟
    last = log[-1]
    try:
        last_dt = datetime.strptime(last.get("ts", ""), "%Y-%m-%d %H:%M:%S")
        age = (datetime.now() - last_dt).total_seconds()
        if age <= GATE_TTL:
            return {
                "ok": False,
                "last_stage": last.get("stage"),
                "ts": last.get("ts"),
                "age_s": int(age),
                "hint": f"检测到 {int(age/60)} 分钟前未完成的任务（最后阶段：{last.get('stage')}），是否恢复？"
            }
    except Exception:
        pass
    return {"ok": True}


# ============================================================================
# 0 号动作：流程唤醒协议（会话 START / RESUME 必走）
# ============================================================================

def wake_g1_input(ctx):
    """G1 输入门：判定输入类型 A/B，确认发票来源。"""
    inp = ctx.get("input_type", "?")
    src = ctx.get("source", "?")
    detail = f"input={inp} source={src}"
    if inp in ("A", "B"):
        return _gate("G1-输入", "PASS", detail)
    return _gate("G1-输入", "BLOCK", detail + " — 输入类型未判定")


def wake_g2_dirs(ctx):
    """G2 目录门：确认已 ls 当月 1发票 与 2报销单 目录（红线 3）。

    轻量设计：只需调用方声明 dirs_checked=true（及可选计数 n1/n2），
    不要求把完整目录清单塞进 ctx（避免重复读取与 token 浪费）。
    """
    if not ctx.get("dirs_checked"):
        return _gate("G2-目录", "BLOCK", "未确认已 ls 两个目录（红线 3：未 ls 不得问科目）")
    n1 = ctx.get("n1")
    n2 = ctx.get("n2")
    detail = f"1发票={n1 if n1 is not None else '已查'}项 2报销单={n2 if n2 is not None else '已查'}项"
    return _gate("G2-目录", "PASS", detail)


def check_exp(ctx):
    """实际检索经验库：基于本次输入特征关键词 Grep 两经验库，返回真实命中。

    返回字段：
      hits          全部命中（供审阅）
      failure_hits  failure-experiences.md 的命中（历史教训）
      prohibited    命中且带禁止标记的失败经验（⛔ / 状态:禁止 / [BLOCK] / 禁止复用）
    这是 G3 经验门的真实执行体，替代原来"只回显 ctx 里随手填的 exp_hits"的装饰性门禁。
    """
    skill_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    exp_dir = os.path.join(skill_root, "references", "experiences")
    keywords = ctx.get("keywords", [])
    if not keywords:
        return {"ok": False, "reason": "未提供检索关键词（须基于本次输入特征给出，如 四川税务/sichuan/invoice-fetch/QR）"}
    hits, failure_hits, prohibited, seen = [], [], [], set()
    for fname in ("failure-experiences.md", "success-experiences.md"):
        fp = os.path.join(exp_dir, fname)
        if not os.path.isfile(fp):
            continue
        try:
            text = open(fp, encoding="utf-8").read()
        except Exception:
            continue
        for b in re.split(r"(?m)^## \[", text):
            if not b.strip():
                continue
            title = ("## [" + b).splitlines()[0].strip()
            kind = "failure" if fname.startswith("failure") else "success"
            if not any(kw in b for kw in keywords):
                continue
            key = (fname, title)
            if key in seen:
                continue
            seen.add(key)
            hit = f"{fname.split('-')[0]}::{title}"
            hits.append(hit)
            if kind == "failure":
                failure_hits.append(hit)
                if any(m in b for m in PROHIBIT_MARKERS):
                    prohibited.append(hit)
    detail = "hits=" + ("; ".join(hits) if hits else "无（已实查）")
    return {"ok": True, "checked": True, "keywords": keywords, "hits": hits,
            "failure_hits": failure_hits, "prohibited": prohibited, "detail": detail}


def _write_gate_state(state):
    try:
        state = dict(state, ts=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        with open(GATE_STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def gate_check(ctx):
    """被调方自检门禁：强制实查经验库，命中禁止性失败经验则硬 BLOCK（除非显式 override）。

    设计目标：把强制逻辑从「调用方先 wake」移入「被调方执行前自检」——
    即使 agent 未调 wake，下载/网络动作也因本门禁而不得执行（fail-closed）。
    """
    keywords = ctx.get("keywords", [])
    if not keywords:
        r = {"ok": False, "reason": "未提供检索关键词（须基于本次输入特征给出）"}
        _write_gate_state({"passed": False, "detail": r["reason"], "keywords": []})
        return r
    r = check_exp(ctx)
    prohibited = r.get("prohibited", [])
    override = ctx.get("override")
    if prohibited and not override:
        detail = ("BLOCK 命中禁止性经验: " + "; ".join(prohibited) +
                  " —— 不得执行该动作；先按 FE 正解处理，或显式 --gate-override <理由>")
        _write_gate_state({"passed": False, "detail": detail, "keywords": keywords,
                           "prohibited": prohibited})
        return {"ok": False, "blocked_by": prohibited, "detail": detail, **r}
    detail = "PASS " + r["detail"] + (f" | override={override}" if override else "")
    _write_gate_state({"passed": True, "detail": detail, "keywords": keywords,
                       "override": override, "hits": r.get("hits")})
    return {"ok": True, "detail": detail, **r}


def verify_gate(ctx):
    """供 archive_op 等被调方读取门禁状态：未通过/过期/关键词不足 → fail。"""
    required = ctx.get("required_keywords", [])
    if not os.path.isfile(GATE_STATE_FILE):
        return {"ok": False, "reason": "无门禁状态文件（须先执行 gate / wake）"}
    try:
        st = json.load(open(GATE_STATE_FILE, encoding="utf-8"))
    except Exception as e:
        return {"ok": False, "reason": "门禁状态读取失败: " + str(e)}
    try:
        age = (datetime.now() - datetime.strptime(st["ts"], "%Y-%m-%d %H:%M:%S")).total_seconds()
    except Exception:
        return {"ok": False, "reason": "门禁时间戳异常"}
    if age > GATE_TTL:
        return {"ok": False, "reason": f"门禁已过期（{int(age)}s > {GATE_TTL}s），须重新 gate"}
    if not st.get("passed"):
        return {"ok": False, "reason": "门禁未通过: " + st.get("detail", "")}
    if required:
        have = set(st.get("keywords", []))
        miss = [k for k in required if k not in have]
        if miss:
            return {"ok": False, "reason": "门禁关键词不足，缺: " + ",".join(miss)}
    return {"ok": True, "detail": st.get("detail"), "age_s": int(age)}


def wake_g3_exp(ctx):
    """G3 经验门：必须基于 flow_engine.check_exp 的真实检索结果，禁止空过。

    未实查（exp_checked=false）→ BLOCK；已查但未通过（exp_passed=false）→ 同样 BLOCK
    并给出真实原因，不再谎报"未调用"。
    """
    if not ctx.get("exp_checked"):
        return _gate(
            "G3-经验", "BLOCK",
            "未调用 check_exp 实查经验库（红线 #6：下载/网络动作前必须先查）"
        )
    if not ctx.get("exp_passed"):
        return _gate(
            "G3-经验", "BLOCK",
            "经验门未通过（命中禁止性经验或关键词不足），不得进入下载/网络动作：" + str(ctx.get("exp_detail", ""))
        )
    detail = ctx.get("exp_detail") or ("hits=" + (",".join(str(h) for h in ctx.get("exp_hits", [])) or "无（已查）"))
    return _gate("G3-经验", "PASS", detail)


def wake_all(ctx):
    """三门一起走（0 号动作）。若给了 keywords 且未显式 exp_checked，自动实查经验库并持久化门禁状态。"""
    # 中断恢复提示 + 跨任务清场：判定为"全新/过期任务"时作废上一任务遗留缓存，
    # 避免连做两笔归档时误用上笔的门禁/阶段状态（防跨任务污染）。
    try:
        r = check_resume()
        if not r.get("ok"):
            print("[RESUME] " + str(r.get("hint", "")))
        else:
            _reset_runtime_caches()
    except Exception:
        pass
    # G3 经验门无条件实查：即使未显式给 keywords，也按输入类型推导后真实检索
    if not ctx.get("exp_checked"):
        if not ctx.get("keywords"):
            it = ctx.get("input_type")
            ctx["keywords"] = (["二维码", "QR", "诺诺", "发票下载"]
                               if it == "B" else ["发票", "归档", "报销单"])
        g = gate_check(ctx)
        # 语义修正：exp_checked = 已查过；exp_passed = 门禁通过
        ctx["exp_checked"] = True
        ctx["exp_passed"] = g.get("ok")
        ctx["exp_detail"] = g.get("detail")
        ctx["exp_hits"] = g.get("hits", [])
    # 写入阶段日志（修正致命项1：pre_flight 强制要求 wake 在日志首位）
    _log_stage("wake", {
        "input_type": ctx.get("input_type"),
        "keywords": ctx.get("keywords"),
        "exp_checked": ctx.get("exp_checked"),
        "exp_passed": ctx.get("exp_passed"),
    })
    return [wake_g1_input(ctx), wake_g2_dirs(ctx), wake_g3_exp(ctx)]


# ============================================================================
# 归档阶段触发锚点
# ============================================================================

def on_input_locked(ctx):
    """P0/P1 后触发：输入与目录已锁定。"""
    _stage(
        "ON_INPUT_LOCKED",
        f"input={ctx.get('input_type')} invoice={ctx.get('invoice_no')} month={ctx.get('month')}"
    )
    _log_stage("on_input_locked", {"input_type": ctx.get("input_type"), "invoice_no": ctx.get("invoice_no")})
    return {"ok": True}


def on_data_extracted(ctx):
    """P2 后触发：校验票面字段非空（修复空壳校验）。"""
    required = ["seller", "amount", "invoice_no", "invoice_date"]
    missing = [f for f in required if not ctx.get(f)]
    _stage(
        "ON_DATA_EXTRACTED",
        f"seller={ctx.get('seller')} amount={ctx.get('amount')} missing={missing}"
    )
    _log_stage("on_data_extracted", {"seller": ctx.get("seller"),
                                     "amount": ctx.get("amount"), "missing": missing})
    if missing:
        # 字段缺失 → 返回 ok=False，流程应停下补提取或问用户
        return {"ok": False, "missing": missing, "fields": required}
    return {"ok": True, "fields": required}


def on_classification_locked(ctx):
    """P3 后触发：科目/细分/人名已确认。"""
    _stage(
        "ON_CLASSIFICATION_LOCKED",
        f"subject={ctx.get('subject')} sub={ctx.get('sub')} person={ctx.get('person')}"
    )
    _log_stage("on_classification_locked", {"subject": ctx.get("subject"), "sub": ctx.get("sub")})
    return {"ok": True}


def on_files_placed(ctx):
    """P4 后触发：校验文件确实落在目标路径。"""
    paths = ctx.get("placed_files", [])
    missing = [p for p in paths if not os.path.exists(p)]
    if missing:
        _stage("ON_FILES_PLACED", f"FAIL missing={missing}")
        _log_stage("on_files_placed", {"status": "FAIL", "missing": missing})
        return {"ok": False, "missing": missing}
    _stage("ON_FILES_PLACED", f"files={len(paths)}")
    _log_stage("on_files_placed", {"status": "OK", "count": len(paths)})
    return {"ok": True, "files": paths}


def on_ledger_written(ctx):
    """P5 落库后触发：确认台账行并决定下一步（默认交接制单）。"""
    row = ctx.get("row")
    note = str(ctx.get("note", ""))
    _stage("ON_LEDGER_WRITTEN", f"row={row}")
    _log_stage("on_ledger_written", {"row": row, "note": note})
    if "不制单" in note:
        next_action = "skip"
    else:
        next_action = "handoff_yonbip"
    _stage("NEXT_ACTION", next_action)
    return {"ok": True, "row": row, "next_action": next_action}


def on_cleanup(ctx):
    """清理阶段触发：资产分析 + 实际删除本技能 scripts/__pycache__（确定动作，不再空壳）。"""
    assets = ctx.get("assets", [])
    temps = ctx.get("temps", [])
    pycache = os.path.join(os.path.dirname(os.path.abspath(__file__)), "__pycache__")
    cleaned = False
    if os.path.isdir(pycache):
        try:
            import shutil as _sh
            _sh.rmtree(pycache)
            cleaned = True
        except Exception:
            pass
    _stage("ON_CLEANUP", f"assets={len(assets)} temps={len(temps)} pycache_cleaned={cleaned}")
    _log_stage("on_cleanup", {"assets": len(assets), "temps": len(temps), "pycache_cleaned": cleaned})
    return {"ok": True, "assets": assets, "temps": temps}


def on_task_done(ctx):
    """任务收尾触发：学习审计（晋升清零 + 写标记）→ 强制前置检查。"""
    promote = ctx.get("promote_pending", [])
    _stage("ON_TASK_DONE", f"promote_pending={len(promote)}")
    _log_stage("on_task_done", {"promote_pending": len(promote)})

    skill_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    # 先执行学习审计（--apply 会做晋升清零并写入 .learning_audit_done 标记）
    audit_script = os.path.join(skill_dir, "scripts", "learning_audit.py")
    if os.path.isfile(audit_script):
        import subprocess as _sp
        try:
            r = _sp.run([sys.executable, audit_script, "--skill", skill_dir, "--apply"],
                        capture_output=True, text=True, timeout=60)
            print(r.stdout)
            print(r.stderr, file=sys.stderr)
        except Exception as e:
            print(f"[WARN] 学习审计执行失败: {e}", file=sys.stderr)

    # 强制前置检查（pre_flight_check=true 时执行，读取上面写的审计标记）
    if ctx.get("pre_flight_check"):
        skill_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        ctx_file = os.path.join(skill_dir, "scripts", ".pre_flight_ctx.json")
        try:
            with open(ctx_file, "w", encoding="utf-8") as f:
                json.dump(ctx, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
        # 调用前置检查脚本
        pf_script = os.path.join(skill_dir, "scripts", "archive_pre_flight.py")
        if os.path.isfile(pf_script):
            import subprocess
            try:
                r = subprocess.run(
                    [sys.executable, pf_script, "--skill", skill_dir, "--ctx-file", ctx_file],
                    capture_output=True, text=True, timeout=30
                )
                print(r.stdout)
                print(r.stderr, file=sys.stderr)
                if r.returncode != 0:
                    return {"ok": False, "block_reason": "前置检查未通过", "todo": r.stdout.strip().split("\n")}
            except Exception as e:
                print(f"[WARN] 前置检查执行失败: {e}", file=sys.stderr)
    
    # 收尾验证通过后清场：作废门禁/阶段/审计标记，避免下次任务误读上一任务缓存
    _reset_runtime_caches()
    return {"ok": True, "promote_pending": promote}


# ============================================================================
# CLI
# ============================================================================
TRIGGERS = {
    "wake": wake_all,
    "wake_g1": wake_g1_input,
    "wake_g2": wake_g2_dirs,
    "wake_g3": wake_g3_exp,
    "check_exp": check_exp,
    "gate": gate_check,
    "verify_gate": verify_gate,
    "on_input_locked": on_input_locked,
    "on_data_extracted": on_data_extracted,
    "on_classification_locked": on_classification_locked,
    "on_files_placed": on_files_placed,
    "on_ledger_written": on_ledger_written,
    "on_cleanup": on_cleanup,
    "on_task_done": on_task_done,
    "check_resume": check_resume,  # 会话开始检查中断任务
    "reset_state": RESET_STATE,    # 手动清场（切换单据/任务）
}


def main():
    ap = argparse.ArgumentParser(
        description="place-on-file 归档流程阶段触发锚点"
    )
    ap.add_argument("trigger", choices=list(TRIGGERS.keys()), help="触发器名")
    ap.add_argument(
        "--ctx",
        default="{}",
        help="JSON 上下文对象（不同触发器读取不同字段）"
    )
    ap.add_argument(
        "--ctx-file",
        default=None,
        help="从文件读取 JSON 上下文对象（避免 shell 引号问题，供被调方脚本调用）"
    )
    args = ap.parse_args()
    if args.ctx_file:
        with open(args.ctx_file, encoding="utf-8") as f:
            ctx = json.load(f)
    else:
        ctx = json.loads(args.ctx)

    res = TRIGGERS[args.trigger](ctx)
    print("FLOW_RESULT:", json.dumps(res, ensure_ascii=False))
    # wake 等触发器返回 list（多门禁行）；其余返回 dict（含 ok）
    if isinstance(res, list):
        ok = not any("BLOCK" in line for line in res)
    else:
        ok = bool(res.get("ok"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
