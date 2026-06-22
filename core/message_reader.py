import re

from core.message_parser import parse_messages, extract_last_customer_message
from core.order_reader import parse_order_panel


def _parse_ozon_tracking_text(text: str) -> dict:
    """从 OZON 追踪页面正文中提取预计到达日期和最新状态节点。"""
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    date_re = re.compile(r"\d{2}\.\d{2}\.\d{2}")
    status_lines = []
    estimated_delivery = None
    for line in lines:
        if len(line) > 120:
            continue
        if date_re.search(line):
            status_lines.append(line)
        if estimated_delivery is None and ("预计" in line or "Ожидаемая" in line
                                           or "Estimated" in line or "доставк" in line.lower()):
            estimated_delivery = line
    return {
        "estimated_delivery": estimated_delivery,
        "status_lines": status_lines[-6:],  # 最近 6 条带日期的状态行
    }


class MessageReader:
    _REGION_CHANGED_SCRIPT = """({selector, before}) => {
        const node = document.querySelector(selector);
        return !!node && node.innerHTML !== before;
    }"""

    def __init__(self, page, config: dict):
        self.page = page
        self.cfg = config
        self.sel = config["selectors"]

    def _snapshot_html(self, selector: str) -> str:
        try:
            return self.page.locator(selector).inner_html()
        except Exception:
            return ""

    def _wait_for_region_change(self, selector: str, before_html: str,
                                timeout_ms: int = 8000, fallback_ms: int = 500) -> None:
        try:
            self.page.wait_for_function(
                self._REGION_CHANGED_SCRIPT,
                {"selector": selector, "before": before_html},
                timeout=timeout_ms,
            )
        except Exception:
            self.page.wait_for_timeout(fallback_ms)

    def select_shop(self, shop_name: str):
        items = self.page.locator(self.sel["shop_list_item"])
        for i in range(items.count()):
            if items.nth(i).inner_text().strip() == shop_name:
                before = self._snapshot_html(self.sel["conversation_item"])
                items.nth(i).click()
                self._wait_for_region_change(self.sel["conversation_item"], before)
                return True
        return False

    def switch_tab(self, tab_text: str):
        tabs = self.page.locator(self.sel["tab_item"])
        for i in range(tabs.count()):
            if tabs.nth(i).inner_text().strip() == tab_text:
                before = self._snapshot_html(self.sel["conversation_item"])
                tabs.nth(i).click()
                self._wait_for_region_change(self.sel["conversation_item"], before)
                return True
        return False

    def open_first_conversation(self) -> dict | None:
        items = self.page.locator(self.sel["conversation_item"])
        if items.count() == 0:
            return None
        first = items.first
        conv_id = first.locator("p").first.inner_text().strip()
        before = self._snapshot_html(self.sel["chat_data"])
        first.click()
        self._wait_for_region_change(self.sel["chat_data"], before)
        return {"conversation_id": conv_id}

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
                before = self._snapshot_html(self.sel["chat_data"])
                items.nth(i).click()
                self._wait_for_region_change(self.sel["chat_data"], before)
                return True
        return False

    def read_last_customer_message(self) -> dict | None:
        html = self.page.locator(self.sel["chat_data"]).inner_html()
        msgs = parse_messages(f"<div class='chatData'>{html}</div>")
        return extract_last_customer_message(msgs)

    def read_order(self) -> dict:
        try:
            before = self._snapshot_html(self.sel["order_panel"])
            self.page.click(self.sel["order_tab_customer"], timeout=3000)
            self._wait_for_region_change(self.sel["order_panel"], before, timeout_ms=3000)
        except Exception:
            pass
        html = self.page.locator(self.sel["order_panel"]).inner_html()
        return parse_order_panel(f"<div class='orderDatas'>{html}</div>")

    def read_logistics_detail(self, order_index: int = 0) -> dict | None:
        """点击订单面板第 order_index 个 Check Logistics Detail 链接，
        新标签页加载后读取追踪文本并关闭。多订单时按索引点对应订单的链接。"""
        link_sel = self.sel.get("logistics_detail_link", "a:has-text('Check Logistics Detail')")
        panel = self.page.locator(self.sel["order_panel"])
        links = panel.locator(link_sel)
        total = links.count()
        if total == 0:
            return None
        idx = order_index if order_index < total else 0
        link = links.nth(idx)
        try:
            with self.page.context.expect_page(timeout=8000) as page_info:
                link.click()
            tracking_page = page_info.value
            tracking_page.wait_for_load_state("domcontentloaded", timeout=15000)
            tracking_page.wait_for_timeout(2000)
            body_text = tracking_page.inner_text("body")
            tracking_page.close()
            return _parse_ozon_tracking_text(body_text)
        except Exception:
            return None

    def fill_reply(self, text: str):
        self.page.fill(self.sel["input_box"], text)
        # 输入框带历史回复自动补全(el-autocomplete)，填入后会弹出建议下拉，
        # 该浮层会盖住发送按钮导致点击被拦截；按 Escape 关掉它。
        try:
            self.page.keyboard.press("Escape")
            popup = self.sel.get("autocomplete_popup")
            if popup:
                self.page.wait_for_selector(popup, state="hidden", timeout=2000)
            else:
                self.page.wait_for_timeout(200)
        except Exception:
            pass
