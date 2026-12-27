"""Seeded pure-Python 50-year stochastic cash-flow and tax Monte Carlo engine."""

import math
import random
import time
import typing


class MonteCarloSim:
    """Simulates 50-year multi-bucket returns, inflation, withdrawals, and taxes."""

    MAX_PATHS = 5000
    MAX_HORIZON_YEARS = 80

    def __init__(
        self,
        clock_fn: typing.Callable[[], float] = time.perf_counter,
    ) -> None:
        """Bind high-resolution clock seam for sub-150ms latency telemetry."""
        self._clock_fn = clock_fn

    @classmethod
    def defaultParams(cls) -> typing.Dict[str, typing.Any]:
        """Return baseline 50-year three-bucket household simulation parameters."""
        return {
            "seed": 20261206,
            "paths": 500,
            "horizon_years": 50,
            "current_age": 45,
            "retirement_age": 60,
            "currency": "CAD",
            "taxable_cents": 25000000,
            "deferred_cents": 45000000,
            "tax_free_cents": 15000000,
            "annual_contribution_cents": 3000000,
            "annual_withdrawal_cents": 6500000,
            "mean_return": 0.068,
            "return_volatility": 0.145,
            "mean_inflation": 0.024,
            "inflation_volatility": 0.011,
            "taxable_drag_rate": 0.18,
            "deferred_tax_rate": 0.28,
        }

    @classmethod
    def validateParams(
        cls,
        raw: typing.Optional[typing.Mapping[str, typing.Any]] = None,
    ) -> typing.Dict[str, typing.Any]:
        """Validate and normalize Monte Carlo simulation inputs with safe bounds."""
        merged = cls.defaultParams()
        if raw is not None:
            for key, val in raw.items():
                if val is not None and key in merged:
                    merged[key] = val

        paths = int(merged["paths"])
        horizon = int(merged["horizon_years"])
        if paths < 1 or paths > cls.MAX_PATHS:
            raise ValueError(f"paths must be in 1..{cls.MAX_PATHS}, got {paths}")
        if horizon < 1 or horizon > cls.MAX_HORIZON_YEARS:
            raise ValueError(f"horizon_years must be in 1..{cls.MAX_HORIZON_YEARS}, got {horizon}")

        cur_age = int(merged["current_age"])
        ret_age = int(merged["retirement_age"])
        if cur_age < 18 or cur_age > 100:
            raise ValueError(f"current_age out of bounds: {cur_age}")
        if ret_age < cur_age or ret_age > 110:
            raise ValueError(f"retirement_age ({ret_age}) must be >= current_age ({cur_age})")

        curr = str(merged["currency"] or "CAD").strip().upper()
        if curr not in ("CAD", "USD"):
            raise ValueError(f"Unsupported currency {curr!r}; expected CAD or USD.")

        for cent_key in (
            "taxable_cents",
            "deferred_cents",
            "tax_free_cents",
            "annual_contribution_cents",
            "annual_withdrawal_cents",
        ):
            c_val = int(merged[cent_key])
            if c_val < 0:
                raise ValueError(f"{cent_key} must be >= 0 integer cents, got {c_val}")
            merged[cent_key] = c_val

        vol = float(merged["return_volatility"])
        inf_vol = float(merged["inflation_volatility"])
        drag = float(merged["taxable_drag_rate"])
        def_tax = float(merged["deferred_tax_rate"])
        if vol < 0.0 or vol > 1.0 or inf_vol < 0.0 or inf_vol > 0.5:
            raise ValueError("Volatility parameters out of bounds.")
        if drag < 0.0 or drag >= 0.95 or def_tax < 0.0 or def_tax >= 0.95:
            raise ValueError("Tax rates must lie inside [0.0, 0.95).")

        return {
            "seed": int(merged["seed"]),
            "paths": paths,
            "horizon_years": horizon,
            "current_age": cur_age,
            "retirement_age": ret_age,
            "currency": curr,
            "taxable_cents": merged["taxable_cents"],
            "deferred_cents": merged["deferred_cents"],
            "tax_free_cents": merged["tax_free_cents"],
            "annual_contribution_cents": merged["annual_contribution_cents"],
            "annual_withdrawal_cents": merged["annual_withdrawal_cents"],
            "mean_return": float(merged["mean_return"]),
            "return_volatility": vol,
            "mean_inflation": float(merged["mean_inflation"]),
            "inflation_volatility": inf_vol,
            "taxable_drag_rate": drag,
            "deferred_tax_rate": def_tax,
        }

    @staticmethod
    def percentileCents(sorted_vals: typing.Sequence[int], q: float) -> int:
        """Compute linearly interpolated integer-cent quantile on sorted values."""
        n = len(sorted_vals)
        if n == 0:
            return 0
        if n == 1:
            return int(sorted_vals[0])
        clamped = max(0.0, min(1.0, float(q)))
        pos = clamped * (n - 1)
        lo = int(math.floor(pos))
        hi = int(math.ceil(pos))
        if lo == hi:
            return int(sorted_vals[lo])
        frac = pos - lo
        interp = sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * frac
        return int(round(interp))

    @staticmethod
    def _withdrawOrdered(
        spending_need: float,
        taxable: float,
        deferred: float,
        tax_free: float,
        deferred_gross_factor: float,
    ) -> typing.Tuple[float, float, float, float, bool]:
        """Draw spending from taxable, grossed-up deferred, and tax-free buckets."""
        rem = spending_need
        taxes_paid = 0.0

        from_taxable = min(taxable, rem)
        taxable -= from_taxable
        rem -= from_taxable

        if rem > 0.0 and deferred > 0.0:
            max_net_def = deferred / deferred_gross_factor
            net_from_def = min(max_net_def, rem)
            gross_def = net_from_def * deferred_gross_factor
            deferred = max(0.0, deferred - gross_def)
            taxes_paid += gross_def - net_from_def
            rem -= net_from_def

        if rem > 0.0 and tax_free > 0.0:
            from_tf = min(tax_free, rem)
            tax_free -= from_tf
            rem -= from_tf

        ruined = rem > 0.5
        return taxable, deferred, tax_free, taxes_paid, ruined

    @classmethod
    def _simulateAllPaths(
        cls,
        cfg: typing.Mapping[str, typing.Any],
    ) -> typing.Tuple[typing.List[typing.List[int]], typing.List[typing.List[int]], int, int]:
        """Execute all stochastic paths and collect per-year real and nominal matrices."""
        rng = random.Random(cfg["seed"])
        gauss = rng.gauss
        paths = cfg["paths"]
        horizon = cfg["horizon_years"]
        ret_offset = cfg["retirement_age"] - cfg["current_age"]

        init_taxable = float(cfg["taxable_cents"])
        init_deferred = float(cfg["deferred_cents"])
        init_tf = float(cfg["tax_free_cents"])
        base_contrib = float(cfg["annual_contribution_cents"])
        base_withdraw = float(cfg["annual_withdrawal_cents"])

        mu_r = cfg["mean_return"]
        sig_r = cfg["return_volatility"]
        mu_i = cfg["mean_inflation"]
        sig_i = cfg["inflation_volatility"]
        tax_drag = cfg["taxable_drag_rate"]
        def_gross = 1.0 / (1.0 - cfg["deferred_tax_rate"])
        withdraw_fn = cls._withdrawOrdered

        real_by_year: typing.List[typing.List[int]] = [[] for _ in range(horizon + 1)]
        nom_by_year: typing.List[typing.List[int]] = [[] for _ in range(horizon + 1)]
        start_total = int(round(init_taxable + init_deferred + init_tf))
        real_by_year[0] = [start_total] * paths
        nom_by_year[0] = [start_total] * paths

        survived_count = 0
        total_tax_sum = 0

        for _ in range(paths):
            taxable = init_taxable
            deferred = init_deferred
            tax_free = init_tf
            cpi = 1.0
            ever_ruined = False
            path_tax = 0.0

            for yr in range(1, horizon + 1):
                raw_ret = max(-0.85, gauss(mu_r, sig_r))
                infl = max(-0.05, gauss(mu_i, sig_i))
                cpi *= 1.0 + infl

                taxable_ret = raw_ret * (1.0 - tax_drag) if raw_ret > 0.0 else raw_ret
                if taxable > 0.0 and raw_ret > 0.0:
                    path_tax += taxable * (raw_ret * tax_drag)
                taxable *= 1.0 + taxable_ret
                deferred *= 1.0 + raw_ret
                tax_free *= 1.0 + raw_ret

                if yr <= ret_offset:
                    contrib = base_contrib * cpi
                    tax_free += contrib * 0.25
                    deferred += contrib * 0.45
                    taxable += contrib * 0.30
                else:
                    need = base_withdraw * cpi
                    taxable, deferred, tax_free, w_tax, ruined = withdraw_fn(
                        need, taxable, deferred, tax_free, def_gross
                    )
                    path_tax += w_tax
                    if ruined:
                        ever_ruined = True

                nom_tot = max(0, int(round(taxable + deferred + tax_free)))
                real_tot = max(0, int(round((taxable + deferred + tax_free) / cpi)))
                nom_by_year[yr].append(nom_tot)
                real_by_year[yr].append(real_tot)

            if not ever_ruined:
                survived_count += 1
            total_tax_sum += int(round(path_tax))

        mean_lifetime_tax = total_tax_sum // paths
        return real_by_year, nom_by_year, survived_count, mean_lifetime_tax

    def runSim(
        self,
        params: typing.Optional[typing.Mapping[str, typing.Any]] = None,
    ) -> typing.Dict[str, typing.Any]:
        """Run seeded 50-year simulation and return P10/P50/P90 trajectories."""
        t0 = self._clock_fn()
        cfg = self.validateParams(params)
        real_mat, nom_mat, survived, mean_tax = self._simulateAllPaths(cfg)

        horizon = cfg["horizon_years"]
        cur_age = cfg["current_age"]
        pct_fn = self.percentileCents
        years_out: typing.List[typing.Dict[str, typing.Any]] = []
        p10_series: typing.List[int] = []
        p50_series: typing.List[int] = []
        p90_series: typing.List[int] = []

        for yr in range(horizon + 1):
            r_sorted = sorted(real_mat[yr])
            n_sorted = sorted(nom_mat[yr])
            p10_r = pct_fn(r_sorted, 0.10)
            p50_r = pct_fn(r_sorted, 0.50)
            p90_r = pct_fn(r_sorted, 0.90)
            p50_n = pct_fn(n_sorted, 0.50)
            p10_series.append(p10_r)
            p50_series.append(p50_r)
            p90_series.append(p90_r)
            years_out.append(
                {
                    "year": yr,
                    "age": cur_age + yr,
                    "p10_real_cents": p10_r,
                    "p50_real_cents": p50_r,
                    "p90_real_cents": p90_r,
                    "p50_nominal_cents": p50_n,
                }
            )

        elapsed_ms = round(max(0.0, (self._clock_fn() - t0) * 1000.0), 3)
        survival_rate = round(survived / float(cfg["paths"]), 4)
        return {
            "params": cfg,
            "seed": cfg["seed"],
            "paths": cfg["paths"],
            "horizon_years": horizon,
            "currency": cfg["currency"],
            "elapsed_ms": elapsed_ms,
            "survival_rate": survival_rate,
            "survived_paths": survived,
            "mean_lifetime_tax_cents": mean_tax,
            "terminal_p10_real_cents": p10_series[-1],
            "terminal_p50_real_cents": p50_series[-1],
            "terminal_p90_real_cents": p90_series[-1],
            "p10_real_cents": p10_series,
            "p50_real_cents": p50_series,
            "p90_real_cents": p90_series,
            "years": years_out,
        }

    def compareScenarios(
        self,
        scenarios: typing.Mapping[str, typing.Mapping[str, typing.Any]],
    ) -> typing.Dict[str, typing.Any]:
        """Run named parameter scenarios and summarize survival and terminal medians."""
        results: typing.Dict[str, typing.Any] = {}
        for name, spec in scenarios.items():
            sim = self.runSim(spec)
            results[str(name)] = {
                "survival_rate": sim["survival_rate"],
                "terminal_p10_real_cents": sim["terminal_p10_real_cents"],
                "terminal_p50_real_cents": sim["terminal_p50_real_cents"],
                "terminal_p90_real_cents": sim["terminal_p90_real_cents"],
                "mean_lifetime_tax_cents": sim["mean_lifetime_tax_cents"],
                "elapsed_ms": sim["elapsed_ms"],
            }
        return {"scenario_count": len(results), "scenarios": results}
