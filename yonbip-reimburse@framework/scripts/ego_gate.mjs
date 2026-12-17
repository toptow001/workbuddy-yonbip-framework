#!/usr/bin/env node
// ego_gate.mjs — 用友报账技能·流程门禁护栏（ego-browser 模型 · 2026-12-16 改进落地版 v2）
//
// 改动要点（相对 v1）：
//   1) 状态按 space 分文件：scripts/.gate_state.d/<space>.json；当前 space 指针 .gate_state.current；
//      并镜像一份到旧路径 .gate_state.json（兼容 Python flow_engine/learning_audit/task_pre_flight 读取）。
//      门禁校验要求脚本声明的 space 与门禁状态 space 一致，防串任务。
//   2) 运行时门控（审计）：NavSession 每步把动作追加到 .ego_run_audit.jsonl；
//      run 在脚本结束后校验审计——声明 query 必须真有 nav.query() 审计（含 rowCount 数值）；
//      声明 query.dateRange=true 必须真有 widenDate/预设调用；声明 nav 必须有对应 nav.to 审计。
//      「结构化声明」从"自声明"升级为"有运行证据"。
//   3) prep 一条龙：wake + gate1 + gate2 (+ gate-login) 一条命令完成；--json @file 支持从文件读 JSON；
//      --quiet 只输出一行结果（降低上下文 token）。
//   4) .task_state.json 任务态持久化：wake/prep 记录 space/doc_type/goal，供压缩/恢复时参考。
//   5) 门禁逻辑唯一实现（本文件）；Python flow_engine 内的 GATE_* 已标停用。
//
// 用法（NODE = <WORKBUDDY_HOME>/binaries/node/versions/22.23.4-6/node.exe，在 scripts/ 目录执行）：
//   node ego_gate.mjs prep  --json @prep.json [--quiet]      # 推荐：一条龙过门（wake+g1+g2+g3载荷+login）
//   node ego_gate.mjs wake  [--space X] [--keywords k1,k2] [--doc-type Y] [--goal "..."]
//   node ego_gate.mjs gate1|gate2|gate3|gate-lite|gate-login --json '<json|@file>' [--quiet]
//   node ego_gate.mjs cite  --id <component_id>
//   node ego_gate.mjs status [--space X]
//   node ego_gate.mjs run   <script.mjs> [--quiet]           # 门禁校验 + 审计校验 + 转交 ego-browser nodejs
//   node ego_gate.mjs reset
//
// prep/gate JSON 字段（G1: doc_type/system/l3/l5/status/next_step；G2: entry/add_mode/tab_reuse/next_step；
//   G3: grep_keywords/grep_hits/attempted/next_step(+override)；登录: popup_seen/popup_handled/login_ok/note）
//
// 脚本结构化声明（推荐，写在脚本顶部）：
//   // @ego-gate {"docType":"物料出库单","action":"query","nav":["物料出库单-WZ"],
//   //             "query":{"dateRange":true,"verifyRowCount":true},"fields":["billDate"]}
// action: query | nav | form | read；声明须与运行审计一致（见上）。

import fs from "node:fs";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath, pathToFileURL } from "node:url";
import { NAV_TARGETS } from "./ego_nav.mjs";

const __filename = fileURLToPath(import.meta.url);
const SCRIPTS_DIR = path.dirname(__filename);
const SKILL_ROOT = path.dirname(SCRIPTS_DIR);
const EXP_DIR = path.join(SKILL_ROOT, "references", "experiences");
const L3_DIR = path.join(SKILL_ROOT, "references", "L3-ui");
const L4_DIR = path.join(SKILL_ROOT, "references", "L4-interaction");
const CONFIG_FILE = path.join(SKILL_ROOT, "references", "runtime-config.json");

const STATE_DIR = path.join(SCRIPTS_DIR, ".gate_state.d");
const CURRENT_PTR = path.join(SCRIPTS_DIR, ".gate_state.current");
const LEGACY_GATE = path.join(SCRIPTS_DIR, ".gate_state.json");
const STAGE_LOG_FILE = path.join(SCRIPTS_DIR, ".stage_log.json");
const LAYER_STATE_FILE = path.join(SCRIPTS_DIR, ".layer_state.json");
const LEARNING_AUDIT_DONE = path.join(SCRIPTS_DIR, ".learning_audit_done");
const TASK_STATE_FILE = path.join(SCRIPTS_DIR, ".task_state.json");
const AUDIT_FILE = path.join(SCRIPTS_DIR, ".ego_run_audit.jsonl");
const LEARNING_SAMPLES = path.join(SCRIPTS_DIR, "learning_samples.json");
const GATE_TTL = 30 * 60; // 秒

