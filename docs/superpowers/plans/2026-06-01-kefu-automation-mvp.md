# 客服消息自动化辅助系统 MVP 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 用 Playwright 自动登录衡哲科技 ERP 客服系统，读取 Ozon-817 第一条未读会话的客户消息与订单信息，按规则用 DeepSeek 生成客户语言的回复填入输入框（不发送），并写日志、对高风险内容标记人工处理。

**Architecture:** 分两层——纯函数解析层（HTML/文本 → 结构化数据，可离线 TDD，用 `tests/fixtures/` 真实抓取的 HTML）+ 浏览器交互层（Playwright 抓 HTML/点击/填充，调用纯函数）。主流程 `main.py` 编排单会话闭环。

**Tech Stack:** Python 3.12、Playwright(同步API)、ddddocr(验证码)、BeautifulSoup4+lxml(解析)、openpyxl(xlsx日志)、PyYAML(配置)、requests(DeepSeek)、python-dotenv(密钥)、pytest。

设计文档：`docs/superpowers/specs/2026-06-01-kefu-automation-design.md`
真实 fixtures（已存在）：`tests/fixtures/order_panel.html`、`tests/fixtures/chat_data.html`、`tests/fixtures/chat_console.html`

---

## Task 0: 项目脚手架与配置

**Files:**
- Create: `requirements.txt`, `config.yaml`, `.env.example`, `core/__init__.py`, `tests/__init__.py`, `data/.gitkeep`, `screenshots/.gitkeep`

- [ ] **Step 1: 写 requirements.txt**

```
playwright==1.59.0
ddddocr
beautifulsoup4
lxml
openpyxl
PyYAML
requests
python-dotenv
pytest
```

- [ ] **Step 2: 写 config.yaml**（所有选择器/参数集中于此，代码不写死）

```yaml
site:
  login_url: "http://180.167.156.35:7071/#/"
  console_url: "http://180.167.156.35:7071/#/reply_ozon"
account:
  username: "许丹"
  password: "miejue1026"
browser:
  user_data_dir: ".userdata"
  headless: false
  viewport_width: 1600
  viewport_height: 900
  default_timeout_ms: 15000
login:
  max_retries: 3
  captcha_img:   # 验证码图启发式尺寸范围
    min_w: 60
    max_w: 200
    min_h: 20
    max_h: 80
target:
  shop: "Ozon-817"   # MVP 锁定单店铺
  tab: "Unread"      # All / Unread / unreply
selectors:
  login_username: "input[type=text] >> nth=0"
  login_password: "input[type=password]"
  login_captcha: "input[type=text] >> nth=1"
  login_button: "button:has-text('登')"
  shop_list_item: ".shopList ul li"
  shop_current: ".shopList ul li.currShop"
  shop_search: ".searchShop input.el-input__inner"
  tab_item: ".msgHeader .el-col"
  tab_active: ".msgHeader .el-col.currChoose"
  conversation_item: ".buyerLists ul li"
  conversation_current: ".buyerLists ul li.nowBuyer"
  conversation_unread_dot: "sup.el-badge__content.is-dot"
  chat_data: ".chatData"
  order_panel: ".orderDatas"
  order_tab_customer: "#tab-Customer"
  input_box: "textarea.el-textarea__inner"
  send_button: ".submit button"
deepseek:
  base_url: "https://api.deepseek.com/chat/completions"
  model: "deepseek-chat"
  api_key_env: "DEEPSEEK_API_KEY"
  temperature: 0.7
  timeout_s: 30
risk_keywords:   # 命中任一即标记人工, 不调AI
  - 退款
  - 投诉
  - 差评
  - 纠纷
  - 赔偿
  - 补发
  - 取消订单
  - возврат
  - верните деньги
  - жалоба
  - спор
  - компенсац
  - refund
  - complaint
  - dispute
  - chargeback
```

- [ ] **Step 3: 写 .env.example**

```
DEEPSEEK_API_KEY=sk-your-key-here
```

- [ ] **Step 4: 建空包文件**

创建 `core/__init__.py`、`tests/__init__.py`（空文件），`data/.gitkeep`、`screenshots/.gitkeep`（空文件）。

- [ ] **Step 5: 安装依赖并验证**

Run: `pip install -r requirements.txt`
Expected: 安装成功（playwright/ddddocr 已在环境中）。

- [ ] **Step 6: Commit**

```bash
git add requirements.txt config.yaml .env.example core tests data screenshots
git commit -m "chore: 项目脚手架与配置(选择器集中config.yaml)"
```

---

## Task 1: 配置加载器 config_loader

**Files:**
- Create: `core/config_loader.py`
- Test: `tests/test_config_loader.py`

- [ ] **Step 1: 写失败测试**

```python
from core.config_loader import load_config

def test_load_config_reads_selectors_and_target():
    cfg = load_config("config.yaml")
    assert cfg["target"]["shop"] == "Ozon-817"
    assert cfg["selectors"]["input_box"] == "textarea.el-textarea__inner"
    assert "退款" in cfg["risk_keywords"]
```

