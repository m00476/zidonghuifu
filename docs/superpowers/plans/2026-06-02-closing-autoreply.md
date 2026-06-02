# 闲聊/结束语自动结束 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 检测到与订单无关的闲聊/结束语（谢谢、OK、表情、等会去取等）时，不调 DeepSeek，直接填入固定俄语回复并按 auto_send 决定是否发送，避免无休止往返。

**Architecture:** 新增纯函数 `ai_reply.is_closing_message(text, cfg)`；`process_all` 与 `run_single` 在风控通过后先判断结束语，命中则用 `config.closing_reply`、intent=`closing`（已在 high_confidence_intents），否则走原 DeepSeek 流程。

**Tech Stack:** Python 3.12、pytest（沿用现有栈）。

设计文档：`docs/superpowers/specs/2026-06-02-closing-autoreply-design.md`

**现有接口：** `core/ai_reply.py` 有 `detect_language/pick_reply_language/classify_intent/generate_reply`。`store_navigator.process_all` 中生成块为 `lang=pick_reply_language;intent=classify_intent;reply=generate_reply;rec["ai_reply"]=reply;reader.fill_reply(reply)`。`main.run_single` 同结构（变量名 `customer_text`/`record`）。`should_auto_send(False, intent, cfg)` 按 `intent in cfg["high_confidence_intents"]` 放行。

---

## Task 1: is_closing_message 纯函数

**Files:**
- Modify: `core/ai_reply.py`
- Create: `tests/test_closing.py`

- [ ] **Step 1: 写失败测试**

```python
from core.ai_reply import is_closing_message

CFG = {"closing_max_len": 12, "closing_keywords": [
    "спасибо", "спасибо большое", "спс", "ок", "хорошо", "заберу позже",
    "谢谢", "好的", "收到", "等会去取", "ok", "thanks", "thank you", "got it"]}

def test_closing_keyword_short():
    assert is_closing_message("спасибо", CFG) is True
    assert is_closing_message("Спасибо!", CFG) is True
    assert is_closing_message("ок", CFG) is True
    assert is_closing_message("好的", CFG) is True
    assert is_closing_message("thanks", CFG) is True

def test_closing_exact_keyword_over_maxlen():
    # "спасибо большое" 长度>12, 但整条就是关键词 -> 仍算结束语
    assert is_closing_message("спасибо большое", CFG) is True

def test_closing_pure_emoji():
    assert is_closing_message("🙏", CFG) is True
    assert is_closing_message("👍😊", CFG) is True

def test_question_is_not_closing():
    assert is_closing_message("спасибо, а где заказ?", CFG) is False
    assert is_closing_message("Где мой заказ?", CFG) is False
    assert is_closing_message("什么时候到？", CFG) is False

def test_long_sentence_not_closing():
    assert is_closing_message(
        "спасибо большое за вашу помощь и за очень быструю доставку моего товара", CFG) is False

def test_empty_not_closing():
    assert is_closing_message("", CFG) is False
    assert is_closing_message("   ", CFG) is False
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/test_closing.py -v`
Expected: FAIL（ImportError: is_closing_message）

- [ ] **Step 3: 实现（追加到 core/ai_reply.py；顶部已有 `import re`，新增 `import string`）**

在文件顶部 import 区加 `import string`，并在 `pick_reply_language` 之后追加：

```python
_CLOSING_PUNCT = set(string.punctuation + "，。！？、；：“”‘’（）【】…—·～「」،")
_EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF"
    "\U00002B00-\U00002BFF️‍]"
)


def is_closing_message(text: str, cfg: dict) -> bool:
    """判断是否为与订单无关的闲聊/结束语(谢谢/OK/表情/等会去取等)。
    含问号则不算; 纯表情/纯标点算; 整条等于关键词算; 短消息含关键词算。"""
    if not text or not text.strip():
        return False
    t = text.strip()
    if "?" in t or "？" in t:
        return False
    no_emoji = _EMOJI_RE.sub("", t)
    stripped = "".join(ch for ch in no_emoji if ch not in _CLOSING_PUNCT and not ch.isspace())
    if stripped == "":
        return True  # 纯表情/纯标点
    kws = [k.lower() for k in cfg.get("closing_keywords", [])]
    low = t.lower()
    core = low.strip("".join(_CLOSING_PUNCT) + " \t\r\n")
    if core in kws:
        return True
    max_len = cfg.get("closing_max_len", 12)
    if len(t) <= max_len and any(kw in low for kw in kws):
        return True
    return False
```

- [ ] **Step 4: 运行确认通过**

Run: `python -m pytest tests/test_closing.py -v`
Expected: PASS（6 passed）

- [ ] **Step 5: Commit**

```bash
git add core/ai_reply.py tests/test_closing.py
git commit -m "feat: is_closing_message识别闲聊/结束语(纯函数)"
```

---

## Task 2: config 新增结束语配置

**Files:**
- Modify: `config.yaml`
- Modify: `tests/test_config_loader.py`

- [ ] **Step 1: 追加失败测试到 tests/test_config_loader.py**

```python
def test_config_closing_section():
    cfg = load_config("config.yaml")
    assert cfg["closing_reply"].startswith("Спасибо")
    assert "спасибо" in cfg["closing_keywords"]
    assert "谢谢" in cfg["closing_keywords"]
    assert cfg["closing_max_len"] == 12
    assert "closing" in cfg["high_confidence_intents"]
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/test_config_loader.py::test_config_closing_section -v`
Expected: FAIL（KeyError 'closing_reply'）

- [ ] **Step 3: 修改 config.yaml**