const DEFAULT_PROHIBIT = ["⛔", "状态: 禁止", "[BLOCK]", "禁止复用"];
const MAX_HITS = 5;

let QUIET = false;
const say = (msg) => { if (!QUIET) console.log(msg); };

// ---------------- 正则常量（沿用旧 flow_engine / bh_gate 口径） ----------------
const RE_LAYER = /C\d|L[1-5]|§\d|第\d/;
const RE_PAGE = /激活页签|页签文本|当前页|R-BH-002|R-EG-002/;
const RE_COORD = /click_at_xy|坐标点击|按坐标|坐标定位|像素点击|真实坐标/;
const RE_LIST_EMPTY = /未显示|没有显示|无单据|空列表|列表为空|无数据|没出单/;
const RE_RETRY = /再试|重试|换种|另种|重新尝试|重发|重新展开|改[用采]为|第[二三]次|换一[种个]|重做|重新点/;
const RE_EXP_PROOF = /已查经验|查过经验|G3|--g3|SE-|FE-|经验库|on_failure_check|命中/;
const RE_NAV = /nav\.to\(|nav_to\(|nav\.[a-z_]+\(/;
const RE_NAV_INTENT = /财务云|财务会计|薪酬计提单|应付管理|税务管理|service-node|菜单|导航|进列表|进入.*列表|单据查询/;
const RE_QUERY = /查询|筛选|列表|日期|单据日期|billDate|过账/;

// ---------------- 基础工具 ----------------
function now() {
  const d = new Date();
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
}
function readJson(file, fallback) {
  try { if (fs.existsSync(file)) return JSON.parse(fs.readFileSync(file, "utf8")); } catch { /* ignore */ }
  return fallback;
}
function writeJson(file, obj) { fs.writeFileSync(file, JSON.stringify(obj, null, 2), "utf8"); }
function fail(msg, code = 1) { console.error(`[ego_gate] BLOCK: ${msg}`); process.exit(code); }
function parseTs(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2}):(\d{2})$/.exec(String(s || ""));
  if (!m) return null;
  return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]), Number(m[4]), Number(m[5]), Number(m[6])).getTime();
}
function fresh(st, key) {
  const node = st && st[key];
  if (!node || typeof node !== "object") return false;
  const ts = parseTs(node.ts || st.ts);
  if (ts === null) return false;
  return (Date.now() - ts) / 1000 <= GATE_TTL;
}

