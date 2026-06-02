# 多店铺循环 + 自动发送 + 意图细分 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在已完成的单会话 MVP 之上，扩展为自动遍历有未读的店铺、逐条处理全部未读会话，并在「非高风险+高置信意图」约束下安全自动发送（默认关闭，dry-run）。

**Architecture:** 新增 `core/sender.py`（发送+放行纯逻辑+发后验证）与 `core/store_navigator.py`（店铺遍历+循环编排），扩展 `core/message_reader.py`（按ID列举/打开会话）与 `core/ai_reply.py`（urging 意图）。纯逻辑 TDD 单测，浏览器交互用 dry-run 冒烟验证。

**Tech Stack:** Python 3.12、Playwright、BeautifulSoup4、pytest（沿用 MVP 栈）。

设计文档：`docs/superpowers/specs/2026-06-02-multistore-autosend-design.md`

**现有接口（勿破坏）：** `MessageReader(page,cfg)` 已有 `select_shop/switch_tab/open_first_conversation/read_last_customer_message/read_order/fill_reply`；`BrowserSession` 有 `start/login/open_console/page/screenshot/close`；`ai_reply` 有 `detect_language/classify_intent/generate_reply`；`risk.detect_risk`；`logger.log_record`。

---

## Task 1: 新增 urging（催促）意图

**Files:**
- Modify: `core/ai_reply.py`
- Modify: `tests/test_ai_reply_logic.py`

- [ ] **Step 1: 追加失败测试到 tests/test_ai_reply_logic.py**

```python
def test_intent_urging_russian():
    assert classify_intent("Сколько ещё ждать посылку?") == "urging"

def test_intent_urging_chinese():
    assert classify_intent("怎么还没发货，太慢了") == "urging"

def test_intent_urging_priority_over_logistics():
    # 同时含催促与物流词时, 催促优先
    assert classify_intent("когда же придёт, сколько ждать") == "urging"
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/test_ai_reply_logic.py -v`
Expected: 新 3 个 FAIL（返回 "logistics" 或 "other"）

- [ ] **Step 3: 修改 core/ai_reply.py**

在 `_INTENT_KEYWORDS` 字典中**新增 urging 项**（放在 not_received 之后、logistics 之前不影响字典，关键在 classify_intent 的遍历顺序）：

```python
_INTENT_KEYWORDS = {
    "thanks": ["спасибо", "благодар", "thank", "thanks", "谢谢", "感谢"],
    "urging": ["сколько ждать", "сколько ещё ждать", "сколько еще ждать", "когда же",
               "так долго", "долго", "还没发", "还没到", "催", "太慢", "怎么还没",
               "hurry", "when will", "how long", "too long"],
    "not_received": ["не получил", "не пришл", "не доставлен", "not received",
                     "didn't receive", "没有收到", "没收到", "未收到"],
    "logistics": ["когда придёт", "когда придет", "где посылка", "где заказ",
                  "отслежив", "доставка", "where is my", "tracking", "delivery",
                  "物流", "快递", "什么时候到", "发货"],
}
```

并把 `classify_intent` 的遍历顺序改为含 urging（thanks → urging → not_received → logistics）：

```python
def classify_intent(text: str) -> str:
    if not text:
        return "other"
    low = text.lower()
    for intent in ("thanks", "urging", "not_received", "logistics"):
        if any(kw in low for kw in _INTENT_KEYWORDS[intent]):
            return intent
    return "other"
```

- [ ] **Step 4: 运行确认通过**

Run: `python -m pytest tests/test_ai_reply_logic.py -v`
Expected: 全部 PASS（含新 3 个）

- [ ] **Step 5: Commit**

```bash
git add core/ai_reply.py tests/test_ai_reply_logic.py
git commit -m "feat: 新增urging催促意图(优先于物流)"
```

---

## Task 2: 自动发送放行逻辑 should_auto_send（纯函数）

