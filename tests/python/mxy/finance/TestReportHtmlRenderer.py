"""Unit tests for mxy.finance.ReportHtmlRenderer."""

import pathlib
import sys
import unittest

_PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[4]
_PROJECTS_ROOT = _PROJECT_ROOT.parent
for _lib in (
    _PROJECT_ROOT / "lib" / "python",
    _PROJECTS_ROOT / "core" / "lib" / "python",
):
    if str(_lib) not in sys.path:
        sys.path.insert(0, str(_lib))

from mxy import finance  # ReportHtmlRenderer


def _assertInHtml(
    case: unittest.TestCase, needle: str, doc: str
) -> None:
    """Assert substring presence inside multi-KB HTML without huge diffs."""
    case.assertTrue(
        needle in doc,
        f"Missing {needle!r} in {len(doc)}B HTML (head={doc[:120]!r})",
    )


class TestReportHtmlRenderer(unittest.TestCase):
    """Single-SUT tests for ReportHtmlRenderer HTML5 sections and escaping."""

    @classmethod
    def setUpClass(cls) -> None:
        """Build shared deterministic rollup and trial balance fixtures once."""
        cls.renderer = finance.ReportHtmlRenderer()
        cls.rollup = {
            "year": 2026,
            "reconciled": True,
            "pnl_cad": {
                "currency": "CAD",
                "gross_income_cents": 2400000,
                "business_expense_cents": 191501,
                "personal_expense_cents": 34000,
                "net_income_cents": 2174499,
                "non_operating_transfer_cents": 65000,
            },
            "pnl_usd": {
                "currency": "USD",
                "gross_income_cents": 1450000,
                "business_expense_cents": 56301,
                "personal_expense_cents": 0,
                "net_income_cents": 1393699,
                "non_operating_transfer_cents": 0,
            },
            "cra_t2125": {
                "currency": "CAD",
                "expense_lines": [
                    {
                        "line": "8523",
                        "gifi_code": "8523",
                        "label": "Meals & Entertainment",
                        "gross_cents": 11501,
                        "allowable_cents": 5750,
                        "addback_cents": 5751,
                    }
                ],
                "reconciliation": {
                    "gross_revenue_cents": 2400000,
                    "operating_net_cents": 2388499,
                    "nondeductible_addback_cents": 5751,
                    "taxable_net_cents": 2394250,
                    "reconciled_diff_cents": 0,
                    "reconciled": True,
                },
            },
            "irs_schedule_c": {
                "currency": "USD",
                "expense_lines": [
                    {
                        "line": "24b",
                        "label": "Deductible meals",
                        "gross_cents": 9501,
                        "allowable_cents": 4750,
                        "addback_cents": 4751,
                    }
                ],
                "reconciliation": {
                    "gross_revenue_cents": 1450000,
                    "operating_net_cents": 1440499,
                    "nondeductible_addback_cents": 4751,
                    "taxable_net_cents": 1445250,
                    "reconciled_diff_cents": 0,
                    "reconciled": True,
                },
            },
        }
        cls.trial = {
            "balanced": True,
            "currencies": {
                "CAD": {
                    "total_debit_cents": 2400000,
                    "total_credit_cents": 2400000,
                    "imbalance_cents": 0,
                    "balanced": True,
                    "accounts": {
                        "Assets:Bank:CAD": {
                            "debit_cents": 2400000,
                            "credit_cents": 0,
                            "net_cents": 2400000,
                        },
                        "Income:Advisory": {
                            "debit_cents": 0,
                            "credit_cents": 2400000,
                            "net_cents": -2400000,
                        },
                    },
                }
            },
        }

    def test_formatDollars(self) -> None:
        """Verify exact signed two-decimal cent formatting."""
        self.assertEqual(finance.ReportHtmlRenderer.formatDollars(0), "0.00")
        self.assertEqual(finance.ReportHtmlRenderer.formatDollars(11501), "115.01")
        self.assertEqual(finance.ReportHtmlRenderer.formatDollars(-505), "-5.05")

    def test_formatDollars_invalid(self) -> None:
        """Reject float and boolean inputs on integer-cent dollar formatting."""
        with self.assertRaises(ValueError):
            finance.ReportHtmlRenderer.formatDollars(12.34)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            finance.ReportHtmlRenderer.formatDollars(True)  # type: ignore[arg-type]

    def test_renderPnlSection(self) -> None:
        """Render CAD and USD profit-and-loss rows inside an HTML section."""
        sec = self.renderer.renderPnlSection(self.rollup)
        _assertInHtml(self, "Currency-Isolated Profit and Loss Summary", sec)
        _assertInHtml(self, "24000.00", sec)
        _assertInHtml(self, "14500.00", sec)

    def test_renderTaxSection_cra(self) -> None:
        """Render CRA T2125 GIFI codes, escaped labels, and PASS proof row."""
        sec = self.renderer.renderTaxSection(
            "CRA T2125", self.rollup["cra_t2125"], has_gifi=True
        )
        _assertInHtml(self, "8523 / 8523", sec)
        _assertInHtml(self, "Meals &amp; Entertainment", sec)
        _assertInHtml(self, "RECONCILIATION_PROOF", sec)
        _assertInHtml(self, "[PASS]", sec)

    def test_renderTaxSection_irs(self) -> None:
        """Render IRS Schedule C line numbers without GIFI slash suffixes."""
        sec = self.renderer.renderTaxSection(
            "IRS Sched C", self.rollup["irs_schedule_c"], has_gifi=False
        )
        _assertInHtml(self, ">24b<", sec)
        _assertInHtml(self, "Deductible meals", sec)
        _assertInHtml(self, "47.50", sec)

    def test_renderTrialSection(self) -> None:
        """Render CAD populated accounts and empty zero-balanced USD block."""
        sec = self.renderer.renderTrialSection(self.trial)
        _assertInHtml(self, "Assets:Bank:CAD", sec)
        _assertInHtml(self, "CAD RECONCILIATION_PROOF", sec)
        _assertInHtml(self, "USD RECONCILIATION_PROOF", sec)

    def test_renderDocument(self) -> None:
        """Render complete print-ready HTML5 pack with zero inline backticks."""
        doc = self.renderer.renderDocument(self.rollup, self.trial)
        self.assertTrue(doc.startswith("<!" + "DOCTYPE html>\n"))
        _assertInHtml(self, "@media print", doc)
        _assertInHtml(self, "Tax Year: 2026 | Reconciled: PASS", doc)
        self.assertFalse(
            "`" in doc, f"Found forbidden backtick in {len(doc)}B HTML"
        )

    def test_renderDocument_escaping(self) -> None:
        """HTML-escape special characters in account names and tax labels."""
        bad_trial = {
            "balanced": True,
            "currencies": {
                "CAD": {
                    "total_debit_cents": 100,
                    "total_credit_cents": 100,
                    "imbalance_cents": 0,
                    "balanced": True,
                    "accounts": {
                        "Assets:<Unsafe>&Acct": {
                            "debit_cents": 100,
                            "credit_cents": 100,
                            "net_cents": 0,
                        }
                    },
                }
            },
        }
        doc = self.renderer.renderDocument(self.rollup, bad_trial)
        _assertInHtml(self, "Assets:&lt;Unsafe&gt;&amp;Acct", doc)
        self.assertFalse("<Unsafe>" in doc, "Unescaped tag leaked into HTML")


if __name__ == "__main__":
    unittest.main()