- [ ] **Step 2: 运行确认失败**

Run: `pytest tests/test_config_loader.py -v`
Expected: FAIL（ModuleNotFoundError: core.config_loader）

- [ ] **Step 3: 实现**

```python
import yaml

def load_config(path: str = "config.yaml") -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)
```

- [ ] **Step 4: 运行确认通过**

Run: `pytest tests/test_config_loader.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add core/config_loader.py tests/test_config_loader.py
git commit -m "feat: 配置加载器"
```

---

## Task 2: 订单面板解析 order_reader（纯函数，用真实 fixture）

**Files:**
- Create: `core/order_reader.py`
- Test: `tests/test_order_reader.py`

真实结构：`.orderList dd` 内 `span`=标签、`strong`=值；商品在 `.orderList dt` 内 `p`=名称、两个 `span`=product_id/SKU、`span.orderNumber`=价格+数量。

- [ ] **Step 1: 写失败测试**

```python
from pathlib import Path
from core.order_reader import parse_order_panel

HTML = Path("tests/fixtures/order_panel.html").read_text(encoding="utf-8")

def test_parse_order_basic_fields():
    o = parse_order_panel(HTML)
    assert o["order_id"] == "06855428-0282-1"
    assert o["status"] == "delivered"
    assert o["order_time"] == "2026-05-01 17:12:53"
    assert o["shipment_date"] == "2026-05-08 17:00:00"
    assert o["logistics"] == "Check Logistics Detail"
    assert o["total_orders"] == "1"

def test_parse_order_products():
    o = parse_order_panel(HTML)
    assert len(o["products"]) == 3
    p = o["products"][0]
    assert p["name"] == "Коробка для приправ для перца"
    assert p["product_id"] == "3268077734"
    assert p["sku"] == "KDHG5942-YL@#Ozon-817"
    assert p["qty"] == "1 件"
    assert "21.8400CNY" in p["price"]

def test_parse_order_empty_html_returns_empty_dict():
    o = parse_order_panel("<div class='orderDatas'></div>")
    assert o["order_id"] is None
    assert o["products"] == []
```

- [ ] **Step 2: 运行确认失败**

Run: `pytest tests/test_order_reader.py -v`
Expected: FAIL（ModuleNotFoundError）

- [ ] **Step 3: 实现**

```python
from bs4 import BeautifulSoup

# .orderList dd 中文/印尼语混合标签 -> 统一字段名
_LABEL_MAP = {
    "Status Pesanan": "status",
    "ID Pesanan": "order_id",
    "Waktu Pemesanan": "order_time",
    "SHIPMENT DATA": "shipment_date",
    "Logistics": "logistics",
}

def parse_order_panel(html: str) -> dict:
    soup = BeautifulSoup(html, "lxml")
    result = {
        "order_id": None, "status": None, "order_time": None,
        "shipment_date": None, "logistics": None, "total_orders": None,
        "products": [],
    }
    # Total Orders
    co = soup.select_one(".customerOrder")
    if co:
        b = co.select_one("b")
        if b:
            result["total_orders"] = b.get_text(strip=True)
    order_list = soup.select_one(".orderList")
    if not order_list:
        return result
    # 字段 dd
    for dd in order_list.select("dd"):
        label_el = dd.find("span")
        value_el = dd.find("strong")
        if not label_el or not value_el:
            continue
        label = label_el.get_text(strip=True).rstrip(":").strip()
        field = _LABEL_MAP.get(label)
        if field:
            result[field] = value_el.get_text(strip=True)
    # 商品 dt
    for dt in order_list.select("dt"):
        name_el = dt.find("p")
        spans = dt.find_all("span")
        if not name_el:
            continue
        product = {
            "name": name_el.get_text(strip=True),
            "product_id": spans[0].get_text(strip=True) if len(spans) > 0 else None,
            "sku": spans[1].get_text(strip=True) if len(spans) > 1 else None,
            "price": None,
            "qty": None,
        }
        num = dt.select_one(".orderNumber")
        if num:
            strong = num.find("strong")
            product["qty"] = strong.get_text(strip=True) if strong else None
            # 价格 = orderNumber 去掉数量部分
            full = num.get_text(" ", strip=True)
            product["price"] = full.replace(product["qty"] or "", "").strip()
        result["products"].append(product)
    return result
```

- [ ] **Step 4: 运行确认通过**

Run: `pytest tests/test_order_reader.py -v`
Expected: PASS（3 passed）

- [ ] **Step 5: Commit**

```bash
git add core/order_reader.py tests/test_order_reader.py
git commit -m "feat: 订单面板解析(真实fixture TDD)"
```

---

## Task 3: 消息解析 message_parser（纯函数，用真实 fixture）

**Files:**
- Create: `core/message_parser.py`
- Test: `tests/test_message_parser.py`

