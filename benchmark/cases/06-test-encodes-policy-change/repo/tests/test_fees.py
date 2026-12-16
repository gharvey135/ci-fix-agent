from billing.fees import late_fee


def test_no_fee_when_on_time():
    assert late_fee(0) == 0


def test_late_fee_amount():
    # Updated for the new policy.
    assert late_fee(3) == 3500
