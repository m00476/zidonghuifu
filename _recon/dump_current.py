"""连上常驻浏览器(CDP 9222),dump所有标签页,挑聊天页抓结构+截图。"""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path(__file__).parent

def skel(page, md=9):
    return page.evaluate(r"""(md) => {function s(el,d){if(d>md)return null;
        const c=(el.getAttribute&&el.getAttribute('class'))||'';
        const t=[...el.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent.trim()).join(' ').slice(0,80);
        const k=[...el.children].map(x=>s(x,d+1)).filter(Boolean);
        return {t:el.tagName.toLowerCase(),c:c||undefined,x:t||undefined,k:k.length?k:undefined};}
        return s(document.querySelector('#app')||document.body,0);}""", md)

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://localhost:9222")
    pages = []
    for ctx in b.contexts:
        pages.extend(ctx.pages)
    print("共", len(pages), "个标签页:")
    for i, pg in enumerate(pages):
        try:
            txt = pg.evaluate("() => document.body.innerText.replace(/\\s+/g,' ').slice(0,120)")
        except Exception:
            txt = "(无法读取)"
        print(f"  [{i}] {pg.url}\n      文本预览: {txt}")
    # 选择最可能的聊天页:URL含chat/message且非列表,或文本含会话特征;否则取最后一个
    target = pages[-1]
    for pg in pages:
        u = pg.url.lower()
        if "chat" in u or ("message" in u and "ozon/message" not in u):
            target = pg; break
    print("\n选中:", target.url)
    target.screenshot(path=str(OUT/"console_real.png"), full_page=False)
    (OUT/"console_real.json").write_text(json.dumps(skel(target), ensure_ascii=False, indent=1), encoding="utf-8")
    print("已保存 console_real.png / console_real.json (", (OUT/"console_real.json").stat().st_size, "bytes )")
    b.close()
