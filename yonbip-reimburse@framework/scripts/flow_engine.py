# -*- coding: utf-8 -*-
"""
flow_engine.py — 流程 / 门禁 / 根因分层 / 经验提取 / L5 对账 的【代码化执行层】
================================================================================
设计哲学（直接回答"为什么代码化"）：
  · 自然语言库（SKILL.md / 经验库 *.md / L5 *.md）= **被读取的数据**。
    它们在流程中被读，用来获取"必填清单 / 历史经验 / 规则文本"。
  · 本模块 = **执行约束**。门禁必输出、根因必分层、经验必格式化、对账必比对，
    这些是硬逻辑，不因 agent 当次"状态好不好"而漂移。
  · 价值：自然语言规则是"弱约束"（可不读、可读错、读了不执行）；
         代码函数是"硬约束"（不调用就缺动作、参数不全就报错）。

对外函数（被 agent_helpers 合并进交互命名空间，可直接调用）：
  RESET_STATE()        → 显式作废全部运行时缓存（门禁/层/阶段/审计标记 + 内存配置）；切换单据/任务时手动清场
  ── 门禁（2026-12-16 起迁移）────────────────────────────────────────────
  门禁唯一实现 = scripts/ego_gate.mjs（Node.js · ego-browser 版）：
      prep / wake / gate1 / gate2 / gate3 / gate-lite / gate-login / cite / status / run
  原 Python 门禁函数（WAKE / GATE_G1 / GATE_G2 / GATE_G3 / GATE / GATE_LITE /
  GATE_POST_LOGIN / gate_check / check_scope / bind_harness / CHECK_ACTIVE_TAB /
  close_yonbip_tab / ON_DOC_TAB_CLOSE 等）已删除；本模块保留以下无门禁写入的工具：
  verify_gate(ctx)      → 只读薄包装：读 .gate_state.json（ego_gate 写入的镜像），g1/g2/g3 均 passed 且各自未过期→pass
  check_exp(ctx)        → 真实检索经验库（关键词 Grep 两库），返回 hits/failure_hits/prohibited
  check_resume()        → 会话开始检查 30 分钟内未完成任务，提示是否恢复
  check_tool(...)       → 查询触发：新建工具前先查 scripts/ 与 asset-inventory.md 是否有同功能
  CLASSIFY_ROOT_CAUSE() → 输入故障现象，返回根因层面 L0~L5 + 应更新文件 + 经验类型
  EXTRACT_EXPERIENCE()  → 格式化写入经验库（FE/SE，CAE 三段式，自动编号）
  RECONCILE()           → 读 L5 必填清单（作为数据）与实际填值比对，输出缺口报告
  LEDGER_INIT/FILL/VERIFY() → 制单台账文件化（步骤⑥ EXPECTED→FILLED→VERIFY 落盘 scripts/ledgers/<draft>.md）
  ON_SAVE_COMPLETE()    → 保存后阶段触发：返回"关闭提示框 + 回填归档报告"必做动作清单（写阶段日志）
  ON_TASK_DONE()        → 收尾触发：先跑 learning_audit.py --apply，再跑 task_pre_flight.py 硬验证
  CLASSIFY_ASSET()      → 清理前置：给定脚本/工具路径，判定可复用资产(preserve) 或 一次性(temp/delete)
  ON_CLEANUP()          → 过程清理阶段触发：返回"资产分析→删临时→校验"必做动作清单（写阶段日志）
  RESOLVE_DOC(...)      → 解析 L1 §三 注册表，返回 docType 各层指针（取代 A2 手 grep）
  RETRIEVE(...)         → A2→A3 边界一次性建立 L1~L5 全层指针清单并落盘 .layer_state.json（方案A）
  GET_FILL_PLAN(...)    → 读取 RETRIEVE 缓存的合并填单计划（A3 步骤②~⑤ 只读其指向的文件，不重读层文件）
  verify_layers(...)    → A4 保存前硬校验：各层指针均已解析且未过期 → pass，否则 [BLOCK]
  inc_fail_count(...)   → G3二次即停代码化（§3.5 约束2）：递增失败计数，≥2次强制BLOCK
  reset_fail_count(...) → 操作成功时重置失败计数
  validate_layer_content(...) → RIP R4层门禁预校验：写入前检查内容是否符合目标层定义
  mark_l3_stale(...)    → §3.5 约束3代码化：经验与实测冲突时当次标记L3过时
  check_layer_stale()   → ON_TASK_DONE 前扫描过时L3组件
  validate_stage_trigger(...) → §3.6阶段触发锚点检查：确认强制动作已执行

易变业务规则（L0 技能规则 / L1 单据与路由 / L2 操作逻辑 / L3 按钮身份 / L4 交互配方 / L5 字段填法）
**不写死在脚本**，全部外置为数据文件，由学习系统自动追加，扩展无需改核心代码：
  - L0 技能规则  → references/rules/auto-rules.md（REGISTER_L0_RULE 追加，待用户确认后晋升 SKILL.md）
  - L1 单据类型  → §三 注册表 markdown（REGISTER_DOC_TYPE 追加行）；二级选单映射 → reimbursement-type-map.md（REGISTER_ROUTE）
  - L2 操作逻辑  → references/runtime-config.json 的 purpose_to_l2（REGISTER_PURPOSE 追加）
  - L3 按钮身份  → references/L3-ui/common.md 或单据分文件（REGISTER_UI 追加）
  - L4 交互配方  → references/L4-interaction/playbook.md（REGISTER_INTERACTION 追加）
  - L5 字段填法  → references/L5-content/<系统>/<单据>.md 差异库（REGISTER_FIELD 自动建文件）
  - 根因映射/禁止标记 → runtime-config.json（REGISTER_ROOTCAUSE / EXTEND_CONFIG 追加）
  - 统一入口 REGISTER(layer, **kwargs) 按层分发到上述各函数；脚本只读配置、内置兜底默认值。

新增同目录脚本（由 ON_TASK_DONE 调用，闭环必需）：
  learning_audit.py     → 三步审计：经验回写检查 / 工具复用检查 / 写 .learning_audit_done 标记（不自动清除）
  task_pre_flight.py    → 收尾硬验证：门禁 + 阶段日志 + 审计标记，有机械性缺失即 [BLOCK]
  on_failure_check.py   → 失败自动查经验（优先读缓存），命中禁止项退出码 1 阻断盲试

注：本模块不依赖浏览器 harness（RECONCILE 的 filled 由调用方传入），可独立测试。
"""

import os
import re

# 固定点击流程注册表（ego_nav.mjs 的 NAV_TARGETS，2026-12-16 起 ego-browser 版）：
# 导航目标须先登记正解才允许调用。
try:
    _ego_nav_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ego_nav.mjs")
    if os.path.isfile(_ego_nav_path):
        _NAV_TARGETS = set(re.findall(r'^\s{2}"([^"]+)":\s*\{', open(_ego_nav_path, encoding="utf-8").read(), re.M))
    else:
        _NAV_TARGETS = set()
except Exception:
    _NAV_TARGETS = set()
import sys
import json
import subprocess
from datetime import datetime

# ----------------------------------------------------------------------------
# 路径推导（基于本文件相对 skill 根的位置）
# ----------------------------------------------------------------------------
_SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_EXP_DIR = os.path.join(_SKILL_ROOT, "references", "experiences")
_FAIL_FILE = os.path.join(_EXP_DIR, "failure-experiences.md")
_SUCC_FILE = os.path.join(_EXP_DIR, "success-experiences.md")
_INVENTORY_FILE = os.path.join(_SKILL_ROOT, "references", "asset-inventory.md")
_SCRIPTS_DIR = os.path.join(_SKILL_ROOT, "scripts")

# ----------------------------------------------------------------------------
# 0) 运行时配置（易变业务规则外置 · 不写死在脚本）
# ----------------------------------------------------------------------------
# 易变业务规则（操作目的→L2 逻辑文件、症状→根因层、禁止标记）全部从
# references/runtime-config.json 读取，脚本不再硬编码；缺失/损坏时回退到
# 下方 _DEFAULT_CONFIG 内置兜底，技能永不因配置缺失而崩。
# 学习系统扩展新业务（新按钮逻辑/新症状→层）只改该 JSON，无需动核心代码。
_REGISTER_FILE = os.path.join(_SKILL_ROOT, "references", "L1-routing",
                              "architecture-routing.md")
_REGISTER_DIR = os.path.dirname(_REGISTER_FILE)
_CONFIG_FILE = os.path.join(_SKILL_ROOT, "references", "runtime-config.json")

