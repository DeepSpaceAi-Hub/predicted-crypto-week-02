import unittest
from strategy import signal, exit_reason, qty_for, rsi
class TestStrategy(unittest.TestCase):
    def test_uptrend_buy(self):
        closes = [100 + i * 0.5 + (2 if i % 3 == 0 else -1) for i in range(80)]
        self.assertEqual(signal("BTC-USD", closes).side, "buy")
    def test_downtrend_flat_long_only(self):
        closes = [200 - i * 0.5 for i in range(80)]
        self.assertEqual(signal("BTC-USD", closes).side, "flat")
    def test_rsi_flat(self):
        self.assertEqual(rsi([100] * 30), 50.0)
    def test_exit_stop(self):
        self.assertEqual(exit_reason(100, 97, 1), "stop_loss")
    def test_qty(self):
        self.assertAlmostEqual(float(qty_for(80000)), 0.1)
if __name__ == "__main__":
    unittest.main()
