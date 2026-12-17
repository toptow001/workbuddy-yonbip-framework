// runtime_config.mjs — 运行时配置读取层（随包发布，无隐私）
// 与 runtime_config.py 对应：所有个人/环境信息从技能根目录 profile.json 读取。
// 用法（脚本在 scripts/ 目录）：
//   import { cfgGet, cfgDict } from "./runtime_config.mjs";
//   const user = cfgGet("user_name", "报销人");
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __f = fileURLToPath(import.meta.url);
const ROOT = path.dirname(path.dirname(__f));           // 技能根目录
const PROFILE = path.join(ROOT, "profile.json");
let _cache = null;

function load() {
  if (_cache === null) {
    try { _cache = JSON.parse(fs.readFileSync(PROFILE, "utf8")); }
    catch { _cache = {}; }
  }
  return _cache;
}

/** 读标量；未填或占位符（<...>）返回 default */
export function cfgGet(key, def = "") {
  const v = load()[key];
  if (v === undefined || v === null) return def;
  if (typeof v === "string" && (!v.trim() || v.trim().startsWith("<"))) return def;
  return v;
}

/** 读业务知识字典（学习生成）；缺失返回空对象 */
export function cfgDict(key) {
  const v = load()[key];
  return (v && typeof v === "object" && !Array.isArray(v)) ? v : {};
}

export function profilePath() { return PROFILE; }
