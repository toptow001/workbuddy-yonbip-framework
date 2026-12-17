# 工具资产注册表（tool-vault）

> **定位**：归档流程中沉淀的**可复用工具**统一注册表 + **择优选择规则**。目的：归档中临时创建的工具（下载脚本、解码脚本等）**固化进技能、登记在案**，后续直接复用，**避免每次归档重复创建**。
> 读取时机：P2 识别/下载前（择优选择工具）；P5 学习审计发现「工具类信号」时（归纳入库）。
> 关联：工具实体 `scripts/tools/`；下载流程细则 `invoice-download.md`；学习引擎 `self-learning-guide.md`（工具归纳见 §7）。

---

## 一、已注册工具

### 1. `qr-decode.py` — 二维码解码（OpenCV 主）
- **路径**：`scripts/tools/qr-decode.py`
- **用途**：从二维码交付图片解码出短链 / 交付链接
- **适用场景**：输入 B 二维码图片；**微信 JPEG 压缩糊化图**（jsqr/BarcodeDetector 会失败）
- **依赖**：python + `opencv-python` + `numpy`（**须用装有 cv2 的解释器**：`<WORKBUDDY_HOME>/binaries/python/envs/default/Scripts/python.exe`（venv default，cv2 5.0.0 已装）；`binaries/python/versions/3.13.12/python.exe` 无 cv2、`3.13.12.old.26392` 不存在，均勿用）
- **调用**：`python <WORKBUDDY_HOME>/skills/place-on-file/scripts/tools/qr-decode.py <图片路径>`
- **已知坑**：jsqr / 浏览器 BarcodeDetector 对 JPEG 压缩糊化图失效（FE-20260803）；OpenCV `QRCodeDetector.detectAndDecode` 直接识别最稳，失败自动走灰度 → 多尺度+CLAHE+Otsu → 反色 链
- **择优**：清晰图 → jsqr 快路径；糊化图 → 本工具

### 2. `invoice-fetch.js` — 发票交付页抓链 + 下载（Node CDP）
- **路径**：`scripts/tools/invoice-fetch.js`
- **用途**：打开税务交付链接 → 从页面 **Vuex store**（`localStorage.state.invoicePreviewData.invoiceSimpleVo`）读取 PDF/XML 直链 → 可选 curl 落盘
- **适用场景**：⚠️ **仅诺诺平台**（`nnfp.jss.com.cn` 等）Vuex 直链；一次访问拿全直链，无需点击模拟
- **⚠️ 不适用**：**四川税务二维码交付页（`dppt.sichuan.chinatax.gov.cn:8443/v/<token>`）页面无 Vuex store**，用本工具只会静默失败 → 必须改用 #5 `sichuan-invoice-fetch.js`（MutationObserver + 单标签）
- **依赖**：Node 22 原生 WebSocket + fetch（无 npm 依赖）；已启动 Edge 调试端口
- **调用**：`node <WORKBUDDY_HOME>/skills/place-on-file/scripts/tools/invoice-fetch.js "<交付链接>" [--dir <落盘目录>] [--port 9222]`
- **已知坑**：Edge 未带 `--remote-allow-origins` 时 Python websocket 连接 403，Node 原生 WS（不发送 Origin 头）可绕过；端口可能仅监听 IPv6（如 `[::1]:18080`），脚本自动尝试 IPv4→IPv6
- **择优**：诺诺平台优先本工具（Vuex 直链最快最稳）；四川税务 → 用 #5；无浏览器时退化为「短链展开 + API 探测」

### 3. `archive_table.py` — 台账录入（既有）
- **路径**：`<WORKBUDDY_HOME>/skills/place-on-file/scripts/archive_table.py`（本技能本地独立副本）
- **用途**：归档落库 `archive` / 批量 `batch` / 格式基线 `init`；实时读表适配格式
- **调用**：`python <WORKBUDDY_HOME>/skills/place-on-file/scripts/archive_table.py batch --data '<json>'`

### 4. `flow_engine.py` — 归档流程阶段触发锚点
- **路径**：`<WORKBUDDY_HOME>/skills/place-on-file/scripts/flow_engine.py`
- **用途**：把 P0→P5 每个阶段结束后的强制动作变成可核验的函数调用，缺调用即执行错误
- **适用场景**：任何归档任务；特别是会话开始/恢复（0 号动作）、落库后、清理前、任务收尾
- **依赖**：Python 标准库，无第三方依赖
- **调用**：`python <WORKBUDDY_HOME>/skills/place-on-file/scripts/flow_engine.py <trigger> --ctx '<json>'`
- **已知坑**：`ctx` 字段需与触发器约定一致；`on_files_placed` 会实际校验目标路径存在性
- **择优**：流程强制触发器，无备选

### 6. `verify_material_receipts.py` — 材料供应商入库单/出库单不含税金额两方核对（P5.5 自动）
- **路径**：`<WORKBUDDY_HOME>/skills/place-on-file/scripts/verify_material_receipts.py`
- **用途**：归档材料供应商发票后，对当月全部材料供应商做「发票不含税 vs 入库单无税」「发票不含税 vs 出库单无税」两方比对，输出 Markdown 核对报告；差异单元格内标注 `差¥X.XX`（带正负号、2 位小数）
- **适用场景**：P5.5 自动触发（落位含 `入库单` 的材料供应商归档后）；或用户指令「核查某月供应商科目入库单出库单不含税」整月口径；也可 `--supplier <结算名>` 单户补核
- **依赖**：Python 标准库 + `PyMuPDF`（`fitz`，已装于 `3.13.12.old.26392`）；无网络/无浏览器
- **输入**：`--month <月>`（文件夹名如 `八月`）、`--root <<归档根>根>`（默认 `<DESKTOP>/<归档根>`）、`--supplier <结算名>`（可选过滤）、`--out <报告.md>`（可选落盘）
- **调用**：`python <WORKBUDDY_HOME>/skills/place-on-file/scripts/verify_material_receipts.py --month 八月 --out "<DESKTOP>/<归档根>/报表/8月供应商入库出库不含税核对.md"`
- **口径**：发票不含税取自 XML `TotalAmWithoutTax`；入库/出库无税 = 各页「合计」行「无税金额」求和（以合计行为准，不依赖逐行加总）；出库单取 `0出库/{结算}/` 下全部 `*出库单*.pdf` 求和；配对先按文件夹名、回退按销售方=分供方名称
- **已知坑**：① 钢材/水电版式逐行抽取偶发偏差，但报告金额取「合计行」且与发票吻合，故仅标「抽取质量」不影响结论；② `0出库/{结算}/` 可能含多张跨期/科研出库单，已全部求和并在备注标「含 N 张待核」；③ 入库单/出库单若为扫描件（无文字层）标「需 OCR」，不强行核验；④ 发票 vs 入库「差异」为强信号须人工核对，发票 vs 出库「差异」多为出库跨期/科研属正常差异；⑤ 单元格仅两向（不再比对入库 vs 出库）
- **择优**：材料供应商归档后核验唯一工具，无备选；非材料供应商（无入库单）不触发