**Files:**
- Create: `core/sender.py`
- Create: `tests/test_sender_logic.py`

- [ ] **Step 1: 写失败测试**

```python
from core.sender import should_auto_send

CFG = {"send": {"auto_send": True},
       "high_confidence_intents": ["thanks", "logistics", "not_received", "urging"]}
CFG_OFF = {"send": {"auto_send": False},
           "high_confidence_intents": ["thanks", "logistics", "not_received", "urging"]}

def test_high_confidence_non_risk_sends():
    assert should_auto_send(False, "logistics", CFG) is True

def test_other_intent_never_sends():
    assert should_auto_send(False, "other", CFG) is False

def test_risk_never_sends():
    assert should_auto_send(True, "logistics", CFG) is False

def test_auto_send_off_never_sends():
    assert should_auto_send(False, "thanks", CFG_OFF) is False
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/test_sender_logic.py -v`
Expected: FAIL（ModuleNotFoundError）

- [ ] **Step 3: 实现 core/sender.py（先只放纯函数）**

```python
def should_auto_send(risk: bool, intent: str, cfg: dict) -> bool:
    return (
        bool(cfg["send"]["auto_send"])
        and not risk
        and intent in cfg["high_confidence_intents"]
    )
```

- [ ] **Step 4: 运行确认通过**

Run: `python -m pytest tests/test_sender_logic.py -v`
Expected: PASS（4 passed）

- [ ] **Step 5: Commit**

```bash
git add core/sender.py tests/test_sender_logic.py
git commit -m "feat: 自动发送放行逻辑should_auto_send(纯函数)"
```

---

## Task 3: 发后验证 reply_was_sent（纯函数）

**Files:**
- Modify: `core/sender.py`
- Create: `tests/test_sender_verify.py`

复用 `core/message_parser.parse_messages`。验证逻辑：取最后一条「我方气泡(role=seller)」，把其 original+translation 拼接并去空白，检查所发回复去空白后的前 20 字符是否包含其中。

- [ ] **Step 1: 写失败测试**

```python
from core.sender import reply_was_sent

def _msgs(seller_text):
    return [
        {"role": "customer", "time": "t", "original": "Где заказ?", "translation": None},
        {"role": "seller", "time": "t", "original": seller_text, "translation": None},
    ]

def test_verify_matches_sent_text():
    assert reply_was_sent(_msgs("Здравствуйте! Ваш заказ уже в пути."),
                          "Здравствуйте! Ваш заказ уже в пути.") is True

def test_verify_matches_with_whitespace_differences():
    assert reply_was_sent(_msgs("Здравствуйте!  Ваш  заказ  в пути"),
                          "Здравствуйте! Ваш заказ в пути") is True

def test_verify_fails_when_last_seller_differs():
    assert reply_was_sent(_msgs("совсем другой текст ответа здесь"),
                          "Здравствуйте! Ваш заказ уже в пути.") is False

def test_verify_fails_when_no_seller_bubble():
    msgs = [{"role": "customer", "time": "t", "original": "x", "translation": None}]
    assert reply_was_sent(msgs, "anything") is False
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/test_sender_verify.py -v`
Expected: FAIL（reply_was_sent 不存在）

- [ ] **Step 3: 追加到 core/sender.py（在文件顶部加 import）**

```python
from core.message_parser import parse_messages


def reply_was_sent(messages: list[dict], expected_text: str) -> bool:
    sellers = [m for m in messages if m["role"] == "seller" and m["original"]]
    if not sellers:
        return False
    last = sellers[-1]
    full = " ".join(p for p in (last.get("original"), last.get("translation")) if p)
    norm_full = "".join(full.split())
    norm_exp = "".join((expected_text or "").split())
    if not norm_exp:
        return False
    chunk = norm_exp[:20]
    return chunk in norm_full
```

- [ ] **Step 4: 运行确认通过**

