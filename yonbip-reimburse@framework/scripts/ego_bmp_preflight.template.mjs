// @ego-gate {"action":"read"}
// 任务 0 号预检（模板）：打开 bmp 判断登录态；已登录→ LOGIN_OK，未登录→ handOff 请用户手动登录一次。
// 用法：复制到任务脚本目录，把 SPACE 改成与任务一致的 space 名（约定 yonbip-<docType>-<YYYYMMDD>），
//      用 `node ego_gate.mjs prep --space <SPACE> ...` 过门后 `node ego_gate.mjs run <本脚本>` 执行。
// 注意：本脚本不 task.finish（保持 space/page 给后续执行轮复用）；任务全部结束时再 task.finish({keep:[]})。
import { cfgGet, cfgDict } from "./runtime_config.mjs";
import { NavSession } from "./ego_nav.mjs";

const SPACE = "yonbip-<docType>-<YYYYMMDD>";
const URL = cfgGet("yonbip_url", "https://your.domain");

const entry = (await listTaskSpaces()).find((s) => s.name === SPACE);
const task = !entry
  ? await createTaskSpace(SPACE)
  : entry.ownership === "user"
    ? await claimTaskSpace(SPACE)
    : entry.ownership === "agentDelegatedToUser"
      ? await takeOverTaskSpace(SPACE)
      : await useTaskSpace(SPACE);
let page;
try {
  page = task.page("p1") || task.userPage();
} catch (e) {
  page = task.userPage();
}

try {
  const cur = String((await page.url()) || "");
  if (!cur.includes(cfgGet("yonbip_url", "https://your.domain"))) {
    await page.goto(URL);
    await new Promise((r) => setTimeout(r, 2500));
  }
  const nav = new NavSession(page, { space: SPACE });
  const st = await nav.currentPage();
  if (st.loginIframe || !st.inWorkbench) {
    await task.handOff();
    console.log(JSON.stringify({ login: "NEED_USER_LOGIN", hint: "请在 ego lite 窗口手动完成 bmp 登录一次后重跑本任务" }));
  } else if (st.loginPopup) {
    const r = await nav.handleLoginPopup();
    console.log(JSON.stringify({ login: r.login_ok ? "LOGIN_OK_POPUP_HANDLED" : "NEED_USER_CHECK", login_ok: r.login_ok }));
  } else {
    console.log(JSON.stringify({ login: st.loginOk ? "LOGIN_OK" : "NEED_USER_CHECK", login_ok: !!st.loginOk }));
  }
} catch (e) {
  console.log(JSON.stringify({ login: "ERROR", message: e && e.message ? e.message : String(e) }));
}
