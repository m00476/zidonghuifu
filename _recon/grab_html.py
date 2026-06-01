"""抓取聊天控制台原始HTML作为离线测试夹具。"""
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path(__file__).parent.parent / "tests" / "fixtures"
OUT.mkdir(parents=True, exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://localhost:9222")
    pages = [pg for ctx in b.contexts for pg in ctx.pages]
    page = next((pg for pg in pages if "reply_ozon" in pg.url), pages[-1])
    # 整个聊天控制台容器
    html = page.evaluate("() => document.querySelector('.lazadareply_box')?.outerHTML || document.body.outerHTML")
    (OUT / "chat_console.html").write_text(html, encoding="utf-8")
    # 单独存订单面板与消息区，便于单元测试
    order = page.evaluate("() => document.querySelector('.orderDatas')?.outerHTML || ''")
    (OUT / "order_panel.html").write_text(order, encoding="utf-8")
    chat = page.evaluate("() => document.querySelector('.chatData')?.outerHTML || ''")
    (OUT / "chat_data.html").write_text(chat, encoding="utf-8")
    print("saved:", [f.name for f in OUT.iterdir()], "chat_console bytes:", (OUT/"chat_console.html").stat().st_size)
    b.close()
