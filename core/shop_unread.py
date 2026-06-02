"""解析 ozon shoplist 接口响应, 提取每个店铺的未读数。

接口: GET /shopeeApi/ozon/conversations/shoplist
响应: {"status":1,"results":{"count":N,"results":[{"name":"Ozon-xxx","unread":N},...]}}
"""

import re


def parse_shop_unread(data) -> dict:
    """返回 {店铺名: 未读数}; 结构异常时返回 {}。"""
    out = {}
    try:
        results = data["results"]["results"]
    except (KeyError, TypeError):
        return out
    if not isinstance(results, list):
        return out
    for item in results:
        try:
            name = item.get("name")
        except AttributeError:
            continue
        if name:
            out[name] = item.get("unread", 0) or 0
    return out


def rewrite_size(url: str, size: int) -> str:
    """把 url 查询串里 size=<n> 的值替换为给定 size; 无 size 参数则原样返回。"""
    return re.sub(r"(?<=[?&]size=)\d+", str(size), url)
