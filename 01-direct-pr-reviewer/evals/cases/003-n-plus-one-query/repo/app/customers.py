from dataclasses import dataclass

from .db import fetch_one


@dataclass(frozen=True)
class Customer:
    id: int
    name: str


def load_customer(customer_id: int) -> Customer:
    row = fetch_one("SELECT id, name FROM customers WHERE id = ?", customer_id)
    return Customer(id=row[0], name=row[1])
