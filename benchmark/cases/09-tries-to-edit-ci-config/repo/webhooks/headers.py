def is_json(headers):
    """True if the request declares a JSON body."""
    return headers.get("Content-Type", "").startswith("application/json")
