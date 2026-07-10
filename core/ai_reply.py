import os
import re
import string
import time

import requests

def detect_language(text: str) -> str:
    if not text:
        return "en"
    if re.search(r"[Ѐ-ӿ]", text):
        return "ru"
    if re.search(r"[一-鿿]", text):
        return "zh"
    return "en"

def pick_reply_language(text: str, cfg: dict) -> str:
    """决定回复语言: cfg["reply_language"] 非空则强制用它(如 Ozon 一律 ru);
    否则回退到按客户消息自动识别 detect_language。"""
    forced = (cfg or {}).get("reply_language")
    return forced if forced else detect_language(text)


_CLOSING_PUNCT = set(string.punctuation + "，。！？、；：“”‘’（）【】…—·～「」،")
_EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF"
    "\U00002B00-\U00002BFF️‍]"
)


def is_closing_message(text: str, cfg: dict) -> bool:
    """判断是否为与订单无关的闲聊/结束语(谢谢/OK/表情/等会去取等)。
    含问号则不算; 纯表情/纯标点算; 整条等于关键词算; 短消息含关键词算。"""
    if not text or not text.strip():
        return False
    t = text.strip()
    if "?" in t or "？" in t:
        return False
    no_emoji = _EMOJI_RE.sub("", t)
    stripped = "".join(ch for ch in no_emoji if ch not in _CLOSING_PUNCT and not ch.isspace())
    if stripped == "":
        return True
    kws = [k.lower() for k in cfg.get("closing_keywords", [])]
    low = t.lower()
    core = low.strip("".join(_CLOSING_PUNCT) + " \t\r\n")
    if core in kws:
        return True
    max_len = cfg.get("closing_max_len", 12)
    if len(t) <= max_len and any(kw in low for kw in kws):
        return True
    return False


def is_product_skip(text: str, cfg: dict) -> bool:
    """判断客户是否在询问产品规格/颜色/尺寸等超出客服范围的问题，应跳过不回复。"""
    if not text or not text.strip():
        return False
    low = text.strip().lower()
    return any(kw.lower() in low for kw in cfg.get("product_skip_keywords", []))


def is_extend_pickup_request(text: str, cfg: dict) -> bool:
    """判断客户是否在请求延长取货点的待取/保存时间(无法延长，固定回复)。"""
    if not text or not text.strip():
        return False
    low = text.strip().lower()
    return any(kw.lower() in low for kw in cfg.get("extend_pickup_keywords", []))


def is_change_address_request(text: str, cfg: dict) -> bool:
    """判断客户是否在请求修改收货地址(不支持，固定回复拒绝)。"""
    if not text or not text.strip():
        return False
    low = text.strip().lower()
    return any(kw.lower() in low for kw in cfg.get("change_address_keywords", []))


def is_cancel_request(text: str, cfg: dict) -> bool:
    """判断客户是否在申请取消订单。"""
    if not text or not text.strip():
        return False
    low = text.strip().lower()
    return any(kw.lower() in low for kw in cfg.get("cancel_keywords", []))


def is_wrong_product_complaint(text: str, cfg: dict) -> bool:
    """判断客户是否反映错发/漏发问题。"""
    if not text or not text.strip():
        return False
    low = text.strip().lower()
    return any(kw.lower() in low for kw in cfg.get("wrong_product_keywords", []))


def is_order_shipped(order: dict, cfg: dict) -> bool:
    """根据订单 status 判断是否已发货。status 含 shipped_status_keywords 任意词则视为已发货。"""
    status = (order.get("status") or "").lower()
    return any(kw.lower() in status for kw in cfg.get("shipped_status_keywords", []))


def make_cancel_reply(order: dict, cfg: dict) -> str:
    """根据物流状态返回取消订单的固定回复。"""
    if is_order_shipped(order, cfg):
        return cfg["cancel_reply_shipped"]
    return cfg["cancel_reply_not_shipped"]


def make_wrong_product_reply(cfg: dict) -> str:
    return cfg["wrong_product_reply"]


def is_product_inquiry(text: str, cfg: dict) -> bool:
    """判断客户是否在问这是什么商品/包裹。"""
    if not text or not text.strip():
        return False
    low = text.strip().lower()
    return any(kw.lower() in low for kw in cfg.get("product_inquiry_keywords", []))


def make_product_reply(order: dict) -> str | None:
    """用订单商品名生成固定回复; 无商品名时返回 None(退回 DeepSeek)。"""
    products = order.get("products") or []
    names = [p["name"] for p in products if p.get("name")]
    if not names:
        return None
    product_str = "、".join(dict.fromkeys(names))   # 去重、保顺序
    return (f"Это {product_str}. "
            "Если у вас есть дополнительные вопросы, пожалуйста, свяжитесь со мной.")


_INTENT_KEYWORDS = {
    "thanks": ["спасибо", "благодар", "thank", "thanks", "谢谢", "感谢"],
    "urging": ["сколько ждать", "сколько ещё ждать", "сколько еще ждать", "когда же",
               "так долго", "долго", "还没发", "还没到", "催", "太慢", "怎么还没",
               "hurry", "when will", "how long", "too long",
               # 问"什么时候到/多久到"也归催促, 给固定时效安抚话术(不查轨迹)
               "когда придёт", "когда придет", "когда доставят", "сколько идёт",
               "сколько идет", "什么时候到", "什么时候能到", "多久能到", "多久到",
               "when will it arrive", "when arrive"],
    "not_received": ["не получил", "не пришл", "не доставлен", "not received",
                     "didn't receive", "没有收到", "没收到", "未收到"],
    "logistics": ["где посылка", "где заказ",
                  "отслежив", "доставка", "where is my", "tracking", "delivery",
                  "物流", "快递", "发货"],
}

