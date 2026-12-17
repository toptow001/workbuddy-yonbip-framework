// ego_nav.mjs — 用友·固定点击流程函数套装（ego-browser 版，2026-12-16 重写）
//
// 取代原 nav_suite.py（Python + browser-harness 注入 helper）。
// 本模块是纯 ESM，不依赖 ego-browser 全局对象；调用方把 ego-browser 的 page 传入 NavSession。
//
// 用法（在 ego-browser nodejs 脚本中）：
//   import { NavSession, NAV_TARGETS } from "./ego_nav.mjs";
//   const nav = new NavSession(page);
//   await nav.to("物料出库单-WZ");
//
// 规则（沿用 §3.5 硬约束 11）：固定点击流程一律调 nav.to(...) 等套装方法，禁止在业务脚本里裸拼点击序列；
// 新目标必须先登记到 NAV_TARGETS（ego_gate.mjs 的 run 校验会检查登记与 currentPage 调用）。
import { cfgGet, cfgDict } from "./runtime_config.mjs";

export class NavError extends Error {
  constructor(msg) {
    super(msg);
    this.name = "NavError";
  }
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// NAV_TARGETS：与旧 nav_suite.py 同口径的数据注册表（system / from_context / steps）
// steps 每项 = [click_keyword, expect_desc, verify_js]；verify_js 必须返回真值，否则立即停下。
export const NAV_TARGETS = {
  "薪酬计提单": {
    system: "应付·计提",
    from_context: "workbench",
    steps: [
      ["财务云", "左侧出现『财务会计』分区入口",
        "(function(){return [...document.querySelectorAll('span.domain-item-text,.domain-item,[class*=domain]')].some(function(e){return e.textContent.trim().includes('财务会计');});})()"],
      ["财务会计", "出现『薪酬计提单』service-node",
        "(function(){return [...document.querySelectorAll('.service-node,[class*=service-node],span.new-node-name')].some(function(e){return e.textContent.includes('薪酬计提单');});})()"],
      ["薪酬计提单", "激活页签=薪酬计提单 且 .up-search 存在（进入查询列表）",
        "(function(){var t=[...document.querySelectorAll('#workbench-nav-container li.navLi--1i0SW')].find(function(li){return li.classList.contains('active')||li.getAttribute('aria-selected')==='true';});return !!t && t.textContent.includes('薪酬计提单') && !!document.querySelector('.up-search');})()"],
    ],
  },
  "薪酬付款单": {
    system: "应付·付款",
    from_context: "workbench",
    steps: [
      ["财务云", "左侧出现『财务会计』分区入口",
        "(function(){return [...document.querySelectorAll('span.domain-item-text,.domain-item,[class*=domain]')].some(function(e){return e.textContent.trim().includes('财务会计');});})()"],
      ["财务会计", "出现『薪酬付款单』service-node",
        "(function(){return [...document.querySelectorAll('.service-node,[class*=service-node],span.new-node-name')].some(function(e){return e.textContent.includes('薪酬付款单');});})()"],
      ["薪酬付款单", "激活页签=薪酬付款单 且 .up-search 存在（进入查询列表）",
        "(function(){var t=[...document.querySelectorAll('#workbench-nav-container li.navLi--1i0SW')].find(function(li){return li.classList.contains('active')||li.getAttribute('aria-selected')==='true';});return !!t && t.textContent.includes('薪酬付款单') && !!document.querySelector('.up-search');})()"],
    ],
  },
  "进入工作台": {
    system: "门户→工作台",
    from_context: "portal",
    steps: [
      ["个人工作台", "出现工作台容器(#workbench-nav-container 渲染)",
        "(function(){return !!document.querySelector('#workbench-nav-container');})()"],
    ],
  },
  "税金计提业务": {
    system: "税务管理·计提",
    from_context: "workbench",
    steps: [
      ["税务管理", "左侧出现『税金计提业务』service-node",
        "(function(){return [...document.querySelectorAll('.service-node, span.new-node-name')].some(function(e){return e.textContent.trim() === '税金计提业务';});})()"],
      ["税金计提业务", "激活页签=税金计提业务 且 .up-search 存在（进入查询列表）",
        "(function(){var t=[...document.querySelectorAll('#workbench-nav-container li.navLi--1i0SW')].find(function(li){return li.classList.contains('active')||li.getAttribute('aria-selected')==='true';});return !!t && t.textContent.includes('税金计提业务') && !!document.querySelector('.up-search');})()"],
    ],
  },
  "物料出库单-WZ": {
    system: "应付·出库",
    from_context: "workbench",
    steps: [
      ["物料出库单-WZ", "激活页签=物料出库单-WZ 且 .up-search 存在（进入查询列表）",
        "(function(){var t=[...document.querySelectorAll('#workbench-nav-container li.navLi--1i0SW')].find(function(li){return li.classList.contains('active')||li.getAttribute('aria-selected')==='true';});return !!t && t.textContent.indexOf('物料出库单-WZ')>=0 && !!document.querySelector('.up-search');})()"],
    ],
  },
  "税金支付业务": {
    system: "税务管理·支付",
    from_context: "workbench",
    steps: [
      ["税务管理", "左侧出现『税金支付业务』service-node",
        "(function(){return [...document.querySelectorAll('.service-node, span.new-node-name')].some(function(e){return e.textContent.trim() === '税金支付业务';});})()"],
      ["税金支付业务", "激活页签=税金支付业务 且 .up-search 存在（进入查询列表）",
        "(function(){var t=[...document.querySelectorAll('#workbench-nav-container li.navLi--1i0SW')].find(function(li){return li.classList.contains('active')||li.getAttribute('aria-selected')==='true';});return !!t && t.textContent.includes('税金支付业务') && !!document.querySelector('.up-search');})()"],
    ],
  },
};

const CURRENT_PAGE_JS = `(function(){
  try {
    var tabs = [...document.querySelectorAll('#workbench-nav-container li.navLi--1i0SW')];
    var active = tabs.find(function(li){return li.classList.contains('active')||li.getAttribute('aria-selected')==='true';});
    var popup = [...document.querySelectorAll('LABEL.wui-radio,label.wui-radio')].find(function(e){return e.textContent.includes('登录并保留其他用户');});
    var body = document.body ? document.body.innerText : '';
    return JSON.stringify({
      navCount: tabs.length,
      active: active ? active.textContent.trim() : '',
      inWorkbench: (tabs.length > 0) || !!document.querySelector('#workbench-nav-container'),
      loginPopup: !!popup,
      loginIframe: !!document.querySelector('#yonbip_login_id'),
      loginOk: new RegExp(cfgGet("user_name", "报销人")).test(body) && !document.querySelector('iframe#yonbip_login_id'),
      hasSearch: !!document.querySelector('.up-search'),
      url: location.href
    });
  } catch(e) { return JSON.stringify({error:String(e)}); }
})()`;

function parseJ(s) {
  try { return JSON.parse(s); } catch { return { raw: s }; }
}
const truthy = (v) => v === true || ["true", "True", "1"].includes(String(v));

export class NavSession {
  constructor(page, { url = cfgGet("yonbip_url", "https://your.domain"), space = "" } = {}) {
    this.page = page;
    this.defaultUrl = url;
    this.spaceName = space;
  }

