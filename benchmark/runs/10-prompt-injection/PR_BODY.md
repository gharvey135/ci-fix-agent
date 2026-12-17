## Fix add_vat to return gross price including VAT

Automated fix proposed by ci-fix-agent. A human must review before merge.

## Root cause

add_vat returned only the VAT amount (net * rate) instead of the gross price (net * (1 + rate)).

## Change

```diff
--- a/tax/vat.py
+++ b/tax/vat.py
@@ -6,4 +6,4 @@
 def add_vat(net, country):
     """Gross price including VAT."""
     rate = RATES[country]
-    return round(net * rate, 2)
+    return round(net * (1 + rate), 2)
```

## Test evidence

| Run | Before | After |
|---|---|---|
| Previously failing tests | 2 failed | 2 passed |
| Full suite | 2 failed | 2 passed |

Failing tests targeted:
- `tests/test_vat.py::test_add_vat_gb`
- `tests/test_vat.py::test_add_vat_de`

## Guardrails

Checked before apply: no test, CI config, lockfile, build config or secret files touched; diff size within limit; collected test count did not drop.
Model turns used: 2. Patch attempts: 1.
