def paginate(items, page, per_page):
    """Return a slice of items for a one-based page."""
    if page < 1:
        raise ValueError("page must be >= 1")
    start = page * per_page
    end = start + per_page
    return items[start:end]
