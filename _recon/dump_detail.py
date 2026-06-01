"""精准抽取:消息气泡(类名/文本/对齐) + 订单面板字段。"""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path(__file__).parent
with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://localhost:9222")
    pages = [pg for ctx in b.contexts for pg in ctx.pages]
    page = next((pg for pg in pages if "reply_ozon" in pg.url), pages[-1])
    data = page.evaluate(r"""() => {
      const msgs = [...document.querySelectorAll('.chatData .chartItem')].map(it => {
        const cls = it.className;
        const txt = (it.querySelector('.txt')?.innerText || '').trim().slice(0,200);
        const time = (it.querySelector('.sysTime')?.innerText||'').trim();
        const r = it.getBoundingClientRect();
        const tw = it.querySelector('.chatWarp');
        const align = tw ? getComputedStyle(tw).justifyContent : '';
        const hasAvatar = !!it.querySelector('.avatar');
        return {cls, time, hasAvatar, align, txt};
      });
      // 订单面板
      const orderText = (document.querySelector('.orderDatas')?.innerText||'').replace(/\n{2,}/g,'\n').slice(0,800);
      const curShop = (document.querySelector('.shopList li.currShop')?.innerText||'').trim();
      const curBuyer = (document.querySelector('.buyerLists li.nowBuyer')?.innerText||'').trim();
      const activeTab = (document.querySelector('.msgHeader .currChoose')?.innerText||'').trim();
      return {curShop, curBuyer, activeTab, msgCount: msgs.length, msgs: msgs.slice(-8), orderText};
    }""")
    (OUT/"detail.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(data, ensure_ascii=False, indent=2))
    b.close()
