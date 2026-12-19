def _format_amount(amount: float) -> str:
    return f"{amount:.2f}"


def format_price(amount: float, currency: str = "USD") -> str:
    return f"{_format_amount(amount)} {currency}"
