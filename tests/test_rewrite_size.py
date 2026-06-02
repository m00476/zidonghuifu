from core.shop_unread import rewrite_size

def test_rewrite_size_replaces_value():
    url = "http://h/shopeeApi/ozon/conversations/shoplist?page=1&size=50&type=0&user=x"
    assert rewrite_size(url, 300) == "http://h/shopeeApi/ozon/conversations/shoplist?page=1&size=300&type=0&user=x"

def test_rewrite_size_only_touches_size_param():
    url = "http://h/x?size=50&pagesize=999"
    assert rewrite_size(url, 300) == "http://h/x?size=300&pagesize=999"

def test_rewrite_size_no_size_param_unchanged():
    url = "http://h/x?page=1&user=y"
    assert rewrite_size(url, 300) == url

def test_rewrite_size_size_at_start_of_query():
    url = "http://h/x?size=50"
    assert rewrite_size(url, 200) == "http://h/x?size=200"
