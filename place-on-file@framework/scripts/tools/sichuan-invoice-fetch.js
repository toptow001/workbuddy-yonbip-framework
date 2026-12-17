/**
 * sichuan-invoice-fetch.js — 四川税务二维码交付发票下载工具（归档技能 tool-vault #5）
 *
 * 平台：四川省电子税务局交付页 dppt.sichuan.chinatax.gov.cn（/v/<token> → /qrcode?cs=...）
 * 机制：单标签复用（R-POF-001）—— 全程只 attach 一个 page target，
 *       每张发票用 Page.navigate 同页跳转，绝不再 new_tab。
 * 抓件（已验证方案，见 SE-20260730-001 / invoice-download.md §二§四）：
 *       注入 MutationObserver 监听页面插入的 <a href="blob:...">，
 *       点「PDF下载」/「XML下载」按钮后从 window.__anchorHref 读取直链，
 *       页面内 fetch 取回 base64 落盘（绕开浏览器原生下载目录，零标签依赖）。
 *
 * 与 invoice-fetch.js 的区别：invoice-fetch.js 读诺诺(nnfp) Vuex store 直链，仅适用诺诺；
 *       本工具针对四川税务（点击触发 + MutationObserver），二者不可混用。
 *
 * 调用：
 *   node sichuan-invoice-fetch.js --urls "url1,url2" --dir <落盘目录> [--port 9222]
 *   node sichuan-invoice-fetch.js --file <urls.json> --dir <落盘目录>
 * 依赖：Node 22 原生 WebSocket + fetch（无 npm 依赖）；已启动 headed Edge 调试端口(9222)。
 * 已知坑：无头模式点击不触发，必须 headed Edge；端口可能仅 IPv6，脚本自动 IPv4→IPv6。
 */
'use strict';
const fs = require('fs');
const path = require('path');

const argv = process.argv.slice(2);
let urlArg = null, fileArg = null, dir = null, port = 9222, gateOverride = null;
for (let i = 0; i < argv.length; i++) {
  if (argv[i] === '--urls') urlArg = argv[++i];
  else if (argv[i] === '--file') fileArg = argv[++i];
  else if (argv[i] === '--dir') dir = argv[++i];
  else if (argv[i] === '--port') port = parseInt(argv[++i], 10);
  else if (argv[i] === '--gate-override') gateOverride = argv[++i];
}
if ((!urlArg && !fileArg) || !dir) {
  console.error('[E] 用法: node sichuan-invoice-fetch.js --urls "u1,u2" --dir <dir> [--port 9222]');
  process.exit(1);
}
fs.mkdirSync(dir, { recursive: true });

// 进度同时写日志文件，避免 process.exit 丢弃缓冲导致无可见输出
const LOGFILE = path.join(dir, '_fetch.log');
fs.writeFileSync(LOGFILE, '');
function log(...a) {
  const s = a.map((x) => (typeof x === 'string' ? x : JSON.stringify(x))).join(' ');
  console.log(s);
  try { fs.appendFileSync(LOGFILE, s + '\n'); } catch (e) {}
}

let urls = [];
if (fileArg) {
  const j = JSON.parse(fs.readFileSync(fileArg, 'utf8'));
  urls = j.map((x) => (typeof x === 'string' ? { url: x, invoice_no: '' } : x));
} else {
  urls = urlArg.split(',').map((u) => ({ url: u.trim(), invoice_no: '' }));
}
urls = urls.filter((x) => x.url);

async function getWsUrl() {
  for (const host of [`127.0.0.1:${port}`, `[::1]:${port}`]) {
    try {
      const r = await fetch(`http://${host}/json/version`, { signal: AbortSignal.timeout(3000) });
      const j = await r.json();
      return j.webSocketDebuggerUrl;
    } catch (e) { /* try next */ }
  }
  throw new Error('无法连接 Edge 调试端口 ' + port);
}

function makeCall(ws, pending, idRef) {
  return (method, params, sessionId) => new Promise((res, rej) => {
    const i = ++idRef.id;
    pending[i] = { res, rej };
    const msg = { id: i, method, params: params || {} };
    if (sessionId) msg.sessionId = sessionId;
    ws.send(JSON.stringify(msg));
  });
}

function sleep(ms) { return new Promise((r) => setTimeout(r, ms)); }

// 带超时的 CDP 调用，绝不无限挂起
function callT(call, method, params, sid, ms) {
  return Promise.race([
    call(method, params, sid),
    new Promise((_, rej) => setTimeout(() => rej(new Error('CDP_TIMEOUT@' + method)), ms || 15000)),
  ]);
}