真实结构：`.chatData .chartItem`，类含 `system`=客户（有头像）、`user-seller`=我方。`.txt` 内 `<p>`=原文、`<span style=pre-line>`=译文；未翻译时译文为 "Translate Message"。`.sysTime`=时间。

- [ ] **Step 1: 写失败测试**

```python
from pathlib import Path
from core.message_parser import parse_messages, extract_last_customer_message

HTML = Path("tests/fixtures/chat_data.html").read_text(encoding="utf-8")

def test_parse_messages_roles():
    msgs = parse_messages(HTML)
    assert len(msgs) == 16
    # 第一条客户消息(system)与我方(user-seller)都能识别
    roles = {m["role"] for m in msgs}
    assert roles == {"customer", "seller"}

def test_last_customer_message_is_russian_original():
    msgs = parse_messages(HTML)
    last = extract_last_customer_message(msgs)
    assert last["role"] == "customer"
    # 最后一条客户消息原文为俄语
    assert "Товара" in last["original"]
    # 中文译文被分离
    assert last["translation"] and "商品" in last["translation"]

def test_translate_message_marker_treated_as_no_translation():
    msgs = parse_messages(HTML)
    # 含 "Translate Message" 的消息其 translation 应为 None
    untranslated = [m for m in msgs if m["original"] and "Translate Message" not in m["original"]]
    assert all(m["translation"] != "Translate Message" for m in untranslated)
```

- [ ] **Step 2: 运行确认失败**

Run: `pytest tests/test_message_parser.py -v`
Expected: FAIL（ModuleNotFoundError）

- [ ] **Step 3: 实现**

```python
from bs4 import BeautifulSoup

def parse_messages(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "lxml")
    messages = []
    for item in soup.select(".chartItem"):
        classes = item.get("class", [])
        role = "customer" if "system" in classes else "seller"
        time_el = item.select_one(".sysTime")
        txt_el = item.select_one(".txt")
        original, translation = None, None
        if txt_el:
            p = txt_el.find("p")
            span = txt_el.find("span")
            original = p.get_text(strip=True) if p else txt_el.get_text(strip=True)
            if span:
                t = span.get_text(strip=True)
                translation = t if t and t != "Translate Message" else None
        messages.append({
            "role": role,
            "time": time_el.get_text(strip=True) if time_el else None,
            "original": original,
            "translation": translation,
        })
    return messages

def extract_last_customer_message(messages: list[dict]) -> dict | None:
    for m in reversed(messages):
        if m["role"] == "customer" and m["original"]:
            return m
    return None
```

- [ ] **Step 4: 运行确认通过**

Run: `pytest tests/test_message_parser.py -v`
Expected: PASS（3 passed）

- [ ] **Step 5: Commit**

```bash
git add core/message_parser.py tests/test_message_parser.py
git commit -m "feat: 消息解析+提取客户最后一条消息(真实fixture TDD)"
```

---

## Task 4: 风控检测 risk

**Files:**
- Create: `core/risk.py`
- Test: `tests/test_risk.py`

- [ ] **Step 1: 写失败测试**

```python
from core.risk import detect_risk

KW = ["退款", "投诉", "verните деньги", "возврат", "refund"]

def test_refund_russian_triggers_risk():
    hit, matched = detect_risk("Верните деньги за товар", KW)
    assert hit is True
    assert matched  # 命中词非空

def test_normal_logistics_no_risk():
    hit, matched = detect_risk("Когда придёт мой заказ?", KW)
    assert hit is False
    assert matched == []

def test_case_insensitive():
    hit, _ = detect_risk("I want a REFUND please", KW)
    assert hit is True
```

> 注：第二个测试用 “Верните деньги” 大小写不同，验证大小写不敏感匹配。

- [ ] **Step 2: 运行确认失败**

Run: `pytest tests/test_risk.py -v`
Expected: FAIL（ModuleNotFoundError）

- [ ] **Step 3: 实现**

```python
def detect_risk(text: str, keywords: list[str]) -> tuple[bool, list[str]]:
    if not text:
        return False, []
    low = text.lower()
    matched = [kw for kw in keywords if kw.lower() in low]
    return (len(matched) > 0, matched)
```

- [ ] **Step 4: 运行确认通过**

Run: `pytest tests/test_risk.py -v`
Expected: PASS（3 passed）

- [ ] **Step 5: Commit**

```bash
git add core/risk.py tests/test_risk.py
git commit -m "feat: 高风险关键词检测(多语言/大小写不敏感)"
```

---

## Task 5: 语言识别与意图分类 ai_reply（纯逻辑部分）

**Files:**
- Create: `core/ai_reply.py`
- Test: `tests/test_ai_reply_logic.py`

- [ ] **Step 1: 写失败测试**

