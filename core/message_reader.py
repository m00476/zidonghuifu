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
