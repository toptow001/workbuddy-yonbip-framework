#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
learning_audit.py —— 学习闭环强制审计（yonbip-cmjt-reimburse 用友报账技能）
=========================================================================
在任务收尾（对应 flow_engine.ON_TASK_DONE）调用，强制走完三步：
  ① 经验回写检查  —— 扫描成功库中"状态: 待晋升"条目，汇总待晋升列表（供收尾向用户
                     逐条确认晋升，见 SKILL §5.0/§5.3）；本脚本**不做自动清除**，晋升固化
                     与活库清退由用户确认后的 §5.3 流程执行（方案① · 2026-08-12）。
  ② 工具复用检查  —— 扫描 scripts/ 中未在 asset-inventory.md 登记的脚本 → 打印登记 [TODO]；
  ③ 写标记        —— 写 .learning_audit_done（含 has_todo 与 pending 列表），供 task_pre_flight 判定。

缺任一步输出即视为流程未闭环。本脚本只读、**绝不自动改写规则文件或清除活经验库条目**。

用法：
  python learning_audit.py --skill cfg_get("wb_home") + "/skills/yonbip-cmjt-reimburse"
  python learning_audit.py --skill cfg_get("wb_home") + "/skills/yonbip-cmjt-reimburse" --apply   # 执行清除+登记
