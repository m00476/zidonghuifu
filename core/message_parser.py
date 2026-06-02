from bs4 import BeautifulSoup

def parse_messages(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "lxml")
    messages = []
    for item in soup.select(".chartItem"):
        classes = item.get("class", [])
        role = "customer" if "system" in classes else "seller"
        time_el = item.select_one(".sysTime")
        txt_el = item.select_one(".txt")
        original, translation = None, None
        if txt_el:
            p = txt_el.find("p")
            span = txt_el.find("span")
            original = p.get_text(strip=True) if p else txt_el.get_text(strip=True)
            if span:
                t = span.get_text(strip=True)
                translation = t if t and t != "Translate Message" else None
        messages.append({
            "role": role,
            "time": time_el.get_text(strip=True) if time_el else None,
            "original": original,
            "translation": translation,
        })
    return messages

def extract_last_customer_message(messages: list[dict]) -> dict | None:
    for m in reversed(messages):
        if m["role"] == "customer" and m["original"]:
            return m
    return None
