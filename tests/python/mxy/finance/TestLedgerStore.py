"""Unit tests for mxy.finance.LedgerStore."""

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

from mxy import finance  # LedgerStore, Paths, StatementParser


class TestLedgerStore(unittest.TestCase):
    """Verify balanced integer-cent JSONL double-entry accounting and provenance."""

    def _makeStore(self, root: pathlib.Path) -> finance.LedgerStore:
        """Create a LedgerStore bound to a canonicalized temporary root."""
        paths = finance.Paths(projects_root=root)
        return finance.LedgerStore(paths=paths, clock_fn=lambda: 1796515200.0)

    def test_validateEntry(self) -> None:
        """Balanced integer-cent multi-leg journal entries validate cleanly."""
        ok = finance.LedgerStore.validateEntry(
            {
                "tx_id": "tx_001",
                "date": "2026-11-10",
                "currency": "CAD",
                "entity": "smb",
                "description": "Stringam Incorporation Retainer",
                "postings": [
                    {"account": "Expenses:Legal", "side": "debit", "cents": 150000},
                    {"account": "Assets:Tax:GST_ITC", "side": "debit", "cents": 7500},
                    {"account": "Assets:Bank:ATB", "side": "credit", "cents": 157500},
                ],
            }
        )
        self.assertEqual(ok["currency"], "CAD")
        self.assertEqual(len(ok["postings"]), 3)

    def test_validateEntry_guards(self) -> None:
        """Imbalanced legs, floats, and unsupported currencies raise ValueError."""
        with self.assertRaises(ValueError):
            finance.LedgerStore.validateEntry(
                {
                    "tx_id": "tx_unbal",
                    "date": "2026-11-10",
                    "currency": "CAD",
                    "postings": [
                        {"account": "Expenses:Office", "side": "debit", "cents": 1000},
                        {"account": "Assets:Bank:ATB", "side": "credit", "cents": 999},
                    ],
                }
            )
        with self.assertRaises(ValueError):
            finance.LedgerStore.validateEntry(
                {
                    "tx_id": "tx_float",
                    "date": "2026-11-10",
                    "currency": "CAD",
                    "postings": [
                        {"account": "Expenses:Office", "side": "debit", "cents": 10.5},
                        {"account": "Assets:Bank:ATB", "side": "credit", "cents": 10.5},
                    ],
                }
            )
        with self.assertRaises(ValueError):
            finance.LedgerStore.validateEntry(
                {
                    "tx_id": "tx_eur",
                    "date": "2026-11-10",
                    "currency": "EUR",
                    "postings": [
                        {"account": "Expenses:Office", "side": "debit", "cents": 500},
                        {"account": "Assets:Cash", "side": "credit", "cents": 500},
                    ],
                }
            )

    def test_appendEntry(self) -> None:
        """Duplicate non-adjustment tx_id appends skip idempotently."""
        with tempfile.TemporaryDirectory() as tmp:
            store = self._makeStore(pathlib.Path(tmp).resolve())
            raw = {
                "tx_id": "tx_starlink_oct",
                "date": "2026-10-01",
                "currency": "CAD",
                "postings": [
                    {"account": "Expenses:Internet", "side": "debit", "cents": 15750},
                    {"account": "Assets:Bank:Checking", "side": "credit", "cents": 15750},
                ],
            }
            first, created1 = store.appendEntry(raw)
            second, created2 = store.appendEntry(raw)
            self.assertTrue(created1)
            self.assertFalse(created2)
            self.assertEqual(first["entry_id"], second["entry_id"])
            self.assertEqual(store.knownTxIds(), {"tx_starlink_oct"})

    def test_appendEntry_adjust(self) -> None:
        """Adjusting entries append cleanly alongside an existing tx_id."""
        with tempfile.TemporaryDirectory() as tmp:
            store = self._makeStore(pathlib.Path(tmp).resolve())
            base = {
                "tx_id": "tx_starlink_oct",
                "date": "2026-10-01",
                "currency": "CAD",
                "postings": [
                    {"account": "Expenses:Internet", "side": "debit", "cents": 15750},
                    {"account": "Assets:Bank:Checking", "side": "credit", "cents": 15750},
                ],
            }
            store.appendEntry(base)
            adj_raw = {
                "tx_id": "tx_starlink_oct",
                "date": "2026-10-02",
                "currency": "CAD",
                "postings": [
                    {"account": "Assets:Bank:Checking", "side": "debit", "cents": 15750},
                    {"account": "Expenses:Internet", "side": "credit", "cents": 15750},
                ],
            }
            adj, created_adj = store.appendEntry(adj_raw, allow_adjustment=True)
            self.assertTrue(created_adj)
            self.assertTrue(adj["is_adjustment"])
            self.assertEqual(len(store.loadEntries()), 2)

    def test_recordStatementTx(self) -> None:
        """Positive inflows and GST-split outflows retain provenance."""
        with tempfile.TemporaryDirectory() as tmp:
            store = self._makeStore(pathlib.Path(tmp).resolve())
            parser = finance.StatementParser()
            csv_res = parser.parseCsv(
                "Date,Description,Amount\n"
                "2026-11-05,Consulting Invoice,5000.00\n"
                "2026-11-08,MNP Accounting,-1050.00\n",
                account_id="atb_bus",
                currency="CAD",
                source_name="atb_nov.csv",
            )
            inflow_tx, outflow_tx = csv_res["transactions"]
            e_in, ok_in = store.recordStatementTx(
                inflow_tx,
                asset_account="Assets:Bank:ATB",
                contra_account="Income:Consulting",
                category="revenue",
                entity="smb",
            )
            e_out, ok_out = store.recordStatementTx(
                outflow_tx,
                asset_account="Assets:Bank:ATB",
                contra_account="Expenses:ProfessionalFees",
                category="professional_fees",
                entity="smb",
                tax_cents=5000,
                receipt_sha256="ab" * 32,
            )
            self.assertTrue(ok_in)
            self.assertTrue(ok_out)
            self.assertEqual(e_in["provenance"]["source_name"], "atb_nov.csv")
            self.assertEqual(e_out["provenance"]["receipt_sha256"], "ab" * 32)
            self.assertEqual(e_out["postings"][0]["cents"], 100000)
            self.assertEqual(e_out["postings"][1]["cents"], 5000)
            self.assertEqual(e_out["postings"][2]["cents"], 105000)

    def test_ingestTransactions(self) -> None:
        """Batch ingest applies classifier hooks and deduplicates imports."""
        with tempfile.TemporaryDirectory() as tmp:
            store = self._makeStore(pathlib.Path(tmp).resolve())
            txs = finance.StatementParser().parseCsv(
                "Date,Description,Amount\n"
                "2026-09-10,AWS Cloud,-200.00\n"
                "2026-09-15,US Advisory,1200.00\n",
                account_id="usd_chk",
                currency="USD",
            )["transactions"]

            def _classify(tx: dict) -> dict:
                if tx["amount_cents"] < 0:
                    return {
                        "category": "software",
                        "account": "Expenses:Software",
                        "entity": "smb",
                        "irs_line": "27a",
                    }
                return {
                    "category": "gross_receipts",
                    "account": "Income:Sales",
                    "entity": "smb",
                    "irs_line": "1",
                }

            res1 = store.ingestTransactions(
                txs, classify_fn=_classify, asset_account="Assets:Bank:USD"
            )
            self.assertEqual(res1["recorded"], 2)
            self.assertEqual(res1["duplicates"], 0)
            self.assertEqual(res1["entries"][0]["tax_meta"]["irs_line"], "27a")

            res2 = store.ingestTransactions(
                txs, classify_fn=_classify, asset_account="Assets:Bank:USD"
            )
            self.assertEqual(res2["recorded"], 0)
            self.assertEqual(res2["duplicates"], 2)

    def test_updateCategory(self) -> None:
        """Category updates rewrite contra account while preserving balance."""
        with tempfile.TemporaryDirectory() as tmp:
            store = self._makeStore(pathlib.Path(tmp).resolve())
            tx = finance.StatementParser().parseCsv(
                "Date,Description,Amount\n2026-10-18,Costco Wholesale,-240.00\n",
                account_id="visa",
                currency="CAD",
            )["transactions"][0]
            store.recordStatementTx(tx, asset_account="Liabilities:Card:Visa")
            updated = store.updateCategory(
                tx["tx_id"],
                category="office_supplies",
                contra_account="Expenses:Office",
                tax_meta={"cra_line": "8810", "source": "human"},
                entity="smb",
            )
            self.assertIsNotNone(updated)
            assert updated is not None
            self.assertEqual(updated["category"], "office_supplies")
            self.assertEqual(updated["entity"], "smb")
            self.assertEqual(updated["postings"][0]["account"], "Expenses:Office")
            self.assertEqual(updated["tax_meta"]["cra_line"], "8810")

    def test_trialBalance(self) -> None:
        """CAD and USD postings stay isolated with zero-cent imbalance."""
        with tempfile.TemporaryDirectory() as tmp:
            store = self._makeStore(pathlib.Path(tmp).resolve())
            parser = finance.StatementParser()
            cad_tx = parser.parseCsv(
                "Date,Description,Amount\n2026-06-01,Telus,-90.00\n",
                currency="CAD",
            )["transactions"][0]
            usd_tx = parser.parseCsv(
                "Date,Description,Amount\n2026-06-02,GitHub,-20.00\n",
                currency="USD",
            )["transactions"][0]
            store.recordStatementTx(cad_tx, contra_account="Expenses:Telecom")
            store.recordStatementTx(usd_tx, contra_account="Expenses:Software")

            tb = store.trialBalance()
            self.assertTrue(tb["balanced"])
            self.assertEqual(tb["currencies"]["CAD"]["total_debit_cents"], 9000)
            self.assertEqual(tb["currencies"]["CAD"]["imbalance_cents"], 0)
            self.assertEqual(tb["currencies"]["USD"]["total_debit_cents"], 2000)
            self.assertEqual(tb["currencies"]["USD"]["imbalance_cents"], 0)

    def test_loadEntries(self) -> None:
        """Year, entity, and currency filters isolate matching entries."""
        with tempfile.TemporaryDirectory() as tmp:
            store = self._makeStore(pathlib.Path(tmp).resolve())
            txs = finance.StatementParser().parseCsv(
                "Date,Description,Amount\n"
                "2025-12-30,Old Utility,-110.00\n"
                "2026-01-15,New Utility,-125.00\n",
                currency="CAD",
            )["transactions"]
            store.recordStatementTx(txs[0], entity="personal")
            store.recordStatementTx(txs[1], entity="smb")
            self.assertEqual(len(store.loadEntries(year=2026)), 1)
            self.assertEqual(len(store.loadEntries(entity="smb")), 1)
            self.assertEqual(len(store.loadEntries(currency="USD")), 0)

    def test_verifyIntegrity(self) -> None:
        """Integrity audit passes clean double-entry journals."""
        with tempfile.TemporaryDirectory() as tmp:
            store = self._makeStore(pathlib.Path(tmp).resolve())
            tx = finance.StatementParser().parseCsv(
                "Date,Description,Amount\n2026-07-01,Rent,-1800.00\n",
                currency="CAD",
            )["transactions"][0]
            store.recordStatementTx(tx, contra_account="Expenses:Rent")
            clean = store.verifyIntegrity()
            self.assertTrue(clean["ok"])
            self.assertEqual(clean["entry_count"], 1)

    def test_verifyIntegrity_tamper(self) -> None:
        """Integrity audit flags imbalanced or corrupted JSONL lines."""
        with tempfile.TemporaryDirectory() as tmp:
            store = self._makeStore(pathlib.Path(tmp).resolve())
            bad_line = json.dumps(
                {
                    "entry_id": "bad1",
                    "tx_id": "bad_tx",
                    "date": "2026-07-02",
                    "currency": "CAD",
                    "postings": [
                        {"account": "Expenses:Rent", "side": "debit", "cents": 500},
                        {"account": "Assets:Bank", "side": "credit", "cents": 400},
                    ],
                }
            )
            store.journal_path.parent.mkdir(parents=True, exist_ok=True)
            with store.journal_path.open("a", encoding="utf-8") as fh:
                fh.write(bad_line + "\n")
            tampered = store.verifyIntegrity()
            self.assertFalse(tampered["ok"])
            self.assertEqual(len(tampered["errors"]), 1)

    def test_reconcileTransfers(self) -> None:
        """reconcileTransfers pairs bank-to-card legs with zero imbalance."""
        with tempfile.TemporaryDirectory() as tmp:
            store = self._makeStore(pathlib.Path(tmp).resolve())
            parser = finance.StatementParser()
            chk_tx = parser.parseCsv(
                "Date,Description,Amount\n2026-09-01,Bill Pay MasterCard,-450.00\n",
                account_id="chk",
                currency="CAD",
            )["transactions"][0]
            mc_tx = parser.parseCsv(
                "Date,Description,Amount\n2026-09-03,Payment Received,450.00\n",
                account_id="mc",
                currency="CAD",
            )["transactions"][0]
            store.recordStatementTx(chk_tx, asset_account="Assets:Bank:Checking")
            store.recordStatementTx(
                mc_tx, asset_account="Liabilities:Card:MasterCard"
            )

            dry = store.reconcileTransfers(window_days=5, dry_run=True)
            self.assertEqual(dry["matched_pairs"], 1)
            self.assertEqual(dry["reclassified_entries"], 2)

            live = store.reconcileTransfers(window_days=5, dry_run=False)
            self.assertEqual(live["reclassified_entries"], 2)
            self.assertTrue(live["zero_cent_cleared"])
            self.assertTrue(store.verifyIntegrity()["ok"])


if __name__ == "__main__":
    unittest.main()