### 5. `sichuan-invoice-fetch.js` — 四川税务/17dz 单标签下载（R-POF-001）
- **路径**：`scripts/tools/sichuan-invoice-fetch.js`
- **用途**：针对四川税务二维码交付页（`dppt.sichuan.chinatax.gov.cn:8443/v/<token>`），**全程单标签页**（R-POF-001）逐张跳转，注入 `MutationObserver` 监听 `<a>` 取 PDF/XML 直链，页面内 `fetch` 取回 base64 落盘
- **适用场景**：⚠️ **四川税务交付页 + 17dz 邮件交付页**（与 #2 诺诺平台互补，互不通用）；17dz 页面按钮为「下载 PDF / 下载 OFD / 下载 XML」，工具已自动兼容按钮标签方向（四川税务为「PDF下载 / XML下载」）；输入 B 批量下载多张二维码发票时**必须**用本工具以遵守单标签规则
- **依赖**：Node 22 原生 WebSocket + fetch（无 npm 依赖）；已启动 headed Edge 调试端口（9222）
- **调用**：`node <WORKBUDDY_HOME>/skills/place-on-file/scripts/tools/sichuan-invoice-fetch.js --urls "<url1>,<url2>,..." --dir <落盘目录> [--port 9222]`
- **已知坑**：① 单标签实现依赖 `Target.getTargets` 取首个 page 后全程 `Page.navigate` 跳转，**绝不再 new_tab**（违反即回到"标签越开越多"旧病）；② 四川税务 Vue 组件按钮需点击触发下载逻辑（无头模式不触发，必须 headed）；③ 复用旧下载 URL 失败（Czsj/timeStampId 为实时毫秒时间戳），须点击时实时捕获
- **择优**：四川税务交付页**唯一首选**（同时满足 R-POF-001 单标签 + 平台正确）；诺诺平台走 #2；无浏览器退化为用户手动给 PDF/XML
- **状态**：✅ **已验证可用（2026-08-06）**——单标签成功下载「<供应商前缀>贸易」两张发票（PDF+XML 均落盘），全程仅 1 标签。曾因工具缺 `ws.onmessage` 消息处理 + 点击选择器误命中外层容器导致全超时，均已修复（见 SE-20260806-005 / FE-20260806-002）。调用前务必先 `flow_engine.py check_exp` 实查（G3 强制，红线 #6），禁止抛开已验证方法另试新手段。2026-08-06 已扩展支持 17dz 邮件交付平台（海伯伦案例验证：按钮「下载 XML」点击成功，XML 直链捕获落盘）。

---

### 7. `archive_supplier_packages.py` — 供应商结算压缩包一站式归档
- **路径**：`scripts/archive_supplier_packages.py`
- **用途**：供应商以压缩包交付结算资料（结算单+入库单+出库单+二维码图+可能含本地发票PDF）时，一站式完成：解压归位 → 出库单分离至 `0出库/` → 二维码图下载发票（`sichuan-invoice-fetch.js`，经 G3）→ 发票归档 → 台账（`archive_table.py`）→ 清理
- **适用场景**：材料供应商结算包归档（SE-20260806-001 已晋升为 SKILL.md 规则）
- **依赖**：Python 标准库 + `PyMuPDF`（fitz）+ `flow_engine.py` 门禁
- **调用**：`python scripts/archive_supplier_packages.py --zip <压缩包> --month <月>`
- **已知坑**：归档月份一律引用红线 #1 单一变量 `MONTH`；出库单含多张跨期/科研须全量归入 `0出库/`
- **择优**：供应商压缩包归档首选，无备选

### 8. `clean_settlement_pdf.py` — 结算单 PDF 审核表页 + 文件名清理
- **路径**：`scripts/clean_settlement_pdf.py`
- **用途**：① 渲染每页识别标题，删除《计量结算支付审核表》页（先识别后删除，非每本都有）；② 同步把文件名「及支付申请」字段删除（directories.md §4.6.1）
- **适用场景**：供应商结算单 PDF 清理（SE-20260806-002 / 009 已晋升为 directories.md §4.6 / §4.6.1 规则）
- **依赖**：Python 标准库 + `PyMuPDF`（fitz）；改名走 `archive_op.py` 门禁封装（禁止裸 `mv`）
- **调用**：`python scripts/clean_settlement_pdf.py --pdf <结算单.pdf>`
- **已知坑**：明锦正式水电结算单为 9 页（无审核表页）须整本保留；删除页码须依据实际识别到的审核表页，禁机械规则
- **择优**：结算单清理唯一工具，无备选

### 9. `extract_invoice_meta.py` — 发票票面字段抽取（价税大写行）
- **路径**：`scripts/extract_invoice_meta.py`
- **用途**：从本地发票 PDF 末页文本抽取销方、发票号（20 位）、开票日期；**价税合计取竖排大写金额行的下一行 `¥`**（勿取末位 `¥` 明细行）
- **适用场景**：批量归档本地发票 PDF 直归档（SE-20260806-003 已晋升为 SKILL.md 规则）
- **依赖**：Python 标准库 + `PyMuPDF`（fitz）
- **调用**：`python scripts/extract_invoice_meta.py --pdf <发票.pdf>`
- **已知坑**：价税合计必须定位大写行下一行 `¥`，否则误取明细行（明锦末页明细 ¥82158.20 vs 实际 ¥292397.44）
- **择优**：发票元数据抽取首选，无备选