// ---------------- space 解析与状态文件 ----------------
function sanitizeSpace(s) { return String(s || "_default").replace(/[\\/:*?"<>|\s]+/g, "_"); }
function readCurrentSpace() { try { return fs.readFileSync(CURRENT_PTR, "utf8").trim(); } catch { return ""; } }
function writeCurrentSpace(space) { try { fs.writeFileSync(CURRENT_PTR, space, "utf8"); } catch { /* ignore */ } }
function stateFileFor(space) { return path.join(STATE_DIR, sanitizeSpace(space) + ".json"); }

let CUR_SPACE = "";
function setSpace(space) { CUR_SPACE = space || CUR_SPACE || readCurrentSpace() || "_default"; return CUR_SPACE; }

function readGate(space) { return readJson(stateFileFor(space || CUR_SPACE), {}); }
function writeGateAll(space, st) {
  fs.mkdirSync(STATE_DIR, { recursive: true });
  st.space = space;
  st.ts = now();
  const txt = JSON.stringify(st, null, 2);
  fs.writeFileSync(stateFileFor(space), txt, "utf8");
  // 镜像到旧路径，兼容 Python 侧（flow_engine/learning_audit/task_pre_flight）读取
  try { fs.writeFileSync(LEGACY_GATE, txt, "utf8"); } catch { /* ignore */ }
  writeCurrentSpace(space);
}
function writeGate(key, data) {
  const st = readGate(CUR_SPACE);
  st[key] = { ...data, ts: data.ts || now() };
  writeGateAll(CUR_SPACE, st);
  return st[key];
}
function listSpaceFiles() {
  try { return fs.readdirSync(STATE_DIR).filter((f) => f.endsWith(".json")); } catch { return []; }
}

// 任务态（跨轮/压缩恢复参考）
function writeTaskState(patch) {
  const ts = readJson(TASK_STATE_FILE, {});
  const next = { ...ts, ...patch, space: CUR_SPACE, updated: now() };
  try { writeJson(TASK_STATE_FILE, next); } catch { /* ignore */ }
}

// ---------------- 阶段日志 / 恢复检查 / 清场 ----------------
function logStage(stage, data = {}) {
  let log = readJson(STAGE_LOG_FILE, []);
  if (!Array.isArray(log)) log = [];
  if (log.length) {
    const lastTs = parseTs(log[log.length - 1].ts);
    if (lastTs !== null && (Date.now() - lastTs) / 1000 > GATE_TTL) log = [];
  }
  log.push({ ts: now(), stage, ...data });
  try { writeJson(STAGE_LOG_FILE, log); } catch { /* ignore */ }
}
function checkResume() {
  const log = readJson(STAGE_LOG_FILE, []);
  if (!Array.isArray(log) || !log.length) return { ok: true };
  const last = log[log.length - 1];
  const ts = parseTs(last.ts);
  if (ts !== null) {
    const age = (Date.now() - ts) / 1000;
    if (age <= GATE_TTL) {
      return { ok: false, last_stage: last.stage, ts: last.ts,
        hint: `检测到 ${Math.floor(age / 60)} 分钟前未完成的任务（最后阶段：${last.stage}），建议重走三门门禁后再恢复` };
    }
  }
  return { ok: true };
}
function resetCaches() {
  for (const f of [LEGACY_GATE, STAGE_LOG_FILE, LAYER_STATE_FILE, LEARNING_AUDIT_DONE]) {
    try { if (fs.existsSync(f)) fs.unlinkSync(f); } catch { /* ignore */ }
  }
  try {
    if (fs.existsSync(STATE_DIR)) for (const f of fs.readdirSync(STATE_DIR)) { try { fs.unlinkSync(path.join(STATE_DIR, f)); } catch { /* ignore */ } }
  } catch { /* ignore */ }
  try { if (fs.existsSync(CURRENT_PTR)) fs.unlinkSync(CURRENT_PTR); } catch { /* ignore */ }
  try { if (fs.existsSync(TASK_STATE_FILE)) fs.unlinkSync(TASK_STATE_FILE); } catch { /* ignore */ }
}

// ---------------- 经验库实查（G3） ----------------
function prohibitMarkers() {
  const cfg = readJson(CONFIG_FILE, {});
  const m = cfg && cfg.prohibit_markers;
  return Array.isArray(m) && m.length ? m : DEFAULT_PROHIBIT;
}
function expSearch(keywords) {
  const kws = (keywords || []).map((k) => String(k).trim()).filter(Boolean);
  if (!kws.length) return { ok: false, reason: "未提供检索关键词" };
  const markers = prohibitMarkers();
  const hits = [], failureHits = [], prohibited = [];
  const seen = new Set();
  for (const fname of ["failure-experiences.md", "success-experiences.md"]) {
    const fp = path.join(EXP_DIR, fname);
    if (!fs.existsSync(fp)) continue;
    let text = "";
    try { text = fs.readFileSync(fp, "utf8"); } catch { continue; }
    const blocks = text.split(/^## \[/m);
    for (const b of blocks) {
      if (!b.trim()) continue;
      const title = ("## [" + b).split(/\r?\n/)[0].trim();
      const kind = fname.startsWith("failure") ? "failure" : "success";
      if (!kws.some((kw) => b.includes(kw))) continue;
      const key = fname + "::" + title;
      if (seen.has(key)) continue;
      seen.add(key);
      const shortKind = fname.split("-")[0];
      if (kind === "failure" && markers.some((m) => b.includes(m))) prohibited.push(`${shortKind}::${title}`);
      if (hits.length < MAX_HITS) {
        const hit = `${shortKind}::${title}`;
        hits.push(hit);
        if (kind === "failure") failureHits.push(hit);
      }
    }
  }
  return { ok: true, checked: true, keywords: kws, hits, failure_hits: failureHits, prohibited, truncated: seen.size > MAX_HITS };
}
function gateCheck(ctx) {
  const keywords = ctx.keywords || [];
  if (!keywords.length) {
    const reason = "未提供检索关键词";
    writeGate("g3", { passed: false, detail: reason, keywords: [], hits: [], prohibited: [] });
    return { ok: false, reason };
  }
  const r = expSearch(keywords);
  const prohibited = r.prohibited || [];
  const override = ctx.override;
  if (prohibited.length && !override) {
    const detail = "BLOCK 命中禁止性经验: " + prohibited.join("; ") + " —— 不得执行该动作；先按 FE 正解处理，或显式 override=<理由>";
    writeGate("g3", { passed: false, detail, keywords, hits: r.hits || [], prohibited });
    return { ok: false, blocked_by: prohibited, detail, ...r };
  }
  const detail = "PASS hits=" + JSON.stringify(r.hits || []) + (override ? " | override=" + override : "");
  writeGate("g3", { passed: true, detail, keywords, hits: r.hits || [], prohibited, override: override || null });
  return { ok: true, detail, ...r };
}

// ---------------- 门禁校验（G1/G2/G3/登录） ----------------
function gateG1(args) {
  const need = ["doc_type", "system", "l3", "l5", "status"];
  const missing = need.filter((n) => !args[n]);
  if (missing.length) fail("G1 路由门参数缺失，未过门即不得执行：" + missing.join(", "));
  const nextStep = String(args.next_step || "");
  if (!RE_LAYER.test(nextStep)) fail(`G1 计划未写明将查的层（如 C2/C8/C1/L2/L3/L5/§三），不得下发操作：next_step=${JSON.stringify(nextStep)}`);
  writeGate("g1", { passed: true, doc_type: args.doc_type, system: args.system, l3: args.l3, l5: args.l5, status: args.status, next_step: nextStep, plan_file: args.plan_file || "" });
  writeTaskState({ doc_type: args.doc_type });
  say(`GATE-G1 docType=${args.doc_type} 系统=${args.system} L3=${args.l3} L5=${args.l5} 状态=${args.status} 计划层=${nextStep}`);
  return "G1";
}
function gateG2(args) {
  const need = ["entry", "add_mode", "tab_reuse"];
  const missing = need.filter((n) => args[n] === undefined || args[n] === null || args[n] === "");
  if (missing.length) fail("G2 入口门参数缺失，未过门即不得下发定位/点击指令：" + missing.join(", "));
  const ns = String(args.next_step || "");
  if (RE_COORD.test(ns)) fail("G2 命中坐标点击硬禁：导航/点菜单一律 JS 文本匹配 click，禁坐标点击。next_step=" + JSON.stringify(ns));
  if (!RE_PAGE.test(ns)) fail("G2 未声明『用激活页签文本判定当前页』(R-EG-002)，不得盲点菜单/瞎猜导航：next_step=" + JSON.stringify(ns));
  if (RE_LIST_EMPTY.test(ns) && !/C2|日期|时间范围|widen|筛选/.test(ns)) fail("G2 空列表≠导航失败：列表不显示单据默认是『日期范围太窄』(C2)，须先 widen 日期范围再 C1 查询。next_step=" + JSON.stringify(ns));
  if (RE_RETRY.test(ns) && !RE_EXP_PROOF.test(ns)) fail("G2 重试拦截：next_step 描述『换种/再试/重发』手段却无已查经验证据(SE-/FE-/G3)。next_step=" + JSON.stringify(ns));
  if (RE_QUERY.test(ns) && !/C2|日期范围|时间范围|widen/.test(ns)) fail("G2 涉及列表查询/日期筛选须先读 L3 C2 并在 next_step 显式引用 C2。next_step=" + JSON.stringify(ns));
  if (RE_NAV_INTENT.test(ns) && !RE_NAV.test(ns)) fail("G2 导航须用 nav 套装(§3.5 硬约束11)：next_step 描述固定点击流程却未引用 nav.to(...)。next_step=" + JSON.stringify(ns));
  const navM = /nav\.to\(\s*['"]([^'"]+)['"]\s*\)/.exec(ns);
  if (navM && !(navM[1] in NAV_TARGETS)) fail(`G2 导航目标 ${JSON.stringify(navM[1])} 未在 ego_nav.mjs NAV_TARGETS 登记。固定点击流程必须先登记正解。`);
  writeGate("g2", { passed: true, entry: args.entry, add_mode: args.add_mode, tab_reuse: args.tab_reuse, next_step: ns });
  say(`GATE-G2 入口=${args.entry} 新增模式=${args.add_mode} 页签复用=${args.tab_reuse} 当前页判定=${ns}`);
  return "G2";
}
function gateG3(args) {
  const need = ["grep_keywords", "grep_hits", "attempted", "next_step"];
  const missing = need.filter((n) => !args[n]);
  if (missing.length) fail("G3 失败门参数缺失：" + missing.join(", "));
  const gkws = String(args.grep_keywords).split(",").map((s) => s.trim()).filter(Boolean);
  const gr = gateCheck({ keywords: gkws, override: args.override });
  if (!gr.ok) fail("G3 命中禁止性经验，门禁未过，不得下发操作：" + (gr.detail || gr.reason || ""));
  const real = (gr.hits && gr.hits.length) ? gr.hits.join("; ") : "无";
  say(`GATE-G3 grep=${args.grep_keywords} 命中=${args.grep_hits} 已尝试=${args.attempted} 下一步=${args.next_step} | 实查命中=${real}`);
  return "G3";
}
function gateG4(args) {
  const s = (v) => String(v ?? "").toLowerCase();
  const seen = ["是", "1", "true", "yes"].includes(s(args.popup_seen));
  const handled = ["是", "1", "true", "yes"].includes(s(args.popup_handled));
  const ok = args.login_ok === true || ["是", "1", "true", "yes"].includes(s(args.login_ok));
  if (seen && !handled) {
    writeGate("g_login", { passed: false, popup_seen: args.popup_seen, popup_handled: args.popup_handled, login_ok: ok, note: "登录管理提示弹窗出现但未点『确定』处置——违规" });
    fail("登录管理提示弹窗出现但未处置：须选『登录并保留其他用户』→点『确定』。未处置不得导航/查询。");
  }
  if (!ok) {
    writeGate("g_login", { passed: false, popup_seen: args.popup_seen, popup_handled: args.popup_handled, login_ok: false, note: "登录未确认成功(三真信号不齐)" });
    fail("登录未确认成功(iframe 消失 + 菜单 + 头像登录人 三信号未齐)，不得导航/查询。");
  }
  writeGate("g_login", { passed: true, popup_seen: args.popup_seen, popup_handled: args.popup_handled, login_ok: true, note: args.note || "登录弹窗已处置/无需处置，登录三信号齐" });
  say(`GATE-LOGIN popup_seen=${args.popup_seen} popup_handled=${args.popup_handled} login_ok=${ok}`);
  return "LOGIN";
}
function gateLite(args) { gateG1(args); gateG2(args); say("GATE-LITE(G1/G2) 已输出并落盘；G3 维持 WAKE 基线"); }
function gateAll(args) { gateG1(args); gateG2(args); gateG3(args); say("GATE-G1/G2/G3 已输出并落盘"); }

function verifyGate(ctx = {}) {
  const st = readGate(CUR_SPACE);
  if (!fs.existsSync(stateFileFor(CUR_SPACE))) return { ok: false, reason: `space=${CUR_SPACE} 无门禁状态文件（须先 wake/prep）` };
  const passed = ["g1", "g2", "g3"].every((k) => st[k] && typeof st[k] === "object" && st[k].passed);
  if (!passed) {
    const miss = ["g1", "g2", "g3"].filter((k) => !st[k] || !st[k].passed);
    return { ok: false, reason: "门禁未全部通过，缺/未过: " + miss.join(", ") + "（G1/G2/G3 须均过方可下发）" };
  }
  const stale = ["g1", "g2", "g3"].filter((k) => !fresh(st, k));
  if (stale.length) return { ok: false, reason: `门禁部分已过期（${stale.join(", ")} 超过 ${GATE_TTL}s），须重新 wake/prep` };
  const req = ctx.required_keywords || [];
  if (req.length) {
    const have = new Set((st.g3 && st.g3.keywords) || []);
    const missing = req.filter((k) => !have.has(k));
    if (missing.length) return { ok: false, reason: "门禁关键词不足，缺: " + missing.join(", ") };
  }
  return { ok: true, space: CUR_SPACE, detail: (st.g3 && st.g3.detail) || "", ts: st.ts };
}

// ---------------- wake / prep ----------------
function wake(args, { silent = false } = {}) {
  setSpace(args.space);
  const resume = checkResume();
  if (!resume.ok) say("[ego_gate] [RESUME] " + resume.hint);
  else resetCaches();
  const kws = String(args.keywords || "").split(",").map((s) => s.trim()).filter(Boolean);
  let gate;
  if (kws.length) gate = gateCheck({ keywords: kws });
  else {
    writeGate("g3", { passed: true, keywords: [], hits: [], prohibited: [], detail: "未提供关键词（G3 基线；首次失败时由 gate3 强制实查）" });
    gate = { ok: true, detail: "未提供关键词（G3 基线已写，首次失败时由 gate3 实查）" };
  }
  logStage("WAKE", { space: CUR_SPACE, keywords: kws, gate_passed: gate.ok, resume_ok: resume.ok });
  if (args["doc-type"] || args.goal) writeTaskState({ doc_type: args["doc-type"] || "", goal: args.goal || "" });
  const taskState = readJson(TASK_STATE_FILE, {});
  if (!silent) console.log(JSON.stringify({ space: CUR_SPACE, resume, gate, task_state: taskState }, null, 2));
  if (!gate.ok) process.exit(1);
  return { space: CUR_SPACE, gate };
}

function prep(args) {
  wake(args, { silent: true });
  const steps = [];
  steps.push(gateG1(args));
  steps.push(gateG2(args));
  if (args.grep_keywords && args.grep_hits && args.attempted) steps.push(gateG3(args));
  if (args.login_ok !== undefined || args.popup_seen !== undefined || args.popup_handled !== undefined) {
    steps.push(gateG4({ popup_seen: args.popup_seen ?? "否", popup_handled: args.popup_handled ?? "否", login_ok: args.login_ok ?? false, note: args.note || args.login_note || "" }));
  }
  const v = verifyGate({});
  if (!v.ok) fail("prep 后仍无法过门：" + v.reason);
  console.log(`[ego_gate] OK prep space=${CUR_SPACE} gates=${steps.join(",")}`);
}

// ---------------- cite ----------------
function cite(args) {
  const id = String(args.id || "").trim();
  if (!id) fail("cite 需 --id '<component_id>'");
  setSpace(args.space);
  const refs = [];
  const scanDir = (dir, kind) => {
    if (!fs.existsSync(dir)) return;
    for (const fn of fs.readdirSync(dir)) {
      if (!fn.endsWith(".md")) continue;
      const fp = path.join(dir, fn);
      const lines = String(fs.readFileSync(fp, "utf8")).split(/\r?\n/);
      lines.forEach((line, i) => {
        if (line.toLowerCase().includes(id.toLowerCase()) && refs.length < 8) {
          refs.push(`[${kind}] ${fn}:${i + 1}: ${line.trim().slice(0, 120)}`);
        }
      });
    }
  };
  scanDir(L3_DIR, "L3");
  scanDir(L4_DIR, "L4");
  if (!refs.length) fail(`cite 失败：组件/字段 ${JSON.stringify(id)} 未在 references/L3-ui 或 L4-interaction 找到定义（先读层文件，禁止未引用就操作 fieldid）。`);
  writeGate("cite", { component_id: id, refs });
  say(`[ego_gate] CITE OK: ${id}`);
  if (!QUIET) refs.forEach((r) => console.log("  " + r));
}

// ---------------- run：脚本校验 + 审计校验 + 转交 ----------------
function findEgoBrowser() {
  const home = process.env.USERPROFILE || process.env.HOME || "";
  const cands = [path.join(home, ".local", "share", "ego", "active_version_dir", "ego-browser.exe")];
  for (const c of cands) if (fs.existsSync(c)) return c;
  return "ego-browser";
}

function spaceFromScript(text) {
  const m = /(?:createTaskSpace|useTaskSpace)\(\s*["'`]([^"'`]+)["'`]/.exec(text);
  return m ? m[1] : "";
}

function validateScript(scriptPath, text) {
  const st = readGate(CUR_SPACE);
  const m = /^\s*\/\/\s*@ego-gate\s+({.*})\s*$/m.exec(text);
  let meta = null;
  if (m) {
    try { meta = JSON.parse(m[1]); } catch (e) { fail("脚本 @ego-gate 声明不是合法 JSON: " + e.message); }
  }
  if (meta) {
    if (meta.space && meta.space !== CUR_SPACE) fail(`脚本声明 space=${JSON.stringify(meta.space)} 与门禁状态 space=${CUR_SPACE} 不一致`);
    if (meta.docType && st.g1 && st.g1.doc_type && meta.docType !== st.g1.doc_type) {
      fail(`脚本声明 docType=${JSON.stringify(meta.docType)} 与 G1 doc_type=${JSON.stringify(st.g1.doc_type)} 不一致`);
    }
    if (meta.action === "query") {
      if (!meta.query || meta.query.dateRange !== true) fail("结构化校验：action=query 但未声明 query.dateRange=true（C2 日期范围硬规则）");
      if (!meta.query || meta.query.verifyRowCount !== true) fail("结构化校验：action=query 但未声明 query.verifyRowCount=true（rowCount 验证硬规则）");
    }
    if (Array.isArray(meta.nav)) {
      for (const t of meta.nav) if (!(t in NAV_TARGETS)) fail(`结构化校验：nav 目标 ${JSON.stringify(t)} 未在 ego_nav.mjs NAV_TARGETS 登记`);
      if (meta.nav.length && !/currentPage\s*\(|ensureOnPage\s*\(/.test(text)) fail("结构化校验：声明了 nav 但脚本未调用 currentPage()/ensureOnPage()");
    }
    if (Array.isArray(meta.fields) && meta.fields.length) {
      const c = st.cite;
      const ts = c && parseTs(c.ts);
      if (!(c && ts !== null && (Date.now() - ts) / 1000 <= 3600)) fail("结构化校验：脚本声明 fieldid 字段 " + JSON.stringify(meta.fields) + " 但 1 小时内未 cite --id");
    }
  }
  // 关键文本兜底
  const ns = String((st.g2 && st.g2.next_step) || "");
  const isQuery = /up-search|click_search|clickSearch|nav\.query|query_btn|查询/.test(text);
  if (isQuery) {
    if (!/C2|日期范围|时间范围|widen/.test(ns)) fail("文本校验：脚本含查询操作，但 g2.next_step 未声明 C2——先 prep/gate2 补 next_step 含 C2。");
    if (!/rowCount|rows\.length|统计.*行|nav\.query/.test(text)) say("[ego_gate] WARN: 含查询但未检测到 rowCount 验证。");
    if (!/(fill_input|page\.fill|\.fill\(|widenDate|nav\.widenDate)/.test(text) && /近30天|近7天|'今天'|"今天"|radio.*value.*-30/.test(text)) {
      fail("文本校验：查询脚本使用预设日期按钮且未见 fill 填日期——禁预设按钮。");
    }
  }
  const navTargets = [...text.matchAll(/nav\.to\(\s*['"]([^'"]+)['"]\s*\)/g)].map((x) => x[1]);
  for (const t of navTargets) if (!(t in NAV_TARGETS)) fail(`文本校验：nav.to(${JSON.stringify(t)}) 未在 NAV_TARGETS 登记。`);
  if (RE_NAV_INTENT.test(text) && !/nav\.to\(|ensureOnPage\(|NAV_TARGETS/.test(text)) fail("文本校验：脚本含导航意图但未用 nav 套装——固定点击流程须登记复用。");
  if (/nav\.to\(|ensureOnPage\(/.test(text) && !/currentPage\s*\(/.test(text)) fail("文本校验：使用导航套装但脚本未先调用 currentPage() 确认激活页签。");
  if (/fieldid/.test(text)) {
    const c = st.cite;
    const ts = c && parseTs(c.ts);
    if (!(c && ts !== null && (Date.now() - ts) / 1000 <= 3600)) fail("文本校验：脚本含 fieldid 操作但未执行 cite --id '<组件>'。");
  }
  if (isQuery || navTargets.length) {
    const g = st.g_login;
    const ts = g && parseTs(g.ts);
    if (!(g && g.passed && ts !== null && (Date.now() - ts) / 1000 <= 1800)) fail("运行时护栏：导航/查询前未处置登录弹窗（g_login 缺失或超过 30 分钟）——先 gate-login/prep。");
  }
  if (/learning|学习样本|CMDN\d/.test(text) && fs.existsSync(LEARNING_SAMPLES)) {
    try {
      const samples = JSON.parse(fs.readFileSync(LEARNING_SAMPLES, "utf8"));
      let next = null;
      for (const biz of Object.values(samples)) { for (const s of biz || []) if (s.status === "pending") { next = s; break; } if (next) break; }
      if (next) say(`[ego_gate] WARN: 检测到学习场景，当前待学样本 ID=${next.id}`);
    } catch { /* ignore */ }
  }
  return meta;
}

function readAuditFrom(offset) {
  try {
    if (!fs.existsSync(AUDIT_FILE)) return [];
    const buf = fs.readFileSync(AUDIT_FILE);
    const tail = buf.subarray(Math.min(offset, buf.length)).toString("utf8");
    return tail.split(/\r?\n/).filter(Boolean).map((l) => { try { return JSON.parse(l); } catch { return null; } }).filter(Boolean);
  } catch { return []; }
}

function verifyAudit(meta, events) {
  if (!meta) return; // 未声明结构化 meta 的脚本：文本兜底已足够，审计放行
  const has = (act) => events.some((e) => e.action === act);
  if (meta.action === "query") {
    const q = events.filter((e) => e.action === "query").pop();
    if (!q) fail("AUDIT 校验失败：声明 action=query，但运行审计里没有 nav.query() 记录——不接受只声明不调用（运行时包装为准）。");
    if (typeof q.rowCount !== "number") fail("AUDIT 校验失败：nav.query() 审计记录缺少数值 rowCount。");
  }
  if (meta.action === "query" && meta.query && meta.query.dateRange === true) {
    if (!has("widenDate") && !has("datePreset")) fail("AUDIT 校验失败：声明 query.dateRange=true，但运行审计未见 widenDate/datePreset（C2 未真正执行）。");
  }
  if (Array.isArray(meta.nav) && meta.nav.length) {
    for (const t of meta.nav) {
      if (!events.some((e) => e.action === "nav.to" && e.target === t)) fail(`AUDIT 校验失败：声明 nav 含 ${t}，但未见 nav.to(${t}) 的审计记录。`);
    }
  }
}

function runScript(scriptPath, args) {
  const abs = path.resolve(scriptPath);
  if (!fs.existsSync(abs)) fail("脚本不存在: " + abs);
  const text = fs.readFileSync(abs, "utf8");
  const scriptSpace = spaceFromScript(text);
  if (scriptSpace && fs.existsSync(stateFileFor(scriptSpace))) {
    setSpace(scriptSpace);
  } else {
    setSpace(args.space);
  }
  if (scriptSpace && scriptSpace !== CUR_SPACE) {
    fail(`门禁状态 space=${CUR_SPACE} 与脚本 space=${scriptSpace} 不一致；先 prep/wake --space ${scriptSpace}。`);
  }
  const v = verifyGate({});
  if (!v.ok) fail("门禁未过：" + v.reason);
  const meta = validateScript(abs, text);
  // 审计偏移（只校验本轮的运行事件）
  let offset = 0;
  try { offset = fs.existsSync(AUDIT_FILE) ? fs.statSync(AUDIT_FILE).size : 0; } catch { offset = 0; }
  say(`[ego_gate] PASS 门禁校验通过（${meta ? "结构化声明" : "文本兜底"}）space=${CUR_SPACE}，转交 ego-browser: ${path.basename(abs)}`);
  const exe = findEgoBrowser();
  const url = pathToFileURL(abs).href;
  const code = `await import(${JSON.stringify(url)});`;
  const res = spawnSync(exe, ["nodejs", "-e", code], { stdio: QUIET ? ["ignore", "inherit", "inherit"] : "inherit" });
  if (res.error) fail("无法启动 ego-browser: " + res.error.message);
  const events = readAuditFrom(offset);
  if (res.status === 0) verifyAudit(meta, events);
  else if (meta) {
    // 失败也看审计缺什么（提示用，不改退出码）
    try { verifyAudit(meta, events); } catch (e) { say("[ego_gate] NOTE: 脚本失败且审计未完整（" + String(e.message || e).slice(0, 120) + "）"); }
  }
  process.exit(res.status === null ? 1 : res.status);
}

// ---------------- CLI 解析 ----------------
function parseArgs(argv) {
  const out = { _: [] };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--quiet" || a === "-q") { out.quiet = true; }
    else if (a.startsWith("--")) {
      const k = a.slice(2);
      const next = argv[i + 1];
      if (next !== undefined && !next.startsWith("--")) { out[k] = next; i++; }
      else out[k] = true;
    } else out._.push(a);
  }
  return out;
}

const args = parseArgs(process.argv.slice(2));
QUIET = !!args.quiet;
const cmd = args._[0];
let j = {};
if (args.json && args.json !== true) {
  let raw = args.json;
  if (raw.startsWith("@")) {
    const jf = raw.slice(1);
    if (!fs.existsSync(jf)) fail("--json 指向的文件不存在: " + jf);
    raw = fs.readFileSync(jf, "utf8");
  }
  try { j = JSON.parse(raw); } catch (e) { fail("--json 解析失败: " + e.message); }
}
if (j.space && !args.space) args.space = j.space;

try {
  switch (cmd) {
    case "wake": wake(args); break;
    case "prep": prep({ ...j, ...args, space: args.space || j.space }); break;
    case "gate1": setSpace(args.space); gateG1(j); break;
    case "gate2": setSpace(args.space); gateG2(j); break;
    case "gate3": setSpace(args.space); gateG3(j); break;
    case "gate": setSpace(args.space); gateAll(j); break;
    case "gate-lite": setSpace(args.space); gateLite(j); break;
    case "gate-login": setSpace(args.space); gateG4(j); break;
    case "cite": cite(args); break;
    case "status": {
      setSpace(args.space);
      const v = verifyGate({});
      console.log(JSON.stringify({ ...v, state: readGate(CUR_SPACE) }, null, 2));
      process.exit(v.ok ? 0 : 1);
      break;
    }
    case "reset": resetCaches(); console.log("[RESET] 运行时缓存已清空（各 space 门禁/阶段日志/任务态/审计标记）"); break;
    case "run": {
      const script = args._[1];
      if (!script) fail("用法: node ego_gate.mjs run <script.mjs>");
      runScript(script, args);
      break;
    }
    default:
      console.log("ego_gate.mjs — 用友报账技能流程门禁（ego-browser 版 v2）\n命令: prep | wake | gate1/2/3 | gate | gate-lite | gate-login | cite --id X | status | run <script.mjs> | reset\n（--quiet 精简输出；--json @file 从文件读 JSON；--space X 指定任务空间）");
      process.exit(cmd ? 1 : 0);
  }
} catch (e) {
  fail("内部错误: " + (e && e.stack ? e.stack : e));
}
