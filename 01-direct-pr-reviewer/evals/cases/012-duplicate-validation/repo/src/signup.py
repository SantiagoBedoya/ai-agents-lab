def is_valid_signup_email(email: str) -> bool:
    parts = email.strip().split("@")
    if len(parts) != 2:
        return False
    local, domain = parts
    return bool(local) and "." in domain