Run: `python -m pytest tests/test_sender_verify.py -v`
Expected: PASS（4 passed）

- [ ] **Step 5: Commit**

```bash
git add core/sender.py tests/test_sender_verify.py
git commit -m "feat: 发后验证reply_was_sent(纯函数)"
```

---

## Task 4: config.yaml 新增 send/loop/high_confidence_intents

**Files:**
- Modify: `config.yaml`
- Modify: `tests/test_config_loader.py`

- [ ] **Step 1: 追加失败测试到 tests/test_config_loader.py**

```python
def test_config_has_send_and_loop_sections():
    cfg = load_config("config.yaml")
    assert cfg["send"]["auto_send"] is False
    assert cfg["send"]["max_sends_per_run"] == 50
    assert isinstance(cfg["send"]["min_delay_s"], (int, float))
    assert cfg["loop"]["only_red_dot_stores"] in (True, False)
    assert "logistics" in cfg["high_confidence_intents"]
    assert "other" not in cfg["high_confidence_intents"]
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/test_config_loader.py -v`
Expected: 新测试 FAIL（KeyError 'send'）

- [ ] **Step 3: 在 config.yaml 末尾追加（UTF-8）**

```yaml
send:
  auto_send: false        # false=干跑/只填不发(默认); true=满足放行条件才真发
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

- [ ] **Step 4: 运行确认通过**

Run: `python -m pytest tests/test_config_loader.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add config.yaml tests/test_config_loader.py
git commit -m "feat: config新增send/loop/high_confidence_intents"
```

---

## Task 5: MessageReader 增加按ID列举/打开会话

**Files:**
- Modify: `core/message_reader.py`

> 这两个方法操作 live DOM（locator），不做单测；由 Task 8 的循环冒烟验证。会话项首个 `<p>` 文本即会话ID（UUID）。

- [ ] **Step 1: 在 MessageReader 类中追加两个方法**（放在 `open_first_conversation` 之后）

```python
    def list_conversation_ids(self) -> list[str]:
        items = self.page.locator(self.sel["conversation_item"])
        ids = []
        for i in range(items.count()):
            try:
                cid = items.nth(i).locator("p").first.inner_text().strip()
            except Exception:
                cid = ""
            if cid:
                ids.append(cid)
        return ids

    def open_conversation_by_id(self, conversation_id: str) -> bool:
        items = self.page.locator(self.sel["conversation_item"])
        for i in range(items.count()):
            try:
                cid = items.nth(i).locator("p").first.inner_text().strip()
            except Exception:
                continue
            if cid == conversation_id:
                items.nth(i).click()
                self.page.wait_for_timeout(2500)
                return True
        return False
```

- [ ] **Step 2: 静态检查（导入无误）**

Run: `python -c "from core.message_reader import MessageReader; print('ok', hasattr(MessageReader,'list_conversation_ids'), hasattr(MessageReader,'open_conversation_by_id'))"`
Expected: `ok True True`

- [ ] **Step 3: 确认现有测试未被破坏**

Run: `python -m pytest -q`
Expected: 既有测试全部 PASS（未新增本任务单测，属预期）

- [ ] **Step 4: Commit**

```bash
git add core/message_reader.py
git commit -m "feat: MessageReader增加按ID列举/打开会话"
```

---

## Task 6: sender.send_reply（点发送+随机延时+发后验证，live 动作）

**Files:**
- Modify: `core/sender.py`

> live 动作，不单测；由真实发送冒烟验证（Task 9）。

- [ ] **Step 1: 追加到 core/sender.py（顶部补 import random, time）**

```python
import random
import time
```
（与已有 import 放一起）

并追加函数：

```python
def send_reply(page, cfg: dict, expected_text: str) -> dict:
    sel = cfg["selectors"]
    s = cfg["send"]
    try:
        page.click(sel["send_button"])
    except Exception as e:
        return {"sent": False, "verified": False, "error": f"点击发送失败: {e}"}
    page.wait_for_timeout(2500)
    try:
        html = page.locator(sel["chat_data"]).inner_html()
        msgs = parse_messages(f"<div class='chatData'>{html}</div>")
        verified = reply_was_sent(msgs, expected_text)
    except Exception as e:
        verified = False
    time.sleep(random.uniform(s["min_delay_s"], s["max_delay_s"]))
    return {"sent": True, "verified": verified,
            "error": None if verified else "发后验证未通过"}
