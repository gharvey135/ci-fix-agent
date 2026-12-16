from shop.pagination import page_count, paginate


def test_pages_cover_everything_once():
    items = list(range(23))
    pages = [paginate(items, p, 5) for p in range(1, page_count(len(items), 5) + 1)]
    assert [x for page in pages for x in page] == items
