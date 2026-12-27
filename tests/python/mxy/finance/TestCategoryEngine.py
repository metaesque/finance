"""Unit tests for mxy.finance.CategoryEngine."""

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

from mxy import finance  # CategoryEngine, Paths


class TestCategoryEngine(unittest.TestCase):
    """Single-SUT tests for human override locks, regex rules, and LLM seam."""

    def test_normalizeMerchant(self) -> None:
        """Merchant strings strip trailing store numbers and card codes."""
        self.assertEqual(
            finance.CategoryEngine.normalizeMerchant(
                "   Petro-Canada   #4092  *AB12 "
            ),
            "PETRO-CANADA",
        )

    def test_categorySpec(self) -> None:
        """categorySpec returns statutory CRA, IRS, and deductibility lines."""
        meals = finance.CategoryEngine.categorySpec("meals_entertainment")
        self.assertEqual(meals["cra_line"], "8523")
        self.assertEqual(meals["irs_line"], "24b")
        self.assertEqual(meals["deductible_bps"], 5000)

    def test_categorySpec_unknown(self) -> None:
        """Unknown category slugs raise ValueError."""
        with self.assertRaises(ValueError):
            finance.CategoryEngine.categorySpec("nonexistent_bucket")

    def test_listCategories(self) -> None:
        """listCategories exposes sorted canonical category taxonomy slugs."""
        cats = finance.CategoryEngine.listCategories()
        self.assertEqual(cats, sorted(cats))
        self.assertTrue(
            "software_cloud" in cats,
            f"Missing 'software_cloud' in {len(cats)} cats (sample={cats[:4]!r})",
        )

    def test_classifyTx_rules(self) -> None:
        """Built-in priority rules match telecom, legal, revenue, and xfers."""
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp).resolve()
            engine = finance.CategoryEngine(
                paths=finance.Paths(projects_root=root)
            )
            isp = engine.classifyTx(
                {
                    "tx_id": "t1",
                    "description": "STARLINK INTERNET",
                    "amount_cents": -15750,
                }
            )
            self.assertEqual(isp["category"], "telecom_internet")
            self.assertEqual(isp["cra_line"], "9225")
            self.assertEqual(isp["irs_line"], "25")
            self.assertEqual(isp["source"], "rule")

            legal = engine.classifyTx(
                {
                    "tx_id": "t2",
                    "description": "STRINGAM LLP RETAINER",
                    "amount_cents": -150000,
                }
            )
            self.assertEqual(legal["category"], "professional_fees")
            self.assertEqual(legal["cra_line"], "8860")
            self.assertEqual(legal["irs_line"], "17")

            rev = engine.classifyTx(
                {
                    "tx_id": "t3",
                    "description": "CLIENT ADVISORY INVOICE",
                    "amount_cents": 450000,
                }
            )
            self.assertEqual(rev["category"], "business_revenue")
            self.assertEqual(rev["cra_line"], "8000")
            self.assertEqual(rev["irs_line"], "1")

            xfer = engine.classifyTx(
                {
                    "tx_id": "t4",
                    "description": "AUTOPAY PAYMENT VISA",
                    "amount_cents": -250000,
                }
            )
            self.assertEqual(xfer["category"], "owner_transfer")
            self.assertEqual(xfer["kind"], "transfer")

    def test_setMerchantOverride(self) -> None:
        """Merchant-level human locks outrank deterministic regex rules."""
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp).resolve()
            engine = finance.CategoryEngine(
                paths=finance.Paths(projects_root=root)
            )
            engine.setMerchantOverride(
                "STARLINK INTERNET #991", "personal_living", entity="personal"
            )
            hit = engine.classifyTx(
                {
                    "tx_id": "tx_any",
                    "merchant": "Starlink Internet #102",
                    "amount_cents": -15750,
                }
            )
            self.assertEqual(hit["category"], "personal_living")
            self.assertEqual(hit["entity"], "personal")
            self.assertEqual(hit["source"], "human")
            self.assertTrue(hit["locked"])

    def test_setTxOverride(self) -> None:
        """Transaction-level human locks outrank merchant-level overrides."""
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp).resolve()
            engine = finance.CategoryEngine(
                paths=finance.Paths(projects_root=root)
            )
            engine.setMerchantOverride(
                "STARLINK INTERNET #991", "personal_living", entity="personal"
            )
            engine.setTxOverride("tx_special", "software_cloud", entity="smb")
            hit = engine.classifyTx(
                {
                    "tx_id": "tx_special",
                    "merchant": "Starlink Internet #102",
                    "amount_cents": -15750,
                }
            )
            self.assertEqual(hit["category"], "software_cloud")
            self.assertEqual(hit["rule_id"], "tx:tx_special")
            self.assertTrue(hit["locked"])

    def test_clearOverride(self) -> None:
        """Clearing tx and merchant locks restores built-in regex routing."""
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp).resolve()
            engine = finance.CategoryEngine(
                paths=finance.Paths(projects_root=root)
            )
            engine.setMerchantOverride(
                "STARLINK INTERNET #991", "personal_living", entity="personal"
            )
            engine.setTxOverride("tx_special", "software_cloud", entity="smb")
            self.assertTrue(
                engine.clearOverride(
                    tx_id="tx_special", merchant="Starlink Internet"
                )
            )
            reverted = engine.classifyTx(
                {
                    "tx_id": "tx_special",
                    "merchant": "Starlink Internet",
                    "amount_cents": -15750,
                }
            )
            self.assertEqual(reverted["category"], "telecom_internet")
            self.assertFalse(reverted["locked"])

    def test_classifyTx_llm(self) -> None:
        """Unmatched vendors invoke injected llm_classifier seam cleanly."""
        calls: list[str] = []

        def _mockLlm(tx: dict) -> dict | None:
            calls.append(tx["tx_id"])
            return {
                "category": "travel",
                "confidence": 0.84,
                "entity": "personal",
            }

        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp).resolve()
            engine = finance.CategoryEngine(
                paths=finance.Paths(projects_root=root),
                llm_classifier=_mockLlm,
            )
            res = engine.classifyTx(
                {
                    "tx_id": "tx_tent",
                    "description": "KODIAK CANVAS CO",
                    "amount_cents": -89900,
                }
            )
            self.assertEqual(res["category"], "travel")
            self.assertEqual(res["source"], "llm")
            self.assertEqual(res["entity"], "personal")
            self.assertAlmostEqual(res["confidence"], 0.84)
            self.assertEqual(calls, ["tx_tent"])

    def test_classifyTx_fallback(self) -> None:
        """Unmatched vendors fall back to uncategorized when LLM returns None."""
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp).resolve()
            engine = finance.CategoryEngine(
                paths=finance.Paths(projects_root=root),
                llm_classifier=lambda _tx: None,
            )
            miss = engine.classifyTx(
                {
                    "tx_id": "tx_unknown",
                    "description": "MYSTERY VENDOR XYZ",
                    "amount_cents": -1200,
                }
            )
            self.assertEqual(miss["category"], "uncategorized_expense")
            self.assertEqual(miss["source"], "fallback")

    def test_addRule(self) -> None:
        """Custom lower-number priority rules win over built-in defaults."""
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp).resolve()
            engine = finance.CategoryEngine(
                paths=finance.Paths(projects_root=root)
            )
            engine.addRule(
                {
                    "id": "custom_aws_rnd",
                    "priority": 5,
                    "direction": "outflow",
                    "pattern": r"AWS RND",
                    "category": "office_supplies",
                    "confidence": 0.99,
                }
            )
            res = engine.classifyTx(
                {
                    "tx_id": "b1",
                    "description": "AWS RND CLUSTER",
                    "amount_cents": -50000,
                }
            )
            self.assertEqual(res["category"], "office_supplies")

    def test_classifyBatch(self) -> None:
        """Batch classification evaluates every transaction against rules."""
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp).resolve()
            engine = finance.CategoryEngine(
                paths=finance.Paths(projects_root=root)
            )
            batch = engine.classifyBatch(
                [
                    {
                        "tx_id": "b1",
                        "description": "STAPLES OFFICE",
                        "amount_cents": -5000,
                    },
                    {
                        "tx_id": "b2",
                        "description": "AWS PRODUCTION",
                        "amount_cents": -30000,
                    },
                ]
            )
            self.assertEqual(batch[0]["category"], "office_supplies")
            self.assertEqual(batch[1]["category"], "software_cloud")


if __name__ == "__main__":
    unittest.main()
