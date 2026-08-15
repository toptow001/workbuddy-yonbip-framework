# 归档目录模板（dirs）

本文件定义归档落位的目录结构。**不写死任何具体业务名（如“物资表”）**——
实际根目录与子目录都从 `config.json` 的 `archive_base` 推导。

## 推荐结构（可改）

```
<archive_base>/                 # 归档总目录（config.archive_base）
├── 1发票/                       # 发票 PDF/XML/图片
├── 2报销单/                     # 报销单/申请单附件
└── 归档报告登记表.xlsx          # 归档记录台账（config.ledger_xlsx）
```

## 规则

- 落位路径由脚本在写台账前规范化（绝对路径、单反斜杠、相对路径自动补 `archive_base`）。
- 子目录名是约定，不是硬规则；你可在 `config.json` 之外另建目录，只要落位时一致即可。
- 发票下载平台地址见 `config.json` 的 `invoice_platforms`（通用，可保留或改）。
