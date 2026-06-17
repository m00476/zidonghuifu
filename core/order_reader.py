import re

from bs4 import BeautifulSoup

_LABEL_MAP = {
    "Status Pesanan": "status",
    "ID Pesanan": "order_id",
    "Waktu Pemesanan": "order_time",
    "SHIPMENT DATA": "shipment_date",
    "Logistics": "logistics",
}

# 订单号形如 98139427-0085-1 / 06855428-0282-1
_ORDER_ID_RE = re.compile(r"\d{6,}-\d{3,}-\d+")


def _parse_one_order(dl) -> dict:
    """解析单个订单 <dl> 节点(含 dd 字段 + dt 商品)。"""
    order = {
        "order_id": None, "status": None, "order_time": None,
        "shipment_date": None, "logistics": None, "products": [],
    }
    for dd in dl.select("dd"):
        label_el = dd.find("span")
        value_el = dd.find("strong")
        if not label_el or not value_el:
            continue
        label = label_el.get_text(strip=True).rstrip(":").strip()
        field = _LABEL_MAP.get(label)
        if field:
            order[field] = value_el.get_text(strip=True)
    for dt in dl.select("dt"):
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
        order["products"].append(product)
    return order


def parse_order_panel(html: str) -> dict:
    """解析订单面板。支持多订单: 每个 <dl> 为一个订单。

    返回 dict 含:
      - orders: 全部订单列表(每个含 order_id/status/.../products)
      - total_orders: 接口标注的订单总数
      - 顶层 order_id/status/... : 第一个订单的字段(向后兼容旧调用)
    """
    soup = BeautifulSoup(html, "lxml")
    result = {
        "order_id": None, "status": None, "order_time": None,
        "shipment_date": None, "logistics": None, "total_orders": None,
        "products": [], "orders": [],
    }
    co = soup.select_one(".customerOrder")
    if co:
        b = co.select_one("b")
        if b:
            result["total_orders"] = b.get_text(strip=True)

    order_list = soup.select_one(".orderList")
    if not order_list:
        return result

    dls = order_list.select("dl")
    # 兜底: 若结构无 dl(理论不会), 退化为整体当作一个订单
    if not dls:
        dls = [order_list]

    orders = [_parse_one_order(dl) for dl in dls]
    # 过滤完全空的订单块
    orders = [o for o in orders if o["order_id"] or o["products"]]
    result["orders"] = orders

    if orders:
        first = orders[0]
        result["order_id"] = first["order_id"]
        result["status"] = first["status"]
        result["order_time"] = first["order_time"]
        result["shipment_date"] = first["shipment_date"]
        result["logistics"] = first["logistics"]
        result["products"] = first["products"]
    return result


def extract_order_ids(text: str) -> list[str]:
    """从客户消息中提取所有订单号(形如 98139427-0085-1)。"""
    if not text:
        return []
    return _ORDER_ID_RE.findall(text)


def select_order(parsed: dict, customer_text: str) -> dict:
    """根据客户消息里的订单号选出对应订单; 命中则返回该订单, 否则返回第一个(默认)。

    返回的 dict 含单个订单字段 + total_orders, 可直接传给回复生成。
    """
    orders = parsed.get("orders") or []
    if not orders:
        return parsed  # 无订单列表时退回原 parsed

    chosen = orders[0]
    ids_in_msg = extract_order_ids(customer_text)
    if ids_in_msg:
        for oid in ids_in_msg:
            for o in orders:
                if o.get("order_id") and o["order_id"] == oid:
                    chosen = o
                    break
            else:
                continue
            break

    return {**chosen, "total_orders": parsed.get("total_orders"),
            "orders": orders}