### 10. `archive_op.py` — 受门禁文件移动/改名封装
- **路径**：`scripts/archive_op.py`
- **用途**：文件移动/改名统一入口，执行前调 `flow_engine.verify_gate` 拦控（无门禁状态/过期/关键词不足 → 拒绝），杜绝裸 `mv` 绕过经验门
- **适用场景**：任何归档文件移动/改名（SE-20260806-007 callee-enforced 门禁落地）
- **依赖**：Python 标准库；`flow_engine.py`
- **调用**：`python scripts/archive_op.py --op move --src <s> --dst <d> [--required-keywords 四川税务,sichuan]`
- **已知坑**：未过门禁直接拒绝；override 须显式 `--gate-override <理由>`
- **择优**：文件移动唯一受控入口，无备选

### 11. `classify_cleanup.py` — 清理分类（资产分析 + 删临时）
- **路径**：`scripts/classify_cleanup.py`
- **用途**：归档收尾做资产分析，判定临时文件（脚本/截图/下载）可删 vs 可复用资产（技能/项目资产），可复用的保留并登记、其余删除
- **适用场景**：P5 清理检查单（`flow_engine.on_cleanup` 调用）
- **依赖**：Python 标准库
- **调用**：`python scripts/classify_cleanup.py --dir <工作区>`
- **已知坑**：只删本次会话自创临时文件，不碰用户已有文件；可复用脚本须先登记资产再保留
- **择优**：清理分类首选，无备选

### 12. `extract_fields.py` — 通用文件字段抽取（R1 实现）
- **路径**：`scripts/extract_fields.py`（原属 workbuddy-env-ops 通用底座，2026-08-06 该底座删除，工具并入本技能）
- **用途**：从发票/单据 PDF/XML 等文件抽取**所需字段**并输出精简摘要，替代「在对话内 Read 整个大文件」的省 token 做法（对应 SKILL.md §3.9 规则 R1）
- **适用场景**：需要从大文件抽金额/税/价/合计/单价/数量等字段时；先 `Glob`/`ls` 确认路径层级再抽，禁止整个 Read 进对话
- **依赖**：Python 标准库 + `PyMuPDF`（fitz，已装于 `3.13.12.old.26392`）；XML 模式仅标准库
- **调用**：`python scripts/extract_fields.py <文件> --mode xml`（或 `pdf` 看版式/坐标样本、`len` 仅大小健康检查）
- **已知坑**：抽取器先小样本验证字段名/坐标再全量跑；输出只给精简摘要，不把整页文字灌进上下文
- **择优**：大文件字段抽取首选，无备选

### 13. `learning_audit.py` — 学习闭环强制审计（收尾钩子）
- **路径**：`scripts/learning_audit.py`（原属 workbuddy-env-ops 通用底座，2026-08-06 该底座删除，工具并入本技能）
- **用途**：技能执行收尾（对应 `flow_engine.on_task_done`）强制走完三步：① 经验回写检查 ② 晋升审计（待晋升→写规则→清零→登记 promoted.md）③ 工具复用检查（未登记工具→登记 tool-vault）
- **适用场景**：任何归档任务收尾；`SKILL.md` `on_task_done` 与 §7 调用本脚本；缺任一步即视为流程未闭环
- **依赖**：Python 标准库
- **调用**：`python scripts/learning_audit.py --skill "<WORKBUDDY_HOME>/skills/place-on-file" --apply`（默认仅报告，加 `--apply` 才清除+登记）
- **已知坑**：仅当目标规则文件已含 marker 才清除待晋升条目（防误写 SKILL.md）；未命中 marker 报 [TODO] 由人补写
- **择优**：学习闭环强制校验唯一工具，无备选

### 14. `fix_xlsx_formula_prefix.py` — editor_sdk 落盘 xlsx 公式双等号修复
- **路径**：`<WORKBUDDY_HOME>/skills/place-on-file/scripts/tools/fix_xlsx_formula_prefix.py`
- **用途**：修复腾讯本地 editor_sdk `save_file` 把含公式 xlsx 写成 `<f>=SUM(D6:M6)</f>`（带前导 `=`，OOXML 非法）的问题；zip 级逐条复制、仅改 `xl/worksheets/*.xml` 的 `<f>` 前导 `=`，其余字节原样保留（不丢格式/样式/合并单元格）；幂等，已正确的文件不会改坏
- **适用场景**：凡是经 editor_sdk 保存过含 `=SUM(...)` 等公式的 xlsx，**保存后必跑一次**（FE-20260806-010）；`--check` 仅检测不修改，作为落盘后强制复验项（对应经验 SE-20260806-014）
- **依赖**：Python 标准库（zipfile / re），无第三方依赖；任何解释器均可
- **调用**：`python <WORKBUDDY_HOME>/skills/place-on-file/scripts/tools/fix_xlsx_formula_prefix.py --check <xlsx>`（检测）；不加 `--check` 直接修复
- **已知坑**：① 编辑器内存里公式显示正确、计算值也正确，**只有落盘 xlsx 才坏**——不能靠 `sheet_get_cell_data include_formula=True` 或 `data_only=True` 复验（必漏判）；② openpyxl 读出 `'==SUM(...)'` 是确证；③ 修复后须 openpyxl 复核 `=SUM(...)` 正常
- **择优**：editor_sdk 公式落盘修复唯一工具，无备选

