# 闲聊/结束语自动结束 设计文档

日期：2026-06-02
目标：检测到与订单无关的「闲聊/结束语」（谢谢、OK、表情、等会去取等）时，不调 DeepSeek，直接回一句固定俄语，避免无休止往返。

## 1. 背景

客户常发与处理无关的结束语/确认语（谢谢、ок、🙏、等会去取）。当前这些会走 DeepSeek 生成回复，可能引出客户再回复、形成无休止聊天，也浪费调用。需要对这类消息回一句**固定的、明确告知"无需再回"**的俄语，自动收尾。

固定回复文案（用户提供）：
`Спасибо, и желаю вам счастливой жизни. Это автоматический ответ; отвечать не нужно. Спасибо.`

## 2. 方案

新增 **`closing` 意图**：命中结束语判定时 → 用固定 `closing_reply`（**跳过 DeepSeek**），intent 记为 `closing`。`closing` 加入 `high_confidence_intents`，故其**发送行为跟随 `send.auto_send` 开关**（与其他高置信意图一致：dry-run 只填、auto_send 开则发）。

## 3. 判定规则 `is_closing_message(text, cfg) -> bool`

保守判定，避免把真实问题误判为结束语：

1. 文本为空 → False
2. 含问号 `?` 或 `？` → **False**（有疑问要正常处理）
3. 去掉 emoji、标点、空白后为空（纯表情/纯标点）→ **True**
4. 否则：`len(text.strip()) <= closing_max_len`（默认 12）且 小写文本包含任一 `closing_keywords` → **True**
5. 其余 → False

> 规则 4 的长度限制确保 "спасибо, а где заказ?"（含问号已被规则 2 拦截）、长句不会因含 "спасибо" 被误判。

emoji 判定：用 Unicode 范围匹配常见 emoji 区段（`\U0001F300-\U0001FAFF`、`☀-➿` 等）；去除 emoji + 标点（`string.punctuation` + 常见中文标点）+ 空白后判断是否为空。

## 4. 配置新增（config.yaml）

```yaml
closing_reply: "Спасибо, и желаю вам счастливой жизни. Это автоматический ответ; отвечать не нужно. Спасибо."
closing_max_len: 12          # 超过此长度的消息不按结束语处理(纯表情除外)
closing_keywords:
  - спасибо
  - спасибо большое
  - спс
  - ок
  - хорошо
  - договорились
  - понятно
  - заберу позже
  - подойду позже
  - заберу
  - 谢谢
  - 好的
  - 收到
  - 行了
  - 等会去取
  - 稍后取
  - ok
  - okay
  - thanks
  - thank you
  - got it
```
并在 `high_confidence_intents` 列表追加 `closing`。

## 5. 模块改动

| 文件 | 改动 |
|---|---|
| `core/ai_reply.py` | 新增 `is_closing_message(text, cfg) -> bool`（纯函数，规则见 §3） |
| `core/store_navigator.py` | `process_all`：风控通过后，先判 `is_closing_message`；命中则 `reply=cfg["closing_reply"]`、`intent="closing"`、`lang` 无关（固定俄语文案）；否则走原 `pick_reply_language`+`classify_intent`+`generate_reply`。后续填充/发送逻辑不变（`should_auto_send(False, intent, cfg)`）。 |
| `main.py` (`run_single`) | 同样的分支：命中结束语用固定回复、跳过 DeepSeek。 |
| `config.yaml` | 新增 `closing_reply`/`closing_max_len`/`closing_keywords`；`high_confidence_intents` 追加 `closing`。 |

日志：`closing` 命中的会话，`ai_reply` 记固定文案，状态同其它（已填充待人工确认 / 已发送）。

## 6. 测试

`is_closing_message` 纯函数 TDD（cfg 用内联关键词表）：
- True：`"спасибо"`、`"Спасибо!"`、`"ок"`、`"🙏"`、`"👍😊"`、`"等会去取"`、`"好的"`、`"thanks"`
- False：`"спасибо, а где заказ?"`（含问号）、`"Где мой заказ?"`、长句含 спасибо（超长度）、`""`

回归：现有 43 单测不破坏。

## 7. 验收标准

- 客户发 谢谢/OK/纯表情/等会去取 等 → 输入框填入固定俄语 `closing_reply`，日志 ai_reply 为该文案；`auto_send=true` 时自动发出、`false` 时只填。
- 客户发含问号的消息（即便带"спасибо"）→ 不走结束语，正常生成回复。
- `is_closing_message` 单测通过，既有测试不回归。

## 8. 非目标

- 不做"已发过结束语就不再处理该会话"的跨运行去重（结束语发出后客户通常不再回；如再回新消息会按新内容正常处理）。
