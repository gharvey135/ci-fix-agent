from payments.config import api_url


def charge_url(order_id):
    return f"{api_url().rstrip('/')}/v1/charges/{order_id}"
