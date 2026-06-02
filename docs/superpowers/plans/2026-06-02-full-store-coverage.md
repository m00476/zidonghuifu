# 全量店铺覆盖 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 通过路由拦截把 shoplist 请求的 `size=50` 改写为 `size=300`，让左侧渲染全部 174 店，使多店铺循环覆盖全部约 89 个未读店铺，并加单轮店铺数/会话数上限。

**Architecture:** 纯函数 `rewrite_size` 改 URL；`BrowserSession` 注册 Playwright 路由拦截器调用它；`process_all` 增加 `max_stores_per_run`/`max_convs_per_run` 上限；`list_unread_stores` 逻辑不变（已按 unread>0 降序）。

**Tech Stack:** Python 3.12、Playwright、pytest。

设计文档：`docs/superpowers/specs/2026-06-02-full-store-coverage-design.md`

**现有接口：** `core/shop_unread.py` 有 `parse_shop_unread`。`BrowserSession.start()` 创建 `self.page`、`open_console()` 监听 shoplist 捕获 `self.shop_unread`、`__init__` 已 `from core.shop_unread import parse_shop_unread`。`store_navigator.process_all(session, reader, cfg, log_fn)` 与 `list_unread_stores(session, cfg)` 已存在。`config.yaml` 有 `loop.only_red_dot_stores`。

---

## Task 1: rewrite_size 纯函数

**Files:**
- Modify: `core/shop_unread.py`
- Create: `tests/test_rewrite_size.py`

- [ ] **Step 1: 写失败测试**

```python
from core.shop_unread import rewrite_size

def test_rewrite_size_replaces_value():
    url = "http://h/shopeeApi/ozon/conversations/shoplist?page=1&size=50&type=0&user=x"
    assert rewrite_size(url, 300) == "http://h/shopeeApi/ozon/conversations/shoplist?page=1&size=300&type=0&user=x"

def test_rewrite_size_only_touches_size_param():
    url = "http://h/x?size=50&pagesize=999"
    assert rewrite_size(url, 300) == "http://h/x?size=300&pagesize=999"

def test_rewrite_size_no_size_param_unchanged():
    url = "http://h/x?page=1&user=y"
    assert rewrite_size(url, 300) == url

def test_rewrite_size_size_at_start_of_query():
    url = "http://h/x?size=50"
    assert rewrite_size(url, 200) == "http://h/x?size=200"
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/test_rewrite_size.py -v`
Expected: FAIL（ImportError: rewrite_size）

- [ ] **Step 3: 实现（追加到 core/shop_unread.py，顶部加 `import re`）**

```python
import re


def rewrite_size(url: str, size: int) -> str:
    """把 url 查询串里 size=<n> 的值替换为给定 size; 无 size 参数则原样返回。"""
    return re.sub(r"(?<=[?&]size=)\d+", str(size), url)
```

- [ ] **Step 4: 运行确认通过**

Run: `python -m pytest tests/test_rewrite_size.py -v`
Expected: PASS（4 passed）

- [ ] **Step 5: Commit**

```bash
git add core/shop_unread.py tests/test_rewrite_size.py
git commit -m "feat: rewrite_size纯函数(改写URL的size参数)"
```

---

## Task 2: config 新增 loop 上限项

**Files:**
- Modify: `config.yaml`
- Modify: `tests/test_config_loader.py`

- [ ] **Step 1: 追加失败测试到 tests/test_config_loader.py**

```python
def test_config_loop_full_store_limits():
    cfg = load_config("config.yaml")
    assert cfg["loop"]["shop_page_size"] == 300
    assert cfg["loop"]["max_stores_per_run"] == 20
    assert cfg["loop"]["max_convs_per_run"] == 100
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/test_config_loader.py::test_config_loop_full_store_limits -v`
Expected: FAIL（KeyError 'shop_page_size'）

- [ ] **Step 3: 修改 config.yaml 的 `loop:` 段**——在现有 `only_red_dot_stores` 下追加三行（保持 UTF-8、缩进 2 空格）：

```yaml
loop:
  only_red_dot_stores: true   # true=用shoplist接口unread字段筛未读店铺(主方案); false=全店遍历(兜底)
  shop_page_size: 300         # 路由拦截把shoplist请求size改写为此值, 渲染全部店铺
  max_stores_per_run: 20      # 单轮最多处理店铺数(按未读降序取前N)
  max_convs_per_run: 100      # 单轮最多处理会话总数(跨店累计)
```

- [ ] **Step 4: 运行确认通过**