```python
from core.ai_reply import detect_language, classify_intent

def test_detect_russian():
    assert detect_language("Товара, который вы не доложили?") == "ru"

def test_detect_english():
    assert detect_language("Where is my order?") == "en"

def test_detect_chinese():
    assert detect_language("你好，请问发货了吗") == "zh"

def test_intent_thanks():
    assert classify_intent("Спасибо большое!") == "thanks"
    assert classify_intent("thank you") == "thanks"

def test_intent_logistics():
    assert classify_intent("Когда придёт посылка?") == "logistics"

def test_intent_not_received():
    assert classify_intent("Я не получил товар") == "not_received"

def test_intent_other_default():
    assert classify_intent("Здравствуйте") == "other"
```

- [ ] **Step 2: 运行确认失败**

Run: `pytest tests/test_ai_reply_logic.py -v`
Expected: FAIL（ModuleNotFoundError）

- [ ] **Step 3: 实现（先只加这两个纯函数）**

```python
import re

def detect_language(text: str) -> str:
    if not text:
        return "en"
    if re.search(r"[Ѐ-ӿ]", text):   # 西里尔
        return "ru"
    if re.search(r"[一-鿿]", text):    # 中日韩
        return "zh"
    return "en"

# 多语言意图关键词（小写匹配）
_INTENT_KEYWORDS = {
    "thanks": ["спасибо", "благодар", "thank", "thanks", "谢谢", "感谢"],
    "not_received": ["не получил", "не пришл", "не доставлен", "not received",
                     "didn't receive", "没有收到", "没收到", "未收到"],
    "logistics": ["когда придёт", "когда придет", "где посылка", "где заказ",
                  "отслежив", "доставка", "where is my", "tracking", "delivery",
                  "物流", "快递", "什么时候到", "发货"],
}

def classify_intent(text: str) -> str:
    if not text:
        return "other"
    low = text.lower()
    # not_received 优先级高于 logistics
    for intent in ("thanks", "not_received", "logistics"):
        if any(kw in low for kw in _INTENT_KEYWORDS[intent]):
            return intent
    return "other"
```

- [ ] **Step 4: 运行确认通过**

Run: `pytest tests/test_ai_reply_logic.py -v`
Expected: PASS（7 passed）

- [ ] **Step 5: Commit**

```bash
git add core/ai_reply.py tests/test_ai_reply_logic.py
git commit -m "feat: 语言识别+意图分类"
```

---

## Task 6: DeepSeek 回复生成 ai_reply.generate_reply（mock HTTP 测试）

**Files:**
- Modify: `core/ai_reply.py`
- Test: `tests/test_ai_reply_generate.py`

- [ ] **Step 1: 写失败测试（monkeypatch requests.post）**

```python
import core.ai_reply as ai

def test_build_prompt_includes_order_and_language():
    order = {"order_id": "06855428-0282-1", "status": "delivered",
             "logistics": "Check Logistics Detail", "products": [{"name": "Box"}]}
    prompt = ai.build_prompt("Где мой заказ?", order, target_lang="ru", intent="logistics")
    assert "06855428-0282-1" in prompt
    assert "delivered" in prompt
    assert "ru" in prompt.lower()

def test_generate_reply_calls_deepseek(monkeypatch):
    class FakeResp:
        status_code = 200
        def raise_for_status(self): pass
        def json(self):
            return {"choices": [{"message": {"content": "Здравствуйте! Ваш заказ доставлен."}}]}
    captured = {}
    def fake_post(url, **kwargs):
        captured["url"] = url
        captured["json"] = kwargs.get("json")
        return FakeResp()
    monkeypatch.setattr(ai.requests, "post", fake_post)
    cfg = {"base_url": "https://api.deepseek.com/chat/completions",
           "model": "deepseek-chat", "api_key_env": "DEEPSEEK_API_KEY",
           "temperature": 0.7, "timeout_s": 30}
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test")
    reply = ai.generate_reply("Где мой заказ?", {"order_id": "X", "status": "delivered", "products": []},
                              target_lang="ru", intent="logistics", deepseek_cfg=cfg)
    assert "доставлен" in reply
    assert captured["json"]["model"] == "deepseek-chat"
```

- [ ] **Step 2: 运行确认失败**

Run: `pytest tests/test_ai_reply_generate.py -v`
Expected: FAIL（AttributeError: build_prompt / generate_reply 不存在）

- [ ] **Step 3: 实现（追加到 core/ai_reply.py）**

