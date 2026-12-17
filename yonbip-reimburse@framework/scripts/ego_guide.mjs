#!/usr/bin/env node
// ego_guide.mjs — ego-browser 使用指南按需缓存（2026-12-16 改进落地）
// 目的：`ego-browser skill` 全量输出约 49KB（上万 token）；这里把它缓存成本地文件，每次只刷新缓存并打印
//       「缓存路径 + 版本行 + 各节标题」，agent 需要哪节再用 Grep/Read 读哪节，避免整本进上下文。
// 用法：node ego_guide.mjs            # 刷新缓存并输出摘要（默认，安全省 token）
//       node ego_guide.mjs --full     # 直接打印整本指南（不推荐，等同 ego-browser skill）
import fs from "node:fs";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const __dir = path.dirname(fileURLToPath(import.meta.url));
const CACHE = path.join(__dir, "ego-guide.md");

function findEgoBrowser() {
  const home = process.env.USERPROFILE || process.env.HOME || "";
  const cands = [
    path.join(home, ".local", "share", "ego", "active_version_dir", "ego-browser.exe"),
  ];
  for (const c of cands) if (fs.existsSync(c)) return c;
  return "ego-browser";
}

const full = process.argv.includes("--full");
const exe = findEgoBrowser();
const res = spawnSync(exe, ["skill"], { encoding: "utf8", maxBuffer: 8 * 1024 * 1024 });
if (res.error || res.status !== 0) {
  console.error("[ego_guide] 无法运行 ego-browser skill：", res.error ? res.error.message : `exit ${res.status}`);
  process.exit(1);
}
const txt = String(res.stdout || "").replace(/\r\n/g, "\n");
fs.writeFileSync(CACHE, txt, "utf8");
if (full) {
  console.log(txt);
  process.exit(0);
}
const lines = txt.split("\n");
const ver = lines.find((l) => l.includes("usage guide")) || lines[0] || "";
const heads = lines.filter((l) => /^#{2,3} /.test(l)).map((l) => l.trim());
console.log(`[ego_guide] CACHED ${CACHE}`);
console.log(`version: ${ver.trim()}`);
console.log(`sections (${heads.length}):`);
for (const h of heads) console.log("  " + h);
console.log("用法：需要哪节 → Grep/Read 缓存文件的对应标题；不要整本读（节选省 token）。");
