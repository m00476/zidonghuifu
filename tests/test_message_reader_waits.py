from core.message_reader import MessageReader


class FakeLocator:
    def __init__(self, html):
        self.html = html

    def inner_html(self):
        return self.html


class FakePage:
    def __init__(self):
        self.wait_calls = []

    def locator(self, selector):
        return FakeLocator("old")

    def wait_for_function(self, script, arg=None, timeout=None):
        self.wait_calls.append({"script": script, "arg": arg, "timeout": timeout})

    def wait_for_timeout(self, timeout):
        raise AssertionError("fixed timeout should only be used as fallback")


def test_wait_for_region_change_uses_condition_wait():
    page = FakePage()
    reader = MessageReader(page, {"selectors": {}})

    reader._wait_for_region_change(".chatData", "old", timeout_ms=3000)

    assert page.wait_calls == [
        {
            "script": MessageReader._REGION_CHANGED_SCRIPT,
            "arg": {"selector": ".chatData", "before": "old"},
            "timeout": 3000,
        }
    ]
