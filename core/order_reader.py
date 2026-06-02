from bs4 import BeautifulSoup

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
    co = soup.select_one(".customerOrder")
    if co:
        b = co.select_one("b")
        if b:
            result["total_orders"] = b.get_text(strip=True)
    order_list = soup.select_one(".orderList")
    if not order_list:
        return result
    for dd in order_list.select("dd"):
        label_el = dd.find("span")
        value_el = dd.find("strong")
        if not label_el or not value_el:
            continue
        label = label_el.get_text(strip=True).rstrip(":").strip()
        field = _LABEL_MAP.get(label)
        if field:
            result[field] = value_el.get_text(strip=True)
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
            full = num.get_text(" ", strip=True)
            product["price"] = full.replace(product["qty"] or "", "").strip()
        result["products"].append(product)
    return result