### 15. `separate_safety_outbound.py` — 出库单安全文明施工费分离（按内容拆两文件）
- **路径**：`<WORKBUDDY_HOME>/skills/place-on-file/scripts/tools/separate_safety_outbound.py`
- **用途**：材料供应商出库单归档后，**逐页**判定「安全文明施工」用途，**按内容拆成两个文件**：安全页 → `{包名}安全文明施工出库单.pdf`，其余页（含空白页，保守不丢页）→ `{包名}出库单.pdf`，删除原混合文件（拆不复制，防《耗用分配表》重复计入）。纯安全单只留一个「安全文明施工出库单」文件；纯一般单不动。供《材料耗用分配表》单独归 J12 /「供应商（安全）」表
- **适用场景**：P5.6 自动触发（出库单落入 `0出库/` 后）；或用户指令「分离安全出库单」「安全出库单与一般出库单分离」
- **依赖**：Python 标准库 + `PyMuPDF`（fitz，已装于 `3.13.12`）
- **调用**：`python <WORKBUDDY_HOME>/skills/place-on-file/scripts/tools/separate_safety_outbound.py <0出库根目录> --apply`（不加 `--apply` 为 dry-run 预览；`--no-backup` 跳过整目录备份；`--force` 强制重处理已拆分包）
- **关键词**：逐页 CLEAR（明确安全费）= 安全文明施工/安全文明/文明施工/安全施工/安全费/安全防护/临边防护/文明施工费/安全用品；BORDERLINE（仅笼统"安全"等，无明确措辞的页）→ 保守归一般文件 + uncertain 清单报告（不阻塞拆分）
- **已知坑**：① **2026-10-12 用户定规：按内容拆分，禁止整单改名**——旧"整单改名"规则会把混合单里的一般材料错归安全（十月实测 3 个混合单：<供应商X> 11 页/<供应商Y> 2 页/<供应商Z> 13 页，SE-20261012-004 覆盖 SE-20260806-016）；② 拆分后删原文件（不复制），防耗用分配表双重计入；③ `--apply` 首次整树备份 `0出库.bak-safety-<时间戳>`（`.safety-bak-done` 幂等标记，dry-run 不备，`--force-backup` 强制重备）；④ 幂等：目标 `{包名}安全文明施工出库单.pdf` 已存在 → 该包跳过；⑤ 历史旧命名 `*安全出库单.pdf` 统一转正为 `*安全文明施工出库单.pdf`；⑥ 扫描件（无文字层）跳过并报告，需人工视觉定位；⑦ 拆分不改变 P5.5 核对报告出库合计（两文件都计入，页一张不少）
- **择优**：出库单安全费分离唯一工具，无备选；关联 SKILL.md P5.6 + `references/safety-outbound-separation.md` + SE-20261012-004

### 16. `archive_packages_batch.py` — 批量归档结算包（可按关键词排除）
- **路径**：`<WORKBUDDY_HOME>/skills/place-on-file/scripts/tools/archive_packages_batch.py`
- **用途**：对某月结算包目录做批量归档，支持 `--exclude` 按文件名关键词排除若干包（挂起待办），其余一次性解压归位 + 发票落位 + 落库
- **适用场景**：同批多个 zip 中个别包缺发票 PDF（只有二维码图）需挂起、用户选择「先归档其余」时；或需跳过已归档/暂缓的包（2026-09-10 九月批次 17 包排除 2 包）
- **依赖**：同 `archive_supplier_packages.py`（**须用装有 pymupdf 的解释器** `<WORKBUDDY_HOME>/binaries/python/envs/default/Scripts/python.exe`；`binaries/python/versions/3.13.12/python.exe` 无 fitz，会 ModuleNotFoundError）
- **调用**：`python scripts/tools/archive_packages_batch.py --src "<含zip目录>" --month 九月 --exclude "兴顺搅拌机,<供应商前缀>供应链采购钢材" [--dry-run]`
- **已知坑**：① 主脚本无 `--exclude`，本工具筛选 zip 列表后以 `--zips` 传入实现排除；② 被排除的 zip 保留在原位、不解压；③ 单包有多张发票时主脚本只处理第一张，其余须手工补归档（`archive_op.py` + `archive_table.py archive`）
- **择优**：整批全量 → 直接 `archive_supplier_packages.py --dir`；需排除 → 用本工具

### 17. `batch_qr_download.py` — 批量二维码发票下载编排器（提速核心）
- **路径**：`scripts/tools/batch_qr_download.py`
- **用途**：把"逐张解码→逐张下载"的两段式长链路，重构为「解码全部→产出 manifest{发票号/平台/URL}（fail-fast）→ 按平台分组→每组一次调用现成 fetch 工具传多链接→幂等续传（已存在 PDF+XML 且非空则跳过）」。提速来自"解码前置不卡下载链 + 同平台一次调用少登录往返"，**非并行**（并行会破 R-POF-001 单标签）。
- **适用场景**：输入 B 多张（≥2）二维码交付发票需批量下载 PDF+XML；用户中途追加"全部补 XML"时，已完成的整张自动跳过，零重下
- **依赖**：Python 标准库 + subprocess；调用 `qr-decode.py`（需 cv2 解释器，见 #1）+ Node（`sichuan-invoice-fetch.js`，见 #5）。门禁：下载前自调 `flow_engine.verify_gate`（§3.8 被调方强制 + 红线 #6）；无门禁状态/过期/被禁 → 拒绝（exit 2）
- **调用**：`python scripts/tools/batch_qr_download.py --qr-dir <二维码图目录> --out <落盘目录> [--month 九月] [--apply] [--max-per-call 5]`
  - 不加 `--apply` = 只解码+分组+打印计划+写 `_qr_manifest.json`，**不联网**，可反复跑确认
  - 也可 `python ...batch_qr_download.py --manifest <已有清单.json> --out <落盘> --apply` 跳过解码直接分组下载
- **已知坑**：① 诺诺平台（`nnfp`/`of1.cn`）不混用本工具，本工具仅自动下四川/17dz 组，诺诺组单列交 `invoice-fetch.js`（#2）逐张；② XML 平台实为 zip，落盘 `.xml.zip`，续传判定同时认 `.xml` 与 `.xml.zip`；③ 单标签批量仍依赖 #5 的 R-POF-001 实现，本工具只是"每组调一次"而非"new_tab"；④ 解释器/Node 路径以环境变量 `QR_DECODE_PY`/`NODE_EXE` 可覆盖（默认实测可用路径见脚本常量）
- **择优**：批量二维码下载首选（替代"逐张串行调用 qr-decode + sichuan-invoice-fetch"）；单张/无浏览器 → 退化为用户手动给 PDF/XML 或 #2/#5 单张
- **状态**：✅ 代码已落地（2026-09-10），待真实多张场景回归验证（见工作经验库 SE-20260910-008）

