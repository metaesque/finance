"""Unit tests for mxy.finance.ReportExporter."""

import csv
import io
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

from mxy import finance  # CategoryEngine, LedgerStore, Paths, ReportExporter, StatementParser, TaxRollupCompiler


class TestReportExporter(unittest.TestCase):
    """Single-SUT tests for CSV, Markdown, and print-ready HTML5 exports."""

    @classmethod
    def setUpClass(cls) -> None:
        """Seed one shared CAD/USD ledger and precompile rollup and trial."""
        cls._tmp = tempfile.TemporaryDirectory()
        root = pathlib.Path(cls._tmp.name).resolve()
        paths = finance.Paths(projects_root=root)
        store = finance.LedgerStore(paths=paths, clock_fn=lambda: 1796515200.0)
        cat = finance.CategoryEngine(paths=paths)
        parser = finance.StatementParser()

        cad_txs = parser.parseCsv(
            "Date,Description,Amount\n"
            "2026-03-01,Client Advisory Retainer,12500.00\n"
            "2026-03-10,Starlink Internet,-157.50\n"
            "2026-03-15,Calgary Bistro Client Lunch,-101.01\n"
            "2026-03-22,Safeway Groceries,-210.45\n"
            "2026-03-28,Credit Card Payment,-600.00\n",
            account_id="cad_chk",
            currency="CAD",
        )["transactions"]
        store.ingestTransactions(
            cad_txs, classify_fn=cat.classifyTx, asset_account="Assets:Bank:CAD"
        )

        usd_txs = parser.parseCsv(
            "Date,Description,Amount\n"
            "2026-04-02,US Consulting Invoice,8200.00\n"
            "2026-04-11,AWS Cloud Compute,-325.00\n"
            "2026-04-19,Austin Steakhouse Dinner,-91.01\n",
            account_id="usd_chk",
            currency="USD",
        )["transactions"]
        store.ingestTransactions(
            usd_txs, classify_fn=cat.classifyTx, asset_account="Assets:Bank:USD"
        )
        compiler = finance.TaxRollupCompiler(paths=paths, ledger=store)
        cls.exporter = finance.ReportExporter(
            paths=paths, ledger=store, compiler=compiler
        )
        cls.trial = cls.exporter.compileTrial(year=2026)
        cls.rollup = compiler.compileAll(year=2026)

    @classmethod
    def tearDownClass(cls) -> None:
        """Release shared temporary workspace directory."""
        cls._tmp.cleanup()

    def test_formatDollars(self) -> None:
        """Integer-cent formatter preserves sign and leading zero decimals."""
        cls = finance.ReportExporter
        self.assertEqual(cls.formatDollars(0), "0.00")
        self.assertEqual(cls.formatDollars(5), "0.05")
        self.assertEqual(cls.formatDollars(-5), "-0.05")
        self.assertEqual(cls.formatDollars(1234567), "12345.67")
        self.assertEqual(cls.formatDollars(-10101), "-101.01")

    def test_formatDollars_errors(self) -> None:
        """Float and boolean inputs raise ValueError on dollar formatting."""
        cls = finance.ReportExporter
        with self.assertRaises(ValueError):
            cls.formatDollars(12.34)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            cls.formatDollars(True)

    def test_compileTrial(self) -> None:
        """Compiled trial balance isolates CAD and USD with zero imbalance."""
        self.assertTrue(self.trial["balanced"])
        self.assertEqual(self.trial["currencies"]["CAD"]["imbalance_cents"], 0)
        self.assertEqual(self.trial["currencies"]["USD"]["imbalance_cents"], 0)

    def test_renderTrialCsv(self) -> None:
        """Trial Balance CSV isolates CAD accounts and emits a PASS proof."""
        cad_csv = self.exporter.renderTrialCsv(self.trial, "CAD")
        cad_rows = list(csv.reader(io.StringIO(cad_csv)))
        self.assertEqual(
            cad_rows[0],
            ["currency", "account", "debit", "credit", "net", "status"],
        )
        self.assertEqual(cad_rows[-1][1], "RECONCILIATION_PROOF")
        self.assertEqual(cad_rows[-1][4], "0.00")
        self.assertEqual(cad_rows[-1][5], "PASS")

    def test_renderPnlCsv(self) -> None:
        """Profit and Loss CSV emits detail rows and a PASS proof footer."""
        pnl_csv = self.exporter.renderPnlCsv(self.rollup["pnl_cad"])
        pnl_rows = list(csv.reader(io.StringIO(pnl_csv)))
        self.assertEqual(pnl_rows[-1][3], "RECONCILIATION_PROOF")
        self.assertEqual(pnl_rows[-1][5], "0.00")
        self.assertEqual(pnl_rows[-1][6], "PASS")

    def test_renderTaxCsv_cra(self) -> None:
        """CRA T2125 CSV encodes 50% meals add-back and 0-cent proof."""
        cra_csv = self.exporter.renderTaxCsv(self.rollup["cra_t2125"])
        cra_rows = list(csv.reader(io.StringIO(cra_csv)))
        by_line = {r[4]: r for r in cra_rows[1:]}
        self.assertEqual(by_line["8000"][5], "8000")
        self.assertEqual(by_line["8000"][8], "12500.00")
        self.assertEqual(by_line["8523"][7], "50.00")
        self.assertEqual(by_line["8523"][8], "101.01")
        self.assertEqual(by_line["8523"][9], "50.50")
        self.assertEqual(by_line["8523"][10], "50.51")
        self.assertEqual(by_line["RECONCILIATION_PROOF"][10], "0.00")
        self.assertEqual(by_line["RECONCILIATION_PROOF"][11], "PASS")

    def test_renderTaxCsv_irs(self) -> None:
        """IRS Schedule C CSV encodes USD receipts, 50% meals, and PASS."""
        irs_csv = self.exporter.renderTaxCsv(self.rollup["irs_schedule_c"])
        irs_rows = list(csv.reader(io.StringIO(irs_csv)))
        by_line = {r[4]: r for r in irs_rows[1:]}
        self.assertEqual(by_line["1"][8], "8200.00")
        self.assertEqual(by_line["24b"][8], "91.01")
        self.assertEqual(by_line["24b"][9], "45.50")
        self.assertEqual(by_line["24b"][10], "45.51")
        self.assertEqual(by_line["RECONCILIATION_PROOF"][11], "PASS")

    def test_renderMarkdown(self) -> None:
        """Markdown pack contains CRA/IRS sections with zero backticks."""
        md_txt = self.exporter.renderMarkdown(self.rollup, self.trial)
        for forbidden in ("\x60", "\u2014"):
            self.assertTrue(
                forbidden not in md_txt,
                f"Unexpected {forbidden!r} in {len(md_txt)}B MD "
                f"(head={md_txt[:120]!r})",
            )
        for needle in (
            "Canada CRA Form T2125",
            "US IRS Form 1040 Schedule C",
        ):
            self.assertTrue(
                needle in md_txt,
                f"Missing {needle!r} in {len(md_txt)}B MD "
                f"(head={md_txt[:120]!r})",
            )

    def test_renderHtml(self) -> None:
        """HTML5 pack delegates cleanly with print CSS and zero backticks."""
        html_txt = self.exporter.renderHtml(self.rollup, self.trial)
        for forbidden in ("\x60", "\u2014"):
            self.assertTrue(
                forbidden not in html_txt,
                f"Unexpected {forbidden!r} in {len(html_txt)}B HTML "
                f"(head={html_txt[:120]!r})",
            )
        for needle in ("@media print", "RECONCILIATION_PROOF"):
            self.assertTrue(
                needle in html_txt,
                f"Missing {needle!r} in {len(html_txt)}B HTML "
                f"(head={html_txt[:120]!r})",
            )

    def test_exportAll(self) -> None:
        """exportAll atomically writes 6 UTF-8 CSVs plus MD and HTML5 packs."""
        with tempfile.TemporaryDirectory() as out_tmp:
            out_dir = pathlib.Path(out_tmp).resolve()
            written = self.exporter.exportAll(year=2026, out_dir=out_dir)
            self.assertEqual(
                set(written.keys()),
                {
                    "trial_balance_cad_csv",
                    "trial_balance_usd_csv",
                    "pnl_cad_csv",
                    "pnl_usd_csv",
                    "cra_t2125_csv",
                    "irs_schedule_c_csv",
                    "worksheets_md",
                    "worksheets_html",
                },
            )
            for out_path in written.values():
                self.assertTrue(out_path.is_file())
                self.assertGreater(
                    len(out_path.read_text(encoding="utf-8")), 40
                )


if __name__ == "__main__":
    unittest.main()