Run: `python -m pytest tests/test_config_loader.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add config.yaml tests/test_config_loader.py
git commit -m "feat: config新增shop_page_size与单轮店铺/会话上限"
```

---

## Task 3: BrowserSession 注册 shoplist 路由拦截

**Files:**
- Modify: `core/browser.py`

> 路由拦截是 live 行为，不单测；由 Task 5 冒烟验证。改写仅作用于主列表请求（不含 `shop_name=`），异常兜底放行原请求。

- [ ] **Step 1: 修改 import**——把 `core/browser.py` 顶部的
```python
from core.shop_unread import parse_shop_unread
```
改为
```python
from core.shop_unread import parse_shop_unread, rewrite_size
```

- [ ] **Step 2: 在 `start()` 中、`self.page = ...` 赋值之后、`return self` 之前注册路由**

把现有 start() 结尾：
```python
        self.page = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()
        return self
```
改为：
```python
        self.page = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()
        self.page.route("**/conversations/shoplist*", self._shoplist_route)
        return self
```

- [ ] **Step 3: 新增 `_shoplist_route` 方法**（放在 `start` 之后、`_needs_login` 之前）

```python
    def _shoplist_route(self, route):
        req = route.request
        try:
            if "conversations/shoplist" in req.url and "shop_name=" not in req.url:
                route.continue_(url=rewrite_size(req.url, self.cfg["loop"]["shop_page_size"]))
                return
        except Exception:
            pass
        route.continue_()
```

- [ ] **Step 4: 静态检查 + 无回归**

Run: `python -c "from core.browser import BrowserSession; print('ok', hasattr(BrowserSession,'_shoplist_route'))"`
Expected: `ok True`
Run: `python -m pytest -q`
Expected: 全部 PASS（不新增本任务单测，属预期）

- [ ] **Step 5: Commit**

```bash
git add core/browser.py
git commit -m "feat: 注册shoplist路由拦截, 改写size渲染全部店铺"
```

---

## Task 4: process_all 增加单轮上限

**Files:**
- Modify: `core/store_navigator.py`

> 上限是循环控制逻辑，嵌在 live 编排里；由 Task 5 冒烟用小上限验证。

- [ ] **Step 1: 替换 `process_all` 函数为含上限的版本**

把现有 `process_all`（从 `def process_all(session, reader, cfg, log_fn) -> dict:` 到其 `return {...}`）整体替换为：

```python
def process_all(session, reader, cfg, log_fn) -> dict:
    """遍历未读店铺->每店全部未读会话: 读->风控->生成->填充->(放行则)发送->日志。
    受 loop.max_stores_per_run / loop.max_convs_per_run 单轮上限约束。"""
    page = session.page
    loop_cfg = cfg["loop"]
    max_stores = loop_cfg.get("max_stores_per_run", 0)
    max_convs = loop_cfg.get("max_convs_per_run", 0)
    sent_count = 0
    conv_count = 0
    processed = set()
    stores = list_unread_stores(session, cfg)
    if max_stores:
        stores = stores[:max_stores]
    for shop in stores:
        try:
            if not reader.select_shop(shop):
                continue
            reader.switch_tab(cfg["target"]["tab"])
            for cid in reader.list_conversation_ids():
                if max_convs and conv_count >= max_convs:
                    break
                if cid in processed:
                    continue
                processed.add(cid)
                conv_count += 1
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
            if max_convs and conv_count >= max_convs:
                break
        except Exception:
            session.screenshot("store_exception")
            continue
    return {"stores": len(stores), "processed": len(processed),
            "sent": sent_count, "convs": conv_count}
```

- [ ] **Step 2: 静态检查 + 无回归**

Run: `python -c "from core.store_navigator import process_all; print('ok')"`
Expected: `ok`
Run: `python -m pytest -q`
Expected: 全部 PASS

- [ ] **Step 3: Commit**

```bash
git add core/store_navigator.py
git commit -m "feat: process_all增加单轮店铺/会话上限"
```

---

## Task 5: 全量冒烟验证（真实站点 + 上限）

**Files:**
- Modify: `scripts/smoke_loop.py`

