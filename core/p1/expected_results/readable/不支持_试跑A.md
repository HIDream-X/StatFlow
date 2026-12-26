# 可读结果 · 不支持（试跑引擎 A × 验收 CSV）— 契约样例

> **待接入契约样例，不是已执行的产品结果**（`contract_only: true, implementation_status: pending_5.7a`）。`trial` 在 5.7a 实现后，产品 `StatFlowCli.exe trial` 必须返回同结构结果与事件；当前没有产品可执行文件运行该命令。

- 计划命令：`StatFlowCli.exe trial --input fixtures/acceptance/acceptance.csv --engine A --out expected_results/contracts/trial_unsupported_A_acceptance.json`
- 预期退出码：**5**（退出码 5 = 引擎不支持当前输入）；`status=unsupported`；`ok=false`；`result_kind=estimate`；`supported=false`；`records_read=0`；`timing=null`
- 原因：`E_ENGINE_UNSUPPORTED` — A 自编基础解析仅支持普通无引号字段；输入包含引号字段/字段内逗号/跨行，请改用 B～F
- 细节：`first_offending_record_id=rec_000002`，`first_offending_column_id=col08`，可选替代引擎 `B,C,D,E,F`
- 规则：**禁止静默切换到其他引擎**；GUI 必须显示不可用原因并提供 B–F 供用户自行选择。
- 事件（2 条，契约）：`started → completed(status=unsupported, exit_code=5, error_code=E_ENGINE_UNSUPPORTED, valid=false)`；见 `expected_events/contract_trial_unsupported_A.jsonl`
- 对照：同输入 `list-engines` 契约中 A 的 `availability={available:false, reason_code:E_ENGINE_UNSUPPORTED}`，B–F `available:true`；普通版 `acceptance_plain.csv` 上 A 可用。