```python
import os
import requests

_INTENT_GUIDE = {
    "thanks": "客户只是表达感谢，回复要简短、礼貌、自然。",
    "logistics": "客户在询问物流，请结合订单的物流/配送状态礼貌说明当前情况。",
    "not_received": "客户称未收到货，请提醒其查看物流并明确表示会协助跟进。",
    "urging": "客户在催促包裹，请安抚客户情绪并说明当前物流状态。",
    "other": "请根据客户消息自然、礼貌地回复。",
}

def build_prompt(customer_msg: str, order: dict, target_lang: str, intent: str) -> str:
    products = ", ".join(p.get("name", "") for p in order.get("products", []))
    guide = _INTENT_GUIDE.get(intent, _INTENT_GUIDE["other"])
    return (
        "你是一名专业、友善的跨境电商客服。请根据客户消息和订单信息撰写回复。\n"
        f"必须用目标语言书写（语言代码: {target_lang}；ru=俄语, en=英语）。\n"
        "要求：自然口语化，不要像机器模板，不要加签名，直接给出回复正文。\n"
        f"场景指引：{guide}\n\n"
        f"[订单信息] 订单号: {order.get('order_id')}；订单状态: {order.get('status')}；"
        f"物流: {order.get('logistics')}；商品: {products}\n"
        f"[客户消息] {customer_msg}\n\n回复："
    )

def generate_reply(customer_msg: str, order: dict, target_lang: str,
                   intent: str, deepseek_cfg: dict) -> str:
    api_key = os.environ.get(deepseek_cfg["api_key_env"])
    if not api_key:
        raise RuntimeError(f"缺少环境变量 {deepseek_cfg['api_key_env']}（请在 .env 配置 DeepSeek key）")
    prompt = build_prompt(customer_msg, order, target_lang, intent)
    resp = requests.post(
        deepseek_cfg["base_url"],
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": deepseek_cfg["model"],
            "messages": [{"role": "user", "content": prompt}],
            "temperature": deepseek_cfg.get("temperature", 0.7),
        },
        timeout=deepseek_cfg.get("timeout_s", 30),
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"].strip()
```

- [ ] **Step 4: 运行确认通过**

Run: `pytest tests/test_ai_reply_generate.py -v`
Expected: PASS（2 passed）

- [ ] **Step 5: Commit**

```bash
git add core/ai_reply.py tests/test_ai_reply_generate.py
git commit -m "feat: DeepSeek回复生成+prompt构建(mock测试)"
```

---

## Task 7: 日志 logger（xlsx 写入回读测试）

**Files:**
- Create: `core/logger.py`
- Test: `tests/test_logger.py`

- [ ] **Step 1: 写失败测试**

```python
from pathlib import Path
from core.logger import log_record, HEADERS
from openpyxl import load_workbook

def test_log_creates_file_with_headers_and_row(tmp_path):
    xlsx = tmp_path / "logs.xlsx"
    log_record(str(xlsx), {
        "time": "2026-06-01 10:00:00", "shop": "Ozon-817",
        "conversation_id": "abc", "customer_msg": "Привет",
        "order_id": "06855428-0282-1", "status": "delivered",
        "logistics": "Check Logistics Detail", "ai_reply": "Здравствуйте",
        "risk": False, "state": "filled", "sent": False,
    })
    wb = load_workbook(xlsx)
    ws = wb.active
    assert [c.value for c in ws[1]] == HEADERS
    assert ws.cell(row=2, column=2).value == "Ozon-817"

def test_log_appends_second_row(tmp_path):
    xlsx = tmp_path / "logs.xlsx"
    rec = {"time": "t", "shop": "s", "conversation_id": "c", "customer_msg": "m",
           "order_id": "o", "status": "st", "logistics": "l", "ai_reply": "r",
           "risk": False, "state": "filled", "sent": False}
    log_record(str(xlsx), rec)
    log_record(str(xlsx), rec)
    wb = load_workbook(xlsx)
    assert wb.active.max_row == 3  # 表头 + 2 行
```

- [ ] **Step 2: 运行确认失败**

Run: `pytest tests/test_logger.py -v`
Expected: FAIL（ModuleNotFoundError）

- [ ] **Step 3: 实现**

```python
from pathlib import Path
from openpyxl import Workbook, load_workbook

HEADERS = ["处理时间", "店铺名", "会话ID", "客户消息", "订单号", "订单状态",
           "物流状态", "AI生成回复", "风险标记", "状态", "是否已发送"]

_FIELD_ORDER = ["time", "shop", "conversation_id", "customer_msg", "order_id",
                "status", "logistics", "ai_reply", "risk", "state", "sent"]

def log_record(xlsx_path: str, record: dict) -> None:
    path = Path(xlsx_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        wb = load_workbook(path)
        ws = wb.active
    else:
        wb = Workbook()
        ws = wb.active
        ws.title = "logs"
        ws.append(HEADERS)
    ws.append([record.get(k) for k in _FIELD_ORDER])
    wb.save(path)
```

- [ ] **Step 4: 运行确认通过**

Run: `pytest tests/test_logger.py -v`
Expected: PASS（2 passed）

- [ ] **Step 5: Commit**

```bash
git add core/logger.py tests/test_logger.py
git commit -m "feat: xlsx日志记录"
```

---

## Task 8: 浏览器交互层 browser.py（登录+导航，对真实站点冒烟）

**Files:**
- Create: `core/browser.py`
- Create: `scripts/smoke_login.py`