- [ ] **Step 1: 修改 scripts/smoke_loop.py**——在 dry-run 设置后追加小上限，并增强断言。把现有
```python
load_dotenv()   # 注入 .env 中的 DEEPSEEK_API_KEY, 使 dry-run 也走真实生成填充
cfg = load_config("config.yaml")
cfg["send"]["auto_send"] = False   # 强制 dry-run
```
改为：
```python
load_dotenv()   # 注入 .env 中的 DEEPSEEK_API_KEY, 使 dry-run 也走真实生成填充
cfg = load_config("config.yaml")
cfg["send"]["auto_send"] = False   # 强制 dry-run
cfg["loop"]["max_stores_per_run"] = 2   # 冒烟用小上限
cfg["loop"]["max_convs_per_run"] = 5
```
并把后半段（从 `# (1)` 到 `print("SMOKE LOOP PASS")`）替换为：
```python
    # (1) 全量加载: DOM 应渲染远多于50个店铺; shop_unread 含全部
    total_li = s.page.locator(cfg["selectors"]["shop_list_item"]).count()
    stores = nav.list_unread_stores(s, cfg)
    print(f"DOM li={total_li}, mapped unread stores={len(s.shop_unread)}, unread>0={len(stores)}")
    print("unread head:", stores[:8])
    assert total_li > 50, "路由改写未生效, DOM 仍只有<=50店"
    assert len(stores) > 0

    # (2) 跑循环, 验证上限生效(<=2店, <=5会话, dry-run不发送)
    summary = nav.process_all(s, reader, cfg, lambda r: records.append(r))
    print("SUMMARY:", summary)
    assert summary["stores"] <= 2, "超出 max_stores_per_run"
    assert summary["convs"] <= 5, "超出 max_convs_per_run"
    assert summary["sent"] == 0, "dry-run 不应发送"
    print("SMOKE LOOP PASS")
```
（注意：删除原先对 `nav.list_unread_stores` 的 monkeypatch 那两行——现在用真实上限控制规模，不再需要把店铺数砍到 1。保留顶部 `records = []` 与 `BrowserSession` 启动、`s.login()`、`s.open_console()`、`reader = MessageReader(...)` 等前置不变。）

- [ ] **Step 2: 运行全量冒烟（真实站点，dry-run）**

Run（PowerShell，仓库根）：`$env:PYTHONIOENCODING="utf-8"; $env:PYTHONPATH="."; python scripts/smoke_loop.py`
Expected:
- `DOM li=174`（或远大于 50），`mapped unread stores=174`，`unread>0=89`（约数）
- `SUMMARY: {'stores': 2, 'processed': <=5, 'sent': 0, 'convs': <=5}`
- `SMOKE LOOP PASS`
ddddocr 失败则重跑（≤3 次）。若 `DOM li` 仍 ≤50，说明路由改写未生效，检查 Task 3 的拦截 glob 与 rewrite。

- [ ] **Step 3: 无回归确认**

Run: `python -m pytest -q`
Expected: 全部 PASS（含新增 rewrite_size 4 测 + config 1 测）

- [ ] **Step 4: 更新 README**——在 README.md 店铺遍历说明里，把"当前处理这可见的 50 店；扩展到全量需翻页加载"替换为：
```markdown
- 全量覆盖：`open_console` 时路由拦截把 shoplist 请求 `size` 改写为 `loop.shop_page_size`(默认300)，
  左侧渲染全部店铺，循环即可覆盖全部未读店。单轮规模受 `loop.max_stores_per_run`/`max_convs_per_run` 限制。
```
Commit:
```bash
git add scripts/smoke_loop.py README.md
git commit -m "test: 全量店铺dry-run冒烟(验证全量加载+上限) + README"
```

---

## Self-Review 结果

**Spec 覆盖：**
- 路由改写 size 渲染全部店铺 → Task 1(rewrite_size) + Task 3(注册拦截) ✅
- 仅改写主请求(不含 shop_name=) → Task 3 条件 ✅
- shop_unread/list_unread_stores 自动覆盖全量(逻辑不变) → 无需改，Task 5 断言验证 ✅
- shop_page_size/max_stores_per_run/max_convs_per_run → Task 2(config) + Task 4(强制上限) ✅
- 异常兜底放行原请求 → Task 3 try/except + route.continue_() ✅
- 单元 rewrite_size → Task 1 ✅；冒烟全量+上限 → Task 5 ✅
- 无回归 → Task 3/4/5 的 pytest -q ✅

**占位符扫描：** 无 TBD/TODO；每个代码步骤含完整代码。

**类型一致性：** `rewrite_size(url, size)` 在 Task 1 定义、Task 3 调用一致；`process_all` 返回新增 `convs` 键，Task 5 断言用到，一致；config 键名 `shop_page_size/max_stores_per_run/max_convs_per_run` 在 Task 2/4/5 一致。