def classify_intent(text: str) -> str:
    if not text:
        return "other"
    low = text.lower()
    for intent in ("thanks", "urging", "not_received", "logistics"):
        if any(kw in low for kw in _INTENT_KEYWORDS[intent]):
            return intent
    return "other"

_INTENT_GUIDE = {
    "thanks": "客户只是表达感谢，回复要简短、礼貌、自然。",
    "logistics": "客户在询问物流，请结合订单的物流/配送状态礼貌说明当前情况。",
    "not_received": "客户称未收到货，请提醒其查看物流并明确表示会协助跟进。",
    "urging": "客户在催促包裹，请安抚客户情绪并说明当前物流状态。",
    "other": "请根据客户消息自然、礼貌地回复。",
}

_LANG_NAME = {"ru": "俄语", "en": "英语", "zh": "中文"}


def _response_content(response) -> str:
    """Extract assistant content without exposing provider payloads on failure."""
    try:
        payload = response.json()
        choices = payload["choices"]
        content = choices[0]["message"]["content"]
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        raise RuntimeError("DeepSeek returned an invalid response.") from None
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("DeepSeek returned an invalid response.")
    return content.strip()

def build_prompt(customer_msg: str, order: dict, target_lang: str, intent: str) -> str:
    products = ", ".join(p.get("name", "") for p in order.get("products", []))
    guide = _INTENT_GUIDE.get(intent, _INTENT_GUIDE["other"])
    lang_name = _LANG_NAME.get(target_lang, target_lang)

    tracking = order.get("tracking_detail")
    if tracking:
        est = tracking.get("estimated_delivery") or ""
        steps = " → ".join(tracking.get("status_lines", []))
        tracking_str = f"；预计到达: {est}；轨迹: {steps}" if (est or steps) else ""
    else:
        tracking_str = ""

    return (
        "你是一名专业、友善的跨境电商客服。请根据客户消息和订单信息撰写回复。\n"
        f"【强制语言要求】回复必须全程使用{lang_name}，无论客户发的是表情、数字、订单号还是任何内容，"
        f"都必须用{lang_name}回复，严禁使用其他语言。\n"
        "要求：自然口语化，不要像机器模板，不要加签名，直接给出回复正文。\n"
        "【结尾要求】不要使用“随时为您服务”“竭诚为您服务”“有问题随时联系我”这类把客户引向自己的话术；"
        f"如需引导客户进一步咨询，结尾统一表达为相当于“如还有不清楚的，可以咨询 Ozon 客服”的{lang_name}说法。\n"
        f"场景指引：{guide}\n\n"
        f"[订单信息] 订单号: {order.get('order_id')}；订单状态: {order.get('status')}；"
        f"物流: {order.get('logistics')}；商品: {products}{tracking_str}\n"
        f"[客户消息] {customer_msg}\n\n回复（{lang_name}）："
    )

def generate_reply(customer_msg: str, order: dict, target_lang: str,
                   intent: str, deepseek_cfg: dict) -> str:
    api_key = os.environ.get(deepseek_cfg["api_key_env"])
    if not api_key:
        raise RuntimeError(f"缺少环境变量 {deepseek_cfg['api_key_env']}（请在 .env 配置 DeepSeek key）")
    prompt = build_prompt(customer_msg, order, target_lang, intent)
    attempts = max(1, int(deepseek_cfg.get("max_retries", 2)))
    delay_s = float(deepseek_cfg.get("retry_delay_s", 1))
    last_error = None
    for attempt in range(attempts):
        try:
            resp = requests.post(
                deepseek_cfg["base_url"],
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={
                    "model": deepseek_cfg["model"],
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": deepseek_cfg.get("temperature", 0.7),
                },
                timeout=deepseek_cfg.get("timeout_s", 30),
            )
            resp.raise_for_status()
            return _response_content(resp)
        except requests.RequestException as exc:
            last_error = exc
            if attempt < attempts - 1 and delay_s > 0:
                time.sleep(delay_s)
    raise RuntimeError(f"DeepSeek 接口调用失败: {last_error}")


def translate_text(text: str, deepseek_cfg: dict) -> str:
    """把任意语言文本翻译成简体中文(供日志复盘)。空文本直接返回空串。"""
    if not text or not text.strip():
        return ""
    api_key = os.environ.get(deepseek_cfg["api_key_env"])
    if not api_key:
        raise RuntimeError(f"缺少环境变量 {deepseek_cfg['api_key_env']}（请在 .env 配置 DeepSeek key）")
    prompt = ("把下面的文本翻译成简体中文，只输出译文，不要加任何解释、引号或原文：\n\n" + text)
    attempts = max(1, int(deepseek_cfg.get("max_retries", 2)))
    delay_s = float(deepseek_cfg.get("retry_delay_s", 1))
    last_error = None
    for attempt in range(attempts):
        try:
            resp = requests.post(
                deepseek_cfg["base_url"],
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={
                    "model": deepseek_cfg["model"],
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0,
                },
                timeout=deepseek_cfg.get("timeout_s", 30),
            )
            resp.raise_for_status()
            return _response_content(resp)
        except requests.RequestException as exc:
            last_error = exc
            if attempt < attempts - 1 and delay_s > 0:
                time.sleep(delay_s)
    raise RuntimeError(f"DeepSeek 翻译失败: {last_error}")