### 18. `edge_headed_fetch.py` — Edge 伴随启动 + 单标签下载（同进程完成）
- **路径**：`scripts/tools/edge_headed_fetch.py`
- **用途**：把「启动 headed Edge」与「调用单标签下载器」合并进**同一进程生命周期**，解决 Edge 实例跨 Bash 命令被回收导致下载器连不上调试端口的问题；并按交付链接域名自动选下载器（四川税务/17dz → #5；诺诺 → #2）、自动选端口（9222→19222 回退）
- **适用场景**：任何需要 headed Edge 的二维码/交付页下载（输入 B）；尤其**当前一次命令启动 Edge、下一次命令才下载**的写法已证明必失败时
- **依赖**：Python 标准库 + subprocess；`msedge.exe`；Node 22 + #5/#2 下载器；`flow_engine.verify_gate`（下载前门禁，被调方强制）
- **调用**：`python scripts/tools/edge_headed_fetch.py --urls "<url1>,<url2>" --dir <落盘目录> [--port 9222] [--tool auto|sichuan|nono]`
- **已知坑**：① 探测 `127.0.0.1:<port>/json/version` 必须**绕过系统代理**——本机 `http_proxy=127.0.0.1:4069` 会劫持本地请求，表现为 HTTPError 假阳性（看似端口活着实则没起）；② 独立 profile（`edge-profile-bh2`）无用户登录态，但四川税务二维码交付页 URL 自带 token、无需登录；③ 若已有 Edge 在目标端口监听则直接复用，不重复启动；④ 下载后如需释放窗口，按 CommandLine 含 `edge-profile-bh2` 精确筛选进程关闭，勿误杀用户日常 Edge
- **择优**：**需要 headed Edge 的下载首选本工具**（一次调用跑完，无需 Edge 常驻）；已有 Edge 常驻且端口可连 → 可直接调 #5/#2
- **状态**：✅ 已验证可用（2026-09-11 实测：东铭页岩砖 8.13 补 XML 一次跑通，PDF+XML 同出，全程单标签）

---

## 二、择优选择规则（识别 / 下载步骤）

### 识别择优
| 场景 | 首选 | 备选 |
|---|---|---|
| PDF 有文本层 | pymupdf 文本提取（`naming.md`） | 无 |
| 图片型 PDF | pymupdf 转 PNG + 多模态读图 | OCR |
| 本地 XML | XML 直接解析字段（`naming.md`） | 无 |
| 微信二维码交付图 | **`qr-decode.py`（OpenCV）** | jsqr（仅清晰图） |

### 下载择优
| 场景 | 首选 | 备选 |
|---|---|---|
| **诺诺平台**交付链接可达 + 浏览器在 | **`invoice-fetch.js`**（Vuex 直链 → curl 落盘） | 页面点击 + Network 监听 |
| **四川税务交付页**（`dppt.sichuan.chinatax.gov.cn:8443/v/<token>`） | **`sichuan-invoice-fetch.js`**（单标签 + MutationObserver 抓链 + 页面内 fetch 落盘，**同时满足 R-POF-001**） | 人工按 `invoice-download.md` §二手动点击抓链 |
| 仅拿到短链（of1.cn） | `curl -L` 展开 → 交付链接 → 对应平台工具 | 用户提供 |
| 无浏览器可用 | 短链展开 + `getIvcDetailShow.do` API 探测直链 | 请用户提供 PDF/XML |

> ⚠️ **平台不可混用**：`invoice-fetch.js`（读 Vuex）对四川税务交付页**必失败**（无 Vuex store）；`sichuan-invoice-fetch.js`（MutationObserver）对诺诺页**不匹配**（诺诺有直链无需点击）。按交付链接域名选工具。

> **决策原则**：能一次拿直链就绝不点击模拟；能脚本化就绝不人工；能复用 vault 工具就绝不临时重写。

---

## 三、工具归纳与精简（学习系统能力）

**触发**：本次归档执行中创建了可复用工具/命令（解码脚本、下载脚本、CDP 客户端等）。

**归纳流程**（走 `self-learning-guide.md` §7）：
1. 判断可复用性：对后续同类任务有通用价值 → 入 vault；仅本次一次性 → 不登记（随 §8 清理检查单删除）；
2. 固化：临时脚本移入 `scripts/tools/`（命名规范：`<动词>-<对象>.{py,js}`）；
3. 登记：按 §一 模板写入本表（用途 / 场景 / 依赖 / 调用 / 已知坑 / 择优）；
4. 精简：同类工具**合并不重复登记**；旧工具被新工具超越 → 保留其一，另一条标注「已被 X 取代」；
5. 择优更新：新工具验证成功后更新 §二 择优表（原首选降备选）；
6. 日志：入 vault 在 `self-learning-log.md` 记一行（信号类型=`工具`，结论=`注册/取代`）。

---

## 四、生命周期

- 工具 **90 天未被引用** → 标记「待归档」，可转存用户级知识库 `logs/`（不静默删，与学习日志滚动一致）；
- 工具更新：修改脚本后**同步更新本表描述**（防描述与实现脱节）；
- 新增依赖：登记到对应工具「依赖」字段，安装一次即可，不重复装。

---

*工具资产化 v1.0 · 2026-08-03 · 首次沉淀：qr-decode.py（OpenCV 解码，源自 08-03 实战胜出方案）+ invoice-fetch.js（Vuex 直链抓取，源自 08-03 实战方案）。*

