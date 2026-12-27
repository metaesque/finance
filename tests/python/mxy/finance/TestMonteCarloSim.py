"""Unit tests for mxy.finance.MonteCarloSim."""

import pathlib
import sys
import unittest

_PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[4]
_PROJECTS_ROOT = _PROJECT_ROOT.parent
for _p in (
    _PROJECT_ROOT / "lib" / "python",
    _PROJECTS_ROOT / "core" / "lib" / "python",
):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy import finance  # MonteCarloSim


class TestMonteCarloSim(unittest.TestCase):
    """Single-SUT tests for reproducibility, tax drag, quantiles, and speed."""

    @classmethod
    def setUpClass(cls) -> None:
        """Initialize shared stateless MonteCarloSim instance."""
        cls.sim = finance.MonteCarloSim()

    def test_defaultParams(self) -> None:
        """Baseline defaults specify 500 paths over a 50-year CAD horizon."""
        cfg = finance.MonteCarloSim.defaultParams()
        self.assertEqual(cfg["paths"], 500)
        self.assertEqual(cfg["horizon_years"], 50)
        self.assertEqual(cfg["currency"], "CAD")

    def test_validateParams(self) -> None:
        """Valid overrides merge cleanly with baseline defaults."""
        cfg = finance.MonteCarloSim.validateParams(
            {"current_age": 50, "retirement_age": 62}
        )
        self.assertEqual(cfg["horizon_years"], 50)
        self.assertEqual(cfg["paths"], 500)
        self.assertEqual(cfg["current_age"], 50)
        self.assertEqual(cfg["retirement_age"], 62)

    def test_validateParams_errors(self) -> None:
        """Out-of-bounds paths, ages, tax rates, and negative balances raise."""
        with self.assertRaises(ValueError):
            finance.MonteCarloSim.validateParams({"paths": 0})
        with self.assertRaises(ValueError):
            finance.MonteCarloSim.validateParams(
                {"current_age": 65, "retirement_age": 60}
            )
        with self.assertRaises(ValueError):
            finance.MonteCarloSim.validateParams({"deferred_tax_rate": 0.99})
        with self.assertRaises(ValueError):
            finance.MonteCarloSim.validateParams({"taxable_cents": -100})

    def test_percentileCents(self) -> None:
        """Quantile helper interpolates integer cents monotonically."""
        sample = [100, 200, 300, 400, 500]
        sim_cls = finance.MonteCarloSim
        self.assertEqual(sim_cls.percentileCents([], 0.5), 0)
        self.assertEqual(sim_cls.percentileCents([750], 0.9), 750)
        self.assertEqual(sim_cls.percentileCents(sample, 0.0), 100)
        self.assertEqual(sim_cls.percentileCents(sample, 0.5), 300)
        self.assertEqual(sim_cls.percentileCents(sample, 1.0), 500)
        self.assertEqual(sim_cls.percentileCents(sample, 0.25), 200)

    def test_runSim_speed(self) -> None:
        """Full 500-path 50-year simulation completes under 150ms monotonically."""
        res = self.sim.runSim({"seed": 42, "paths": 500, "horizon_years": 50})
        self.assertEqual(len(res["years"]), 51)
        self.assertGreaterEqual(res["elapsed_ms"], 0.0)
        self.assertLess(res["elapsed_ms"], 150.0)
        for row in res["years"]:
            self.assertLessEqual(row["p10_real_cents"], row["p50_real_cents"])
            self.assertLessEqual(row["p50_real_cents"], row["p90_real_cents"])

    def test_runSim_seed(self) -> None:
        """Identical seeds match exactly while distinct seeds diverge."""
        res1 = self.sim.runSim({"seed": 42, "paths": 80, "horizon_years": 20})
        res2 = self.sim.runSim({"seed": 42, "paths": 80, "horizon_years": 20})
        res3 = self.sim.runSim({"seed": 99, "paths": 80, "horizon_years": 20})
        self.assertEqual(res1["p10_real_cents"], res2["p10_real_cents"])
        self.assertEqual(res1["p50_real_cents"], res2["p50_real_cents"])
        self.assertEqual(res1["p90_real_cents"], res2["p90_real_cents"])
        self.assertNotEqual(res1["p50_real_cents"], res3["p50_real_cents"])

    def test_runSim_tax(self) -> None:
        """Higher deferred tax rates lower P50 wealth and raise tax drag."""
        base = {
            "seed": 77,
            "paths": 120,
            "horizon_years": 30,
            "current_age": 60,
            "retirement_age": 60,
            "taxable_cents": 0,
            "deferred_cents": 100000000,
            "tax_free_cents": 0,
            "annual_withdrawal_cents": 2500000,
        }
        low_tax = self.sim.runSim({**base, "deferred_tax_rate": 0.10})
        high_tax = self.sim.runSim({**base, "deferred_tax_rate": 0.45})
        self.assertGreater(low_tax["terminal_p50_real_cents"], 0)
        self.assertGreater(
            low_tax["terminal_p50_real_cents"],
            high_tax["terminal_p50_real_cents"],
        )
        self.assertGreaterEqual(
            low_tax["survival_rate"], high_tax["survival_rate"]
        )
        self.assertGreater(
            high_tax["mean_lifetime_tax_cents"],
            low_tax["mean_lifetime_tax_cents"],
        )

    def test_runSim_ruin(self) -> None:
        """Unsustainable withdrawals drive survival near zero and 0 median."""
        ruin_case = self.sim.runSim(
            {
                "seed": 77,
                "paths": 100,
                "horizon_years": 30,
                "current_age": 60,
                "retirement_age": 60,
                "taxable_cents": 10000000,
                "deferred_cents": 0,
                "tax_free_cents": 0,
                "annual_withdrawal_cents": 3000000,
            }
        )
        self.assertLess(ruin_case["survival_rate"], 0.10)
        self.assertEqual(ruin_case["terminal_p50_real_cents"], 0)

    def test_compareScenarios(self) -> None:
        """Scenario comparator ranks lean withdrawals above fat withdrawals."""
        comp = self.sim.compareScenarios(
            {
                "lean": {
                    "seed": 12,
                    "paths": 100,
                    "horizon_years": 30,
                    "annual_withdrawal_cents": 4000000,
                },
                "fat": {
                    "seed": 12,
                    "paths": 100,
                    "horizon_years": 30,
                    "annual_withdrawal_cents": 12000000,
                },
            }
        )
        self.assertEqual(comp["scenario_count"], 2)
        self.assertGreaterEqual(
            comp["scenarios"]["lean"]["survival_rate"],
            comp["scenarios"]["fat"]["survival_rate"],
        )


if __name__ == "__main__":
    unittest.main()
