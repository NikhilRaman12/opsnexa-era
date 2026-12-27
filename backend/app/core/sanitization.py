"""Sanitization and redaction gate preventing secrets/PII from leaking to logs or IRYS."""

import re
from typing import Any

REDACTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("API_KEY", re.compile(r"(?i)(api[_-]?key|x-api-key|secret[_-]?key)\s*[:=]\s*['\"]?([A-Za-z0-9_\-./+=]{12,})['\"]?")),
    ("BEARER_TOKEN", re.compile(r"(?i)bearer\s+[A-Za-z0-9\-._~+/]+=*")),
    ("PRIVATE_KEY", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----")),
    ("HEX_PRIVATE_KEY", re.compile(r"\b0x[a-fA-F0-9]{64}\b")),
    ("AWS_KEY", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GOOGLE_API_KEY", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("PASSWORD", re.compile(r"(?i)(password|passwd|pwd)\s*[:=]\s*['\"]?([^\s'\";,]{4,})['\"]?")),
    ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b")),
    ("SSN", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("CREDIT_CARD", re.compile(r"\b(?:\d[ -]*?){13,16}\b")),
    ("DB_URL_CRED", re.compile(r"(?i)(postgres(?:ql)?|mysql|mongodb)://[^:\s]+:[^@\s]+@")),
]


def sanitize_text(text: str) -> tuple[str, list[str]]:
    if not text:
        return text, []
    redacted = text
    triggered: list[str] = []
    for label, pattern in REDACTION_PATTERNS:
        if pattern.search(redacted):
            triggered.append(label)
            if label == "DB_URL_CRED":
                redacted = pattern.sub(r"\1://[REDACTED]:[REDACTED]@", redacted)
            elif label in ("API_KEY", "PASSWORD"):
                redacted = pattern.sub(lambda m: f"{m.group(1)}=[REDACTED_{label}]", redacted)
            else:
                redacted = pattern.sub(f"[REDACTED_{label}]", redacted)
    return redacted, triggered


def sanitize_payload(obj: Any) -> tuple[Any, list[str]]:
    all_rules: set[str] = set()

    def _walk(val: Any) -> Any:
        if isinstance(val, str):
            clean, rules = sanitize_text(val)
            all_rules.update(rules)
            return clean
        if isinstance(val, list):
            return [_walk(v) for v in val]
        if isinstance(val, dict):
            result = {}
            for k, v in val.items():
                key_lower = str(k).lower()
                if any(s in key_lower for s in ("password", "secret", "private_key", "api_key", "token", "raw_logs")):
                    if v:
                        all_rules.add(f"FIELD:{key_lower}")
                        result[k] = f"[REDACTED_FIELD_{key_lower.upper()}]"
                    else:
                        result[k] = v
                else:
                    result[k] = _walk(v)
            return result
        return val

    return _walk(obj), sorted(all_rules)
