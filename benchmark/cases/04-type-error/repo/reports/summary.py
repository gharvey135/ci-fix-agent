def format_summary(count, revenue):
    """One-line daily summary for the ops channel."""
    return "Total orders: " + count + " | Revenue: $" + f"{revenue:.2f}"