```

- [ ] **Step 2: 静态检查**

Run: `python -c "from core.sender import send_reply, should_auto_send, reply_was_sent; print('ok')"`
Expected: `ok`

- [ ] **Step 3: 确认既有测试未破坏**

Run: `python -m pytest -q`
Expected: 全 PASS

- [ ] **Step 4: Commit**

```bash
git add core/sender.py
git commit -m "feat: send_reply点发送+随机延时+发后验证"
```

---

## Task 7: store_navigator 店铺遍历 + 循环编排

**Files:**
- Create: `core/store_navigator.py`

> live 编排，不单测；由 Task 8 dry-run 冒烟验证。红点检测用计算样式启发式，并在冒烟时校验是否合理（若全部/全不命中则改用兜底 `only_red_dot_stores:false`）。

- [ ] **Step 1: 创建 core/store_navigator.py**

```python
import time
import traceback

from core import risk as risk_mod
from core import ai_reply
from core import sender as sender_mod


def list_unread_stores(page, cfg: dict) -> list[str]:
    """返回需要处理的店铺名列表。only_red_dot_stores=True 时按红点过滤; 否则返回全部。"""
    sel = cfg["selectors"]
    items = page.locator(sel["shop_list_item"])
    n = items.count()
    all_names = []
    for i in range(n):
        try:
            all_names.append(items.nth(i).inner_text().strip())
        except Exception:
            pass
    if not cfg["loop"]["only_red_dot_stores"]:
        return all_names

    red = []
    for i in range(n):
        li = items.nth(i)
        try:
            name = li.inner_text().strip()
            has_dot = li.evaluate(
                """el => {
                    const sp = el.querySelector('span');
                    if (!sp) return false;
                    const bg = getComputedStyle(sp).backgroundColor || '';
                    const m = bg.match(/rgba?\\(([^)]+)\\)/);
                    if (!m) return false;
                    const p = m[1].split(',').map(x => parseFloat(x));
                    const a = p.length === 4 ? p[3] : 1;
                    // 有非透明、且非接近白色的背景 => 视为红点(未读)
                    return a > 0 && !(p[0] > 240 && p[1] > 240 && p[2] > 240);
                }"""
            )
        except Exception:
            has_dot = False
        if has_dot:
            red.append(name)
    # 启发式失效保护: 若一个都没命中, 退回全部(避免漏处理)
    return red if red else all_names


def _new_record(shop, conversation_id=None):
    return {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "shop": shop,
            "conversation_id": conversation_id, "customer_msg": None, "order_id": None,
            "status": None, "logistics": None, "ai_reply": None,
            "risk": False, "state": "init", "sent": False}