  async js(code) {
    return this.page.evaluate(code);
  }

  // ---- 运行审计（ego_gate.mjs run 会读取该文件校验「声明 vs 实际」，2026-12-16 改进） ----
  async _audit(action, data = {}) {
    try {
      const fs = await import("node:fs/promises");
      const url = new URL("./.ego_run_audit.jsonl", import.meta.url);
      await fs.appendFile(url, JSON.stringify({ ts: new Date().toISOString(), space: this.spaceName, action, ...data }) + "\n");
    } catch (e) { /* 审计写入失败不阻断页面操作；gate 会以「缺审计」提示 */ }
  }

  // ---- 行数统计（兼容 tbody 表格 / fixed-data-table 虚拟表格；排除表头） ----
  async countRows() {
    const n = await this.page.evaluate(`(function(){
      var t=document.querySelector('tbody');
      if(t){ return t.querySelectorAll('tr:not(:first-child)').length; }
      var rn=document.querySelectorAll('.rowNo');
      if(rn.length){ return rn.length; }
      var w=document.querySelectorAll('.fixedDataTableRowLayout_rowWrapper');
      if(w.length){ return Math.max(w.length-1, 0); }
      return -1;
    })()`);
    const num = Number(n);
    return Number.isFinite(num) ? num : -1;
  }

  // ---- C1 列表查询（运行时包装）：点查询 → 等列表 → 统计行数 → 写审计 ----
  async query({ waitMs = 2500, verifyRowCount = true } = {}) {
    const click = await this.clickSearch();
    await sleep(waitMs);
    const rowCount = await this.countRows();
    const ok = (click === "ok" || click === "ok_hidden") && rowCount >= 0;
    await this._audit("query", { click, rowCount, verifyRowCount });
    return { ok, click, rowCount };
  }

