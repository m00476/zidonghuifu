"""衡哲科技 ERP 后端 API 客户端(替代 Playwright 爬 DOM)。

抓包确认的 4 个接口(base = http://<host>/shopeeApi/ozon):
  GET  conversations/list?shop_name=&chat_id=&find_type=unread&user=&page=&size=
  GET  message/list?chat_id=&shop_name=
  GET  order/check?chat_id=&shop_name=&user=&order_status=1
  POST message/send  {text, content, shop_name, chat_id, user, customer_id, site}
认证: Authorization: Bearer <JWT>(约10小时过期)。

解析函数输出形状对齐 message_parser.parse_messages / order_reader.parse_order_panel,
以便复用现有风控/意图/固定话术/订单选择逻辑。
"""
import base64
import json

import requests


# ---------------- 纯解析函数(可单测, 不依赖网络) ----------------

def _extract_content(content) -> str | None:
    """content 形如 '["文本"]' 的 JSON 数组字符串; 取出拼接为纯文本。"""
    if content is None:
        return None
    data = content
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except Exception:
            return content
    if isinstance(data, list):
        parts = [str(x) for x in data if x]
        return " ".join(parts) if parts else None
    return str(data)


def parse_conversations(data) -> list[dict]:
    """conversations/list 响应 -> [{chat_id, unread, last_message_date, last_message_id, ...}]"""
    try:
        items = data["results"]["results"]
    except (KeyError, TypeError):
        return []
    if not isinstance(items, list):
        return []
    out = []
    for it in items:
        if not isinstance(it, dict):
            continue
        out.append({
            "chat_id": it.get("chat_id"),
            "unread": it.get("unread", 0) or 0,
            "last_message_date": it.get("last_message_date"),
            "last_message_id": it.get("last_message_id"),
            "first_unread_message_id": it.get("first_unread_message_id"),
        })
    return out


def parse_messages(data) -> list[dict]:
    """message/list 响应 -> [{role, original, translation, time, message_id, is_image}]
    role: user_type=='Customer' -> customer, 否则 seller。形状对齐 message_parser.parse_messages。"""
    try:
        items = data["results"]
    except (KeyError, TypeError):
        return []
    if not isinstance(items, list):
        return []
    out = []
    for it in items:
        if not isinstance(it, dict):
            continue
        role = "customer" if it.get("user_type") == "Customer" else "seller"
        out.append({
            "role": role,
            "original": _extract_content(it.get("content")),
            "translation": None,
            "time": it.get("created_at"),
            "message_id": str(it.get("message_id")) if it.get("message_id") is not None else None,
            "is_image": bool(it.get("is_image")),
        })
    return out


def _parse_products(products_field) -> list[dict]:
    if not products_field:
        return []
    data = products_field
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except Exception:
            return []
    out = []
    for p in (data or []):
        if not isinstance(p, dict):
            continue
        sku = p.get("sku")
        out.append({
            "name": p.get("name"),
            "product_id": p.get("offer_id"),
            "sku": str(sku) if sku is not None else None,
            "price": p.get("price"),
            "qty": p.get("quantity"),
        })
    return out


def parse_order(data) -> dict:
    """order/check 响应 -> 形状对齐 order_reader.parse_order_panel(含 orders 列表+顶层兼容字段)。
    order_id 取 posting_number(客户通常引用这个带尾号的单号)。"""
    result = {
        "order_id": None, "status": None, "order_time": None,
        "shipment_date": None, "logistics": None, "total_orders": None,
        "products": [], "orders": [],
    }
    try:
        block = data["results"]
        rows = block["results"]
    except (KeyError, TypeError):
        return result
    if not isinstance(rows, list):
        return result
    cnt = block.get("count")
    result["total_orders"] = str(cnt) if cnt is not None else None

    orders = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        orders.append({
            "order_id": row.get("posting_number") or row.get("order_number"),
            "posting_number": row.get("posting_number"),
            "order_number": row.get("order_number"),
            "status": row.get("status"),
            "status_chinese": row.get("status_chinese"),
            "substatus_chinese": row.get("substatus_chinese"),
            "order_time": row.get("in_process_at"),
            "shipment_date": row.get("shipment_date"),
            "logistics": row.get("tracking_number"),
            "tracking_number": row.get("tracking_number"),
            "products": _parse_products(row.get("products")),
        })
    result["orders"] = orders
    if orders:
        f = orders[0]
        for k in ("order_id", "status", "order_time", "shipment_date", "logistics"):
            result[k] = f.get(k)
        result["products"] = f["products"]
    return result


