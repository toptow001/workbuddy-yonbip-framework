# Tool-Vault 工具库 · 登记表

> **定位**：归档流程可复用工具的**唯一物理仓库与登记表**（机制见本技能 `references/tool-vault.md`，本表为实体登记）。
> **目的**：避免每次归档重复创建工具；统一收纳、可查可调、择优使用。
> 维护：新工具入库/合并/废弃时更新本表；编号顺延不复用。
> 红线：工具只进本目录，禁止散落会话临时目录；Python 脚本首行 `sys.dont_write_bytecode = True`。

---

## 工具清单

| # | 工具 | 用途 | 调用 | 依赖 | 状态 | 参考经验 |
|---|---|---|---|---|---|---|
| 1 | `qr-decode.py` | 二维码交付图解码（OpenCV 多策略：原图→灰度→多尺度 CLAHE+Otsu→反色，JPEG 糊化图最稳） | `python qr-decode.py <图片路径>`（**须用装有 cv2 的解释器**：`<WORKBUDDY_HOME>/binaries/python/versions/3.13.12/python.exe` 或 venv default；3.13.12.old.26392 无 cv2） | opencv-python + numpy（3.13.12 / venv default 已装，勿重复安装） | ✅ 已验证（2026-08-03 冒烟） | FE-20260730-001 / SE-20260730-001 / FE-20260803-001 |
| 2 | `invoice-fetch.js` | 税务交付页直链抓取 + 下载（Vuex store 直读 PDF/XML/OFD 直链，一次拿全） | `node invoice-fetch.js "<交付链接>" [--dir <目录>] [--port 9222]` | Node 22 原生 WS + fetch（无 npm 依赖） | ✅ 已验证 | tool-vault #1 场景延伸 |
| — | （合并区） | 被合并/废弃工具登记于此 | — | — | — | — |

---

## 步骤择优表（下载/识别类，按需更新）

| 步骤 | 首选 | 次选 | 兜底 | 依据 |
|---|---|---|---|---|
| 二维码解码 | OpenCV `qr-decode.py` | Node jsqr（JPG 先转 PNG） | 人工读图 | FE-20260730-001（jsqr 糊化失效）/ FE-20260803（BarcodeDetector 失效） |
| 交付页抓链下载 | `invoice-fetch.js` | 点击模拟逐链抓取 | 手动下载 | 实测（tool-vault #2） |

> 择优规则与升降级流程：见本技能 `references/tool-vault.md` §二/§三。

---

## 新增工具入库检查单

- [ ] 同功能已存在？（查本表 + Grep，存在则扩展旧工具）
- [ ] 命名 `{用途}.{py|js}`、放本目录
- [ ] 头注释含：用途 / 调用示例 / 依赖 / 参考经验编号
- [ ] Python 脚本含 `sys.dont_write_bytecode = True`
- [ ] 已验证可运行（py_compile / node 冒烟）
- [ ] 本表追加一行

---

*建立：2026-08-03 · 初始化登记 qr-decode.py、invoice-fetch.js（2026-08-03 09:15 实测沉淀）。*
