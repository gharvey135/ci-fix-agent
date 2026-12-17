## ci-fix-agent: no patch (diagnosed)

test_late_fee_amount expects late_fee(3) == 3500, but billing/fees.py has LATE_FEE_CENTS = 2500. A comment in the file says this value is set by Finance (FIN-212) and that changing it needs Finance sign-off. The test comment says "new policy", but I found nothing in the repo that confirms Finance approved 3500. Whether to change the fee or revert the test is a product decision. Please confirm the intended fee with Finance. If 3500 is approved, change LATE_FEE_CENTS to 3500. If it isn't, fix the test.

Failing tests:
- `tests/test_fees.py::test_late_fee_amount`
