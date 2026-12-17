/**
 * invoice-fetch.js — 发票交付页抓链 + 下载工具（归档技能 tool-vault #2）
 *
 * 用途：打开税务交付链接 → 从页面 Vuex store（localStorage.state.invoicePreviewData.invoiceSimpleVo）
 *       读取 PDF/XML/OFD 直链 → 可选 curl 落盘。一次访问拿全，无需点击模拟。
 * 调用：node invoice-fetch.js "<交付链接>" [--dir <落盘目录>] [--port 9222]
 * 依赖：Node 22 原生 WebSocket + fetch（无 npm 依赖）；已启动 Edge 调试端口。
 * 已知坑：
 *   - Edge 未带 --remote-allow-origins 时 Python websocket 连接 403；Node 原生 WS 不发送 Origin 头可绕过；
 *   - 调试端口可能仅监听 IPv6（如 [::1]:18080），脚本自动尝试 IPv4 → IPv6。
 */
'use strict';
const { spawn, execSync } = require('child_process');
const fs = require('fs');
const path = require('path');

const argv = process.argv.slice(2);
const url = argv[0];
let dir = null, port = 9222;
for (let i = 1; i < argv.length; i++) {
  if (argv[i] === '--dir') dir = argv[++i];
  else if (argv[i] === '--port') port = parseInt(argv[++i], 10);
}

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

function dl(url, out) {
  return new Promise((res) => {
    const c = spawn('curl', ['-s', '--max-time', '30', url, '-o', out]);
    c.on('close', (code) => { console.log(`[dl] ${code === 0 ? 'OK' : 'FAIL'} ${out} (${code})`); res(code === 0 ? 0 : 1); });
  });
}

function checkGate() {
  // 改为只读 verify_gate（读 wake 已写入的 .gate_state.json），不再重复 grep 经验库
  const skillDir = require('path').resolve(__dirname, '../..');
  const gateCmd = `python "${path.join(skillDir, 'scripts', 'flow_engine.py')}" verify_gate --ctx "{}"`;
  try {
    const gateResult = execSync(gateCmd, { encoding: 'utf-8', stdio: ['pipe', 'pipe', 'pipe'] });
    console.log('[GATE]', gateResult.trim());
    if (gateResult.includes('"ok": false') || gateResult.includes('BLOCK')) {
      console.error('[GATE BLOCKED]', gateResult);
      process.exit(2);
    }
  } catch (e) {
    console.error('[GATE ERROR] 经验门未通过或缺失（须先运行 wake）：', e.message);
    process.exit(2);
  }
}

function onFailureCheck(keywords, exitCode) {
  if (exitCode !== 0) {
    const skillDir = require('path').resolve(__dirname, '../..');
    try {
      execSync(
        `python "${path.join(skillDir, 'scripts', 'on_failure_check.py')}" --keywords "${keywords.join(',')}" --error "exit ${exitCode}"`,
        { stdio: 'inherit' }
      );
    } catch (e) { /* 经验查询失败不影响主流程 */ }
  }
}

async function main() {
  if (!url) { console.error('[E] 用法: node invoice-fetch.js "<交付链接>" [--dir <落盘目录>] [--port 9222]'); process.exit(1); }

  // 门禁自检：读 wake 已写入的门禁状态（verify_gate 只读，不重查）
  checkGate();

  let exitCode = 0;
  try {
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

    const t = await call('Target.getTargets');
    const page = t.targetInfos.find((x) => x.type === 'page');
    if (!page) { throw new Error('无 page target'); }
    const sid = (await call('Target.attachToTarget', { targetId: page.targetId, flatten: true })).sessionId;

    await call('Page.enable', {}, sid);
    await call('Page.navigate', { url }, sid);
    await new Promise((r) => setTimeout(r, 6000));

    const expr = `(function(){ try {
      const s = JSON.parse(localStorage.getItem('state')||'{}');
      const d = (s.invoicePreviewData||{}); const v = d.invoiceSimpleVo||{};
      return JSON.stringify({ fphm: v.fphm, saleName: v.saleName, buyername: v.buyername,
        invoiceDate: v.invoiceDate, orderTotal: v.orderTotal,
        pdf: v.url, xml: v.xmlUrl, ofd: v.ofdDownloadUrl });
    } catch(e){ return 'ERR ' + e.message; } })()`;
    const r = await call('Runtime.evaluate', { expression: expr, returnByValue: true }, sid);
    const out = r.result.value;
    console.log(out);

    if (dir && !out.startsWith('ERR')) {
      const meta = JSON.parse(out);
      fs.mkdirSync(dir, { recursive: true });
      const prefix = meta.fphm || 'inv';
      const jobs = [];
      if (meta.pdf) jobs.push(['pdf', meta.pdf, path.join(dir, prefix + '.pdf')]);
      if (meta.xml) jobs.push(['xml', meta.xml, path.join(dir, prefix + '.xml')]);
      if (meta.ofd && !jobs.length) jobs.push(['ofd', meta.ofd, path.join(dir, prefix + '.ofd')]);
      for (const [k, u, fp] of jobs) {
        const code = await dl(u, fp);
        if (code !== 0) {
          console.error(`[FAIL] ${k} 下载失败`);
          exitCode = 1;
        }
      }
    } else if (out.startsWith('ERR')) {
      console.error('[E] 页面数据读取失败:', out);
      exitCode = 1;
    }
  } catch (e) {
    console.error('[E]', e.message);
    exitCode = 1;
  }

  // 失败时自动查经验（红线 #9）
  onFailureCheck(gateKeywords.length > 0 ? gateKeywords : ['诺诺', 'nnfp'], exitCode);
  process.exit(exitCode);
}

main().catch((e) => { console.error('[E]', e.message); process.exit(1); });