const setupObserver = `(() => {
  window.__anchorHref = null;
  if (window.__ao) try { window.__ao.disconnect(); } catch(e){}
  window.__ao = new MutationObserver((muts) => {
    for (const m of muts) {
      for (const n of m.addedNodes) {
        if (n.tagName === 'A' && n.href) window.__anchorHref = n.href;
        else if (n.querySelector) { const a = n.querySelector('a'); if (a && a.href) window.__anchorHref = a.href; }
      }
    }
  });
  window.__ao.observe(document.body, { childList: true, subtree: true });
  return 'observer-ready';
})()`;

const clickExpr = (label) => `(() => {
  const label = ${JSON.stringify(label)};
  const all = Array.from(document.querySelectorAll('button, a, [role="button"], div, span'));
  let btns = all.filter(b => b.tagName === 'BUTTON' || b.tagName === 'A');
  let el = btns.find(b => ((b.innerText||b.textContent||'').trim().startsWith(label)) && b.offsetParent !== null);
  if (!el) el = all.find(b => ((b.innerText||b.textContent||'').trim().startsWith(label)) && b.offsetParent !== null);
  if (!el) return 'NO_BTN:' + label;
  el.click();
  return 'clicked:' + label;
})()`;

const fetchExpr = (href) => `(async () => {
  const to = new Promise((_, rej) => setTimeout(() => rej(new Error('FETCH_TIMEOUT')), 25000));
  try {
    const res = await Promise.race([fetch(${JSON.stringify(href)}), to]);
    const blob = await res.blob();
    const buf = await blob.arrayBuffer();
    const bytes = new Uint8Array(buf);
    let bin = '';
    for (let i = 0; i < bytes.byteLength; i++) bin += String.fromCharCode(bytes[i]);
    return { status: res.status, type: blob.type, size: blob.size, base64: btoa(bin) };
  } catch (e) { return { error: String(e) }; }
})()`;

function decodeB64ToBuf(b64) { return Buffer.from(b64, 'base64'); }

function sniffExt(buf) {
  const head = buf.slice(0, 16).toString('latin1');
  if (head.startsWith('%PDF')) return '.pdf';
  if (/^PK\x03\x04/.test(buf.slice(0, 4).toString('latin1'))) return '.zip';
  if (head.includes('<?xml') || head.trim().startsWith('<')) return '.xml';
  return '.bin';
}

function parseInvNo(url) {
  const m = url.match(/_(\d{20})_/);
  return m ? m[1] : ('inv' + Date.now());
}

async function pollHref(sid, call, timeoutMs) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    const h = await callT(call, 'Runtime.evaluate', { expression: 'window.__anchorHref', returnByValue: true }, sid, 8000);
    if (h.result && h.result.value) return h.result.value;
    await sleep(300);
  }
  return null;
}