# ---------------- 无头登录(拿 JWT token) ----------------

def login(site_url: str, username: str, password: str, ocr=None,
          max_retries: int = 3, timeout_s: int = 30) -> str:
    """GET /aips/auth/vCode 拿验证码(img+uuid) -> ddddocr 识码 ->
    POST /aips/auth/login 提交 -> 返回 JWT token。识码可能失败, 故重试。

    ocr 传入 ddddocr.DdddOcr 实例可复用; 不传则自行创建。
    """
    site = site_url.rstrip("/")
    if ocr is None:
        import ddddocr
        ocr = ddddocr.DdddOcr(show_ad=False)
    sess = requests.Session()
    last = None
    for _ in range(max(1, max_retries)):
        v = sess.get(f"{site}/aips/auth/vCode", timeout=timeout_s).json()
        code = ocr.classification(base64.b64decode(v["img"]))
        r = sess.post(f"{site}/aips/auth/login",
                      json={"username": username, "password": password,
                            "uuid": v["uuid"], "code": code}, timeout=timeout_s)
        try:
            j = r.json()
        except Exception:
            j = {}
        token = j.get("token") if isinstance(j, dict) else None
        if token:
            return token
        last = j
    raise RuntimeError(f"登录失败(验证码识别或凭证问题): {last}")


# ---------------- HTTP 客户端 ----------------

class ErpApi:
    def __init__(self, base_url: str, token: str, user: str, timeout_s: int = 30):
        self.base = base_url.rstrip("/")
        self.user = user
        self.timeout = timeout_s
        self._auth = {"Authorization": f"Bearer {token}", "Accept": "application/json"}

    def list_shops(self, size: int = 300) -> dict:
        """conversations/shoplist -> {店铺名: 未读数}(复用 parse_shop_unread)。"""
        from core.shop_unread import parse_shop_unread
        r = requests.get(f"{self.base}/conversations/shoplist", headers=self._auth,
                         params={"size": size, "user": self.user}, timeout=self.timeout)
        r.raise_for_status()
        return parse_shop_unread(r.json())

    def list_conversations(self, shop_name: str, find_type: str = "unread",
                           page: int = 1, size: int = 50) -> list[dict]:
        r = requests.get(f"{self.base}/conversations/list", headers=self._auth,
                         params={"shop_name": shop_name, "chat_id": "",
                                 "find_type": find_type, "user": self.user,
                                 "page": page, "size": size}, timeout=self.timeout)
        r.raise_for_status()
        return parse_conversations(r.json())

    def get_messages(self, chat_id: str, shop_name: str) -> list[dict]:
        r = requests.get(f"{self.base}/message/list", headers=self._auth,
                         params={"chat_id": chat_id, "shop_name": shop_name},
                         timeout=self.timeout)
        r.raise_for_status()
        return parse_messages(r.json())

    def get_order(self, chat_id: str, shop_name: str, order_status: int = 1) -> dict:
        r = requests.get(f"{self.base}/order/check", headers=self._auth,
                         params={"chat_id": chat_id, "shop_name": shop_name,
                                 "user": self.user, "order_status": order_status},
                         timeout=self.timeout)
        r.raise_for_status()
        return parse_order(r.json())

    def send_message(self, chat_id: str, shop_name: str, text: str) -> dict:
        """发送回复。返回原始响应 JSON(含 status/msg)。"""
        body = {"text": text, "content": text, "shop_name": shop_name,
                "customer_id": "", "site": "", "user": self.user, "chat_id": chat_id}
        r = requests.post(f"{self.base}/message/send",
                          headers={**self._auth, "Content-Type": "application/json"},
                          json=body, timeout=self.timeout)
        r.raise_for_status()
        return r.json()
