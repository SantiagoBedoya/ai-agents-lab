def build_report(orders, load_customer):
    rows = []
    for order in orders:
        customer = load_customer(order.customer_id)
        rows.append(
            {
                "id": order.id,
                "total": order.total,
                "customer": customer.name,
            }
        )
    return rows