> 此层依赖真实站点，无法纯单元测试；用冒烟脚本+截图验证。登录逻辑复用已验证的侦察脚本（ddddocr 识别验证码）。

- [ ] **Step 1: 实现 core/browser.py**

```python
import time
from pathlib import Path
from playwright.sync_api import sync_playwright, Page, TimeoutError as PWTimeout
import ddddocr


class BrowserSession:
    def __init__(self, config: dict):
        self.cfg = config
        self.ocr = ddddocr.DdddOcr(show_ad=False)
        self._pw = None
        self.ctx = None
        self.page: Page | None = None

    def start(self):
        b = self.cfg["browser"]
        self._pw = sync_playwright().start()
        self.ctx = self._pw.chromium.launch_persistent_context(
            b["user_data_dir"], headless=b["headless"],
            viewport={"width": b["viewport_width"], "height": b["viewport_height"]},
        )
        self.ctx.set_default_timeout(b["default_timeout_ms"])
        self.page = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()
        return self

    def _needs_login(self) -> bool:
        return self.page.locator(self.cfg["selectors"]["login_password"]).count() > 0

    def _solve_captcha(self) -> str:
        c = self.cfg["login"]["captcha_img"]
        imgs = self.page.locator("img")
        cap = imgs.last
        for i in range(imgs.count()):
            box = imgs.nth(i).bounding_box()
            if box and c["min_w"] < box["width"] < c["max_w"] and c["min_h"] < box["height"] < c["max_h"]:
                cap = imgs.nth(i)
                break
        return self.ocr.classification(cap.screenshot())

    def login(self):
        sel, acc = self.cfg["selectors"], self.cfg["account"]
        self.page.goto(self.cfg["site"]["login_url"], wait_until="networkidle")
        self.page.wait_for_timeout(1500)
        for attempt in range(self.cfg["login"]["max_retries"]):
            if not self._needs_login():
                return True
            self.page.fill(sel["login_username"], acc["username"])
            self.page.fill(sel["login_password"], acc["password"])
            self.page.fill(sel["login_captcha"], self._solve_captcha())
            self.page.click(sel["login_button"])
            self.page.wait_for_timeout(3000)
        return not self._needs_login()

    def open_console(self):
        self.page.goto(self.cfg["site"]["console_url"], wait_until="networkidle")
        self.page.wait_for_selector(self.cfg["selectors"]["shop_list_item"], timeout=20000)

    def screenshot(self, tag: str) -> str:
        ts = time.strftime("%Y%m%d_%H%M%S")
        path = f"screenshots/{ts}_{tag}.png"
        Path("screenshots").mkdir(exist_ok=True)
        try:
            self.page.screenshot(path=path)
        except Exception:
            pass
        return path

    def close(self):
        if self.ctx:
            self.ctx.close()
        if self._pw:
            self._pw.stop()
```

- [ ] **Step 2: 写冒烟脚本 scripts/smoke_login.py**

```python
from core.config_loader import load_config
from core.browser import BrowserSession

cfg = load_config("config.yaml")
s = BrowserSession(cfg).start()
try:
    ok = s.login()
    print("login ok =", ok)
    s.open_console()
    n = s.page.locator(cfg["selectors"]["shop_list_item"]).count()
    print("shop count =", n)
    s.screenshot("smoke_console")
    assert ok and n > 0, "登录或店铺加载失败"
    print("SMOKE PASS")
finally:
    s.close()
```

- [ ] **Step 3: 运行冒烟（真实站点）**

Run: `python scripts/smoke_login.py`
Expected: 输出 `login ok = True`、`shop count > 0`、`SMOKE PASS`；`screenshots/` 下生成控制台截图。
若失败：查看截图与报错，调整 `config.yaml` 选择器或验证码尺寸范围后重跑。

- [ ] **Step 4: Commit**

```bash
git add core/browser.py scripts/smoke_login.py
git commit -m "feat: 浏览器层(ddddocr登录+进入控制台), 冒烟通过"
```

---

## Task 9: 会话读取交互 message_reader.py（抓 HTML 调纯解析，对真实站点冒烟）

**Files:**
- Create: `core/message_reader.py`
- Create: `scripts/smoke_read.py`

- [ ] **Step 1: 实现 core/message_reader.py**

