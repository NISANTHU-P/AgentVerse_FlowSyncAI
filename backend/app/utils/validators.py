import re

_EMAIL_RE = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")
_UUID_RE  = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
    re.IGNORECASE,
)


def is_valid_email(value: str) -> bool:
    return bool(_EMAIL_RE.match(value))


def is_valid_uuid(value: str) -> bool:
    return bool(_UUID_RE.match(value))


def is_non_empty_string(value: str) -> bool:
    return isinstance(value, str) and bool(value.strip())


def clamp(value: int | float, min_val: int | float, max_val: int | float) -> int | float:
    """Clamp a numeric value between min and max."""
    return max(min_val, min(value, max_val))