### 18. `remove_blank_pages.py` — 出入库单空白页清理（三重安全判定）
- **路径**：`<WORKBUDDY_HOME>/skills/place-on-file/scripts/tools/remove_blank_pages.py`
- **用途**：删除入库单/出库单 PDF 空白页。三重安全判定（任一不满足即不删）：无文字层 + 无嵌入图片 + 渲染墨迹率<0.5%（非白像素占比，防无文字的淡印/签章/水印页误删）。疑似空白页（无文字但有图/有墨迹）**只报告不删**，交人工确认
- **适用场景**：P5.7 自动触发（`archive_supplier_packages.py` 出库单分离后自动跑）；存量手动跑：`python scripts/tools/remove_blank_pages.py <目录或PDF> [--apply]`
- **依赖**：Python 标准库 + `PyMuPDF`（fitz）
- **调用**：`python <WORKBUDDY_HOME>/skills/place-on-file/scripts/tools/remove_blank_pages.py "<DESKTOP>/<归档根>/2报销单/供应商/十月" --apply`；模块函数 `clean_blank_pages(pdf, apply=True)` 供 archive_supplier_packages 内联调用
- **已知坑**：① `--apply` 逐个备份 `<pdf>.bak-blank-<时间戳>`（同目录），备份文件本身不重复处理（幂等）；② 墨迹率判定用 dpi=36 渲染采样，阈值 0.5%——扫描件淡页会进"疑似"而非误删；③ 十月实证 3 处真空白（<供应商X>/<供应商Z>出库单尾页、<供应商前缀>出库单 P3），删除后核对报告金额不变（空白页无金额）
- **择优**：空白页清理唯一工具；关联 SKILL.md §4 P5.7 + 用户 2026-10-12 定规

### 19. `split_scanned_inbound.py` — 手签扫描汇总件按入库单原件拆分归档（P5.8）
- **路径**：`<WORKBUDDY_HOME>/skills/place-on-file/scripts/tools/split_scanned_inbound.py`
- **用途**：系统入库单打印手签后扫描成一个汇总 PDF，按目录内已有入库单**一包一文件、同名原位替换**。子命令 `detect`（形态门）/`ocr`（逐页取编号）/`plan`（数据门预检）/`apply`（备份→拆分→替换→校验→回滚）/`verify`（存量校验）/`auto`（一条龙）
- **适用场景**：P5.8 自动触发（SKILL §4）；用户交付「已签字扫描件、替换入库单」时先跑 `detect`，返回 0 才进入
- **依赖**：`PyMuPDF`(fitz)；OCR 需 `rapidocr` + `onnxruntime`（缺失时仅 ocr/auto/verify 不可用，detect/plan 仍可用）；`lib.common.attach_supplier_root` 定位附件根
- **调用**：`python <S> auto --pdf "<汇总件>" --month 十一月`；分步 `detect → ocr → plan → apply`；门禁用 `--required-keywords "入库单,扫描件"`；非标目录 `--root <附件根>`
- **已知坑**：① `.gate_state.json` 无状态/过期(>30min) → G-A 拒绝 `exit 2`，须先 `flow_engine.py wake`；② `signer_docs.json` 的 `pages` 字段**不是**单据占用页数，页数基准必须从原件 PDF 逐页提编号重算；③ `re.findall` 带捕获组只返回 `RKD`，须 `search().group(0)`；④ **P5.7 对扫描件永远删不掉页**（有图即入"疑似"），扫描页下方留白是页内空白；⑤ 扫描件可能仍在写入（mtime <5 分钟、页数变动）→ OCR 结果不可信；⑥ OCR 供应商名会串字（<供应商X>→法川达/云川达），**只用编号做键**；⑦ 汇总件页数 = 单据数 + 续页数（十一月 92 = 86 + 6）
- **择优**：手签扫描件拆分唯一工具；退出码 0/2/3/4 = 成功/门禁拒绝/校验回滚/数据门不通过，脚本化判定不靠肉眼

### 20. `build_material_allocation.py` — 材料耗用分配表编制（P5.9）
- **路径**：`<WORKBUDDY_HOME>/skills/place-on-file/scripts/tools/build_material_allocation.py`
- **用途**：按 `0出库/` 已分离的出库单 + 对应发票 XML，一个结算包 × 一种去向生成一张 sheet，写 K6/J12/K9。子命令 `scan`（只扫描出计划表）/`plan`（计划+母本+输出路径）/`apply`（生成工作簿）/`verify`（校验既有文件）/`auto`（=apply）
- **适用场景**：P5.9 触发；用户要求「根据出库单编制/更新材料耗用分配表」「本月材料出账」
- **依赖**：`openpyxl`、`PyMuPDF`、`verify_material_receipts.extract_receipt`（复用出库单不含税抽取器）、`flow_engine.gate_check`（G-A 经验门）
- **调用**：`python <S> apply --month 十一月 [--force]`；预览 `scan`；隔离测试 `--root`；`--json` 导出计划供制单引用
- **取数**：一般 K6＝发票不含税 − 同包安全出库单不含税；安全 J12＝安全出库单不含税；科技 K9＝科技出库单不含税；钢筋/钢材 K6＝整包出库单不含税（例外，发票差异不阻断）；备用金采购 K6＝发票不含税、无票跳过
- **已知坑**：① 作废发票必须排除（有「作废」字样的 XML）；② 日期后缀正则须 `(?:结算)?` 不能写 `结算?`；③ `copy_worksheet` 不复制 `print_area`/`freeze_panes`，须逐表补；④ 母本 `calcChain.xml` 索引越界 + `externalLinks/` 残留会触发 Excel「提示修复」，靠 `purge_package()` 剥离；⑤ 改 sheet 名后必须重写 Print_Area；⑥ 排序须 `StrCmpLogicalW`，`sorted()` 码点序会与归档目录顺序不符；⑦ Excel 占用目标文件 → 写 `.tmp-p59.xlsx` 后 `exit 6`
- **择优**：材料耗用分配表唯一生成工具；退出码 0/2/3/4/5/6 = 成功/经验门/回滚/数据门/形态门/文件占用


### 21. `split_replace_outbound.py` — 【已废弃 · 仅留痕】出库单重排替换（批次专用，被 #22 取代）
- **路径**：`<0出库>/_build/split_replace_outbound.py`（批次专用，不随技能分发）
- **用途**：把出库单手签扫描汇总件按**原件页序**重排后拆分，原位替换 19 个出库单 PDF；两个月只允许 dry 校验映射
- **门禁**：G-A 页数门（19 文件 / 106 页 / 不重不漏）→ G-B 编号门（末 4 位必须相等，日期允许 ±1 天）→ G-C 例外门（例外集必须与白名单完全一致）→ 只读预检 → G-D 备份门（19 文件 + MANIFEST）→ G-E 回读门（页数 + 纯图 + 像素 MD5 比对）
- **退出码**：0 成功 / 2 未知模式 / 3 备份或回滚失败 / 4 数据门 / 6 文件锁定
- **实测**：2026-11 月 19 文件 / 106 页 / 逐页像素 106-106 全等；备份 `十一月/_backup_出库单原件文字层_20261118`
- **已知坑**：① 只读属性会被误判成"占用"；② 扫描堆叠常分块逆序；③ MAP 换月必须重建

