def calculate_total(lines):
    """Sum line totals in cents. Renamed from compute_total in the billing refactor."""
    return sum(line["unit_cents"] * line["qty"] for line in lines)
