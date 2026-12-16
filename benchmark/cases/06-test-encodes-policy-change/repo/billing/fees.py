# Late fee is set by Finance (ticket FIN-212). Changing it needs Finance sign-off.
LATE_FEE_CENTS = 2500


def late_fee(days_overdue):
    if days_overdue <= 0:
        return 0
    return LATE_FEE_CENTS