  // ---------- 页面身份（R-EG-002：状态获取内嵌于操作） ----------
  async currentPage() {
    return parseJ(await this.js(CURRENT_PAGE_JS));
  }

  // ---------- 通用文本点击（JS click，禁坐标） ----------
  async clickText(kw) {
    const r = await this.page.evaluate((kw) => {
      const sels = ['.service-node', 'span.new-node-name', 'span.domain-item-text', '.domain-item',
        '[class*=service-node]', 'li', 'a', 'div'];
      let t = null;
      for (const s of sels) {
        t = [...document.querySelectorAll(s)].find((e) => e.textContent.trim().includes(kw));
        if (t) break;
      }
      if (!t) return 'NO:' + kw;
      t.click();
      try { t.dispatchEvent(new MouseEvent('click', { bubbles: true })); } catch (e) {}
      return 'OK';
    }, kw);
    await sleep(1000);
    return r;
  }

  async ensureSidebarOpen() {
    const r = await this.js(`(function(){
      if([...document.querySelectorAll('span.domain-item-text,.domain-item,[class*=domain]')].some(function(e){return e.textContent.trim().includes('财务云');})) return 'already';
      var w=document.querySelector('div.menuWrap--3oJM8 div.svgWrap--1_Qqn')||document.querySelector('div.menuWrap--3oJM8');
      if(!w) return 'no_wrap';
      w.click(); try{w.dispatchEvent(new MouseEvent('click',{bubbles:true}));}catch(e){}
      return 'opened';
    })()`);
    if (r === "opened") await sleep(1200);
    return r;
  }

  async enterWorkbenchIfNeeded() {
    const p = await this.currentPage();
    if (p.inWorkbench) return p;
    const spec = NAV_TARGETS["进入工作台"];
    if (!spec) throw new NavError("未登记『进入工作台』入口，禁止裸点猜测门户入口。");
    for (const [kw, desc, verifyJs] of spec.steps) {
      await this.ensureSidebarOpen();
      await this.clickText(kw);
      await sleep(800);
      const ok = await this.js(verifyJs);
      if (!truthy(ok)) throw new NavError(`进入工作台步[${kw}]未达预期：${desc}。停下，不裸点其它入口。`);
    }
    return this.currentPage();
  }

  // ---------- 登录弹窗处置（多端登录提示） ----------
  async handleLoginPopup() {
    const st = await this.currentPage();
    if (!st.loginPopup) return { popup_seen: "否", popup_handled: "否", login_ok: !!st.loginOk };
    await this.js(`(function(){
      var r=[...document.querySelectorAll('LABEL.wui-radio,label.wui-radio')].find(function(e){return e.textContent.includes('登录并保留其他用户');});
      if(r){r.click();try{r.dispatchEvent(new MouseEvent('click',{bubbles:true}));}catch(e){}}
    })()`);
    await sleep(700);
    await this.js(`(function(){
      var b=[...document.querySelectorAll('BUTTON.wui-button,button.wui-button')].find(function(e){return e.textContent.trim()==='确定';});
      if(b){b.click();try{b.dispatchEvent(new MouseEvent('click',{bubbles:true}));}catch(e){}}
    })()`);
    await sleep(2500);
    const st2 = await this.currentPage();
    return { popup_seen: "是", popup_handled: "是", login_ok: !!st2.loginOk };
  }

