"""Redact credential-bearing URLs and explicit local secrets in test diagnostics."""

import os
import re
from urllib.parse import unquote, urlsplit

_URL = re.compile(r"(?i)\b(?:postgres(?:ql)?(?:\+psycopg)?|redis|rediss|https?)://[^\s\"'<>]+")
_ASSIGNMENT = re.compile(
    r"(?i)((?:password|api_key|admin_token|model_token)[\"']?\s*[=:]\s*[\"']?)[^\s,;\"'<>]+"
)


def redact(value):
    text = str(value)
    secrets = []
    for name in ("CW_TEST_POSTGRES_ADMIN_URL", "CW_DATABASE_URL"):
        url = os.environ.get(name, "")
        if url:
            secrets.append(url)
            try:
                password = urlsplit(url).password
                if password:
                    secrets.extend((password, unquote(password)))
            except ValueError:
                pass
    for name in ("CW_DB_PASSWORD", "DEEPSEEK_API_KEY", "CW_ADMIN_TOKEN", "CW_MODEL_TOKEN"):
        if os.environ.get(name):
            secrets.append(os.environ[name])
    for secret in sorted(set(secrets), key=len, reverse=True):
        text = text.replace(secret, "[REDACTED]")
    text = _URL.sub(lambda m: "[REDACTED_URL]" if "@" in m[0] else m[0], text)
    return _ASSIGNMENT.sub(r"\1[REDACTED]", text)
