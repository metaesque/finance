"""Unit tests for mxy.finance.TaxRollupCompiler."""

import json
import pathlib
import sys
import tempfile
import unittest

_PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[4]
_PROJECTS_ROOT = _PROJECT_ROOT.parent
for _p in (
    _PROJECT_ROOT / "lib" / "python",
    _PROJECTS_ROOT / "core" / "lib" / "python",
):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy import finance  # CategoryEngine, LedgerStore, Paths, StatementParser, TaxRollupCompiler


class TestTaxRollupCompiler(unittest.TestCase):
    """Single-SUT tests for CAD/USD P&L, CRA T2125, and IRS Schedule C."""

    @classmethod
    def setUpClass(cls) -> None:
        """Populate one shared cross-border CAD/USD ledger for read-only tests."""
        cls._tmp = tempfile.TemporaryDirectory()
        root = pathlib.Path(cls._tmp.name).resolve()
        paths = finance.Paths(projects_root=root)
        store = finance.LedgerStore(paths=paths, clock_fn=lambda: 1796515200.0)
        cat = finance.CategoryEngine(paths=paths)
        parser = finance.StatementParser()

        cad_txs = parser.parseCsv(
            "Date,Description,Amount\n"
            "2026-10-02,Client Advisory Invoice,10000.00\n"
            "2026-10-04,Starlink Internet,-150.00\n"
            "2026-10-09,Calgary Bistro Client Dinner,-101.01\n"
            "2026-10-12,Safeway Groceries,-220.00\n"
            "2026-10-15,Autopay Payment Visa,-500.00\n",
            account_id="atb_cad",
            currency="CAD",
        )["transactions"]
        store.ingestTransactions(
            cad_txs, classify_fn=cat.classifyTx, asset_account="Assets:Bank:ATB"
        )

        legal_tx = parser.parseCsv(
            "Date,Description,Amount\n"
            "2026-11-01,Stringam LLP Incorporation,-1050.00\n",
            account_id="atb_cad",
            currency="CAD",
        )["transactions"][0]
        store.recordStatementTx(
            legal_tx,
            asset_account="Assets:Bank:ATB",
            contra_account="Expenses:Business:ProfessionalFees",
            category="professional_fees",
            entity="smb",
            tax_cents=5000,
            tax_meta={"cra_line": "8860"},
        )

        usd_txs = parser.parseCsv(
            "Date,Description,Amount\n"
            "2026-10-05,US Consulting Retainer,6000.00\n"
            "2026-10-07,AWS Cloud Cluster,-400.00\n"
            "2026-10-18,Austin Steakhouse Dinner,-85.01\n",
            account_id="chase_usd",
            currency="USD",
        )["transactions"]
        store.ingestTransactions(
            usd_txs,
            classify_fn=cat.classifyTx,
            asset_account="Assets:Bank:Chase",
        )
        cls.compiler = finance.TaxRollupCompiler(paths=paths, ledger=store)

    @classmethod
    def tearDownClass(cls) -> None:
        """Release shared temporary workspace directory."""
        cls._tmp.cleanup()

    def test_compilePnl(self) -> None:
        """P&L separates business expenses, personal living, ITCs, and xfers."""
        pnl_cad = self.compiler.compilePnl(currency="CAD", year=2026)
        self.assertTrue(pnl_cad["reconciled"])
        self.assertEqual(pnl_cad["gross_income_cents"], 1000000)
        self.assertEqual(
            pnl_cad["business_expense_cents"], 15000 + 10101 + 100000
        )
        self.assertEqual(pnl_cad["personal_expense_cents"], 22000)
        self.assertEqual(pnl_cad["recoverable_tax_cents"], 5000)
        self.assertEqual(pnl_cad["non_operating_transfer_cents"], 50000)
        self.assertEqual(
            pnl_cad["net_income_cents"],
            1000000 - (125101 + 22000),
        )

    def test_compileCraT2125(self) -> None:
        """CRA T2125 applies 50% ITA s. 67.1 limit on meals with 0-cent diff."""
        cra = self.compiler.compileCraT2125(
            year=2026, entity="smb", currency="CAD"
        )
        self.assertEqual(cra["income"]["line"], "8000")
        self.assertEqual(cra["income"]["gross_cents"], 1000000)
        self.assertEqual(cra["recoverable_gst_itc_cents"], 5000)

        by_line = {row["line"]: row for row in cra["expense_lines"]}
        self.assertEqual(by_line["8523"]["gross_cents"], 10101)
        self.assertEqual(by_line["8523"]["allowable_cents"], 5050)
        self.assertEqual(by_line["8523"]["addback_cents"], 5051)
        self.assertEqual(by_line["8860"]["gross_cents"], 100000)
        self.assertEqual(by_line["9225"]["gross_cents"], 15000)
        line_keys = sorted(by_line.keys())
        self.assertTrue(
            "personal_living" not in by_line,
            f"Unexpected 'personal_living' in CRA lines {line_keys!r}",
        )

        recon = cra["reconciliation"]
        self.assertTrue(recon["reconciled"])
        self.assertEqual(recon["reconciled_diff_cents"], 0)
        self.assertEqual(recon["ledger_expense_cents"], 125101)
        self.assertEqual(recon["nondeductible_addback_cents"], 5051)
        self.assertEqual(recon["allowable_expense_cents"], 120050)
        self.assertEqual(
            recon["operating_net_cents"] + recon["nondeductible_addback_cents"],
            recon["taxable_net_cents"],
        )

    def test_compileIrsSchedC(self) -> None:
        """IRS Schedule C maps USD receipts to Line 1 and meals to Line 24b."""
        irs = self.compiler.compileIrsSchedC(
            year=2026, entity="smb", currency="USD"
        )
        self.assertEqual(irs["income"]["line"], "1")
        self.assertEqual(irs["income"]["gross_cents"], 600000)

        by_line = {row["line"]: row for row in irs["expense_lines"]}
        self.assertEqual(by_line["24b"]["gross_cents"], 8501)
        self.assertEqual(by_line["24b"]["allowable_cents"], 4250)
        self.assertEqual(by_line["24b"]["addback_cents"], 4251)
        self.assertEqual(by_line["27a"]["gross_cents"], 40000)

        recon = irs["reconciliation"]
        self.assertTrue(recon["reconciled"])
        self.assertEqual(recon["reconciled_diff_cents"], 0)
        self.assertEqual(recon["taxable_net_cents"], 600000 - 44250)

    def test_compileAll(self) -> None:
        """compileAll reconciles CAD/USD P&L plus CRA and IRS worksheets."""
        bundle = self.compiler.compileAll(year=2026)
        self.assertTrue(bundle["reconciled"])
        self.assertEqual(bundle["pnl_cad"]["currency"], "CAD")
        self.assertEqual(bundle["pnl_usd"]["currency"], "USD")
        self.assertEqual(bundle["cra_t2125"]["jurisdiction"], "CA_CRA")
        self.assertEqual(bundle["irs_schedule_c"]["jurisdiction"], "US_IRS")

    def test_writeReports(self) -> None:
        """writeReports writes all five reconciled JSON artifacts cleanly."""
        with tempfile.TemporaryDirectory() as out_tmp:
            out_dir = pathlib.Path(out_tmp).resolve()
            written = self.compiler.writeReports(year=2026, out_dir=out_dir)
            self.assertEqual(
                set(written.keys()),
                {
                    "summary",
                    "pnl_cad",
                    "pnl_usd",
                    "cra_t2125",
                    "irs_schedule_c",
                },
            )
            summary = json.loads(written["summary"].read_text(encoding="utf-8"))
            self.assertTrue(summary["reconciled"])
            self.assertEqual(written["cra_t2125"].name, "cra_t2125_2026.json")

    def test_exportReports(self) -> None:
        """exportReports emits JSON rollups alongside CSV, MD, and HTML5."""
        with tempfile.TemporaryDirectory() as out_tmp:
            out_dir = pathlib.Path(out_tmp).resolve()
            written = self.compiler.exportReports(year=2026, out_dir=out_dir)
            keys = sorted(written.keys())
            for req in (
                "summary",
                "cra_t2125_csv",
                "irs_schedule_c_csv",
                "worksheets_html",
            ):
                self.assertTrue(
                    req in written,
                    f"Missing {req!r} in written keys {keys!r}",
                )
            self.assertTrue(written["worksheets_html"].is_file())


if __name__ == "__main__":
    unittest.main()