(a) 在 `high_confidence_intents:` 列表末尾追加一项：
```yaml
high_confidence_intents:
  - thanks
  - logistics
  - not_received
  - urging
  - closing
```
(b) 在文件末尾追加（UTF-8）：
```yaml
closing_reply: "Спасибо, и желаю вам счастливой жизни. Это автоматический ответ; отвечать не нужно. Спасибо."
closing_max_len: 12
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

- [ ] **Step 4: 运行确认通过**

Run: `python -m pytest tests/test_config_loader.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add config.yaml tests/test_config_loader.py
git commit -m "feat: config新增closing_reply/closing_keywords + closing高置信意图"
```

---

## Task 3: 接入 process_all 与 run_single

**Files:**
- Modify: `core/store_navigator.py`
- Modify: `main.py`

> 编排接入，无新单测；由 Task 4 dry-run 冒烟验证。

- [ ] **Step 1: 修改 core/store_navigator.py 的生成块**

把：
```python
                    lang = ai_reply.pick_reply_language(text, cfg)
                    intent = ai_reply.classify_intent(text)
                    reply = ai_reply.generate_reply(text, order, lang, intent, cfg["deepseek"])
                    rec["ai_reply"] = reply
                    reader.fill_reply(reply)
```
替换为：
```python
                    if ai_reply.is_closing_message(text, cfg):
                        reply = cfg["closing_reply"]
                        intent = "closing"
                    else:
                        lang = ai_reply.pick_reply_language(text, cfg)
                        intent = ai_reply.classify_intent(text)
                        reply = ai_reply.generate_reply(text, order, lang, intent, cfg["deepseek"])
                    rec["ai_reply"] = reply
                    reader.fill_reply(reply)
```

- [ ] **Step 2: 修改 main.py 的 run_single 生成块（约 65-70 行）**

把：
```python
        lang = ai_reply.pick_reply_language(customer_text, cfg)
        intent = ai_reply.classify_intent(customer_text)
        reply = ai_reply.generate_reply(customer_text, order, lang, intent, cfg["deepseek"])
        record["ai_reply"] = reply

        reader.fill_reply(reply)
```
替换为：
```python
        if ai_reply.is_closing_message(customer_text, cfg):
            reply = cfg["closing_reply"]
            intent = "closing"
        else:
            lang = ai_reply.pick_reply_language(customer_text, cfg)
            intent = ai_reply.classify_intent(customer_text)
            reply = ai_reply.generate_reply(customer_text, order, lang, intent, cfg["deepseek"])
        record["ai_reply"] = reply

        reader.fill_reply(reply)
```

- [ ] **Step 3: 静态检查 + 无回归**

Run: `python -c "import main; from core.store_navigator import process_all; print('ok')"`
Expected: `ok`
Run: `python -m pytest -q`
Expected: 全部 PASS

- [ ] **Step 4: Commit**

```bash
git add core/store_navigator.py main.py
git commit -m "feat: process_all/run_single接入结束语固定回复(跳过DeepSeek)"
```

---

## Task 4: dry-run 冒烟验证（真实站点）

**Files:** 无（仅运行验证）

- [ ] **Step 1: 确认 config 为 dry-run**

确保 `config.yaml` 中 `send.auto_send: false`（避免误发）。若为 true，临时改回 false。

- [ ] **Step 2: 运行多店铺 dry-run**

Run（PowerShell，仓库根）：`$env:PYTHONIOENCODING="utf-8"; python main.py`
Expected: `LOOP DONE: {...}` 正常结束。

- [ ] **Step 3: 检查日志中结束语会话用了固定回复**

Run（PowerShell，仓库根）：
```powershell
$env:PYTHONIOENCODING="utf-8"; python -c "from openpyxl import load_workbook; ws=load_workbook('data/logs.xlsx').active; rows=list(ws.iter_rows(min_row=2,values_only=True)); closers=[r for r in rows if r[7] and r[7].startswith('Спасибо, и желаю')]; print('固定结束语命中条数:', len(closers)); [print('  msg=',repr((r[3] or '')[:20])) for r in closers[:8]]"
```
Expected: 命中条数 ≥ 0；若本轮存在 谢谢/OK/表情 类会话，其 `ai_reply` 应为固定文案 `Спасибо, и желаю...`，且对应客户消息确为结束语类。
（若本轮恰好没有结束语会话，命中 0 属正常；可手动找一个发过"спасибо"的会话用 run_single 验证。）

- [ ] **Step 4: 无回归确认**

Run: `python -m pytest -q`
Expected: 全部 PASS（含新增 closing 测试 + config 测试）

---

## Self-Review 结果

**Spec 覆盖：**
- is_closing_message 判定规则(问号否决/纯表情/短消息+关键词/整条等于关键词) → Task 1 ✅
- 固定回复跳过 DeepSeek → Task 3 分支 ✅
- closing 入 high_confidence_intents、发送跟随 auto_send → Task 2(config) + Task 3(intent="closing", 后续 should_auto_send 不变) ✅
- 风控优先(结束语判定在风控之后) → Task 3 替换的代码块位于原风控 `if hit: ... continue` 之后, 顺序不变 ✅
- config closing_reply/closing_max_len/closing_keywords → Task 2 ✅
- 测试: is_closing_message 单测 + 冒烟 → Task 1 + Task 4 ✅

**占位符扫描：** 无 TBD/TODO；代码步骤均含完整代码。

**类型一致性：** `is_closing_message(text, cfg)` 在 Task 1 定义、Task 3 两处调用一致；`cfg["closing_reply"]`/`closing_keywords`/`closing_max_len` 键名跨 Task 1/2/3 一致；intent 字符串 `"closing"` 与 config `high_confidence_intents` 中的 `closing` 一致。