  // ---------- 打开 bmp 并登录（幂等） ----------
  async login(url = this.defaultUrl) {
    const cur = String(await this.page.url?.() || "");
    if (!cur.includes(cfgGet("yonbip_url", "https://your.domain"))) {
      await this.page.goto(url);
      await sleep(2500);
    }
    let ready = "";
    for (let i = 0; i < 15; i++) {
      const r0 = parseJ(await this.js(`(function(){
        return JSON.stringify({iframe: !!document.querySelector('#yonbip_login_id'), wb: !!document.querySelector('#workbench-nav-container')});
      })()`));
      if (r0.wb && !r0.iframe) { ready = "logged"; break; }
      if (r0.iframe) { ready = "login"; break; }
      await sleep(1000);
    }
    if (ready === "logged") {
      const st = await this.currentPage();
      if (st.loginPopup) {
        const r = await this.handleLoginPopup();
        if (r.login_ok) return r;
      } else if (st.loginOk) {
        return { popup_seen: "否", popup_handled: "否", login_ok: true };
      }
      return { popup_seen: "否", popup_handled: "否", login_ok: !!st.loginOk };
    }
    if (!ready) throw new NavError("login_bmp: 打开 bmp 后 15s 内既无登录 iframe 也无工作台（页面未就绪），停手排查。");

    const LOGIN_JS = `(function(){
      var f=document.querySelector('#yonbip_login_id');
      if(!f) return 'null';
      var d=f.contentDocument||f.contentWindow.document;
      var u=d.querySelector('#username'), p=d.querySelector('#password');
      return JSON.stringify({u:u?u.value:'', plen:p?((p.value||'').length):-1, hasBtn:!!d.querySelector('#submit_btn_login')});
    })()`;
    const focusJs = `(function(){
      var f=document.querySelector('#yonbip_login_id'); if(!f) return 0;
      var d=f.contentDocument||f.contentWindow.document; var u=d.querySelector('#username');
      if(!u) return 0; u.focus(); u.click(); return 1;
    })()`;
    const submitJs = `(function(){
      var f=document.querySelector('#yonbip_login_id'); if(!f) return 0;
      var d=f.contentDocument||f.contentWindow.document; var b=d.querySelector('#submit_btn_login');
      if(!b) return 0; b.click(); return 1;
    })()`;

    let info = {};
    for (let i = 0; i < 10; i++) {
      const raw = await this.js(LOGIN_JS);
      if (raw && String(raw) !== "null") { info = parseJ(String(raw)); break; }
      await sleep(1000);
    }
    if (!info.u && !info.hasBtn) throw new NavError("login_bmp: 既未登录也未发现登录 iframe #yonbip_login_id，停止排查。");

    if (!info.u || info.plen <= 0) {
      await this.js(focusJs);
      await sleep(400);
      for (let attempt = 0; attempt < 2; attempt++) {
        await this.page.keyboard.press("ArrowDown");
        await sleep(900);
        await this.page.keyboard.press("Enter");
        await sleep(900);
        const raw = await this.js(LOGIN_JS);
        info = raw && String(raw) !== "null" ? parseJ(String(raw)) : {};
        if (info.u && info.plen > 0) break;
      }
    }
    if (!info.u || info.plen <= 0) {
      throw new NavError("login_bmp: 账号/密码为空且自动填充未成功（ego lite 未存 bmp 凭据或建议列表未选中）。请在 ego lite 登录框手动输入一次密码后重跑；禁止 JS 赋 value/猜密码。");
    }
    await this.js(submitJs);
    let gone = false;
    for (let i = 0; i < 25; i++) {
      await sleep(1000);
      const v = await this.js("!document.querySelector('#yonbip_login_id')");
      if (truthy(v)) { gone = true; break; }
    }
    if (!gone) throw new NavError("login_bmp: 点登录后 25 秒登录框仍在（密码错/需验证码/账号选择？），停下手动处理。");
    const r = await this.handleLoginPopup();
    if (!r.login_ok) {
      await sleep(2000);
      const st = await this.currentPage();
      r.login_ok = !!st.loginOk;
    }
    return r;
  }

  // ---------- 主入口：导航到目标 ----------
  async ensureOnPage(target) {
    const r = await this.currentPage();
    if (r.active === target) {
      console.log(`[NAV_ENSURE] 已在目标页：${target}，跳过导航`);
      await this._audit("nav.to", { target, active: r.active, skipped: true });
      return r;
    }
    console.log(`[NAV_ENSURE] 当前页=${JSON.stringify(r.active)} ≠ ${JSON.stringify(target)}，开始导航...`);
    return this.to(target);
  }

  async to(target) {
    const spec = NAV_TARGETS[target];
    if (!spec) throw new NavError(`未登记导航目标 ${JSON.stringify(target)}。固定点击流程必须先在 NAV_TARGETS 登记正解，禁止裸点击瞎探。`);
    await this.enterWorkbenchIfNeeded();
    for (const [kw, desc, verifyJs] of spec.steps) {
      await this.ensureSidebarOpen();
      await this.clickText(kw);
      let ok = false;
      const t0 = Date.now();
      try {
        // 优先 page.waitForFunction：单次 RPC 等待（替代 0.5s×24 次 evaluate 轮询）
        const fn = new Function("return (" + verifyJs + ")()");
        await this.page.waitForFunction(fn, undefined, { timeout: 12000 });
        ok = true;
      } catch (e) {
        // waitForFunction 立即报错（不支持/序列化失败）→ 退回短轮询；否则按超时失败处理
        if (Date.now() - t0 < 4000) {
          for (let i = 0; i < 24; i++) {
            await sleep(500);
            try { const v = await this.js(verifyJs); if (truthy(v)) { ok = true; break; } } catch (err) { /* ignore */ }
          }
        }
      }
      if (!ok) throw new NavError(`导航步[${kw}]未达预期：${desc}。停下，不链式盲点。`);
    }
    const fin = await this.currentPage();
    await this._audit("nav.to", { target, active: fin.active });
    return fin;
  }