### 22. `split_scanned_outbound.py` — 出库单手签扫描件重排拆分替换（P5.8 出库单分支 · 正式）
- **路径**：`<WORKBUDDY_HOME>/skills/place-on-file/scripts/tools/split_scanned_outbound.py`
- **用途**：手签扫描汇总件 → 判归属 → 自动建图（OCR 编号 + 块窗口补齐）→ 按原件页序重排 → 拆分 → 原位替换；一包可 1~2 个出库单文件
- **子命令**：`detect`（形态 + 页数唯一匹配定分支）/ `map`（建图 + 门禁，输出 `_build/outbound_map.json`）/ `apply`（备份 + 替换 + 像素回读，须 `--yes`）/ `verify` / `auto`
- **门禁**：G-0 归属门 → G-A 形态门 → G-B 覆盖门（1..N 一一对应）→ G-C 编号门（末 4 位 + 日期±1，超出须白名单）→ 经验门 → G-D 备份门 → G-E 回读门（像素 MD5）
- **退出码**：0 成功 / 2 参数（含未加 --yes）/ 3 备份或回滚失败 / 4 数据门 / 5 归属不明 / 6 替换被拒
- **关键参数**：`--pdf --month --kind auto|inbound|outbound --map --dpi --out-root --yes --force`
- **实测**：2026-11 月自动建图与人工核对 19 文件 / 106 页 **0 差异**；替换后逐页像素 106/106 全等
- **已知坑**：① 只读属性 → `os.replace` 报"拒绝访问"，须 `S_IWRITE` 预检；② 堆叠常分块逆序（晓康 16-17/13-15/9-12/5-8/1-4），必须按原件页序重排；③ 块补齐要选"冲突最少"窗口，固定向左扩会撞邻包；④ 300dpi/106 页 OCR 约 15 分钟，缓存 `_build/scan_ocr_cache.json`

### 23. `check_allocation_vs_invoice.py` — 分配表 × 发票 多维度核对（P5.9 配套）
- **路径**：`<WORKBUDDY_HOME>/skills/place-on-file/scripts/tools/check_allocation_vs_invoice.py`
- **用途**：把《材料耗用分配表》每个 sheet 的金额与对应发票按票种口径比对，四维度出报告（逐 sheet / 逐结算包含一般+安全合并 / 按票种 / 全表合计）
- **口径**：专票取 `TotalAmWithoutTax`、普票取 `TotalTax-includedAmount`；作废票排除；票种看同名 PDF 抬头（XML `GeneralOrSpecialVAT` 为空）
- **用法**：`python check_allocation_vs_invoice.py --month 十一月 [--xlsx ...] [--out ...]`
- **要点**：金额**必须读工作簿单元格实际值**，不得用 `scan` 重算——否则改了口径会"自证一致"（踩过）
- **实测**：十一月 21 张 / 4,108,933.78；专票 16 包差 +407,058.90（钢筋例外）、普票 2 包差 -23.16、无票 1 包

### 24. `split_allocation_scan.py` — 分配表签字扫描件按包拆分归档（P5.9 附加 · 正式）
- **路径**：`<WORKBUDDY_HOME>/skills/place-on-file/scripts/tools/split_allocation_scan.py`
- **用途**：多页《材料耗用分配表》签字扫描汇总件 → OCR 金额 → 唯一匹配工作簿 sheet → 按结算包目录拆分落位（一页 = 一张 sheet，表里无供应商名，只能按金额认领）
- **子命令**：`detect`（形态门）/ `plan`（只读预览）/ `apply`（写盘，须 `--yes`）/ `verify`（回读校验）
- **门禁**：G-0 经验 → G-A 形态（无文字层 + 页数≥2）→ G-B 金额唯一匹配（J12+K6+K9，容差 0.005，0 命中或多命中即 exit 4）→ G-C 覆盖（页 1..N 连续 + 目录存在）→ G-D 同名备份 `*.bak-alloc-<ts>` → G-E 页数 + 逐页像素 MD5
- **退出码**：0 成功 / 2 经验门 / 3 备份或回读失败 / 4 匹配或覆盖门 / 5 形态门
- **关键参数**：`--pdf --month [--root] [--xlsx] [--dpi 220] [--yes]`
- **实测**：2026-11 汇总件 19 页 → 19 文件 / 17 包，金额 19/19 唯一命中，像素 19/19 全等
- **已知坑**：① 不旋转 90° 直接 OCR 竖排数字会读成 `00.0`；② 同一包的一般页与安全页要拆两个文件（安全加「（安全）」）；③ <项目B>系备用金 sheet 无出库目录、扫描件无对应页，SKIP 属正常；④ 汇总件是拆分母件，留在 `0出库/` 根目录，勿当散件删

### 25. `check_office_package.py` — Office 包完整性门禁（xlsx/docx/pptx · 落盘后必跑）
- **路径**：`scripts/tools/check_office_package.py`
- **用途**：手工改过 Office 包（剥外链 / 注缓存值 / 换 sheet XML / 改 docx 行）后，落盘前校验包内引用是否闭合，拦截 Excel「发现部分内容有问题，是否尝试恢复？」
- **子命令**：`check <文件...>`（支持 glob 通配）
- **五项检查**：C-1 全部 XML well-formed / C-2 definedName 的 `[n]` 外链前缀有对应 `externalLinks` 部件且 ≤ externalReferences 条数 / C-3 所有 rels 非 External Target 存在 / C-4 Content_Types Override 部件存在 / C-5 sheet `r:id` 在 rels 中有定义
- **退出码**：0 全过 / 1 有问题 / 2 参数错误
- **实测**：2026-11-26 水电成本分配表修复前 C-2 命中 3 条悬空（enum_aa_boolean / enum_DeductTaxTypeEnum / enum_DirectionEnum），修复后五项全过，Excel 实际打开无提示；反向注入故障样本可稳定抓出

