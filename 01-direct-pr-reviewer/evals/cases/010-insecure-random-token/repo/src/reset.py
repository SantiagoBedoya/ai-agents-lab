import random
import string


def create_token(user_id: int) -> str:
    alphabet = string.ascii_letters + string.digits
    suffix = "".join(random.choice(alphabet) for _ in range(8))
    return f"reset-{user_id}-{suffix}"
