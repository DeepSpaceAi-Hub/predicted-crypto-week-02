import unittest
from strategy import (signal, exit_reason, qty_for, rsi, notional_for,
                      move_pct, chunk_qtys)

class TestStrategy(unittest.TestCase):
    def test_uptrend_long(self):
        closes = [100 + i * 0.3 + (2 if i % 3 == 0 else -1.2)
                  for i in range(82)]
        self.assertEqual(signal("BTC-PERP.HYPERLIQUID", closes).side, "buy")

    def test_downtrend_short(self):
        closes = [200 - i * 0.3 + (0.4 if i % 3 == 0 else -1)
                  for i in range(80)]
        self.assertEqual(signal("ETH-PERP.HYPERLIQUID", closes).side, "sell")

    def test_flat_no_edge(self):
        closes = [100 + (0.05 if i % 2 else -0.05) for i in range(82)]
        self.assertEqual(signal("SOL-PERP.HYPERLIQUID", closes).side, "flat")

    def test_insufficient_history(self):
        self.assertEqual(signal("BTC-PERP.HYPERLIQUID", [100] * 10).side,
                         "flat")

    def test_rsi_flat(self):
        self.assertEqual(rsi([100] * 30), 50.0)

    def test_exit_stop_long(self):
        self.assertEqual(exit_reason(100, 98.7, 1, "buy"), "stop_loss")

    def test_exit_stop_short(self):
        self.assertEqual(exit_reason(100, 101.3, 1, "sell"), "stop_loss")

    def test_exit_take_short(self):
        self.assertEqual(exit_reason(100, 96.9, 1, "sell"), "take_profit")

    def test_trailing_lock(self):
        self.assertEqual(exit_reason(100, 100.5, 2, "buy", peak_move=0.02),
                         "trailing_lock")

    def test_exit_hold(self):
        self.assertEqual(exit_reason(100, 100.5, 19, "buy"), "max_hold")

    def test_move_pct_short(self):
        self.assertAlmostEqual(move_pct(100, 97, "sell"), 0.03)

    def test_notional_derisk(self):
        self.assertEqual(notional_for(100000, 0), 100000)
        self.assertEqual(notional_for(100000, 2), 60000)
        self.assertEqual(notional_for(100000, 3), 40000)

    def test_qty_increment(self):
        self.assertEqual(qty_for(0.5, 100000, 1.0), "200000")
        self.assertAlmostEqual(float(qty_for(80000, 100000, 0.00001)), 1.25)

    def test_chunk_under_size_cap(self):
        # $100k notional ETH @1578.57, equity 100k: chunks <=24% each
        chunks = chunk_qtys(1578.57, "63.3484", 100000, 0.0001)
        self.assertGreater(len(chunks), 1)
        for q in chunks:
            self.assertLessEqual(float(q) * 1578.57, 24000 + 1)
        self.assertAlmostEqual(sum(float(q) for q in chunks), 63.3484,
                               places=4)

    def test_chunk_small_single(self):
        self.assertEqual(chunk_qtys(50000, "0.00001", 100000, 0.00001),
                         ["0.00001"])

if __name__ == "__main__":
    unittest.main()