"""
from runtime_config import cfg_get, cfg_dict
import sys, os, re, argparse, json
from datetime import datetime

# 晋升机制（方案① · 2026-08-12）：晋升须用户显式确认，本脚本不自动清除活经验库条目。
# 待晋升条目由 ① 汇总后交 SKILL §5.0 收尾向用户逐条询问；确认晋升走 §5.3 固化并清退活库。

# 控制平面（框架）脚本不是"可复用业务工具"，扫描工具复用检查时跳过
EXCLUDE_SCRIPT_DIRS = ("lib", "__pycache__", "ledgers")
EXCLUDE_SCRIPT_FILES = (
    ".gate_state.json", ".stage_log.json", ".learning_audit_done", ".pre_flight_ctx.json",
    "flow_engine.py", "learning_audit.py", "task_pre_flight.py",
    "on_failure_check.py", "archive_table.py", "validate_experience.py", "rules_ingest.py",
)


def split_blocks(md_text):
    """按 '## [' 标题切分条目块，返回 [行列表]。"""
    blocks, cur = [], None
    for line in md_text.splitlines():
        if line.startswith("## ["):
            if cur:
                blocks.append(cur)
            cur = [line]
        elif cur is not None:
            cur.append(line)
    if cur:
        blocks.append(cur)
    return blocks


def find_pending_se(md_text):
    out = []
    for b in split_blocks(md_text):
        head = b[0]
        m = re.match(r"## \[(SE-\d{8}-\d{3})\]", head)
        if not m:
            continue
        body = "\n".join(b[1:])
        if re.search(r"状态.*待晋升", body):
            out.append(m.group(1))
    return out


def step_experience_check(skill_dir):
    print("=== ① 经验回写检查 ===")
    suc = os.path.join(skill_dir, "references", "experiences", "success-experiences.md")
    if os.path.isfile(suc):
        pend = find_pending_se(open(suc, encoding="utf-8").read())
        if pend:
            print("  尚有 %d 条待晋升未处理：%s（见步骤②）" % (len(pend), ", ".join(pend)))
            return pend
        else:
            print("  无遗留待晋升 ✓")
            return []
    else:
        print("  (无成功经验库)")
        return []


def step_tools(skill_dir):
    print("=== ③ 工具复用检查 ===")
    scripts_dir = os.path.join(skill_dir, "scripts")
    refs = os.path.join(skill_dir, "references")
    registry_names = ("tool-vault.md", "asset-inventory.md", "tools-management.md")
    vault = None
    for rn in registry_names:
        p = os.path.join(refs, rn)
        if os.path.isfile(p):
            vault = p
            break
    if not os.path.isdir(scripts_dir):
        print("  (无 scripts 目录，跳过)")
        return
    if vault is None:
        print("  (无工具登记注册表，跳过)")
        return
    vault_text = open(vault, encoding="utf-8").read()
    found = []
    for root, dirs, files in os.walk(scripts_dir):
        dirs[:] = [d for d in dirs if d not in EXCLUDE_SCRIPT_DIRS]
        for fn in files:
            if fn in EXCLUDE_SCRIPT_FILES:
                continue
            if not (fn.endswith(".py") or fn.endswith(".js")):
                continue
            if fn in vault_text:
                continue
            found.append(os.path.relpath(os.path.join(root, fn), skill_dir))
    if not found:
        print("  所有可复用脚本均已登记 ✓")
    else:
        for rel in found:
            print("  [TODO] 未登记脚本：%s → 请补登 asset-inventory.md（用途/场景/调用/复用范围）" % rel)


# ---------------------------------------------------------------------------
# 查重 / 冲突检测（D 组 · 2026-08-16 新增）
# 根因：今天出现 FE-20260816-006/007 自相矛盾（"service-node 须真实坐标" vs
# "纯 JS click 有效零坐标"、"harness 无法展开左抽屉" vs "menuWrap svgWrap 可展开"），
# 却无脚本自动发现，导致重复犯错。本步扫描全部经验块，标出互相矛盾的断言与
# 高度雷同的重复块，供收尾人工核对修订（冲突 exit code 2，ON_TASK_DONE 据以 BLOCK）。
# ---------------------------------------------------------------------------

# 导航相关经验块才参与点击/展开机制冲突检测（避免"固定表抽样须真实坐标"等
# 非导航场景被误判为与导航结论矛盾）。
_NAV_KW = ["service-node", "导航", "左抽屉", "三列", "财务云", "menuWrap",
           "svgWrap", "侧边分区", "展开", "抽屉", "应用列表"]

# 互斥信号对：若两个不同（且均未结案）块分别命中，即为冲突
_CONFLICT_PAIRS = [
    ("js_click_routes", "js_click_no_route"),
    ("js_click_routes", "needs_real_coord"),
    ("menu_expands", "harness_cannot_expand"),
]


def _is_resolved(body):
    """已结案(已解决/已证伪/已修订/已归纳/有效/已验证)的经验块视为历史，不参与冲突检测
    （其正文常引用旧错判，且已结案块之间互相引用不构成需处理的冲突）。"""
    return bool(re.search(r"已(解决|证伪|修订|关闭|归纳)|状态[:：]\s*有效|已落实|已验证", body))


def _block_signals(text):
    """仅对导航相关块提取点击/展开机制断言；非导航块返回空集。"""
    sig = set()
    if not any(k in text for k in _NAV_KW):
        return sig
    if re.search(r"JS click.{0,14}(直接路由|有效|打开成功|可路由)", text) or "纯 JS click" in text or "零坐标" in text:
        sig.add("js_click_routes")
    if "不路由" in text:
        sig.add("js_click_no_route")
    if "真实坐标" in text or "真实指针" in text or "坐标点击" in text:
        sig.add("needs_real_coord")
    if re.search(r"无法(自动)?展开", text) or "harness 无法展开" in text:
        sig.add("harness_cannot_expand")
    if "menuWrap" in text or "svgWrap" in text or "弹出侧边分区" in text or "可自动展开" in text:
        sig.add("menu_expands")
    return sig


def _block_id(head):
    m = re.match(r"## \[(FE-\d{8}-\d{3}|SE-\d{8}-\d{3})\]", head)
    return m.group(1) if m else head.strip()[:24]


def _iter_blocks(md_text):
    """yield (id, body_text) for each '## [..]' block."""
    for b in split_blocks(md_text):
        if not b:
            continue
        yield _block_id(b[0]), "\n".join(b[1:])


def _sig_body(body):
    """去 boilerplate 后的中文 token 集（用于重复检测）。"""
    toks = set()
    for line in body.splitlines():
        if re.search(r"关联|状态[:：]|晋升|归档|L3 补充|对应成功经验|适用问题|来源[:：]", line):
            continue
        toks.update(re.findall(r"[\u4e00-\u9fa5]{2,}", line))
    return toks


def step_conflict_dedup(skill_dir):
    print("=== ④ 查重 / 冲突检测 ===")
    exp_dir = os.path.join(skill_dir, "references", "experiences")
    blocks = []
    for fn in ("failure-experiences.md", "success-experiences.md"):
        fp = os.path.join(exp_dir, fn)
        if os.path.isfile(fp):
            for bid, body in _iter_blocks(open(fp, encoding="utf-8").read()):
                if _is_resolved(body):
                    continue
                blocks.append((bid, body))
    if len(blocks) < 2:
        print("  经验块不足 2 个，跳过")
        return []
    conflicts, dups = [], []
    # 冲突：跨块互斥信号（仅当至少一方未结案才报，避免已结案历史块互相引用误报）
    for i in range(len(blocks)):
        for j in range(i + 1, len(blocks)):
            if _is_resolved(blocks[i][1]) and _is_resolved(blocks[j][1]):
                continue
            si, sj = _block_signals(blocks[i][1]), _block_signals(blocks[j][1])
            for a, b in _CONFLICT_PAIRS:
                if a in si and b in sj:
                    conflicts.append((blocks[i][0], a, blocks[j][0], b))
                elif b in si and a in sj:
                    conflicts.append((blocks[i][0], b, blocks[j][0], a))
    # 重复：根因/问题文本高度雷同（Jaccard >= 0.7，且非同 ID；至少一方未结案才报）
    sigs = [_sig_body(b[1]) for b in blocks]
    for i in range(len(blocks)):
        for j in range(i + 1, len(blocks)):
            if blocks[i][0] == blocks[j][0]:
                continue
            if _is_resolved(blocks[i][1]) and _is_resolved(blocks[j][1]):
                continue
            si, sj = sigs[i], sigs[j]
            if not si or not sj:
                continue
            inter, union = len(si & sj), len(si | sj)
            if union and inter / union >= 0.7:
                dups.append((blocks[i][0], blocks[j][0]))
    if not conflicts and not dups:
        print("  无冲突 / 无重复 ✓")
        return []
    for c in conflicts:
        print("  [CONFLICT] %s(命中:%s) 与 %s(命中:%s) 断言互相矛盾 → 须人工核对修订" % c)
    for d in dups:
        print("  [DUP] %s 与 %s 根因/问题文本高度雷同 → 疑似重复，须合并或去重" % d)
    return conflicts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill", required=True, help="技能目录绝对路径")
    ap.add_argument("--apply", action="store_true", help="真正执行清除+登记（默认仅报告）")
    args = ap.parse_args()
    if not os.path.isdir(args.skill):
        print("ERR 技能目录不存在: %s" % args.skill)
        sys.exit(2)
    print("# 学习闭环审计：%s" % args.skill)
    print("# 模式：%s" % ("APPLY(执行)" if args.apply else "REPORT(仅报告)"))
    pend = step_experience_check(args.skill)
    step_tools(args.skill)
    conflicts = step_conflict_dedup(args.skill)
    print("\n# 三步均输出即视为流程闭环；含 [TODO]/[CONFLICT]/[DUP] 项须补完后再结束任务。")

    # 写审计标记（无论有无 TODO 都写，避免标记缺失导致 task_pre_flight 永远 BLOCK）
    done_file = os.path.join(args.skill, "scripts", ".learning_audit_done")
    try:
        with open(done_file, "w", encoding="utf-8") as f:
            json.dump({
                "has_todo": bool(pend) or bool(conflicts),
                "todo_items": pend,
                "conflicts": [list(c) for c in conflicts],
                "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            }, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

    # 经验冲突 → 退出码 2（最高优先级，须先人工核对修订 FE/SE 再收尾；ON_TASK_DONE 据以 BLOCK）
    if conflicts:
        print("\n[CONFLICT] 检出 %d 处经验冲突，须人工核对修订后再收尾" % len(conflicts))
        sys.exit(2)
    # 待晋升未处理 → 退出码 1（供 ON_TASK_DONE 感知）
    if pend:
        print("\n[TODO] 待晋升条目数：%d，须在任务结束前向用户确认晋升或保留" % len(pend))
        sys.exit(1)


if __name__ == "__main__":
    main()
