def apply_discount(subtotal, tier):
    if tier == "gold":
        return subtotal * 0.8
    if tier == "silver":
        return subtotal * 0.9
    return subtotal