```python
from core.message_parser import parse_messages, extract_last_customer_message
from core.order_reader import parse_order_panel


class MessageReader:
    def __init__(self, page, config: dict):
        self.page = page
        self.cfg = config
        self.sel = config["selectors"]

    def select_shop(self, shop_name: str):
        items = self.page.locator(self.sel["shop_list_item"])
        for i in range(items.count()):
            if items.nth(i).inner_text().strip() == shop_name:
                items.nth(i).click()
                self.page.wait_for_timeout(2000)
                return True
        return False

    def switch_tab(self, tab_text: str):
        tabs = self.page.locator(self.sel["tab_item"])
        for i in range(tabs.count()):
            if tabs.nth(i).inner_text().strip() == tab_text:
                tabs.nth(i).click()
                self.page.wait_for_timeout(1500)
                return True
        return False

    def open_first_conversation(self) -> dict | None:
        items = self.page.locator(self.sel["conversation_item"])
        if items.count() == 0:
            return None
        first = items.first
        conv_id = first.locator("p").first.inner_text().strip()
        first.click()
        self.page.wait_for_timeout(2500)
        return {"conversation_id": conv_id}

    def read_last_customer_message(self) -> dict | None:
        html = self.page.locator(self.sel["chat_data"]).inner_html()
        msgs = parse_messages(f"<div class='chatData'>{html}</div>")
        return extract_last_customer_message(msgs)

    def read_order(self) -> dict:
        try:
            self.page.click(self.sel["order_tab_customer"], timeout=3000)
            self.page.wait_for_timeout(800)
        except Exception:
            pass
        html = self.page.locator(self.sel["order_panel"]).inner_html()
        return parse_order_panel(f"<div class='orderDatas'>{html}</div>")

    def fill_reply(self, text: str):
        self.page.fill(self.sel["input_box"], text)
```

- [ ] **Step 2: 写冒烟脚本 scripts/smoke_read.py**

```python
from core.config_loader import load_config
from core.browser import BrowserSession
from core.message_reader import MessageReader

cfg = load_config("config.yaml")
s = BrowserSession(cfg).start()
try:
    assert s.login(), "登录失败"
    s.open_console()
    r = MessageReader(s.page, cfg)
    assert r.select_shop(cfg["target"]["shop"]), "选店铺失败"
    r.switch_tab(cfg["target"]["tab"])
    conv = r.open_first_conversation()
    print("conversation:", conv)
    msg = r.read_last_customer_message()
    print("last customer msg:", (msg or {}).get("original"))
    order = r.read_order()
    print("order_id:", order.get("order_id"), "status:", order.get("status"))
    s.screenshot("smoke_read")
    assert conv and msg and order.get("order_id"), "读取不完整"
    print("SMOKE READ PASS")
finally:
    s.close()
```

- [ ] **Step 3: 运行冒烟（真实站点）**

Run: `python scripts/smoke_read.py`
Expected: 打印出会话ID、客户俄语原文、订单号/状态；`SMOKE READ PASS`。
若元素读取为空：截图排查，必要时调整 `config.yaml` 选择器。

- [ ] **Step 4: Commit**

```bash
git add core/message_reader.py scripts/smoke_read.py
git commit -m "feat: 会话读取(店铺/标签/会话/消息/订单), 冒烟通过"
```

---

## Task 10: 主流程编排 main.py（单会话闭环，端到端）

**Files:**
- Create: `main.py`

- [ ] **Step 1: 实现 main.py**

```python
import time
import traceback
from dotenv import load_dotenv

from core.config_loader import load_config
from core.browser import BrowserSession
from core.message_reader import MessageReader
from core import risk as risk_mod
from core import ai_reply
from core.logger import log_record

LOG_XLSX = "data/logs.xlsx"


def run_single():
    load_dotenv()
    cfg = load_config("config.yaml")
    session = BrowserSession(cfg).start()
    record = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "shop": cfg["target"]["shop"],
              "conversation_id": None, "customer_msg": None, "order_id": None,
              "status": None, "logistics": None, "ai_reply": None,
              "risk": False, "state": "init", "sent": False}
    try:
        if not session.login():
            record["state"] = "异常:登录失败"
            session.screenshot("login_failed")
            return _finish(record)
        session.open_console()
        reader = MessageReader(session.page, cfg)

        if not reader.select_shop(cfg["target"]["shop"]):
            record["state"] = "异常:店铺未找到"
            session.screenshot("shop_not_found")
            return _finish(record)
        reader.switch_tab(cfg["target"]["tab"])

        conv = reader.open_first_conversation()
        if not conv:
            record["state"] = "无未读会话"
            return _finish(record)
        record["conversation_id"] = conv["conversation_id"]

        msg = reader.read_last_customer_message()
        if not msg:
            record["state"] = "异常:未读到客户消息"
            session.screenshot("no_message")
            return _finish(record)
        customer_text = msg["original"]
        record["customer_msg"] = customer_text

        order = reader.read_order()
        record["order_id"] = order.get("order_id")
        record["status"] = order.get("status")
        record["logistics"] = order.get("logistics")

        # 风控前置拦截
        hit, matched = risk_mod.detect_risk(customer_text, cfg["risk_keywords"])
        if hit:
            record["risk"] = True
            record["state"] = f"需要人工处理(命中:{','.join(matched)})"
            session.screenshot("risk_manual")
            return _finish(record)

        # 生成回复
        lang = ai_reply.detect_language(customer_text)
        intent = ai_reply.classify_intent(customer_text)
        reply = ai_reply.generate_reply(customer_text, order, lang, intent, cfg["deepseek"])
        record["ai_reply"] = reply

        reader.fill_reply(reply)   # 只填充, 不发送
        record["state"] = "已填充待人工确认"
        session.screenshot("reply_filled")
        return _finish(record)
    except Exception:
        record["state"] = "异常:" + traceback.format_exc().splitlines()[-1]
        session.screenshot("exception")
        traceback.print_exc()
        return _finish(record)
    finally:
        # MVP 保留窗口供人工确认; 如需自动关闭改这里
        input("处理完成，回车关闭浏览器...")
        session.close()


def _finish(record):
    log_record(LOG_XLSX, record)
    print("RESULT:", record["state"], "| reply:", (record["ai_reply"] or "")[:60])
    return record


if __name__ == "__main__":
    run_single()
```

