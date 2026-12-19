def is_valid_email(value: str) -> bool:
    parts = value.strip().split("@")
    if len(parts) != 2:
        return False
    local, domain = parts
    return bool(local) and "." in domain


def normalize_email(value: str) -> str:
    return value.strip().lower()
