def detect_risk(text: str, keywords: list[str]) -> tuple[bool, list[str]]:
    if not text:
        return False, []
    low = text.lower()
    matched = [kw for kw in keywords if kw.lower() in low]
    return (len(matched) > 0, matched)