async function main() {
  // ---- 经验门（被调方强制自检，fail-closed：不依赖调用方是否先 wake）----
  const { execSync } = require('child_process');
  const os = require('os');
  function deriveGateKeywords(urls) {
    const kw = ['invoice-fetch', '单标签'];
    const all = urls.map((u) => u.url).join(' ');
    if (/sichuan\.chinatax/.test(all)) kw.push('四川税务', 'sichuan');
    if (/jiangsu\.chinatax/.test(all)) kw.push('江苏税务', 'jiangsu');
    if (/17dz\.com/.test(all)) kw.push('17dz', '邮件交付');
    return kw;
  }
  const gateKeywords = deriveGateKeywords(urls);
  // 门禁校验：直接读 wake 已写入的门禁状态文件，复刻 flow_engine.verify_gate 判定
  // （fail-closed 语义完全不变：无状态文件 / 时间戳异常 / 过期 / 未通过 → 拒绝执行）。
  // 为何不 spawn python：本机沙箱限制 node 内 spawn 子进程（spawnSync cmd.exe/python EBUSY），
  // 而 verify_gate 本身就是只读该 JSON 状态文件，直读等价、零 spawn 依赖。
  // --gate-override 需调 python gate 重查并落 override，沙箱内不可用 → 显式报错，绝不静默放行。
  if (gateOverride) {
    log('[GATE BLOCKED] --gate-override 需调用 python gate 重查（沙箱内 node 无法 spawn 子进程）。');
    log('  请在本机执行: python ' + path.join(__dirname, '..', 'flow_engine.py') + ' gate --ctx-file <override.json>');
    process.exit(2);
  }
  {
    const gateStateFile = path.join(__dirname, '..', '.gate_state.json');
    let st = null;
    try { st = JSON.parse(fs.readFileSync(gateStateFile, 'utf-8')); } catch (_) { st = null; }
    if (!st) { log('[GATE BLOCKED] 无门禁状态文件（须先 flow_engine.py wake）'); process.exit(2); }
    let age = NaN;
    try { age = (Date.now() - new Date(String(st.ts).replace(' ', 'T')).getTime()) / 1000; } catch (_) {}
    if (!(age >= 0 && age <= 1800)) { log('[GATE BLOCKED] 门禁时间戳异常或已过期（age=' + Math.round(age) + 's > 1800s），须重新 wake'); process.exit(2); }
    if (!st.passed) { log('[GATE BLOCKED] 门禁未通过: ' + (st.detail || '')); process.exit(2); }
    log('[GATE] PASS（直读状态文件 age=' + Math.round(age) + 's）');
  }

  const guard = setTimeout(() => { log('[E] 整体超时（150s），强制退出'); process.exit(1); }, 150000);
  log('[start] 连接 Edge 调试端口 ' + port);
  const wsUrl = await getWsUrl();
  const ws = new WebSocket(wsUrl);
  const pending = {}; const idRef = { id: 0 };
  const call = makeCall(ws, pending, idRef);
  ws.onmessage = (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && pending[m.id]) {
      const p = pending[m.id];
      delete pending[m.id];
      m.error ? p.rej(new Error(JSON.stringify(m.error))) : p.res(m.result);
    }
  };
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = (e) => rej(new Error('WS: ' + e.message)); });
  log('[ws] 已连接');

  const t = await callT(call, 'Target.getTargets', {}, null, 10000);
  const pages = t.targetInfos.filter((x) => x.type === 'page');
  let page = pages.find((x) => {
    const u = x.url || '';
    return (u === 'about:blank' || u.startsWith('edge://newtab') || u === '') && !/hecom|cloud\./.test(u);
  });
  if (!page) page = pages.find((x) => !/hecom|cloud\./.test(x.url || ''));
  if (!page) throw new Error('无可用 page target，请先打开一个空白标签页');
  const sid = (await callT(call, 'Target.attachToTarget', { targetId: page.targetId, flatten: true }, null, 10000)).sessionId;
  await callT(call, 'Page.enable', {}, sid, 10000);
  log('[tab] 复用单标签 targetId=' + page.targetId + ' url=' + (page.url || ''));

  for (const item of urls) {
    const url = item.url;
    const invNo = item.invoice_no || parseInvNo(url);
    const is17 = /17dz\.com/.test(url);
    log('[nav] ' + url);
    await callT(call, 'Page.navigate', { url }, sid, 10000);
    await sleep(4500);

    await callT(call, 'Runtime.evaluate', { expression: setupObserver, returnByValue: true }, sid, 8000);

    // PDF
    await callT(call, 'Runtime.evaluate', { expression: 'window.__anchorHref=null', returnByValue: true }, sid, 8000);
    let r = await callT(call, 'Runtime.evaluate', { expression: clickExpr(is17 ? '下载 PDF' : 'PDF下载'), returnByValue: true }, sid, 8000);
    log('  PDF click:', r.result.value);
    let href = await pollHref(sid, call, 15000);
    log('  PDF href:', href);
    if (href) {
      const out = await callT(call, 'Runtime.evaluate', { expression: fetchExpr(href), returnByValue: true, awaitPromise: true }, sid, 40000);
      const v = out.result.value;
      if (v && v.base64) {
        const buf = decodeB64ToBuf(v.base64);
        const ext = sniffExt(buf);
        fs.writeFileSync(path.join(dir, invNo + ext), buf);
        log('  [PDF] saved', invNo + ext, buf.length, 'bytes', v.type);
      } else log('  [PDF] fetch FAIL', JSON.stringify(v));
    } else log('  [PDF] FAIL: 未捕获下载直链');

    // XML
    await callT(call, 'Runtime.evaluate', { expression: 'window.__anchorHref=null', returnByValue: true }, sid, 8000);
    r = await callT(call, 'Runtime.evaluate', { expression: clickExpr(is17 ? '下载 XML' : 'XML下载'), returnByValue: true }, sid, 8000);
    log('  XML click:', r.result.value);
    href = await pollHref(sid, call, 15000);
    log('  XML href:', href);
    if (href) {
      const out = await callT(call, 'Runtime.evaluate', { expression: fetchExpr(href), returnByValue: true, awaitPromise: true }, sid, 40000);
      const v = out.result.value;
      if (v && v.base64) {
        const buf = decodeB64ToBuf(v.base64);
        let ext = sniffExt(buf);
        if (ext === '.zip') ext = '.xml.zip'; // XML 实为 zip，落盘 .xml.zip 供后续 zipfile 解压
        fs.writeFileSync(path.join(dir, invNo + ext), buf);
        log('  [XML] saved', invNo + ext, buf.length, 'bytes', v.type);
      } else log('  [XML] fetch FAIL', JSON.stringify(v));
    } else log('  [XML] FAIL: 未捕获下载直链');
  }

  await callT(call, 'Page.navigate', { url: 'about:blank' }, sid, 8000);
  ws.close();
  clearTimeout(guard);
  log('[done] 单标签下载完成，全程仅 1 个标签');
  process.exit(0);
}

main().catch((e) => { log('[E]', e.message); process.exit(1); });