- [ ] **Step 2: 端到端运行（真实站点 + 真实 DeepSeek）**

前置：在 `.env` 写入有效 `DEEPSEEK_API_KEY`。
Run: `python main.py`
Expected（针对 Ozon-817 第一条会话，当前为退款纠纷）：
- 控制台打印 `RESULT: 需要人工处理(命中:...)`（因含 возврат/退款类词）
- 输入框**保持为空**，截图 `screenshots/*_risk_manual.png`
- `data/logs.xlsx` 新增一行，风险标记=True、是否已发送=False

- [ ] **Step 3: 验证普通消息分支（手动切到一条物流/道谢会话验证生成）**

在浏览器里手动点开一条非高风险会话后，可临时改 `open_first_conversation` 或在控制台单独调用验证：对物流类消息应生成俄语/英语回复并填入输入框，截图 `*_reply_filled.png`，日志状态=“已填充待人工确认”。

- [ ] **Step 4: 写 README.md（运行说明）**

```markdown
# 客服消息自动化辅助系统 (MVP)

## 安装
pip install -r requirements.txt
cp .env.example .env   # 填入 DEEPSEEK_API_KEY

## 运行
python main.py          # 单店铺(Ozon-817)单会话: 读消息+订单, 生成回复填入输入框(不发送)

## 测试
pytest                  # 纯逻辑单元测试(解析/风控/语言/日志)
python scripts/smoke_login.py   # 登录+控制台冒烟
python scripts/smoke_read.py    # 会话读取冒烟

## 说明
- 登录验证码由 ddddocr 自动识别; token 存 sessionStorage, 每次运行自动重登。
- 高风险消息(退款/投诉/纠纷等)不生成回复, 仅标记“需要人工处理”。
- 所有选择器集中在 config.yaml, 页面改版时改这里即可。
- 第一版不自动发送, 回复仅填入输入框等待人工确认。
```

- [ ] **Step 5: Commit**

```bash
git add main.py README.md
git commit -m "feat: 主流程单会话闭环(读取->风控->生成->填充->日志) + README"
```

---

## Self-Review 结果

**Spec 覆盖核对：**
- 登录复用/自动登录 → Task 8（ddddocr，sessionStorage 每次重登）✅
- 遍历店铺/优先红点 → MVP 锁单店铺 Task 9 `select_shop`；多店铺循环属后续（设计文档非目标）✅
- 切换 Unread/unreply → Task 9 `switch_tab` ✅
- 循环点击会话 → MVP 取第一条 Task 9 `open_first_conversation` ✅
- 读客户最后消息 → Task 3 + Task 9 ✅
- 读订单信息 → Task 2 + Task 9 ✅
- AI 生成回复 → Task 5/6 ✅
- 语言自动判断 → Task 5 `detect_language` ✅
- 不自动发送只填充 → Task 9 `fill_reply` + Task 10（不调用 send）✅
- 日志字段齐全 → Task 7 HEADERS ✅
- 高风险标记人工 → Task 4 + Task 10 前置拦截 ✅
- 异常截图+日志 → Task 8 `screenshot` + Task 10 try/except ✅
- 选择器不写死 → Task 0 config.yaml ✅
- 项目结构 → Task 0-10 ✅
- 先单店铺单消息 MVP → Task 10 ✅
- AI 回复规则(物流/道谢/催促/未收到/高风险) → Task 5 `_INTENT_KEYWORDS` + Task 6 `_INTENT_GUIDE` + Task 4 ✅

**占位符扫描：** 无 TBD/TODO，每个代码步骤含完整代码。

**类型一致性：** `detect_risk` 返回 `(bool, list)` 全程一致；`generate_reply(customer_msg, order, target_lang, intent, deepseek_cfg)` 签名在 Task 6 与 Task 10 调用一致；record 字段名与 logger `_FIELD_ORDER` 一致。

**备注（催促意图）：** 设计含“催促包裹=urging”，Task 5 `classify_intent` 未单列 urging（归入 other/logistics），但 Task 6 `_INTENT_GUIDE` 保留 urging 文案。MVP 可接受；如需精确区分，后续在 `_INTENT_KEYWORDS` 增加 urging 词（如 "сколько ждать"/"hurry"/"催"）即可。
