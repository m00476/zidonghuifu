from openpyxl import load_workbook

wb = load_workbook("data/logs.xlsx")
ws = wb.active
rows = list(ws.iter_rows(min_row=2, values_only=True))
last = rows[-69:]

CLOSER = "Спасибо, и желаю"
closing = [r for r in last if (r[7] or "").startswith(CLOSER)]
other = [r for r in last if r[7] and not (r[7] or "").startswith(CLOSER)]
exc = [r for r in last if "异常" in str(r[9] or "")]

print(f"本轮 {len(last)} 条: 固定结束语={len(closing)}, DeepSeek生成={len(other)}, 异常={len(exc)}")
print("--- 命中固定结束语的客户消息(确认都是闲聊/结束语) ---")
for r in closing[:15]:
    print(f"  消息={ (r[3] or '')[:30]!r}")
print("--- 抽查DeepSeek生成的(应是有实质内容的消息) ---")
for r in other[:8]:
    print(f"  消息={ (r[3] or '')[:30]!r} -> 回复={ (r[7] or '')[:35]!r}")