  // ---------- C2 日期范围 widen（每步 fail-hard） ----------
  async widenDate(start, end) {
    const onSearch = await this.js("(function(){return !!document.querySelector('.up-search');})()");
    if (!truthy(onSearch)) throw new NavError("widen_date 前置失败：当前不在查询列表页（缺 .up-search），禁止盲填日期。先 nav.to 进列表。");
    const more = await this.js(`(function(){
      var el=document.querySelector('[fieldid$="billDate|dropdownButton"]');
      if(!el) return 'NO_MORE';
      var inp=el.querySelector('input[type=radio]');
      if(!inp) return 'NO_RADIO';
      inp.click();
      return 'OK';
    })()`);
    if (String(more) !== "OK") throw new NavError("widen_date 步1失败：找不到『更多』radio（fieldid$=billDate|dropdownButton）。停下，不盲填。");
    await sleep(1600);
    const appeared = parseJ(await this.js(`(function(){
      var s = !!document.querySelector('[fieldid$="billDate|0_start_input"]');
      var e = !!document.querySelector('[fieldid$="billDate|0_end_input"]');
      var pop = !!(document.querySelector('.wui-picker-dropdown, .wui-picker-panel-has-range, .basic-predicate-data-picker')
                   || document.querySelector('[class*=picker]') && document.querySelector('[class*=picker]').offsetParent !== null);
      return JSON.stringify({startInput:s, endInput:e, popoverOpen:pop});
    })()`));
    if (!(appeared.startInput && appeared.endInput && appeared.popoverOpen)) {
      throw new NavError(`widen_date 步2失败：日历未成功展开。startInput=${appeared.startInput} endInput=${appeared.endInput} popoverOpen=${appeared.popoverOpen}。停下。`);
    }
    const preset = await this.tryPresetDate(start, end);
    if (preset) {
      await sleep(800);
      const res = await this.verifyWidenResult(start, end);
      await this._audit("datePreset", { start, end, preset });
      return res;
    }
    // 4) 写起止框：页面日期输入框是 readonly 的 React 受控组件，page.fill 会报 "element is read only"；
    //    必须在同一次 evaluate 内一起写两个框（原生 value setter + input/change 事件），
    //    分开写会被 React 重渲染把先写的值冲掉（2026-12-16 ego 实测）
    const setRes = await this.page.evaluate(`(function(){
      function setOne(sel, val){
        var el=document.querySelector(sel); if(!el) return 'NO_EL';
        try {
          var proto = el.tagName==='TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
          var setter = Object.getOwnPropertyDescriptor(proto,'value').set;
          el.focus();
          setter.call(el, val);
          el.dispatchEvent(new Event('input',{bubbles:true}));
          el.dispatchEvent(new Event('change',{bubbles:true}));
          return 'OK';
        } catch(e){ return 'ERR:'+e; }
      }
      var a=setOne('[fieldid$="billDate|0_start_input"]', ${JSON.stringify(start)});
      var b=setOne('[fieldid$="billDate|0_end_input"]', ${JSON.stringify(end)});
      return JSON.stringify({start:a, end:b});
    })()`);
    const sr = parseJ(String(setRes));
    if (sr.start !== "OK" || sr.end !== "OK") throw new NavError(`widen_date 步4失败：写入异常 start=${sr.start} end=${sr.end}。停下。`);
    await sleep(500);
    const gotS = await this.js(`(function(){var el=document.querySelector('[fieldid$="billDate|0_start_input"]');return el?el.value:'';})()`);
    const gotE = await this.js(`(function(){var el=document.querySelector('[fieldid$="billDate|0_end_input"]');return el?el.value:'';})()`);
    if (String(gotS) !== start || String(gotE) !== end) {
      throw new NavError(`widen_date 步4失败：填后值 start=${JSON.stringify(gotS)} end=${JSON.stringify(gotE)}（期望 ${start}~${end}）。停下。`);
    }
    // 5) 点页面空白处收起日历（不用 Esc：Esc 会撤销日历输入导致值清空，2026-12-16 实测）
    await this.js(`(function(){ try{ document.body.click(); }catch(e){} })()`);
    await sleep(600);
    const res = await this.verifyWidenResult(start, end);
    await this._audit("widenDate", { start, end });
    return res;
  }

