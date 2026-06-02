# 多店铺循环 + 自动发送 + 意图细分 设计文档

日期：2026-06-02
基于：`2026-06-01-kefu-automation-design.md`（MVP 已完成并合并 master）
目标：在已验证的单会话闭环之上，扩展为多店铺自动遍历，并在严格安全约束下支持自动发送。

## 1. 目标与范围

在现有 MVP（单店铺单会话：读消息→读订单→风控→生成→填充→日志）基础上新增：
1. **多店铺循环**：自动遍历有未读的店铺，逐条处理该店 Unread 标签下全部未读会话。
2. **自动发送**：在严格放行条件下把 AI 回复真正发送给客户（默认关闭）。
3. **意图细分**：新增「催促(urging)」意图。

非目标（YAGNI）：并发处理多店铺、图片/附件消息、快捷短语集成、All/unreply 标签（仍只用 Unread）。

## 2. 自动发送安全架构（核心）

### 放行条件（全部满足才发送）
```
非高风险(risk=False) AND 高置信意图 AND auto_send=True AND 本次已发数 < max_sends_per_run
```
任一不满足 → 仅填入输入框，记录状态，不发送。

### 置信度模型
- **高置信意图**：`thanks / logistics / not_received / urging`——这些由关键词命中分类，意图明确。
- **低置信**：`other`——DeepSeek 自由生成、意图模糊，**永不自动发**，只填充等人工。
- 高置信 ≠ 用模板回复；回复文本仍由 DeepSeek 生成，只是「意图是否明确」作为能否自动发的代理判据。
- 高置信意图集合放 `config.yaml` 的 `high_confidence_intents`，可调。

### 纯函数（可单测）
`core/sender.py` 中：
```
should_auto_send(risk: bool, intent: str, cfg: dict) -> bool
```
逻辑：`cfg["send"]["auto_send"] and not risk and intent in cfg["high_confidence_intents"]`
（发送上限在调用方按运行计数另行判断，便于纯函数无状态。）

## 3. 发送保险措施

| 措施 | 实现 | 配置 |
|---|---|---|
| 干跑(dry-run) | `auto_send: false`（默认）即只填不发；一个开关兼做 dry-run | `send.auto_send` |
| 随机延时 | 每次成功发送后 `sleep(random.uniform(min,max))` | `send.min_delay_s`/`max_delay_s` |
| 单次发送上限 | 运行内计数，达到上限后续会话只填充不发送 | `send.max_sends_per_run` |
| 发后验证 | 点发送后重读聊天区，确认最后一条「我方气泡(.chartItem.user-seller)」文本与所发一致(去空白比较)；不一致记「发送失败」 | — |

## 4. 多店铺循环

### 遍历范围
- 仅处理**有红点（未读）的店铺**。
- **红点判据待 live 探测确定**（店铺 `li > span` 为空元素，红点经 CSS 渲染；静态快照无法判断）。实现第一步做一次极小 live 探测，确定区分「有未读/无未读」的依据（计算样式 background-color，或动态 class）。
- **兜底方案**（红点判据不可靠时）：遍历全部店铺，进店切 Unread，若会话列表为空则跳过。该兜底不依赖红点也能正确工作，仅效率略低。配置 `loop.only_red_dot_stores` 控制走主方案还是兜底全遍历。

### 每店处理
```
切 Unread 标签
读取该标签下全部未读会话列表(会话ID集合)
for 每个未处理会话:
    点击进入 → 读客户最后消息 → 读订单
    风控检测
    生成回复(非高风险时)
    填入输入框
    if should_auto_send(...) and 已发数 < 上限:
        发送(随机延时 + 发后验证) → sent=True/发送失败
    else:
        sent=False(仅填充/需人工/低置信)
    写日志
```

### 幂等
- 运行内维护 `processed_conversation_ids` 集合，避免同一轮重复处理。
- 已发送会话会自动离开 Unread；跨运行天然不重复。
- 已填充未发送的会话仍留在 Unread，下次运行会重新填充（可接受，不会重复发送）。

## 5. 意图细分（urging）

`core/ai_reply.py` 的 `_INTENT_KEYWORDS` 增加 `urging` 项，关键词（多语言、小写匹配）：
`сколько ждать / сколько ещё ждать / когда же / так долго / долго / 还没发 / 还没到 / 催 / 太慢 / hurry / when will / how long`
分类优先级：`thanks → urging → not_received → logistics → other`（urging 高于 logistics，避免催促被误判为普通物流询问）。
`_INTENT_GUIDE["urging"]` 文案已存在（安抚客户+说明当前物流状态）。

## 6. 模块改动

| 文件 | 改动 |
|---|---|
| `core/sender.py`（新） | `should_auto_send(risk,intent,cfg)->bool`；`send_reply(page, cfg, expected_text)->dict{sent,verified,error}`（点发送+随机延时+发后验证） |
| `core/store_navigator.py`（新） | `list_unread_stores(page,cfg)->list[str]`（含红点检测+兜底）；`process_all(session, reader, sender, cfg, log_fn)`（多店铺循环编排，运行计数与幂等集合在此） |
| `core/ai_reply.py` | `_INTENT_KEYWORDS` 增加 `urging`，调整 `classify_intent` 优先级顺序 |
| `core/message_reader.py` | 增加 `list_conversation_ids()->list[str]`（返回当前标签下全部会话ID，供循环用）；`open_conversation_by_id(cid)` 或按索引点击 |
| `main.py` | 默认入口改为多店铺循环 `run_loop()`；保留 `run_single()` 调试用 |
| `config.yaml` | 新增 `send:` 段、`loop:` 段、`high_confidence_intents` |

### config.yaml 新增
```yaml
send:
  auto_send: false        # false = 干跑/只填不发(默认); true = 满足放行条件才真发
  min_delay_s: 3
  max_delay_s: 8
  max_sends_per_run: 50
loop:
  only_red_dot_stores: true   # true=仅红点店铺(主方案); false=全店遍历(兜底)
high_confidence_intents:
  - thanks
  - logistics
  - not_received
  - urging
```

## 7. 错误处理

- 单个会话异常（元素缺失/超时/生成失败）：截图 + 记日志（状态=异常）+ **继续下一条**，不中断循环。
- 单个店铺异常：截图 + 记日志 + 继续下一店。
- 发送失败（发后验证不通过）：状态记「发送失败」，sent=False，继续。
- 达发送上限：后续会话只填充，状态记「达发送上限-仅填充」。

## 8. 测试

**单元测试（纯逻辑）：**
- `classify_intent` 新增 urging 用例（俄/中/英）及优先级（催促 vs 物流）。
- `should_auto_send` 真值表：风险×意图×auto_send 各组合。
- 发后验证的气泡匹配：用 fixture 构造「最后一条 user-seller 文本=X」，验证比较逻辑。

**冒烟（真实站点）：**
- 多店铺遍历 dry-run（`auto_send:false`）：遍历红点店铺、逐条填充、写日志、不真发；打印处理条数。
- 单条真发：临时 `auto_send:true` 且选一条明确高置信（如道谢）会话，验证发送+发后验证+延时；谨慎执行。

## 9. 验收标准

- dry-run 模式下：能自动遍历所有有未读的店铺，对每条未读会话填入回复并写日志，全程不发送，单店异常不影响其它店。
- `auto_send:true` 下：仅对「非高风险+高置信意图」的会话自动发送，发送间有随机延时，达上限后停止发送，发后验证生效；高风险与 `other` 意图绝不自动发。
- 新增 urging 意图分类正确且优先级正确。