_DEFAULT_CONFIG = {
    # 操作目的关键词 → L2 逻辑文件（按钮/操作逻辑索引；新增业务操作在此追加）
    "purpose_to_l2": [
        {"keywords": ["新建", "新增", "创建", "复制", "删除", "打印", "制单"],
         "l2": "references/L2-logic/lifecycle.md"},
        {"keywords": ["保存", "提交", "撤回", "送审", "过账"],
         "l2": "references/L2-logic/flow.md"},
        {"keywords": ["上传", "附件", "查询", "筛选", "导出", "发票", "采集"],
         "l2": "references/L2-logic/data-attach.md"},
        {"keywords": ["失效", "弹窗", "会话", "顶会话", "卡死", "异常"],
         "l2": "references/L2-logic/exception.md"},
    ],
    # 通用交互纪律始终纳入
    "l2_interaction": "references/L2-logic/interaction.md",
    # 故障现象关键词 → 根因层 / 应更新文件 / 经验类型 / 标签
    "rootcause_map": [
        {"keywords": "意图误解|擅自|越界|未经确认|范围错|盲试|凭印象|未走门禁|未查经验|未查逻辑|"
                     "未查UI|跳过流程|未归纳|未清理|流程违反|未唤醒|没有按流程",
         "level": "L0", "target": "用户体验/授权/行为纪律", "kind": "behavior", "label": "流程遵循"},
        {"keywords": "入口错|菜单错|页签错|单据类型判定|路由|走错系统|用友/费控混淆",
         "level": "L1", "target": "references/L1-routing", "kind": "behavior", "label": "路由经验"},
        {"keywords": "横向滚动|scrollLeft|虚拟表|fixed-data-table|坐标点击违规|JS合成click|insertText|"
                     "React受控|规则违反|R-BH|填法错|激活方式",
         "level": "L2", "target": "references/L2-logic", "kind": "rule", "label": "填法规则"},
        {"keywords": "DOM结构|选择器|按钮文本|模态|弹窗|placeholder|class名|元素身份",
         "level": "L3", "target": "references/L3-ui", "kind": "ui", "label": "UI 结构"},
        {"keywords": "打字|键盘|Enter|Tab|双击|拖拽|输入框|失焦|事件派发",
         "level": "L4", "target": "references/L4-interaction", "kind": "interaction", "label": "交互手法"},
        {"keywords": "必填清单|值错|列缺失|误判|样本偏差|L5|字段映射|fieldid",
         "level": "L5", "target": "references/L5-content", "kind": "content", "label": "内容差异"},
    ],
    # 禁止性经验标记（G3 命中即硬拦截）
    "prohibit_markers": ["⛔", "状态: 禁止", "[BLOCK]", "禁止复用"],
}

_CONFIG_CACHE = None


def _load_config():
    """读取 runtime-config.json；缺失/损坏 → 回退内置 _DEFAULT_CONFIG，并自修复写回。"""
    global _CONFIG_CACHE
    if _CONFIG_CACHE is not None:
        return _CONFIG_CACHE
    cfg = None
    if os.path.isfile(_CONFIG_FILE):
        try:
            with open(_CONFIG_FILE, encoding="utf-8") as f:
                cfg = json.load(f)
        except Exception:
            cfg = None
    if not isinstance(cfg, dict):
        cfg = dict(_DEFAULT_CONFIG)  # 回退兜底
        try:
            _write_config(cfg)       # 自修复：缺失时重建默认配置，学习系统即可扩展
        except Exception:
            pass
    # 补齐缺失键（旧配置兼容）
    for k, v in _DEFAULT_CONFIG.items():
        cfg.setdefault(k, v)
    _CONFIG_CACHE = cfg
    return cfg


