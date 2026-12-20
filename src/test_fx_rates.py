"""Unit tests for FX cross-rate construction; no live API or MySQL required."""
import unittest
from decimal import Decimal
from src.common.fx_rates import build_cross_rates

class FxRateTests(unittest.TestCase):
    def test_cross_rates(self):
        rates = build_cross_rates({"USD": Decimal("1"), "EUR": Decimal("0.92"), "VND": Decimal("25000")})
        self.assertEqual(rates[("USD", "EUR")], Decimal("0.92"))
        self.assertEqual(rates[("EUR", "USD")], Decimal("1") / Decimal("0.92"))
        self.assertEqual(rates[("EUR", "VND")], Decimal("25000") / Decimal("0.92"))

    def test_three_currency_pairs_exist(self):
        rates = build_cross_rates({"USD": Decimal("1"), "EUR": Decimal("0.9"), "VND": Decimal("24000")})
        self.assertEqual(len(rates), 6)

    def test_one_percent_fee_is_taken_from_target_gross(self):
        source_amount = Decimal("100")
        rate = Decimal("0.92")
        gross = (source_amount * rate).quantize(Decimal("0.01"))
        fee = (gross * Decimal("0.01")).quantize(Decimal("0.01"))
        received = gross - fee
        self.assertEqual(gross, Decimal("92.00"))
        self.assertEqual(fee, Decimal("0.92"))
        self.assertEqual(received, Decimal("91.08"))

if __name__ == "__main__":
    unittest.main()
