# Agent Shadow Review Design

## Goal

Enable the customer-service Agent in shadow mode while keeping all customer sending manual. Let operators record whether each Agent suggestion was adopted directly, adopted after editing, or rejected in the existing `data/logs.xlsx` workbook.

## Scope

- Set the shipped configuration to `agent.enabled: true`, `agent.mode: shadow`, and retain `send.auto_send: false`.
- Preserve the existing rule-based ERP draft in shadow mode.
- Continue logging Agent intent, confidence, tools, reason, draft, action, error category, latency, and model.
- Use the existing final Excel column, `人工结果`, for operator-entered values: `采用`, `修改后采用`, or `未采用`.
- Report counts for the three review outcomes when Agent-assisted rows are present.

## Safety Rules

- Shadow mode does not replace the existing draft and cannot call any send API.
- Agent runtime validation continues to reject API mode and `send.auto_send: true`.
- Existing risk handling bypasses Agent drafting.
- Blank or unrecognized review values are retained as manual data but excluded from the outcome counts.

## Data Flow

1. Browser flow generates the current rule-based draft.
2. Agent runs read-only in shadow mode and logs its recommendation.
3. The operator reviews the ERP draft and sends manually if appropriate.
4. The operator enters one approved review value in the final `人工结果` Excel column.
5. The report shows the outcome counts and each Agent-assisted row's recorded review result.

## Verification

- Config test confirms shadow mode is enabled and automatic send remains disabled.
- Report tests cover review outcome counts and blank/unrecognized values.
- Full pytest suite and compile check pass.