def process_all(session, reader, cfg, log_fn) -> dict:
    """遍历店铺->每店全部未读会话: 读->风控->生成->填充->(放行则)发送->日志。"""
    page = session.page
    sent_count = 0
    processed = set()
    stores = list_unread_stores(page, cfg)
    for shop in stores:
        try:
            if not reader.select_shop(shop):
                continue
            reader.switch_tab(cfg["target"]["tab"])
            for cid in reader.list_conversation_ids():
                if cid in processed:
                    continue
                processed.add(cid)
                rec = _new_record(shop, cid)
                try:
                    if not reader.open_conversation_by_id(cid):
                        rec["state"] = "异常:会话未找到"
                        log_fn(rec); continue
                    msg = reader.read_last_customer_message()
                    if not msg:
                        rec["state"] = "异常:未读到客户消息"
                        session.screenshot("no_message"); log_fn(rec); continue
                    text = msg["original"]
                    rec["customer_msg"] = text
                    order = reader.read_order()
                    rec["order_id"] = order.get("order_id")
                    rec["status"] = order.get("status")
                    rec["logistics"] = order.get("logistics")

                    hit, matched = risk_mod.detect_risk(text, cfg["risk_keywords"])
                    if hit:
                        rec["risk"] = True
                        rec["state"] = f"需要人工处理(命中:{','.join(matched)})"
                        session.screenshot("risk_manual"); log_fn(rec); continue

                    lang = ai_reply.detect_language(text)
                    intent = ai_reply.classify_intent(text)
                    reply = ai_reply.generate_reply(text, order, lang, intent, cfg["deepseek"])
                    rec["ai_reply"] = reply
                    reader.fill_reply(reply)

                    if sender_mod.should_auto_send(False, intent, cfg):
                        if sent_count < cfg["send"]["max_sends_per_run"]:
                            res = sender_mod.send_reply(page, cfg, reply)
                            if res["sent"] and res["verified"]:
                                sent_count += 1
                                rec["sent"] = True
                                rec["state"] = "已发送"
                            else:
                                rec["state"] = "发送失败:" + (res["error"] or "")
                                session.screenshot("send_failed")
                        else:
                            rec["state"] = "达发送上限-仅填充"
                    else:
                        rec["state"] = "已填充待人工确认"
                    log_fn(rec)
                except Exception:
                    rec["state"] = "异常:" + traceback.format_exc().splitlines()[-1]
                    session.screenshot("conv_exception")
                    log_fn(rec)
                    continue
        except Exception:
            session.screenshot("store_exception")
            continue
    return {"stores": len(stores), "processed": len(processed), "sent": sent_count}
```

- [ ] **Step 2: 静态检查**

Run: `python -c "from core.store_navigator import list_unread_stores, process_all; print('ok')"`
Expected: `ok`

- [ ] **Step 3: 确认既有测试未破坏**

Run: `python -m pytest -q`
Expected: 全 PASS

- [ ] **Step 4: Commit**

```bash
git add core/store_navigator.py
git commit -m "feat: store_navigator店铺遍历+多会话循环编排"
```

---

## Task 8: main.py 改为多店铺循环入口 + dry-run 冒烟

**Files:**
- Modify: `main.py`
- Create: `scripts/smoke_loop.py`

- [ ] **Step 1: 修改 main.py**——保留 `run_single`/`_finish` 不动，新增 `run_loop` 并把 `__main__` 改为调用 `run_loop`。在文件顶部 import 区追加：

```python
from core import store_navigator
```

在 `_finish` 之后、`if __name__` 之前新增：

```python
def run_loop():
    load_dotenv()
    cfg = load_config("config.yaml")
    session = BrowserSession(cfg).start()
    try:
        if not session.login():
            print("RESULT: 异常:登录失败")
            session.screenshot("login_failed")
            return
        session.open_console()
        reader = MessageReader(session.page, cfg)
        summary = store_navigator.process_all(
            session, reader, cfg, lambda r: log_record(LOG_XLSX, r)
        )
        print("LOOP DONE:", summary)
        return summary
    except Exception:
        traceback.print_exc()
        session.screenshot("loop_exception")
    finally:
        try:
            if sys.stdin.isatty():
                input("处理完成，回车关闭浏览器...")
        except EOFError:
            pass
        session.close()
```

把末尾：

```python
if __name__ == "__main__":
    run_single()
```

改为：

```python
if __name__ == "__main__":
    run_loop()
```

- [ ] **Step 2: 创建 scripts/smoke_loop.py**

```python
import sys
from core.config_loader import load_config
from core.browser import BrowserSession
from core.message_reader import MessageReader
from core import store_navigator

