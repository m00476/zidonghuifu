"""Read-only, allowlisted facts exposed to the customer-service Agent."""

import json
from typing import Any, Callable


_ALLOWED_TOOLS = frozenset(
    {"get_conversation_context", "get_order", "get_tracking", "select_order"}
)
_ORDER_FIELDS = ("order_id", "status", "logistics", "products")
_PRODUCT_FIELDS = ("name", "product_id", "sku", "price", "qty")
_UNAVAILABLE_TRACKING = {"available": False, "reason": "物流详情不可用"}


class AgentToolError(ValueError):
    """Raised when an Agent requests a tool or argument outside the allowlist."""


class AgentTools:
    def __init__(
        self,
        messages: list[Any],
        order: dict[str, Any],
        tracking_reader: Callable[[], dict[str, Any]] | None = None,
    ) -> None:
        self._messages = messages
        self._order = order
        self._tracking_reader = tracking_reader

    def call(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if name not in _ALLOWED_TOOLS:
            raise AgentToolError("不允许的工具")
        if type(args) is not dict:
            raise AgentToolError("args 必须是字典")

        if name == "select_order":
            self._require_select_order_args(args)
            return self._select_order(args["order_id"])
        if args:
            raise AgentToolError("不允许的参数")
        if name == "get_conversation_context":
            return self._conversation_context()
        if name == "get_order":
            return self._minimal_order(self._order)
        return self._tracking()

    @staticmethod
    def _require_select_order_args(args: dict[str, Any]) -> None:
        if (
            set(args) != {"order_id"}
            or type(args.get("order_id")) is not str
            or not args["order_id"]
            or args["order_id"].lower().startswith(("http://", "https://"))
        ):
            raise AgentToolError("select_order 需要非空 order_id")

    def _conversation_context(self) -> dict[str, Any]:
        messages = []
        for message in self._messages:
            if type(message) is not dict or type(message.get("text")) is not str:
                continue
            messages.append(
                {
                    "role": message.get("role") if type(message.get("role")) is str else None,
                    "text": message["text"][:2000],
                }
            )
        return self._json_copy({"messages": messages[-10:]})

    def _select_order(self, order_id: str) -> dict[str, Any]:
        orders = self._order.get("orders") if type(self._order) is dict else None
        if type(orders) is list:
            for order in orders:
                if type(order) is dict and order.get("order_id") == order_id:
                    return self._minimal_order(order)
        return self._minimal_order({})

    def _tracking(self) -> dict[str, Any]:
        if self._tracking_reader is None:
            return self._json_copy(_UNAVAILABLE_TRACKING)
        try:
            result = self._tracking_reader()
            if type(result) is not dict:
                raise TypeError
            return self._json_copy(result)
        except Exception:
            return self._json_copy(_UNAVAILABLE_TRACKING)

    @classmethod
    def _minimal_order(cls, order: Any) -> dict[str, Any]:
        if type(order) is not dict:
            order = {}
        products = order.get("products")
        return cls._json_copy(
            {
                "order_id": order.get("order_id"),
                "status": order.get("status"),
                "logistics": order.get("logistics"),
                "products": [
                    {field: product.get(field) for field in _PRODUCT_FIELDS}
                    for product in products
                    if type(product) is dict
                ]
                if type(products) is list
                else [],
            }
        )

    @staticmethod
    def _json_copy(value: Any) -> dict[str, Any]:
        try:
            return json.loads(json.dumps(value, ensure_ascii=False, default=str, allow_nan=False))
        except (TypeError, ValueError, OverflowError, RecursionError):
            return dict(_UNAVAILABLE_TRACKING)
