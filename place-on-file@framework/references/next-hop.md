# “下一跳”交接协议（next-hop · 归档侧）

归档技能完成归档后，向制单技能传出交接 JSON（不绑死具体技能名）：

```json
{
  "source_skill": "place-on-file",
  "target_hint": "reimbursement",
  "trigger": "on_archive_complete",
  "payload": {
    "invoice_refs": ["发票号1", "发票号2"],
    "archive_location": "落位路径",
    "doc_type_hint": "通用报销单",
    "pending_items": ["待制单条目"]
  }
}
```

收尾时把这份 JSON 写入 `.runtime/next_hop.json`；制单技能（target_hint=reimbursement）
初始化/唤醒时读取并决定是否接手。

反向（制单完成回传归档）：

```json
{
  "source_skill": "yonbip-reimburse",
  "target_hint": "archive",
  "trigger": "on_reimburse_done",
  "payload": { "doc_no": "单据号", "ledger_row": "台账行号" }
}
```