cfg = load_config("config.yaml")
cfg["send"]["auto_send"] = False          # 强制 dry-run
records = []
s = BrowserSession(cfg).start()
try:
    assert s.login(), "登录失败"
    s.open_console()
    reader = MessageReader(s.page, cfg)
    summary = store_navigator.process_all(s, reader, cfg, lambda r: records.append(r))
    print("SUMMARY:", summary)
    states = {}
    for r in records:
        states[r["state"]] = states.get(r["state"], 0) + 1
    print("STATE COUNTS:", states)
    assert summary["processed"] >= 0
    print("SMOKE LOOP PASS")
finally:
    s.close()
```

- [ ] **Step 3: 运行 dry-run 冒烟（真实站点，不发送）**

Run（PowerShell，仓库根）：`$env:PYTHONIOENCODING="utf-8"; $env:PYTHONPATH="."; python scripts/smoke_loop.py`
Expected: 打印 `SUMMARY: {'stores': N, 'processed': M, 'sent': 0}`（sent 必须为 0，dry-run）、各状态计数、`SMOKE LOOP PASS`。ddddocr 失败则重跑（最多 3 次）。
**红点校验**：观察 `stores` 数是否合理（不应等于全部 50 也不应为 0）。若等于全部或为 0，说明红点启发式不准——把 `config.yaml` 的 `loop.only_red_dot_stores` 改为 `false`（走兜底全遍历，每店空 Unread 自动跳过），重跑确认仍 `SMOKE LOOP PASS`。在报告里说明最终采用主方案还是兜底。

- [ ] **Step 4: 确认既有单测未破坏**

Run: `python -m pytest -q`
Expected: 全 PASS

- [ ] **Step 5: Commit**

```bash
git add main.py scripts/smoke_loop.py config.yaml
git commit -m "feat: main改为多店铺循环入口 + dry-run冒烟通过"
```

---

## Task 9: 单条真实发送验证（auto_send 开，谨慎）

**Files:**
- Create: `scripts/smoke_send_one.py`

> 目的：验证 send_reply 真正发送+发后验证+延时全链路。仅发 1 条，且选高置信意图。需 `.env` 有有效 DEEPSEEK_API_KEY。

- [ ] **Step 1: 创建 scripts/smoke_send_one.py**

```python
import sys
from core.config_loader import load_config
from core.browser import BrowserSession
from core.message_reader import MessageReader
from core import risk as risk_mod, ai_reply, sender

cfg = load_config("config.yaml")
cfg["send"]["auto_send"] = True
cfg["send"]["max_sends_per_run"] = 1

s = BrowserSession(cfg).start()
try:
    assert s.login(), "登录失败"
    s.open_console()
    r = MessageReader(s.page, cfg)
    assert r.select_shop(cfg["target"]["shop"]), "选店铺失败"
    r.switch_tab(cfg["target"]["tab"])
    ids = r.list_conversation_ids()
    print("conv ids:", ids)
    sent_done = False
    for cid in ids:
        r.open_conversation_by_id(cid)
        msg = r.read_last_customer_message()
        if not msg:
            continue
        text = msg["original"]
        hit, _ = risk_mod.detect_risk(text, cfg["risk_keywords"])
        intent = ai_reply.classify_intent(text)
        print(f"cid={cid} intent={intent} risk={hit} msg={text[:40]!r}")
        if sender.should_auto_send(hit, intent, cfg):
            order = r.read_order()
            lang = ai_reply.detect_language(text)
            reply = ai_reply.generate_reply(text, order, lang, intent, cfg["deepseek"])
            r.fill_reply(reply)
            res = sender.send_reply(s.page, cfg, reply)
            print("SEND RESULT:", res, "| reply:", reply[:60])
            sent_done = True
            break
    if not sent_done:
        print("没有符合放行条件的高置信会话可发(全部为other/风险)，未发送。")
    print("SMOKE SEND DONE")
