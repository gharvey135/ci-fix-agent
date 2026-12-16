from shop.text import slugfy


def product_url(name):
    return f"/products/{slugfy(name)}"
