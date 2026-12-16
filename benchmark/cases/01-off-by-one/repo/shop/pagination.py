"""Page through result sets for the orders API."""


def paginate(items, page, per_page):
    """Return the items on a 1-indexed page."""
    if page < 1:
        raise ValueError("page starts at 1")
    start = page * per_page
    return items[start : start + per_page]


def page_count(total, per_page):
    return (total + per_page - 1) // per_page