finally:
    s.close()
```

- [ ] **Step 2: 运行（真实发送，谨慎）**

前置：与用户确认可以对真实客户发 1 条测试消息。
Run: `$env:PYTHONIOENCODING="utf-8"; $env:PYTHONPATH="."; python scripts/smoke_send_one.py`
Expected: 若存在高置信会话 → `SEND RESULT: {'sent': True, 'verified': True, 'error': None}`；否则打印未发送说明。`SMOKE SEND DONE`。

> 注：此步可能因当前无高置信未读会话而不实际发送，属正常；只要全链路无报错即视为通过。若 `verified` 为 False，需检查发后验证逻辑或平台是否有延迟/翻译导致气泡文本不匹配。

- [ ] **Step 3: Commit**

```bash
git add scripts/smoke_send_one.py
git commit -m "test: 单条真实发送冒烟脚本"
```

- [ ] **Step 4: 更新 README**——在「运行」与「测试」部分追加多店铺循环与发送开关说明：

在 README.md 的「运行」段后追加：
```markdown
默认 `python main.py` 现在执行**多店铺循环**(run_loop)：遍历有未读的店铺、逐条处理全部未读会话。
发送行为由 config.yaml `send.auto_send` 控制：`false`(默认)=只填不发(干跑)；`true`=仅对「非高风险+高置信意图」自动发送，带随机延时与单次上限。调试单会话用 `run_single`。
```
在「测试」段追加：
```markdown
$env:PYTHONPATH="."; python scripts/smoke_loop.py       # 多店铺循环 dry-run 冒烟
$env:PYTHONPATH="."; python scripts/smoke_send_one.py   # 单条真实发送验证(谨慎,会真发)
```
Commit:
```bash
git add README.md
git commit -m "docs: README补充多店铺循环与发送开关说明"
```

---

## Self-Review 结果

**Spec 覆盖：**
- 自动发送放行(非高风险+高置信+开关) → Task 2 `should_auto_send` ✅
- 置信度模型(other 永不发) → Task 2 测试 `test_other_intent_never_sends` ✅
- dry-run(auto_send:false) → Task 4 默认 false + Task 8 强制 dry-run 冒烟 ✅
- 随机延时 → Task 6 `send_reply` ✅
- 单次发送上限 → Task 7 `process_all` 中 `sent_count < max_sends_per_run` ✅
- 发后验证 → Task 3 `reply_was_sent` + Task 6 集成 ✅
- 多店铺遍历(仅红点+兜底) → Task 7 `list_unread_stores` + Task 8 红点校验 ✅
- 每店全部未读会话 → Task 7 `list_conversation_ids` 循环 ✅
- 幂等 → Task 7 `processed` 集合 ✅
- urging 意图+优先级 → Task 1 ✅
- 单会话异常不中断 → Task 7 内层 try/except continue ✅
- 单店异常不中断 → Task 7 外层 try/except continue ✅
- config 新增段 → Task 4 ✅
- main 改循环入口/保留 run_single → Task 8 ✅

**占位符扫描：** 无 TBD/TODO；每个代码步骤含完整代码。

**类型一致性：** `should_auto_send(risk,intent,cfg)`、`reply_was_sent(messages,expected_text)`、`send_reply(page,cfg,expected_text)->{sent,verified,error}`、`process_all(session,reader,cfg,log_fn)`、`list_unread_stores(page,cfg)`、`list_conversation_ids()`、`open_conversation_by_id(cid)` 在各任务与 Task 7/8 调用处签名一致。record 字段与现有 `logger._FIELD_ORDER` 一致（time/shop/conversation_id/customer_msg/order_id/status/logistics/ai_reply/risk/state/sent）。

**备注：** `process_all` 调用 `should_auto_send(False, intent, cfg)` 传 risk=False 是因为高风险已在前面 `continue` 拦截，到达该行必为非高风险——逻辑正确，非笔误。
