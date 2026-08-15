# “下一跳”交接协议（next-hop）

归档技能完成 → 制单技能接手，框架版用统一 JSON 格式传数据，**不绑死具体技能名**。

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

字段含义：

- `source_skill`：谁发出的（固定写技能名）。
- `target_hint`：语义提示（如 `reimbursement`），接收方技能按这个匹配自己，不必代码写死对方名。
- `trigger`：什么时候触发（如 `on_archive_complete`）。
- `payload`：传什么数据（发票号、落位位置、建议单据类型、待制单条目）。

接收方技能读到 `target_hint` 匹配自己，就接手处理。本框架版里，归档技能在收尾时生成这份
JSON 写入 `.runtime/next_hop.json`，制单技能初始化/唤醒时读取并决定是否接手。
