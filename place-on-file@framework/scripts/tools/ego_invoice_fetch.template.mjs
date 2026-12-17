// ego_invoice_fetch.template.mjs — ego-browser 下载输入B发票的调用模板
// 用法：复制本文件为本次任务的脚本（改 CONFIG 的 urls / outDir），
//       在 ego lite 运行时执行：
//         <NODE> <ego_gate路径> run <本脚本>   （归档技能直接运行）
//       或 bash: ego-browser nodejs -e "await import('file:///D:/.../ego_invoice_fetch_xxx.mjs')"
import { downloadDeliveredInvoices } from "./ego_invoice_fetch_lib.mjs";

const CONFIG = {
  urls: [
    // "https://dppt.sichuan.chinatax.gov.cn:8443/v/<token>",
  ],
  outDir: "<下载落盘目录>",
};

const r = await downloadDeliveredInvoices(CONFIG);
console.log(JSON.stringify(r, null, 2));