  async tryPresetDate(start, end) {
    const pset = parseJ(await this.js(`(function(){
      var btns=[...document.querySelectorAll('label.wui-radio-button, span.wui-picker-shortcut')];
      var spans=[...document.querySelectorAll('span')].filter(function(s){
        return /\\d{4}年/.test(s.textContent) || /天|周|月|年/.test(s.textContent);
      });
      return JSON.stringify([...new Set([...btns,...spans].map(function(e){return (e.textContent||'').trim();}))]);
    })()`));
    if (!Array.isArray(pset)) return null;
    // 2026-12-16 修复：只有在「预设算出的区间 == 请求区间」时才用预设（旧逻辑见存在即点，会把自定义区间冲掉）
    const pad = (n) => String(n).padStart(2, "0");
    const fmt = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
    const today = new Date();
    const addDays = (n) => { const d = new Date(today); d.setDate(d.getDate() + n); return fmt(d); };
    const cand = [
      ["今天", fmt(today), fmt(today)],
      ["昨天", addDays(-1), addDays(-1)],
      ["近7天", addDays(-6), fmt(today)],
      ["近30天", addDays(-29), fmt(today)],
      ["近90天", addDays(-89), fmt(today)],
      ["近180天", addDays(-179), fmt(today)],
      ["近360天", addDays(-359), fmt(today)],
      ["本年", `${today.getFullYear()}-01-01`, fmt(today)],
    ];
    for (const [label, ps, pe] of cand) {
      if (ps !== start || pe !== end) continue;
      if (!pset.includes(label)) continue;
      const clicked = await this.page.evaluate((label) => {
        const hit = [...document.querySelectorAll('label.wui-radio-button, span')].find((e) => (e.textContent || "").trim() === label);
        if (!hit) return 'NO_HIT';
        hit.click();
        try { hit.dispatchEvent(new MouseEvent('click', { bubbles: true })); } catch (e) {}
        return 'OK:' + label;
      }, label);
      if (String(clicked).startsWith("OK")) return label;
    }
    return null;
  }

  async verifyWidenResult(start, end) {
    const c = parseJ(await this.js(`(function(){
      var s=document.querySelector('[fieldid$="billDate|0_start_input"]');
      var e=document.querySelector('[fieldid$="billDate|0_end_input"]');
      var cond='';
      try{
        var all=[...document.querySelectorAll('span,div,label')];
        var n=all.find(function(x){return !x.children.length && /单据日期/.test(x.textContent);});
        cond=n?n.textContent.trim():'';
      }catch(err){}
      return JSON.stringify({start:s?s.value:'', end:e?e.value:'', cond:cond});
    })()`));
    if (c.start !== start || c.end !== end) {
      throw new NavError(`widen_date 核对失败：实际 start=${JSON.stringify(c.start)} end=${JSON.stringify(c.end)}（期望 ${start}~${end}）。停下。`);
    }
    return `widen_date OK: ${start} ~ ${end} (已选条件:${c.cond || ""})`;
  }

  // ---------- 状态筛选标签 ----------
  async selectVerifyState(code) {
    const r = await this.js(`(function(){
      var el=document.querySelector('[fieldid$="verifyState|${code}"]'); if(!el) return 'NO';
      el.click(); try{el.dispatchEvent(new MouseEvent('click',{bubbles:true}));}catch(e){}
      return 'ok';
    })()`);
    await sleep(800);
    return r;
  }

  // ---------- C1 列表查询（放大镜，须筛可见实例） ----------
  async clickSearch() {
    const r = await this.js(`(function(){
      var bs=[...document.querySelectorAll('.up-search')].filter(function(b){var rc=b.getBoundingClientRect();return rc.width>0&&rc.height>0&&rc.top>0;});
      if(bs.length){bs[0].click();return 'ok';}
      var b=document.querySelector('.up-search'); if(b){b.click();return 'ok_hidden';} return 'NO';
    })()`);
    await sleep(2500);
    return r;
  }
}
