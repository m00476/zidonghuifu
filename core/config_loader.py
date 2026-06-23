import os

import yaml


def load_config(path: str = "config.yaml") -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def resolve_account_credentials(config: dict) -> tuple[str, str]:
    account = config.get("account", {})
    username_env = account.get("username_env", "ERP_USERNAME")
    password_env = account.get("password_env", "ERP_PASSWORD")
    username = os.environ.get(username_env) or account.get("username")
    password = os.environ.get(password_env) or account.get("password")

    missing = []
    if not username:
        missing.append(username_env)
    if not password:
        missing.append(password_env)
    if missing:
        raise RuntimeError("缺少账号环境变量: " + ", ".join(missing))
    return username, password