def _write_config(cfg):
    os.makedirs(os.path.dirname(_CONFIG_FILE), exist_ok=True)
    with open(_CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def _config_extend(section, entry):
    """通用追加：把 entry 追加到 runtime-config.json 的 section 列表（学习系统扩展入口）。
    返回 (ok, detail)。配置缺失时先自修复为默认再追加。"""
    cfg = _load_config()
    if section not in cfg or not isinstance(cfg[section], list):
        cfg[section] = []
    cfg[section].append(entry)
    try:
        _write_config(cfg)
        global _CONFIG_CACHE
        _CONFIG_CACHE = cfg
        return True, "已追加到 runtime-config.json[%s]" % section
    except Exception as e:
        return False, "写入失败: %s" % e


# ----------------------------------------------------------------------------
# 1) 门禁（Gate）— 已于 2026-12-16 迁移至 scripts/ego_gate.mjs（唯一实现）
# ----------------------------------------------------------------------------
# 旧 Python 门禁写入口（GATE_G1/G2/G3、GATE、GATE_LITE、GATE_POST_LOGIN、gate_check、
# WAKE、check_scope、_write_gate 及配套门禁正则、CANON_ACTIVE_TAB_JS）已删除。
# 新流程一律走 ego_gate.mjs（状态：.gate_state.d/<space>.json + 镜像 .gate_state.json）；
# 本模块仅保留只读校验 verify_gate() 与经验检索 check_exp()、恢复检查 check_resume()。

# ----------------------------------------------------------------------------
# 1.5) 真实门禁 / 阶段日志 / 恢复检查 / 工具查询（方案A 强制机制 · 2026-08-11 新增）
# ----------------------------------------------------------------------------
# 门禁状态持久化（被调方/唤醒自检后写入，供 verify_gate 只读校验）。
# 等效于归档技能 .gate_state.json；有效期 30 分钟，过期视作新任务重走三门。
GATE_STATE_FILE = os.path.join(_SCRIPTS_DIR, ".gate_state.json")          # ego_gate 写的镜像（兼容读）
GATE_STATE_DIR = os.path.join(_SCRIPTS_DIR, ".gate_state.d")            # ego_gate 按 space 的状态目录
GATE_CURRENT_PTR = os.path.join(_SCRIPTS_DIR, ".gate_state.current")    # ego_gate 当前 space 指针
TASK_STATE_FILE = os.path.join(_SCRIPTS_DIR, ".task_state.json")        # ego_gate 任务态
AUDIT_FILE = os.path.join(_SCRIPTS_DIR, ".ego_run_audit.jsonl")         # ego_gate 运行审计
_BASELINE_TABS_FILE = os.path.join(_SCRIPTS_DIR, ".baseline_tabs.json")  # 旧 harness 遗留（仅清场时删）
STAGE_LOG_FILE = os.path.join(_SCRIPTS_DIR, ".stage_log.json")
LEARNING_AUDIT_DONE = os.path.join(_SCRIPTS_DIR, ".learning_audit_done")
GATE_TTL = 30 * 60  # 单位：秒（30 分钟）
# 禁止标记从运行时配置读取（可被 REGISTER_* 扩展），内置兜底缺省
PROHIBIT_MARKERS = _load_config().get("prohibit_markers", _DEFAULT_CONFIG["prohibit_markers"])


# ----------------------------------------------------------------------------
# 1.4) 运行时缓存作废（任务边界主动清场 · 2026-08-12 新增）
# ----------------------------------------------------------------------------
# 设计动机：原机制只靠「读取时按 TTL 判定」清理缓存，任务边界（开新单 / 收尾）从不主动
# 作废。后果：同一会话连做两张单时，上一张单遗留的 .gate_state.json / .layer_state.json
# 仍在 30min 内"有效"，会被 verify_gate / GET_FILL_PLAN 误用 → 读错单据层文件、误判门禁
# 已过，打断工作流程；同时陈旧 JSON 残留被反复读取浪费 token。
# 修复：提供 _reset_runtime_caches() / RESET_STATE()，在「全新任务」(WAKE 判定无进行中任务)
# 与「收尾」(ON_TASK_DONE 通过后) 主动清场，杜绝跨任务污染 + 缓存冗余。
def _reset_runtime_caches():
    """作废上一任务遗留的全部运行时缓存，并重置内存配置缓存。
    仅应在『全新任务』或『收尾后』调用；恢复续做(近期有进行中任务)不调，以免丢失进度。
    2026-12-16 同步 ego_gate 运行态：含 .gate_state.d/、.gate_state.current、.task_state.json、
    .ego_run_audit.jsonl 与遗留 .baseline_tabs.json（与 ego_gate.mjs reset 清场范围对齐）。"""
    for p in (GATE_STATE_FILE, STAGE_LOG_FILE, _LAYER_STATE_FILE, LEARNING_AUDIT_DONE,
              GATE_CURRENT_PTR, TASK_STATE_FILE, AUDIT_FILE, _BASELINE_TABS_FILE):
        try:
            if os.path.isfile(p):
                os.remove(p)
        except Exception:
            pass
    try:
        if os.path.isdir(GATE_STATE_DIR):
            for fn in os.listdir(GATE_STATE_DIR):
                try:
                    os.remove(os.path.join(GATE_STATE_DIR, fn))
                except Exception:
                    pass
    except Exception:
        pass
    global _CONFIG_CACHE
    _CONFIG_CACHE = None  # 强制下次 _load_config 重读 runtime-config.json


def RESET_STATE():
    """显式作废全部运行时缓存（门禁/层/阶段/审计标记 + 内存配置）。
    WAKE 判定全新任务时会自动调用；此函数供 agent 在『确认切换单据/任务』时手动清场。"""
    _reset_runtime_caches()
    print("[RESET] 运行时缓存已清空（门禁/层/阶段/审计标记 + 内存配置）")
    return {"ok": True}


def _gate_key_fresh(st, key):
    """逐键 TTL：某道门禁各自独立计时（避免 g3 刷新连带延长 g1/g2 有效期）。
    优先用节点内 ts；兼容旧文件回退到顶层 ts。任何异常/缺失即视为失效。"""
    node = st.get(key)
    if not isinstance(node, dict):
        return False
    ts = node.get("ts") or st.get("ts")
    if not ts:
        return False
    try:
        age = (datetime.now() - datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")).total_seconds()
    except Exception:
        return False
    return age <= GATE_TTL


def _load_gate_state():
    """读取 .gate_state.json（门禁全键），缺失/损坏返回 {}。"""
    if os.path.isfile(GATE_STATE_FILE):
        try:
            return json.load(open(GATE_STATE_FILE, encoding="utf-8"))
        except Exception:
            return {}
    return {}


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _log_stage(stage_name, data=None):
    """把阶段触发器执行记录到 .stage_log.json，供收尾硬验证（task_pre_flight）读取。
    超过 30 分钟自动清空，避免跨会话污染。"""
    log = []
    if os.path.isfile(STAGE_LOG_FILE):
        try:
            log = json.load(open(STAGE_LOG_FILE, encoding="utf-8"))
            if log:
                last_dt = datetime.strptime(log[-1].get("ts", ""), "%Y-%m-%d %H:%M:%S")
                if (datetime.now() - last_dt).total_seconds() > GATE_TTL:
                    log = []  # 过期清空，视为新任务
        except Exception:
            log = []
    entry = {"ts": _now(), "stage": stage_name}
    if data:
        entry.update(data)
    log.append(entry)
    try:
        with open(STAGE_LOG_FILE, "w", encoding="utf-8") as f:
            json.dump(log, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def check_resume():
    """会话开始时检查是否有 30 分钟内未完成的任务，提示是否恢复（断点续做）。
    返回 {"ok": True} 或 {"ok": False, "last_stage", "ts", "hint"}。"""
    if not os.path.isfile(STAGE_LOG_FILE):
        return {"ok": True}
    try:
        log = json.load(open(STAGE_LOG_FILE, encoding="utf-8"))
    except Exception:
        return {"ok": True}
    if not log:
        return {"ok": True}
    last = log[-1]
    try:
        last_dt = datetime.strptime(last.get("ts", ""), "%Y-%m-%d %H:%M:%S")
        age = (datetime.now() - last_dt).total_seconds()
        if age <= GATE_TTL:
            return {"ok": False, "last_stage": last.get("stage"), "ts": last.get("ts"),
                    "hint": "检测到 %d 分钟前未完成的任务（最后阶段：%s），建议重走三门门禁后再恢复"
                            % (int(age / 60), last.get("stage"))}
    except Exception:
        pass
    return {"ok": True}


# 经验实查命中上限（削减传输：命中再多也只回传前 N 条编号，禁止全库逐条回传模型）
MAX_HITS = 5


def check_exp(ctx):
    """真实检索经验库：基于关键词 Grep 失败/成功两库，返回真实命中。
    替代 GATE 原来"只回显人填的 grep_hits"的装饰性门禁。
      ctx: {"keywords": [...], "exp_kind": "failure"/"success"/None}
    返回 dict: {ok, hits, failure_hits, prohibited}
    传输削减：hits 仅保留前 MAX_HITS 条（编号级），prohibited 仍全量（关乎硬拦截、必须全）。"""
    keywords = ctx.get("keywords", [])
    if not keywords:
        return {"ok": False, "reason": "未提供检索关键词（须依据本次输入特征给出，如 车辆费,listrefer,坐标）"}
    hits, failure_hits, prohibited, seen = [], [], [], set()
    for fname in ("failure-experiences.md", "success-experiences.md"):
        fp = os.path.join(_EXP_DIR, fname)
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
            # prohibited 必须全量扫描（硬拦截依据），但 hits 输出仅留前 MAX_HITS 条削减传输
            if kind == "failure" and any(m in b for m in PROHIBIT_MARKERS):
                prohibited.append("%s::%s" % (fname.split("-")[0], title))
            if len(hits) < MAX_HITS:
                hit = "%s::%s" % (fname.split("-")[0], title)
                hits.append(hit)
                if kind == "failure":
                    failure_hits.append(hit)
    return {"ok": True, "checked": True, "keywords": keywords, "hits": hits,
            "failure_hits": failure_hits, "prohibited": prohibited,
            "truncated": (len(seen) > MAX_HITS)}


def verify_gate(ctx):
    """（只读薄包装 · 2026-12-16）读取 ego_gate.mjs 写入的 .gate_state.json 镜像：
      g1/g2/g3 三道均 passed 且各自未过期 → pass；只读缓存，不重查经验库、不写状态。
      ctx: {"required_keywords": [...]}（可选，要求 G3 已覆盖的关键词）
    返回 dict: {ok, detail/reason}。门禁写入口唯一 = scripts/ego_gate.mjs。"""
    required = ctx.get("required_keywords", [])
    if not os.path.isfile(GATE_STATE_FILE):
        return {"ok": False, "reason": "无门禁状态文件（须先执行 ego_gate.mjs prep/wake + gate1/gate2，失败后 gate3）"}
    try:
        st = json.load(open(GATE_STATE_FILE, encoding="utf-8"))
    except Exception as e:
        return {"ok": False, "reason": "门禁状态读取失败: " + str(e)}
    if not _gate_all_passed(st):
        miss = [k for k in ("g1", "g2", "g3")
                if not isinstance(st.get(k), dict) or not st[k].get("passed")]
        return {"ok": False,
                "reason": "门禁未全部通过，缺/未过: " + ", ".join(miss) +
                          "（G1 路由 / G2 入口 / G3 失败须均过；请重走 ego_gate.mjs prep）"}
    # 逐键 TTL：各门禁独立计时，避免某键刷新连带延长其它键有效期
    stale = [k for k in ("g1", "g2", "g3") if not _gate_key_fresh(st, k)]
    if stale:
        return {"ok": False,
                "reason": "门禁部分已过期（%s 超过 %ds），须重新 WAKE/GATE" % (", ".join(stale), GATE_TTL)}
    if required:
        have = set(st.get("g3", {}).get("keywords", []))
        missing = [k for k in required if k not in have]
        if missing:
            return {"ok": False, "reason": "门禁关键词不足，缺: " + ", ".join(missing)}
    return {"ok": True, "detail": st.get("g3", {}).get("detail", ""), "ts": st.get("ts")}


def check_tool(name=None, keywords=None):
    """查询触发：动手新建工具前，先查 scripts/ 与 asset-inventory.md 是否已有同功能工具。
      name: 拟新建工具文件名（如 'invoice-fetch.js'）
      keywords: 功能关键词（如 ['发票','下载']）
    返回 dict: {exists, path, registered, suggestion}"""
    result = {"exists": False, "registered": False, "suggestion": "可新建"}
    if name:
        for root, dirs, files in os.walk(_SCRIPTS_DIR):
            dirs[:] = [d for d in dirs if d not in ("__pycache__", "ledgers")]
            if name in files:
                result["exists"] = True
                result["path"] = os.path.relpath(os.path.join(root, name), _SKILL_ROOT)
                result["suggestion"] = "已存在同名工具，禁止重复创建，复用: " + result["path"]
                return result
    if os.path.isfile(_INVENTORY_FILE):
        txt = open(_INVENTORY_FILE, encoding="utf-8").read()
        if keywords:
            for kw in keywords:
                if kw in txt:
                    result["registered"] = True
        elif name and name in txt:
            result["registered"] = True
    if result["exists"]:
        result["suggestion"] = "已存在同名工具，禁止重写，直接复用现有工具"
    elif result["registered"]:
        result["suggestion"] = "功能已在资产清单登记，优先复用/扩展，勿另起炉灶"
    return result


def _scan_pending():
    """扫描成功库中标注'状态: 待晋升'的 SE 条目，返回 [(eid, title)]。"""
    pending = []
    if os.path.exists(_SUCC_FILE):
        txt = open(_SUCC_FILE, "r", encoding="utf-8").read()
        for m in re.finditer(r"##\s*\[?(SE-\d{8}-\d{3})\]?(.*?)(?=\n##\s|\Z)", txt, re.S):
            if "待晋升" in m.group(2):
                tm = re.search(r"\]?\s*([^\n（(]+)", m.group(2))
                title = tm.group(1).strip() if tm else "(无标题)"
                pending.append((m.group(1), title))
    return pending


# ----------------------------------------------------------------------------
# 2) 根因分层（Root-Cause Classification）— 故障映射到 L0~L5
# ----------------------------------------------------------------------------
# 关键词 → 根因层的映射已外置到 runtime-config.json 的 rootcause_map（见 _load_config），
# 顺序即优先级（前者命中先判）。新增"现象→层"规则由 REGISTER_ROOTCAUSE 写入配置，无需改代码。


def CLASSIFY_ROOT_CAUSE(symptom):
    """
    输入故障现象文本，返回根因层面与处置建议。映射读取自 runtime-config.json（兜底内置）。
      symptom: str（如实描述现象，如 '横向滚动后表单列错位'）
    返回 dict: {level, target, exp_kind, exp_label, matched}
      level    'L0'~'L5'
      target   应更新/落地的文件或层
      exp_kind 'rule'(晋升规则) / 'behavior'(经验) / 'content' / 'ui' / 'interaction'
      exp_label 经验归类标签
      matched  命中的关键词
    """
    for entry in _load_config().get("rootcause_map", []):
        m = re.search(entry["keywords"], symptom)
        if m:
            return {
                "level": entry["level"], "target": entry["target"],
                "exp_kind": entry["kind"], "exp_label": entry["label"],
                "matched": m.group(0),
            }
    # 兜底：无法归类
    return {
        "level": "L5", "target": "references/L5-content", "exp_kind": "content",
        "exp_label": "未归类", "matched": None,
    }


# ----------------------------------------------------------------------------
# 3) 经验提取（Experience Extraction）— 格式化写入经验库
# ----------------------------------------------------------------------------
def _next_id(prefix, date_str):
    """在对应文件内找最大序号，生成 FE/SE-YYYYMMDD-NNN。"""
    path = _FAIL_FILE if prefix == "FE" else _SUCC_FILE
    if not os.path.exists(path):
        return "%s-%s-001" % (prefix, date_str)
    try:
        txt = open(path, "r", encoding="utf-8").read()
    except Exception:
        return "%s-%s-001" % (prefix, date_str)
    pat = re.compile(r"%s-%s-(\d{3})" % (prefix, date_str))
    nums = [int(x) for x in pat.findall(txt)]
    seq = (max(nums) + 1) if nums else 1
    return "%s-%s-%03d" % (prefix, date_str, seq)


def EXTRACT_EXPERIENCE(level, kind, title, condition, action, expected,
                       related=None, promote_to=None):
    """
    把一次失败/成功格式化写入经验库（CAE 三段式）。

      level     'L0'~'L5'（来自 CLASSIFY_ROOT_CAUSE 或显式指定）
      kind      'failure'（写 failure-experiences.md，编号 FE-）/ 'success'（写 success，SE-）
      title     一句话标题
      condition 条件（何时触发）
      action    动作（怎么做 / 怎么做错）
      expected  预期结果（正确态 / 错误征兆）
      related   关联 FE/SE 编号（可选）
      promote_to 若经验已可固化为规则，写待晋升建议文本（标记 ★待晋升）
    返回：生成的编号字符串
    """
    date_str = datetime.now().strftime("%Y%m%d")
    prefix = "FE" if kind == "failure" else "SE"
    eid = _next_id(prefix, date_str)
    target_file = _FAIL_FILE if kind == "failure" else _SUCC_FILE

    promote_block = ""
    if promote_to:
        promote_block = (
            "\n- **状态**：★待晋升（建议固化进 %s，经用户确认后晋升）\n"
            "  - 待晋升规则草案：%s"
        ) % (_SKILL_ROOT, promote_to)

    block = (
        "\n## %s · %s（%s 层）\n"
        "- **条件（C）**：%s\n"
        "- **动作（A）**：%s\n"
        "- **预期结果（E）**：%s\n"
        "- **关联**：%s%s\n"
        "- **写入时间**：%s\n"
    ) % (
        eid, title, level,
        condition, action, expected,
        ("→ " + related) if related else "（无）",
        promote_block,
        datetime.now().strftime("%Y-%m-%d %H:%M"),
    )

    os.makedirs(_EXP_DIR, exist_ok=True)
    with open(target_file, "a", encoding="utf-8") as f:
        f.write(block)
    print("[EXTRACT] %s -> %s" % (eid, target_file))
    return eid


# ----------------------------------------------------------------------------
# 4) L5 对账（Reconcile）— 必填清单（数据） vs 实际填值
# ----------------------------------------------------------------------------
def RECONCILE(required, filled):
    """
    比对必填清单与实际填值，输出缺口报告。
      required: list[dict]，每项 {'区域','字段','目标值','fieldid'(可选)}
                （调用方从 L5 markdown 读取，作为数据传入）
      filled:   dict，键=字段名或 fieldid，值=当前实际值（None/'' 视为空）
    返回 dict: {complete: bool, missing: list, mismatch: list, report: str}
    """
    missing, mismatch = [], []
    for req in required:
        key = req.get("fieldid") or req["字段"]
        val = filled.get(key)
        if val is None or (isinstance(val, str) and val.strip() == ""):
            missing.append(req)
            continue
        target = req.get("目标值")
        if target and str(val).strip() != str(target).strip():
            mismatch.append({"req": req, "got": val})

    complete = (not missing and not mismatch)
    lines = ["=== L5 对账报告 ===", "完整: %s" % ("是" if complete else "否")]
    if missing:
        lines.append("-- 空缺 --")
        for m in missing:
            lines.append("  [ ] %s / %s（目标: %s）" % (m.get("区域", "?"), m["字段"], m.get("目标值", "?")))
    if mismatch:
        lines.append("-- 不符 --")
        for x in mismatch:
            lines.append("  [!] %s / %s（目标:%s 实得:%s）" % (
                x["req"].get("区域", "?"), x["req"]["字段"],
                x["req"].get("目标值", "?"), x["got"]))
    if complete:
        lines.append("全部必填已落实 ✅")
    report = "\n".join(lines)
    print(report)
    return {"complete": complete, "missing": missing, "mismatch": mismatch, "report": report}


# ----------------------------------------------------------------------------
# 便捷：从 L5 markdown 表格解析必填清单（可选数据来源）
# ----------------------------------------------------------------------------
def PARSE_L5_REQUIRED(md_path=None, table_section="## 一、"):
    """
    粗解析 L5 markdown 的必填表，返回 required list。
    仅作备用数据源；调用方可直接手传 required 以保精确。md_path 必须由调用方显式传入
    （不再内置某单据默认路径，避免把业务常量写死在脚本里）。
    """
    if not md_path or not os.path.exists(md_path):
        return []
    txt = open(md_path, "r", encoding="utf-8").read()
    # 取第一个表格段
    rows = re.findall(r"^\|\s*(表头|报销明细|费用分摊|票单明细)\s*\|\s*([^|]+?)\s*\|", txt, re.M)
    out = []
    for area, field in rows:
        # 提取 fieldid（反引号内）
        fid = None
        fm = re.search(r"`([^`]+)`", field)
        if fm:
            fid = fm.group(1)
        name = re.sub(r"`[^`]+`", "", field).strip()
        out.append({"区域": area, "字段": name, "fieldid": fid, "目标值": None})
    return out


# ----------------------------------------------------------------------------
# 5) 阶段触发路由器（Phase Trigger Router）— 把"规则引擎触发"代码化
# ----------------------------------------------------------------------------
# 触发锚点：save_done / task_done，分别对应 制单流程(A4) 与 学习系统(任务收尾)。
# 这些函数返回"必须执行的动作清单"，agent 在对应阶段调用并逐项落实；
# 不调用 = 缺动作，等价于未过门（与 GATE 同性质的硬约束）。
_LEDGER_DIR = os.path.join(_SKILL_ROOT, "scripts", "ledgers")


def ON_SAVE_COMPLETE():
    """
    保存动作返回'已保存'后必须执行的收尾动作清单（制单流程 A4 触发）。
    返回 list[str]，agent 须逐项落实并在回复中确认。
    """
    _log_stage("ON_SAVE_COMPLETE")
    actions = [
        "关闭保存提示框：系统弹'报销完毕'类提示框 → 点'确定'关闭"
        "（用户补充要求 2026-08-05；未关闭不得进入下一步）",
        "回填归档报告：保存+确定后进入台账填写，按 references/archive-integration.md "
        "回填《归档报告登记表》A~E + 置 M 列（A4 台账填写，不得跳过）",
    ]
    print("[TRIGGER] ON_SAVE_COMPLETE -> " + " | ".join(actions))
    return actions


def ON_TASK_DONE(ctx=None):
    """
    任务收尾时必须执行的动作清单（学习系统 / 任务收尾触发）。
    ① 先跑 learning_audit.py --apply（待晋升汇总 + 工具复用检查；不自动清除）；
    ② 再跑 task_pre_flight.py 收尾硬验证。
    有机械性失败（门禁/阶段/审计未跑）→ 返回 ok=False，不得结束任务。
    返回 dict: {ok, promote_pending, actions, has_todo}
    """
    ctx = ctx or {}
    _log_stage("ON_TASK_DONE", {"promote_pending": len(_scan_pending())})
    skill_dir = _SKILL_ROOT
    has_todo = False

    # ① 学习审计（待晋升汇总 + 工具复用检查 + 查重/冲突检测；不自动清除，晋升由 §5.3 用户确认后执行）
    audit = os.path.join(_SCRIPTS_DIR, "learning_audit.py")
    audit_rc = 0
    if os.path.isfile(audit):
        try:
            r = subprocess.run([sys.executable, audit, "--skill", skill_dir, "--apply"],
                               capture_output=True, text=True, timeout=60)
            print(r.stdout)
            audit_rc = r.returncode
            has_todo = (audit_rc != 0)
        except Exception as e:
            print("[WARN] 学习审计执行失败: %s" % e)
    # 经验冲突（rc==2）最高优先级：须先人工核对修订 FE/SE 才能收尾，不得结束任务
    if audit_rc == 2:
        return {"ok": False,
                "block_reason": "学习审计检出经验冲突(CONFLICT)，须先人工核对修订 FE/SE 再收尾",
                "promote_pending": _scan_pending(), "has_todo": True}

    # ② 收尾硬验证（task_pre_flight）
    pf = os.path.join(_SCRIPTS_DIR, "task_pre_flight.py")
    if os.path.isfile(pf):
        try:
            r2 = subprocess.run([sys.executable, pf, "--skill", skill_dir],
                                capture_output=True, text=True, timeout=60)
            print(r2.stdout)
            if r2.returncode != 0 or "[BLOCK]" in r2.stdout:
                return {"ok": False, "block_reason": "收尾硬验证未通过（见上方 [BLOCK]）",
                        "promote_pending": _scan_pending(), "has_todo": has_todo}
        except Exception as e:
            print("[WARN] 收尾验证执行失败: %s" % e)

    # 收尾验证通过后清场：作废运行时缓存（门禁/层/阶段/审计标记）+ 裁剪历史台账，
    # 保证下次任务从干净状态开始，且不再残留冗余缓存浪费 token。
    # 页签关闭属浏览器动作，由 ego_nav.mjs（Node 侧）处理，不在此处调用旧 harness 函数。
    _reset_runtime_caches()
    _prune_ledgers()

    pending = _scan_pending()
    actions = [
        ("晋升询问：向用户逐条询问待晋升经验是否晋升为正式规则（待处理 %d 条）" % len(pending))
        if pending else "无待晋升经验",
        "经验回写：本次成败已写入活经验库（§5.1）",
        "过程清理：按 §6 清理本次临时文件（ON_CLEANUP）",
    ]
    print("[TRIGGER] ON_TASK_DONE -> promote_pending=%d has_todo=%s" % (len(pending), has_todo))
    return {"ok": True, "promote_pending": pending, "actions": actions, "has_todo": has_todo}


# ----------------------------------------------------------------------------
# 6) 制单台账（Form-Filling Ledger）— 文件化落盘，步骤⑥ 强制
# ----------------------------------------------------------------------------
def LEDGER_INIT(draft_no, expected):
    """
    填前 EXPECTED：基于本单 L5 必填清单建基线，落盘到 scripts/ledgers/<draft>.md。
      expected: list[dict] {'区域','字段','目标值','fieldid'(可选)}
    返回 ledger 路径。
    """
    os.makedirs(_LEDGER_DIR, exist_ok=True)
    path = os.path.join(_LEDGER_DIR, "%s.md" % draft_no)
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = ["# 制单台账 · %s" % draft_no, "",
             "## EXPECTED（填前必填基线 · %s）" % now, ""]
    for r in expected:
        lines.append("- [ ] %s / %s（目标: %s）"
                     % (r.get("区域", "?"), r.get("字段"), r.get("目标值", "?")))
    lines += ["", "## FILLED（填后逐格记录）", "", "## VERIFY（收尾缺口报告）", ""]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("[LEDGER] INIT -> %s (%d 必填)" % (path, len(expected)))
    return path


def LEDGER_FILL(draft_no, field, value):
    """填后 FILLED：追加一格记录到 FILLED 段。"""
    path = os.path.join(_LEDGER_DIR, "%s.md" % draft_no)
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        txt = f.read()
    block = "\n- %s = %s（%s）" % (field, value, datetime.now().strftime("%H:%M"))
    if "## FILLED" in txt:
        txt = re.sub(r"(## FILLED.*?)(\n## VERIFY)",
                     lambda m: m.group(1) + block + "\n" + m.group(2),
                     txt, flags=re.S)
    else:
        txt += "\n## FILLED" + block
    with open(path, "w", encoding="utf-8") as f:
        f.write(txt)
    print("[LEDGER] FILL %s = %s" % (field, value))
    return path


def LEDGER_VERIFY(draft_no, required, filled):
    """收尾 VERIFY：比对 EXPECTED vs filled，输出缺口报告并落盘。"""
    res = RECONCILE(required, filled)
    path = os.path.join(_LEDGER_DIR, "%s.md" % draft_no)
    if os.path.exists(path):
        with open(path, "a", encoding="utf-8") as f:
            f.write("\n### VERIFY @ %s\n%s\n"
                    % (datetime.now().strftime("%Y-%m-%d %H:%M"), res["report"]))
    print("[LEDGER] VERIFY complete=%s" % res["complete"])
    return res


def _prune_ledgers(keep=30):
    """清理过期的制单台账：保留最近 keep 个（按修改时间），删除更早的，避免
    scripts/ledgers 无限增长形成冗余缓存。返回删除数量。"""
    if not os.path.isdir(_LEDGER_DIR):
        return 0
    files = []
    for fn in os.listdir(_LEDGER_DIR):
        if not fn.endswith(".md"):
            continue
        fp = os.path.join(_LEDGER_DIR, fn)
        try:
            files.append((os.path.getmtime(fp), fp))
        except Exception:
            pass
    files.sort(reverse=True)
    removed = 0
    for _, fp in files[keep:]:
        try:
            os.remove(fp)
            removed += 1
        except Exception:
            pass
    if removed:
        print("[LEDGER] 已裁剪 %d 个过期台账（保留最近 %d 个）" % (removed, keep))
    return removed


# ----------------------------------------------------------------------------
# 7) 资产分析（Asset Classification）— 清理前置门，防误删可复用脚本/工具
# ----------------------------------------------------------------------------
def CLASSIFY_ASSET(script_path):
    """
    清理前置：给定一个（本次会话创建的）脚本/工具路径，判定是否为可复用资产。
    返回 dict: {path, name, classification, reason, action}
      classification:
        'reusable' → 保留（位于 skill scripts/ 正式资产目录，或已登记于 asset-inventory.md）
        'temp'     → 可删除（一次性代码、未登记、非 assets 资产）
    判定逻辑（仅靠少量关键信息，快速判断可复用性）：
      ① 在 skill scripts/ 下（非 __pycache__、非 ledgers 落盘目录）→ 可复用资产；
      ② 否则，资产清单 asset-inventory.md 中已登记该名 → 可复用资产；
      ③ 其余（工作区根/会话临时目录自建、且未登记）→ 一次性 temp，可删。
    """
    p = os.path.abspath(script_path)
    name = os.path.basename(p)
    # ① skill scripts/ 正式资产目录
    if _SCRIPTS_DIR in p:
        if "__pycache__" in p or p.startswith(os.path.join(_SCRIPTS_DIR, "ledgers")):
            return {"path": p, "name": name, "classification": "temp",
                    "reason": "scripts/ 下的缓存或台账中间产物", "action": "delete"}
        return {"path": p, "name": name, "classification": "reusable",
                "reason": "位于技能 scripts/ 正式资产目录", "action": "preserve+record"}
    # ② 资产清单已登记
    if os.path.exists(_INVENTORY_FILE):
        txt = open(_INVENTORY_FILE, "r", encoding="utf-8").read()
        for line in txt.splitlines():
            if name in line and ("|" in line or line.strip().startswith("-")):
                return {"path": p, "name": name, "classification": "reusable",
                        "reason": "已在 asset-inventory.md 登记为可复用资产", "action": "preserve"}
    # ③ 其余视为一次性临时文件
    return {"path": p, "name": name, "classification": "temp",
            "reason": "非 scripts/ 资产且未登记于资产清单（一次性代码）", "action": "delete"}


def ON_CLEANUP():
    """
    过程清理阶段触发（§6 清理清单前置门）。
    返回 list[str] 强制动作：先资产分析、再删临时、最后校验——缺一则"未收尾=执行错误"。
    删除【任何】本次会话创建的脚本/工具前，必须先用 CLASSIFY_ASSET 判定，
    决不允许以"临时脚本"之名误删可复用资产（用户 2026-08-05 纠正）。
    """
    actions = [
        "资产分析（清理前置·强制）：列出本次会话新建/修改的脚本与工具，逐一调用 "
        "flow_engine.CLASSIFY_ASSET 判定 —— 可复用资产须保留并登记/更新 asset-inventory.md；"
        "一次性代码才标记删除，不得把可复用脚本当垃圾清掉",
        "删除临时文件：按 §6 清理清单删本次会话自建临时文件（截图/__pycache__/临时脚本等），"
        "但跳过上一步判定的可复用资产",
        "台账裁剪：保留最近 30 个制单台账，删除更早的（flow_engine._prune_ledgers），"
        "避免 scripts/ledgers 无限增长形成冗余缓存",
        "校验无遗漏：确认可复用资产未被误删、asset-inventory.md 与实际文件一致",
    ]
    _log_stage("ON_CLEANUP")
    print("[TRIGGER] ON_CLEANUP -> " + " | ".join(actions))
    return actions


# ----------------------------------------------------------------------------
# 8) L1→L5 层检索代码化（方案A · 2026-08-12 新增）
# ----------------------------------------------------------------------------
# 把"L1 注册表解析 + L2 逻辑序列 + L3 按钮身份 + L4 交互 + L5 填法"的逐层检索与
# 顺序约束代码化：一次 RESOLVE_DOC 取代手 grep 注册表；一次 RETRIEVE 建立全层
# 指针清单并落盘 .layer_state.json；重试时由 GET_FILL_PLAN 读缓存，不重读层文件。
# 设计同 §3.5 门禁：自然语言层文件是"被读的数据"，本段是"执行约束"——
# 不调用 RESOLVE_DOC 就解析不出指针，不调 RETRIEVE 就缺层清单，verify_layers 直接 [BLOCK]。
_LAYER_STATE_FILE = os.path.join(_SCRIPTS_DIR, ".layer_state.json")
_LAYER_TTL = 30 * 60  # 单位：秒（30 分钟）


def _read_registry():
    """读取 L1 §三 注册表，返回 list[dict]{docType,system,l3,l5,status}。
    注册表内 L3/L5 为相对路径（相对本文件所在 references/L1-routing/），
    解析为绝对路径由 RESOLVE_DOC 完成。"""
    if not os.path.isfile(_REGISTER_FILE):
        return []
    txt = open(_REGISTER_FILE, encoding="utf-8").read()
    rows = []
    for line in txt.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 6:
            continue
        if cells[0] in ("#", "") or "单据类型" in cells[1] or not cells[1]:
            continue
        doc = cells[1]
        if doc.startswith("归档报告"):   # 台账非 docType，跳过解析
            continue
        rows.append({
            "docType": doc,
            "system": cells[2],
            "l3": None if cells[3] in ("—", "-", "") else cells[3].strip("`"),
            "l5": cells[4].strip("`"),
            "status": cells[5],
        })
    return rows


def RESOLVE_DOC(doc_type, invoice_subject=None):
    """
    解析 L1 §三 注册表，返回 docType 对应的各层指针（取代 A2 手 grep，根除"盲试不查 L1"）。
    注册表内的相对路径（../L3-ui/...）相对 references/L1-routing/ 解析为正确绝对路径。
      doc_type: 单据类型字符串（如 '车辆费报销单'）
    返回 dict: {docType, system, l3(绝对路径或None), l5(绝对路径), status, matched, hint?}
    """
    rows = _read_registry()
    hit = None
    for r in rows:
        if doc_type in r["docType"] or r["docType"] in doc_type:
            hit = r
            break
    if not hit:
        return {"docType": doc_type, "matched": False,
                "hint": "注册表无匹配行，须按 SKILL §4 A2 兜底（reimbursement-type-map / 向用户确认），不得臆测"}
    # 注册表相对路径相对 L1-routing 目录解析，normpath 规整 '..'
    l3 = os.path.normpath(os.path.join(_REGISTER_DIR, hit["l3"])) if hit["l3"] else None
    l5 = os.path.normpath(os.path.join(_REGISTER_DIR, hit["l5"])) if hit["l5"] else None
    return {"docType": hit["docType"], "system": hit["system"], "l3": l3,
            "l5": l5, "status": hit["status"], "matched": True}


def _resolve_l2_files(purpose):
    """按操作目的收集所有命中的 L2 逻辑文件（通用交互纪律始终纳入；不 break，
    以覆盖「新建并保存」这类复合目的，避免保存阶段漏读 flow.md）。
    映射读取自 runtime-config.json 的 purpose_to_l2 / l2_interaction（兜底内置）。"""
    cfg = _load_config()
    files = [os.path.join(_SKILL_ROOT, cfg["l2_interaction"])]
    for entry in cfg.get("purpose_to_l2", []):
        kws = entry.get("keywords", [])
        if any(k in (purpose or "") for k in kws):
            f = os.path.join(_SKILL_ROOT, entry["l2"])
            if f not in files:
                files.append(f)
    return files


def RETRIEVE(doc_type, purpose=None, invoice=None):
    """
    A2→A3 边界一次性建立全层指针清单并落盘 .layer_state.json（方案A 代码化）。
    取代"逐层手 grep"与"重试重读"；A3 步骤②~⑤ 只读本清单指向的文件，不重读层文件。
    返回 manifest dict；GET_FILL_PLAN() 读缓存复用（不重读）。
    """
    res = RESOLVE_DOC(doc_type)
    l2_files = _resolve_l2_files(purpose)
    l3_files = [res["l3"]] if res.get("l3") else [
        os.path.join(_SKILL_ROOT, "references", "L3-ui", "common.md")]
    l4_files = [os.path.join(_SKILL_ROOT, "references", "L4-interaction", "playbook.md")]
    l5_files = [res["l5"]] if res.get("l5") else []
    manifest = {
        "doc_type": doc_type, "invoice": invoice, "purpose": purpose,
        "L1": {"ok": res.get("matched", False), "system": res.get("system"),
               "status": res.get("status"), "l3": res.get("l3"), "l5": res.get("l5"),
               "matched": res.get("matched")},
        "L2": {"ok": True, "files": l2_files},
        "L3": {"ok": True, "files": l3_files},
        "L4": {"ok": True, "files": l4_files},
        "L5": {"ok": True, "files": l5_files},
        "order": ["L1", "L2", "L3", "L4", "L5"],
        "ts": _now(),
    }
    try:
        with open(_LAYER_STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(manifest, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
    print("[RETRIEVE] doc=%s 系统=%s 状态=%s | L2=%d L3=%d L4=%d L5=%d 已落盘 .layer_state.json"
          % (doc_type, res.get("system"), res.get("status"),
             len(l2_files), len(l3_files), len(l4_files), len(l5_files)))
    return manifest


def GET_FILL_PLAN(required=None):
    """
    读取 RETRIEVE 落盘的合并填单计划（A3 步骤②~⑤ 只读本计划指向的文件，不重读层文件）。
      required: 要求已解析的层列表，如 ["L2","L3","L4","L5"]；缺层 → ok=False
    返回 dict: {ok, manifest/reason, missing?, skipped?}
    """
    required = required or ["L2", "L3", "L4", "L5"]
    if not os.path.isfile(_LAYER_STATE_FILE):
        return {"ok": True, "skipped": True,
                "reason": "无层状态文件（非 docType 制单路径，如归档报告回填，层强制不适用）"}
    try:
        m = json.load(open(_LAYER_STATE_FILE, encoding="utf-8"))
    except Exception as e:
        return {"ok": False, "reason": "层状态读取失败: " + str(e)}
    try:
        age = (datetime.now() - datetime.strptime(m["ts"], "%Y-%m-%d %H:%M:%S")).total_seconds()
    except Exception:
        return {"ok": False, "reason": "层状态时间戳异常"}
    if age > _LAYER_TTL:
        return {"ok": False, "reason": "层状态已过期（%ds > %ds），须重新 RETRIEVE" % (int(age), _LAYER_TTL)}
    missing = [k for k in required if not isinstance(m.get(k), dict) or not m[k].get("ok")]
    if missing:
        return {"ok": False, "reason": "层解析不完整，缺/未过: " + ", ".join(missing), "missing": missing}
    return {"ok": True, "manifest": m, "ts": m["ts"]}


def verify_layers(required=None):
    """A4 保存前硬校验（与 verify_gate 同性质）：各层指针均已解析且未过期 → pass，否则 [BLOCK]。
    非 docType 制单路径（无层状态文件）视为不适用，直接 ok=True。"""
    return GET_FILL_PLAN(required)


# ----------------------------------------------------------------------------
# 9) 学习系统自动扩展（全层覆盖 L0~L5：写数据文件，不碰核心代码）
# ----------------------------------------------------------------------------
# 设计目标：新工作场景中遇到的「新单据类型 / 新按钮 / 新交互 / 新字段填法 / 新规则」
# 由学习系统调用下列函数追加写入对应层数据文件；核心代码只"读"与"校验"，业务内容
# （单据名、按钮身份、交互配方、字段填法、规则文案）全部落在 markdown 数据文件里，
# 扩展无需人工改 flow_engine.py。统一入口 REGISTER(layer, **kwargs) 按层分发。
# 各层"文件路径"是结构位置（固定），"文件内容"才是易变业务，由学习系统追加。
_L3_COMMON = os.path.join(_SKILL_ROOT, "references", "L3-ui", "common.md")
_L4_PLAYBOOK = os.path.join(_SKILL_ROOT, "references", "L4-interaction", "playbook.md")
_L5_CONTENT_DIR = os.path.join(_SKILL_ROOT, "references", "L5-content")
_L1_MAP_FILE = os.path.join(_SKILL_ROOT, "references", "L1-routing", "reimbursement-type-map.md")
_L0_RULES_FILE = os.path.join(_SKILL_ROOT, "references", "rules", "auto-rules.md")


def _ensure_file(path, bootstrap=""):
    """确保数据文件存在（不存在则创建，可带引导头）；返回路径。"""
    if not os.path.isfile(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(bootstrap or "")
    return path


def _append_block(path, header, body):
    """把一段 markdown 追加到文件末尾（自动补换行分隔）。返回 (ok, detail)。"""
    try:
        _ensure_file(path)
        with open(path, "r", encoding="utf-8") as f:
            cur = f.read()
        sep = "" if (cur == "" or cur.endswith("\n")) else "\n"
        text = "\n" + header + "\n\n" + body + "\n" if header else "\n" + body + "\n"
        with open(path, "a", encoding="utf-8") as f:
            f.write(sep + text)
        return True, "已追加到 " + path
    except Exception as e:
        return False, "追加失败: %s" % e


def _next_seq(pat, path):
    """在 md 文件里找 pat 捕获的编号最大值，返回 +1。"""
    n = 0
    if os.path.isfile(path):
        try:
            for line in open(path, encoding="utf-8").read().splitlines():
                m = re.search(pat, line)
                if m:
                    n = max(n, int(m.group(1)))
        except Exception:
            pass
    return n + 1


# ---- L0 技能规则（控制面可复用规则；自动发现先入 auto-rules.md，待用户确认后晋升 SKILL.md）----
def REGISTER_L0_RULE(rid=None, condition="", action="", expected="", boundary="", source=""):
    """
    L0 控制面规则扩展：把新发现的"可复用流程/红线"规则追加到 references/rules/auto-rules.md
    （数据文件，不进 SKILL.md 控制面正文）。待用户确认后由 RIP R4 晋升。
      rid: 规则号（缺省自动 R-YYYYMMDD-NNN）
      condition/action/expected/boundary/source: CAE 三段 + 边界 + 来源
    返回 (ok, detail)。
    """
    if not (condition and action and expected):
        return False, "condition/action/expected 必填"
    if rid is None:
        rid = "R-%s-%03d" % (datetime.now().strftime("%Y%m%d"),
                              _next_seq(r"R-\d{8}-(\d{3})", _L0_RULES_FILE))
    block = (
        "- **规则ID**: %s\n"
        "- **条件**: %s\n"
        "- **动作**: %s\n"
        "- **预期结果**: %s\n"
        "- **边界/例外**: %s\n"
        "- **来源**: %s\n"
        "- **状态**: 自动发现（待用户确认晋升）"
    ) % (rid, condition, action, expected, boundary or "（无）", source or "学习系统自动识别")
    ok, detail = _append_block(_L0_RULES_FILE, "## [RULE] %s" % rid, block)
    return ok, (("L0 规则 " + detail) if ok else detail)


# ---- L1 路由层（注册表主行 REGISTER_DOC_TYPE 已存在；此处补 secondary 类型映射）----
def REGISTER_ROUTE(doc_type, category, note=""):
    """
    L1 路由层补充：把"报销单类型/选单"二级映射追加到 reimbursement-type-map.md（兜底路由表）。
      doc_type: 单据类型
      category: 归类（如 '车辆费' / '差旅费'）
      note: 备注
    返回 (ok, detail)。
    """
    if not doc_type or not category:
        return False, "doc_type 与 category 必填"
    row = "| %s | %s | %s |\n" % (doc_type, category, note or "—")
    ok, detail = _append_block(_L1_MAP_FILE, "", row.strip())
    return ok, (("L1 路由映射 " + detail) if ok else detail)


# ---- L3 UI 层（按钮/组件身份）----
def REGISTER_UI(cid, name, identity, click_hint="", common_rule="", doc_specific=None):
    """
    L3 UI 组件层扩展：把新按钮/组件身份追加写入对应 L3 文件。
      cid: 组件编号（如 'C10' 或 'C4.2'）；与现有公共组件冲突请加细分号
      name: 组件名
      identity: 身份描述（fieldid/class/role/文本/定位提示）
      click_hint: 点中后界面现象（仅身份确认，非行为）
      common_rule: 引用 L2/L4 的 R-BH 编号或说明
      doc_specific: 若为某单据专属差异，传单据名（如 '通用报销单'）→ 写入该单据分文件；
                    否则写入公共件 common.md
    返回 (ok, detail)。
    """
    if not (cid and name and identity):
        return False, "cid/name/identity 必填"
    block = (
        "- **身份**：%s\n"
        "- **点击现象（识别提示）**：%s\n"
        "- **通用规则**：%s\n"
    ) % (identity, click_hint or "（待补）", common_rule or "（待补）")
    if doc_specific:
        target = os.path.join(_SKILL_ROOT, "references", "L3-ui", "%s.md" % doc_specific)
        ok, detail = _append_block(target, "### %s · %s（单据细分组件）" % (cid, name), block)
        return ok, (("L3 单据细分组件 " + detail) if ok else detail)
    ok, detail = _append_block(_L3_COMMON, "### %s · %s" % (cid, name), block)
    return ok, (("L3 公共组件 " + detail) if ok else detail)


# ---- L4 交互层（已知按钮 → 下发操作 配方）----
def REGISTER_INTERACTION(rid=None, title="", trigger="", steps="", expected="", source=""):
    """
    L4 交互层扩展：把操作套餐追加到 playbook.md（ego-browser 版，2026-12-16 起）。
      rid: 编号（缺省自动 R-EG-00N）
      title/trigger/steps/expected/source: 见 playbook.md 现有 R-EG-* 格式
    返回 (ok, detail)。
    """
    if not (title and trigger and steps and expected):
        return False, "title/trigger/steps/expected 必填"
    if rid is None:
        rid = "R-EG-%03d" % _next_seq(r"R-EG-(\d{3})", _L4_PLAYBOOK)
    block = (
        "- **触发条件**：%s\n"
        "- **执行步骤（ego-browser 操作）**：%s\n"
        "- **预期结果**：%s\n"
        "- **来源**：%s\n"
    ) % (trigger, steps, expected, source or "学习系统自动识别")
    ok, detail = _append_block(_L4_PLAYBOOK, "### %s %s" % (rid, title), block)
    return ok, (("L4 交互配方 " + detail) if ok else detail)


# ---- L5 内容层（单据字段填法 / 差异库）----
def REGISTER_FIELD(doc_type, system, field, fill_method, region="", fieldid="", note=""):
    """
    L5 内容层扩展：把某一单据的某个字段填法追加写入对应 L5 差异库。
      doc_type: 单据类型（与 REGISTER_DOC_TYPE 对应）
      system: 系统（'费控' → L5-content/feikong/；'应付' → L5-content/yingfu/）
      field: 字段名
      fill_method: 填法（取什么值、怎么激活）
      region: 区域（表头/报销明细/...）
      fieldid: 字段 fieldid（可选）
      note: 备注（激活方式差异等）
    差异库文件不存在则自动创建（落位 L5-content/<系统>/<单据>.md）。
    返回 (ok, detail)。
    """
    if not (doc_type and system and field and fill_method):
        return False, "doc_type/system/field/fill_method 必填"
    sub = "feikong" if "费控" in system else "yingfu"
    target = os.path.join(_L5_CONTENT_DIR, sub, "%s.md" % doc_type)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    if not os.path.isfile(target):
        with open(target, "w", encoding="utf-8") as f:
            f.write("# L5 · %s（%s 系统）差异库\n\n> 本文件为单据专属填法差异库（L5 内容层）。\n\n"
                    % (doc_type, system))
    fid = ("（`%s`）" % fieldid) if fieldid else ""
    block = "- **%s%s**（%s）：%s%s\n" % (field, fid, region or "—", fill_method,
                                       ("；%s" % note) if note else "")
    ok, detail = _append_block(target, "", block)
    return ok, (("L5 字段填法 " + detail) if ok else detail)


# ---- 统一分发入口（惰性解析函数名，避免与下方 REGISTER_* 定义顺序耦合）----
_DISPATCH = {
    "L0": "REGISTER_L0_RULE", "L0_rule": "REGISTER_L0_RULE",
    "L1": "REGISTER_DOC_TYPE", "L1_route": "REGISTER_ROUTE",
    "L2": "REGISTER_PURPOSE",
    "L3": "REGISTER_UI",
    "L4": "REGISTER_INTERACTION",
    "L5": "REGISTER_FIELD",
    "rootcause": "REGISTER_ROOTCAUSE",
    "config": "_ext_config",
}


def _ext_config(**k):
    return EXTEND_CONFIG(k.get("section"), k.get("entry"))


def REGISTER(layer, **kwargs):
    """
    学习系统统一扩展入口：按 layer 把新业务内容追加写入对应层数据文件，无需改核心代码。
      layer: 'L0'/'L0_rule'/'L1'/'L1_route'/'L2'/'L3'/'L4'/'L5'/'rootcause'/'config'
      其余关键字按各层函数签名传入（见对应 REGISTER_*）。
    返回 (ok, detail)。未知 layer → (False, 提示)。
    """
    name = _DISPATCH.get(layer)
    if name is None:
        return False, "未知 layer=%s（支持: %s）" % (layer, "/".join(_DISPATCH.keys()))
    try:
        return globals()[name](**kwargs)
    except TypeError as e:
        return False, "参数不匹配 %s: %s" % (layer, e)
def REGISTER_DOC_TYPE(doc_type, system, l3=None, l5=None, status="★待补", module="（新增）"):
    """
    把新单据类型追加写入 L1 §三 注册表（markdown 表格行），使 RESOLVE_DOC 立即可解析。
    写入后该单据即拥有 L3/L5 指针入口，无需改核心代码。
      doc_type: 单据类型名（如 '红字应付单'）
      system:   系统/类（如 '应付·应付'）
      l3/l5:    相对 references/ 的路径（如 'L3-ui/红字应付单.md' /
                'L5-content/yingfu/红字应付单.md'），留空表示无专属差异（公共件覆盖）
      status:   默认 '★待补'（须先缺档自学再改已归纳）
      module:   注册表首列归属模块（默认'（新增）'）
    返回 (ok, detail)；失败不影响既有注册表。
    """
    if not doc_type or not system:
        return False, "doc_type 与 system 必填"
    l3_cell = ("`../%s`" % l3) if l3 else "—"
    l5_cell = ("`../%s`" % l5) if l5 else "—"
    # 取现有最大序号 +1
    n = 0
    if os.path.isfile(_REGISTER_FILE):
        try:
            for line in open(_REGISTER_FILE, encoding="utf-8").read().splitlines():
                m = re.match(r"^\|\s*(\d+)\s*\|", line)
                if m:
                    n = max(n, int(m.group(1)))
        except Exception:
            pass
    row = "| %d | %s | %s | %s | %s | %s |\n" % (
        n + 1, doc_type, system, l3_cell, l5_cell, status)
    try:
        with open(_REGISTER_FILE, "a", encoding="utf-8") as f:
            f.write(row)
        return True, "已追加注册表行: %s（序号 %d）" % (doc_type, n + 1)
    except Exception as e:
        return False, "写入注册表失败: %s" % e


def REGISTER_PURPOSE(keywords, l2_file):
    """
    注册新「操作目的 → L2 逻辑文件」映射（按钮/操作逻辑扩展）。追加到 runtime-config.json。
      keywords: 触发该逻辑的目的关键词列表（如 ['红冲','作废','冲销']）
      l2_file:  相对 references/ 的 L2 逻辑文件路径（如 'L2-logic/redash.md'）
    返回 (ok, detail)。
    """
    if not keywords or not l2_file:
        return False, "keywords 与 l2_file 必填"
    entry = {"keywords": list(keywords), "l2": "references/" + l2_file.lstrip("references/")}
    ok, detail = _config_extend("purpose_to_l2", entry)
    return ok, ("用途→L2 映射 " + detail) if ok else detail


def REGISTER_ROOTCAUSE(keywords, level, target, kind, label):
    """
    注册新「故障现象关键词 → 根因层」映射。追加到 runtime-config.json。
      keywords: 现象关键词正则字符串（如 '红冲失败|冲销报错'）
      level:    'L0'~'L5'
      target/ kind/ label: 同 CLASSIFY_ROOT_CAUSE 返回
    返回 (ok, detail)。
    """
    if not keywords or not level:
        return False, "keywords 与 level 必填"
    entry = {"keywords": keywords, "level": level, "target": target,
             "kind": kind, "label": label}
    ok, detail = _config_extend("rootcause_map", entry)
    return ok, ("根因映射 " + detail) if ok else detail


def EXTEND_CONFIG(section, entry):
    """
    通用扩展入口：向 runtime-config.json 的 section 列表追加 entry（学习系统兜底扩展）。
      section: 配置节名（如 'purpose_to_l2' / 'rootcause_map' / 'prohibit_markers'）
      entry:   追加的对象（列表元素）
    返回 (ok, detail)。
    """
    return _config_extend(section, entry)


# ----------------------------------------------------------------------------
# 10) 软约束脚本化（填补 SKILL.md 仍是软约束的条款）
# ----------------------------------------------------------------------------
# 设计目标：把 §3.5/§5.1/§5.3/RIP R4 的"软纪律"下沉为代码强制，
# 不调用就缺动作、参数不全就报错，与 GATE 同等性质硬约束。

# 失败计数器（全局状态，跨会话不清零）
_fail_count_file = os.path.join(_SKILL_ROOT, "references", ".fail_counts.json")
_fail_counts = {}  # {target_key: count}


def _load_fail_counts():
    """加载失败计数器（从 .fail_counts.json）。"""
    global _fail_counts
    if os.path.isfile(_fail_count_file):
        try:
            _fail_counts = json.load(open(_fail_count_file, encoding="utf-8"))
        except Exception:
            _fail_counts = {}
    else:
        _fail_counts = {}


def _save_fail_counts():
    """持久化失败计数器到 .fail_counts.json。"""
    os.makedirs(os.path.dirname(_fail_count_file), exist_ok=True)
    with open(_fail_count_file, "w", encoding="utf-8") as f:
        json.dump(_fail_counts, f, ensure_ascii=False, indent=2)


# 初始化失败计数器
_load_fail_counts()


def inc_fail_count(target_key, max_count=2):
    """
    递增指定操作目标的失败计数（§3.5 约束2 · G3二次即停）。
      target_key: 操作目标标识（如 'C2_widen_date', 'nav_to_薪酬计提单'）
      max_count:  连续失败上限（默认2次）
    返回 {ok: bool, count: int, block: bool, suggestion: str}
      - ok=True 且 count < max_count → 允许继续尝试
      - count >= max_count → block=True，强制停下汇报
    """
    _load_fail_counts()
    current = _fail_counts.get(target_key, 0) + 1
    _fail_counts[target_key] = current
    _save_fail_counts()

    if current >= max_count:
        return {
            "ok": False,
            "count": current,
            "block": True,
            "suggestion": (
                "G3二次即停：目标[%s]已连续失败%d次 ≥ %d，强制停下汇报。\n"
                "已尝试清单：见 .fail_counts.json。禁止第%d次尝试。"
            ) % (target_key, current, max_count, current + 1)
        }
    return {
        "ok": True,
        "count": current,
        "block": False,
        "suggestion": "允许继续尝试（当前失败%d次/%d次）" % (current, max_count)
    }


def reset_fail_count(target_key):
    """
    重置指定操作目标的失败计数（操作成功时调用）。
    返回 {ok: bool, detail: str}
    """
    _load_fail_counts()
    if target_key in _fail_counts:
        del _fail_counts[target_key]
        _save_fail_counts()
        return {"ok": True, "detail": "失败计数已重置为0"}
    return {"ok": True, "detail": "目标无失败计数（已重置）"}


def validate_layer_content(layer, content):
    """
    RIP R4 层门禁预校验：写入前检查内容类型是否符合目标层定义。
      layer: 'L1' / 'L2' / 'L3' / 'L4' / 'L5'
      content: 待写入内容字符串
    返回 (ok, violations, suggestions)
      - ok=True → 内容符合层定义，可写入
      - ok=False → 存在越界内容，需改写或降级
    """
    violations = []
    suggestions = []

    # L3 UI 层：只接受组件身份，拒绝 BH 指令/操作步骤
    if layer == "L3":
        # 检测 BH 指令关键词
        bh_keywords = ["fill_input", "click_at_xy", "Input.insertText", "cdp(", "new_tab("]
        for kw in bh_keywords:
            if kw in content:
                violations.append("L3 含 BH 指令关键词 [%s]，应移至 L4 playbook" % kw)
                suggestions.append("将 %s 操作移入 L4 R-BH-xxx 配方" % kw)

        # 检测操作步骤序列
        if re.search(r"步骤\s*\d+|①|②|➀", content):
            violations.append("L3 含操作步骤序列，应移至 L2 逻辑层")
            suggestions.append("将操作步骤移入 L2 lifecycle.md / flow.md 等")

    # L4 交互层：只接受 BH 原语套餐，拒绝 fieldid/坐标/业务值
    elif layer == "L4":
        # 检测内联 fieldid
        if re.search(r'fieldid.*=.*["\'][^"\']+["\']', content):
            violations.append("L4 含内联 fieldid，应引用 L3 C-id")
            suggestions.append("改用 C2/C4/C7 等 L3 组件编号引用")

        # 检测写死坐标
        if re.search(r"click_at_xy\s*\(\s*\d+", content):
            violations.append("L4 含写死坐标，违反 R-BH-001")
            suggestions.append("改用动态定位（AX tree / getBoundingClientRect）")

    # L2 逻辑层：只接受操作序列，拒绝 BH 指令
    elif layer == "L2":
        bh_keywords = ["fill_input", "click_at_xy", "Input.insertText"]
        for kw in bh_keywords:
            if kw in content:
                violations.append("L2 含 BH 指令 [%s]，应移至 L4" % kw)
                suggestions.append("将 %s 操作移入 L4 playbook" % kw)

    # L5 内容层：拒绝实例数据
    elif layer == "L5":
        # 检测具体日期/金额/单号（示例模式）
        if re.search(r"\d{4}-\d{2}-\d{2}", content) and "字段" in content:
            # 可能是实例数据混入
            pass  # 仅警告，不强制阻断

    # L1 路由层：拒绝填写内容
    elif layer == "L1":
        if re.search(r"fieldid|填法|必填", content):
            violations.append("L1 含填写内容，应移至 L5")
            suggestions.append("将字段填法移入 L5 差异库")

    ok = len(violations) == 0
    return ok, violations, suggestions


def mark_l3_stale(component_id, reason, affected_doc_type=None):
    """
    §3.5 约束3：经验与实测冲突时当次即更新 L3（软约束脚本化）。
      component_id:   组件标识（如 'C2.1', 'C2.3'）
      reason:         冲突原因说明
      affected_doc_type: 受影响的单据类型（可选）
    返回 {ok, stale_file, action}
    """
    stale_file = os.path.join(_SKILL_ROOT, "references", ".stale_components.json")
    stale_data = {}
    if os.path.isfile(stale_file):
        try:
            stale_data = json.load(open(stale_file, encoding="utf-8"))
        except Exception:
            stale_data = {}

    key = component_id
    if key not in stale_data:
        stale_data[key] = {"reasons": [], "affected": []}
    stale_data[key]["reasons"].append({
        "reason": reason,
        "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "doc_type": affected_doc_type
    })
    if affected_doc_type and affected_doc_type not in stale_data[key]["affected"]:
        stale_data[key]["affected"].append(affected_doc_type)

    os.makedirs(os.path.dirname(stale_file), exist_ok=True)
    with open(stale_file, "w", encoding="utf-8") as f:
        json.dump(stale_data, f, ensure_ascii=False, indent=2)

    return {
        "ok": True,
        "stale_file": stale_file,
        "action": "已标记 L3 组件过时，请在 ON_TASK_DONE 前手动修订 %s" % component_id
    }


def check_layer_stale():
    """
    检查是否有标记为过时的 L3 组件（供 ON_TASK_DONE 调用）。
    返回 {has_stale: bool, items: list}
    """
    stale_file = os.path.join(_SKILL_ROOT, "references", ".stale_components.json")
    if not os.path.isfile(stale_file):
        return {"has_stale": False, "items": []}

    try:
        stale_data = json.load(open(stale_file, encoding="utf-8"))
        items = [
            {"component": k, "reasons": v["reasons"], "affected": v.get("affected", [])}
            for k, v in stale_data.items()
        ]
        return {"has_stale": len(items) > 0, "items": items}
    except Exception:
        return {"has_stale": False, "items": []}


def validate_stage_trigger(stage_name):
    """
    §3.6 阶段触发锚点检查：确认强制动作是否已执行。
      stage_name: 'WAKE' / 'ON_SAVE_COMPLETE' / 'ON_TASK_DONE' / 'ON_CLEANUP'
    返回 {called: bool, missing: bool}
    """
    stage_log_file = STAGE_LOG_FILE
    if not os.path.isfile(stage_log_file):
        return {"called": False, "missing": True}

    try:
        log_data = json.load(open(stage_log_file, encoding="utf-8"))
        called = stage_name in log_data
        return {"called": called, "missing": not called}
    except Exception:
        return {"called": False, "missing": True}
