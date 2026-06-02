from pathlib import Path
from core.message_parser import parse_messages, extract_last_customer_message

HTML = Path("tests/fixtures/chat_data.html").read_text(encoding="utf-8")

def test_parse_messages_roles():
    msgs = parse_messages(HTML)
    assert len(msgs) == 16
    roles = {m["role"] for m in msgs}
    assert roles == {"customer", "seller"}

def test_last_customer_message_is_russian_original():
    msgs = parse_messages(HTML)
    last = extract_last_customer_message(msgs)
    assert last["role"] == "customer"
    assert "Товара" in last["original"]
    assert last["translation"] and "商品" in last["translation"]

def test_translate_message_marker_treated_as_no_translation():
    msgs = parse_messages(HTML)
    untranslated = [m for m in msgs if m["original"] and "Translate Message" not in m["original"]]
    assert all(m["translation"] != "Translate Message" for m in untranslated)