### 26. `build_utility_allocation.py` — 水电费成本分配表 + 结算单 一键生成（P5.10 · 正式）
- **路径**：`scripts/tools/build_utility_allocation.py`
- **用途**：扫 `1发票/<月>/水电费/{电费,水费}/*.xml` → 按期聚合（每期 1 应税 + 1 代收）→ 套历史月版式 → 填 xlsx（重建公式、净化包、注缓存值）→ 生成 docx → 回读校验
- **子命令**：`detect`（形态探测）/ `plan`（只读预览，`--json`）/ `apply`（写盘，须 `--yes`）/ `verify`（校验既有成品）/ `auto`（全链路）
- **六门**：G-0 经验 → G-A 形态（发票目录 + 模板结构：sheet 名/`D5`/`M5`/`Q6`/`T16` SUM）→ G-B 数据（每期票对成双、用量一致、金额>0、不含税+税=含税；`--allow-partial` 降级）→ G-C 期次（≤3 行）→ G-D 备份（`*.bak-utility-<ts>`）→ G-E 回读（xlsx 逐格 + 公式 + docx 逐行 + `check_office_package` 五项）
- **退出码**：0 成功 / 2 经验门 / 3 回读失败 / 4 数据或期次门 / 5 形态门 / 6 文件被占用
- **关键参数**：`--month --template-dir --out-dir --yes --force --allow-partial --gate-override`
- **实测**：2026-11 回归——电 2 期 116,755.28、水 3 期 38,554.05，与既有成品逐格比对 **0 差异**（公式/值/docx 表格行全等），Excel 实开无修复提示
- **已内置防坑**：外链四处 + `definedNames` 悬空名、`fullCalcOnLoad`、日期 `yyyy-mm-dd`、合并区跳过、签字栏补「制单：」、缓存值按 sheet 分发注入

### 27. `fill_missing_xml.py` — 为「已归档缺 XML」的发票补下载 XML（P4 配套 · 一键）
- **路径**：`scripts/tools/fill_missing_xml.py`
- **用途**：扫 `1发票/{月}/{科目}/` 下「有 PDF 无 XML」的包目录 → 从**包内 zip** 或**暂存二维码图池**解码 → 从链接取 20 位发票号 → **台账「关联发票号」反查归属** → 下载 → 解压 `.xml.zip` 取真 XML → 按已归档 PDF 主名落 `¥金额销方.xml` → 金额/销方双向校验后才写盘
- **适用场景**：① 归档时漏补 XML（有本地 PDF 就跳过了下载分支，FE-20261210-001）；② zip 已被清理、只剩暂存里的哈希名图；③ 批次补票（SE-20260910-006）从「手工流程」改为一条命令
- **配对原理（关键）**：绝不靠哈希名图片文件名猜归属——解码得发票号，用台账反查「归档路径」末段目录名，只认与目标目录一致的；不一致一律跳过
- **调用**：`python scripts/tools/fill_missing_xml.py --month 十二月 [--subject 供应商] [--invoice-root <路径>] [--batch 5] [--apply]`
  - 不加 `--apply` = 只解码+核对+打印计划，**不联网**
  - `--subject` 默认 `供应商`（避免把 差旅费/办公费 下的包目录误当补票目标）
- **依赖**：`qr-decode.py`（cv2 解释器 `binaries/python/envs/default/Scripts/python.exe`）+ `edge_headed_fetch.py`（自带启动 headed Edge，单标签）+ `lib/common`（台账/落位规则）
- **已知坑**：① `qr-decode.py` 先打 `[via]`/`[GATE]` 诊断行，URL **不在首行**，必须逐行找 `http`；② 17dz 短链（`t.17win.com/xxx`）不含发票号，直接交下载器报 `Cannot navigate to invalid URL`，须先跟 302；③ 17dz 交付页可能**只给 XML 不给 PDF**，落位仍按已有 PDF 主名；④ 台账无该发票号时不猜、直接跳过
- **状态**：✅ 已验证（2026-12-10 十二月 11 包：10 张一次跑通 + 海伯伦 17dz 单张补齐，14/14 目录 PDF/XML 配对完整）

---

### 28. `ego_invoice_fetch_lib.mjs` — 输入B 发票下载 ego-browser 主通道（2026-12-16 新增 · 双轨主通道）
- **路径**：`scripts/tools/ego_invoice_fetch_lib.mjs`（调用模板 `scripts/tools/ego_invoice_fetch.template.mjs`）
- **用途**：ego-browser 打开交付链接 → MutationObserver 捕获动态 PDF/XML 链接 → `page.fetch(url,{saveAs})` 落盘（带 Cookie）；替代旧 Edge 9222 下载器的"主通道"。
- **调用**：复制模板改 `CONFIG.urls/outDir` 后由 ego-browser 执行；需 ego lite 已由桌面快捷方式启动。
- **回退**：无链接/失败时用旧下载器（#2 `invoice-fetch.js` / #5 `sichuan-invoice-fetch.js` / #18 `edge_headed_fetch.py` / #17 `batch_qr_download.py`），回退轨保留不变。
- **验证**：下载机制已实测（fetch saveAs → 200 落盘；waitForEvent("download")+saveAs 成功）；**2026-12-16 真实四川税务交付链接实测通过**（PDF 154KB %PDF-1.7 + XML 实为 zip 含 dzfp_*.xml，库自动改存 .zip）；诺诺平台待实测（可回退 invoice-fetch.js）。
### 29. `make_handoff.py` — 归档→制单交接单落盘（2026-12-16 新增）
- **路径**：`scripts/make_handoff.py`
- **用途**：P5 落库后写出 `scripts/handoff_to_yonbip.json`（doc_type/subject/amount/payee/month/archived_path/report_row/note/source/created_at/consumed），供 yonbip 技能读取业务上下文；`--consumed` 标记已处理。
- **调用**：`python scripts/make_handoff.py --doc-type ... --subject ... --amount ... --payee ... --month ... --archived_path ... --report_row N`；或 `--json-file <payload.json>`；`--out` 可改路径。
- **依赖**：Python 标准库（json / argparse / os）。
