// ego_invoice_fetch_lib.mjs — 输入 B 发票下载：ego-browser 通道（双轨主通道，2026-12-16 新增 / 18:42 实测修订）
//
// 双轨方案（Q13 C）：
//   主通道（本库）：ego-browser 打开交付链接 → 捕获/点击「PDF下载 / XML下载」→ download 事件 saveAs 或 page.fetch(url,{saveAs})
//   回退通道：原 Edge 9222 下载器（scripts/tools/sichuan-invoice-fetch.js / invoice-fetch.js / edge_headed_fetch.py）
//
// 实测（2026-12-16）：四川税务二维码交付页（/qrcode?cs=...&jrxt=EWMJF）页面含 BUTTON 文本
//   「PDF下载」「OFD下载」「XML下载」——直接按按钮文本点击即可触发下载。
//
// 用法：
//   import { downloadDeliveredInvoices } from "./ego_invoice_fetch_lib.mjs";
//   const r = await downloadDeliveredInvoices({ urls: [...], outDir: "D:/xxx" });
//   console.log(JSON.stringify(r, null, 2));

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const DEFAULT_BUTTONS = [
  { text: "PDF下载", ext: "pdf" },
  { text: "XML下载", ext: "xml" },
  { text: "OFD下载", ext: "ofd" },
  { text: "下载PDF", ext: "pdf" },
  { text: "下载XML", ext: "xml" },
];

export async function downloadDeliveredInvoices({
  urls,
  outDir,
  spaceName = "invoice-ego-download",
  buttons = DEFAULT_BUTTONS,
  downloadTimeoutMs = 12000,
  includeOfd = false,
} = {}) {
  if (!Array.isArray(urls) || !urls.length) throw new Error("urls 必填（交付链接数组）");
  if (!outDir) throw new Error("outDir 必填（落盘目录，绝对路径）");
  const fs = await import("node:fs/promises");
  const path = await import("node:path");
  await fs.mkdir(outDir, { recursive: true });

  const wanted = buttons.filter((b) => includeOfd || b.ext !== "ofd");
  const task = await createTaskSpace(spaceName);
  const page = task.page("p1");
  const result = { ok: true, outDir, items: [] };
  try {
    for (const url of urls) {
      const item = { url, files: [], notes: [] };
      try {
        await page.goto(url);
        // 等交付页渲染出按钮（SPA；最多等 12s）
        await page
          .waitForFunction(
            () => [...document.querySelectorAll("button,a,span")].some((e) => /PDF下载|XML下载|下载PDF|下载XML/.test((e.textContent || "").trim())),
            undefined,
            { timeout: 12000 },
          )
          .catch(() => {});
        await sleep(800);

        // 页面注入捕获器：点击后若动态插入 <a>/<iframe> 则记录其 href（旧经验：链接可能是动态插入的）
        await page.evaluate(() => {
          window.__egoCaptured = [];
          if (window.__egoObserverInstalled) return;
          window.__egoObserverInstalled = true;
          const cap = (href) => {
            if (href && !window.__egoCaptured.includes(href)) window.__egoCaptured.push(href);
          };
          try {
            new MutationObserver((muts) => {
              for (const m of muts) {
                for (const n of m.addedNodes || []) {
                  if (n.nodeType !== 1) continue;
                  const links = n.matches && n.matches("a[href],iframe[src]")
                    ? [n]
                    : [...(n.querySelectorAll ? n.querySelectorAll("a[href],iframe[src]") : [])];
                  for (const a of links) cap(a.href || a.src);
                }
              }
            }).observe(document.documentElement, { childList: true, subtree: true });
          } catch (e) {}
        });

        // 逐个按钮：先挂 download 事件监听 → 点击 → 等事件；事件没来则查捕获链接走 page.fetch(saveAs)
        for (const { text, ext } of wanted) {
          const clicked = await page
            .evaluate((label) => {
              const els = [...document.querySelectorAll("button,a,span,div")].filter((e) => {
                const t = (e.textContent || "").trim();
                const r = e.getBoundingClientRect();
                return t === label && r.width > 0 && r.height > 0;
              });
              if (!els.length) return 0;
              // 优先点最内层（span）并冒泡到 button
              const el = els[els.length - 1];
              el.click();
              try { el.dispatchEvent(new MouseEvent("click", { bubbles: true })); } catch (err) {}
              return els.length;
            }, text)
            .catch(() => 0);
          if (!clicked) continue;

          const dlPromise = page.waitForEvent("download", { timeout: downloadTimeoutMs }).catch(() => null);
          const dl = await dlPromise;
          if (dl && dl.saveAs) {
            const fp = path.join(outDir, `ego_${Date.now()}_${item.files.length + 1}.${ext}`);
            await dl.saveAs(fp);
            let savedPath = fp;
            // 四川税务「XML下载」实际下载的是 zip 包（内含 .xml），按文件头识别改扩展名
            try {
              const buf = await fs.readFile(fp);
              if (ext === "xml" && buf.length > 2 && buf[0] === 0x50 && buf[1] === 0x4b) {
                const zp = fp.replace(/\.xml$/i, ".zip");
                await fs.rename(fp, zp);
                savedPath = zp;
                item.notes.push("XML 下载为 zip 包（需解压取 .xml）");
              }
            } catch (e) { /* ignore */ }
            item.files.push(savedPath);
            item.notes.push(`download 事件：${text} → ${dl.suggestedFilename && dl.suggestedFilename ? dl.suggestedFilename() : path.basename(savedPath)}`);
            continue;
          }
          await sleep(1500);
          // 查捕获/页面链接
          const found = await page.evaluate(() => {
            const all = new Set(window.__egoCaptured || []);
            for (const a of document.querySelectorAll("a[href]")) all.add(a.href);
            return [...all].filter((h) => h && !h.startsWith("javascript:"));
          });
          let saved = false;
          for (const href of found) {
            const isTarget = /\.(pdf|xml)(\?|#|$)/i.test(href) || (ext === "xml" && /xml/i.test(href)) || /download|file|fj\?/i.test(href) || href.startsWith("blob:");
            if (!isTarget) continue;
            const fp = path.join(outDir, `ego_${Date.now()}_${item.files.length + 1}.${ext}`);
            try {
              const res = await page.fetch(href, { saveAs: fp, timeout: 30000 });
              if (res && res.ok) { item.files.push(fp); saved = true; break; }
              else item.notes.push(`fetch fail status=${res && res.status} ${href}`);
            } catch (e) {
              item.notes.push("fetch err " + (e && e.message ? e.message : e));
            }
          }
          if (!saved && !item.files.length) item.notes.push(`点击「${text}」未触发 download 事件且未捕获到可 fetch 链接`);
        }
        if (!item.files.length) item.notes.push("未下载到任何文件；若站点改版需补按钮文案/选择器，或回退 Edge 9222 下载器（sichuan-invoice-fetch.js / invoice-fetch.js / edge_headed_fetch.py）");
      } catch (e) {
        item.notes.push("page err " + (e && e.message ? e.message : e));
      }
      result.items.push(item);
    }
  } finally {
    await task.finish({ keep: [] });
  }
  return result;
}
