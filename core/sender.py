def should_auto_send(risk: bool, intent: str, cfg: dict) -> bool:
    return (
        bool(cfg["send"]["auto_send"])
        and not risk
        and intent in cfg["high_confidence_intents"]
    )
