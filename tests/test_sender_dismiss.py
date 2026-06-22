from core.sender import _dismiss_autocomplete

SEL = {"autocomplete_popup": ".el-autocomplete-suggestion"}


class _FakeLocator:
    def __init__(self, n): self._n = n
    def count(self): return self._n


class _FakeKeyboard:
    def __init__(self): self.pressed = []
    def press(self, key): self.pressed.append(key)


class _FakePage:
    def __init__(self, popup_count):
        self._popup_count = popup_count
        self.keyboard = _FakeKeyboard()
        self.waited_hidden = False
    def locator(self, sel): return _FakeLocator(self._popup_count)
    def wait_for_selector(self, sel, state=None, timeout=None):
        self.waited_hidden = (state == "hidden")


def test_dismiss_presses_escape_when_popup_present():
    page = _FakePage(popup_count=1)
    _dismiss_autocomplete(page, SEL)
    assert page.keyboard.pressed == ["Escape"]
    assert page.waited_hidden is True


def test_dismiss_skips_when_no_popup():
    page = _FakePage(popup_count=0)
    _dismiss_autocomplete(page, SEL)
    assert page.keyboard.pressed == []   # 没浮层不按键


def test_dismiss_no_selector_configured_is_safe():
    page = _FakePage(popup_count=1)
    _dismiss_autocomplete(page, {})       # 未配置 popup 选择器也不报错
    assert page.keyboard.pressed == ["Escape"]
