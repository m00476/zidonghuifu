"""用真实抓包响应验证 erp_api 解析函数与字段对齐。"""
from core import erp_api

# ---- 真实抓包样本(节选) ----

CONV_RESP = {
    "status": 1, "msg": "ok",
    "results": {"count": 2, "results": [
        {"id": 4467986, "chat_id": "086c9f47-0058-43d0-b81e-77bd081d1ffa",
         "unread": 4, "last_message_date": "2026-06-23 02:09:30",
         "last_message_id": 3000000426790947039,
         "first_unread_message_id": 3000000426790486748},
        {"id": 4461217, "chat_id": "ca074ac4-ca4d-4373-ac30-91063c3b217c",
         "unread": 1, "last_message_date": "2026-06-22 21:07:58",
         "last_message_id": 3000000426722962486,
         "first_unread_message_id": 3000000426722962486},
    ]},
}

MSG_RESP = {
    "status": 1, "msg": "ok",
    "results": [
        {"id": 3742257, "chat_id": "82ebf853", "message_id": "3000000426672674785",
         "user_type": "Seller", "created_at": "2026-06-22 17:42:36", "is_read": 1,
         "is_image": 0, "content": "[\"Номер места: 0201257283-0035-10 Здравствуйте\"]"},
        {"id": 3753640, "chat_id": "82ebf853", "message_id": "3000000426805018541",
         "user_type": "Customer", "created_at": "2026-06-23 06:05:29", "is_read": 0,
         "is_image": 0, "content": "[\"Спасибо\"]"},
    ],
}

ORDER_RESP = {
    "status": 1, "msg": "ok",
    "results": {"count": 1, "results": [{
        "id": 5231606, "chat_id": "82ebf853",
        "posting_number": "0201257283-0035-10", "order_number": "0201257283-0035",
        "order_id": "36737434419", "status": "delivering", "status_chinese": "运输中",
        "substatus_chinese": "在取货点", "in_process_at": "2026-06-03 06:27:29",
        "shipment_date": "2026-06-08 07:00:00", "tracking_number": "UF6123",
        "products": "[{\"price\": \"18.0000\", \"offer_id\": \"FSW232@#803\", "
                    "\"name\": \"Аргановое масло 100 мл\", \"sku\": 3368847674, \"quantity\": 1}]",
    }]},
}


def test_parse_conversations():
    convs = erp_api.parse_conversations(CONV_RESP)
    assert len(convs) == 2
    assert convs[0]["chat_id"] == "086c9f47-0058-43d0-b81e-77bd081d1ffa"
    assert convs[0]["unread"] == 4


def test_parse_messages_role_and_content():
    msgs = erp_api.parse_messages(MSG_RESP)
    assert len(msgs) == 2
    assert msgs[0]["role"] == "seller"
    assert msgs[1]["role"] == "customer"
    assert msgs[1]["original"] == "Спасибо"            # 从 JSON 数组取出纯文本
    assert msgs[1]["message_id"] == "3000000426805018541"


def test_parse_messages_compatible_with_extract_last_customer():
    from core.message_parser import extract_last_customer_message
    msgs = erp_api.parse_messages(MSG_RESP)
    last = extract_last_customer_message(msgs)   # 复用现有逻辑
    assert last["original"] == "Спасибо"


def test_parse_order_fields_and_shape():
    o = erp_api.parse_order(ORDER_RESP)
    assert o["order_id"] == "0201257283-0035-10"       # 取 posting_number(客户引用的单号)
    assert o["status"] == "delivering"
    assert o["logistics"] == "UF6123"                   # tracking_number 直接可用
    assert o["total_orders"] == "1"
    assert len(o["products"]) == 1
    assert o["products"][0]["name"] == "Аргановое масло 100 мл"
    assert o["products"][0]["sku"] == "3368847674"
    assert len(o["orders"]) == 1


def test_parse_order_shipped_detection_reuses_existing():
    """status=delivering 应被现有 is_order_shipped 判为已发货。"""
    from core import ai_reply
    o = erp_api.parse_order(ORDER_RESP)
    cfg = {"shipped_status_keywords": ["shipped", "delivering", "delivered"]}
    assert ai_reply.is_order_shipped(o, cfg) is True


def test_parse_empty_responses():
    assert erp_api.parse_conversations({}) == []
    assert erp_api.parse_messages({}) == []
    assert erp_api.parse_order({})["orders"] == []


def test_login_flow(monkeypatch):
    import base64
    captured = {}

    class FakeOcr:
        def classification(self, b):
            return "ABCD"

    class FakeResp:
        def __init__(self, j): self._j = j
        def json(self): return self._j

    class FakeSession:
        def get(self, url, timeout=None):
            assert url.endswith("/aips/auth/vCode")
            return FakeResp({"img": base64.b64encode(b"imgbytes").decode(), "uuid": "u-1"})

        def post(self, url, json=None, timeout=None):
            assert url.endswith("/aips/auth/login")
            captured["body"] = json
            return FakeResp({"token": "JWT-XYZ", "user": {"username": json["username"]}})

    monkeypatch.setattr(erp_api.requests, "Session", lambda: FakeSession())
    tok = erp_api.login("http://host:7071", "许丹", "pw", ocr=FakeOcr())
    assert tok == "JWT-XYZ"
    assert captured["body"]["uuid"] == "u-1"        # 验证码 uuid 带上了
    assert captured["body"]["code"] == "ABCD"       # ddddocr 识别结果带上了
    assert captured["body"]["username"] == "许丹"
