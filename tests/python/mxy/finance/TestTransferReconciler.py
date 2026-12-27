"""Unit tests for mxy.finance.TransferReconciler."""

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

from mxy import finance  # CategoryEngine, LedgerStore, Paths, StatementParser, TaxRollupCompiler, TransferReconciler


class TestTransferReconciler(unittest.TestCase):
    """Single-SUT tests for transfer matching, human locks, and P&L safety."""

    def _makeEnv(
        self, root: pathlib.Path
    ) -> tuple[
        finance.Paths,
        finance.LedgerStore,
        finance.CategoryEngine,
        finance.TransferReconciler,
    ]:
        """Construct Paths, LedgerStore, CategoryEngine, TransferReconciler."""
        paths = finance.Paths(projects_root=root)
        store = finance.LedgerStore(paths=paths, clock_fn=lambda: 1796515200.0)
        cat = finance.CategoryEngine(paths=paths)
        rec = finance.TransferReconciler(
            paths=paths, ledger=store, categorizer=cat, window_days=5
        )
        return paths, store, cat, rec

    def _seedCardCycle(
        self,
        store: finance.LedgerStore,
        cat: finance.CategoryEngine,
    ) -> None:
        """Ingest checking and card statements containing one card payment."""
        parser = finance.StatementParser()
        chk_txs = parser.parseCsv(
            "Date,Description,Amount\n"
            "2026-08-01,Client Advisory Retainer,5000.00\n"
            "2026-08-10,Web Banking Ref 9981,-1200.00\n",
            account_id="chk",
            currency="CAD",
        )["transactions"]
        card_txs = parser.parseCsv(
            "Date,Description,Amount\n"
            "2026-08-04,Starlink Dish Subscription,-150.00\n"
            "2026-08-12,Thank You Web Ref 9981,1200.00\n",
            account_id="card",
            currency="CAD",
        )["transactions"]
        store.ingestTransactions(
            chk_txs,
            classify_fn=cat.classifyTx,
            asset_account="Assets:Bank:Checking",
            entity="smb",
        )
        store.ingestTransactions(
            card_txs,
            classify_fn=cat.classifyTx,
            asset_account="Liabilities:Card:Visa",
            entity="smb",
        )

    def test_extractBankLeg(self) -> None:
        """Two-leg bank entries extract signed cents and account metadata."""
        with tempfile.TemporaryDirectory() as tmp:
            _, store, _, rec = self._makeEnv(pathlib.Path(tmp).resolve())
            tx = finance.StatementParser().parseCsv(
                "Date,Description,Amount\n2026-05-01,Online Banking Bill,-750.00\n",
                account_id="chk",
                currency="CAD",
            )["transactions"][0]
            entry, _ = store.recordStatementTx(
                tx, asset_account="Assets:Bank:Checking"
            )
            leg = rec.extractBankLeg(entry)
            self.assertIsNotNone(leg)
            assert leg is not None
            self.assertEqual(leg["signed_cents"], -75000)
            self.assertEqual(leg["account"], "Assets:Bank:Checking")

    def test_extractBankLeg_itc(self) -> None:
        """Three-leg entries with recoverable ITC tax splits return None."""
        with tempfile.TemporaryDirectory() as tmp:
            _, store, _, rec = self._makeEnv(pathlib.Path(tmp).resolve())
            itc_tx = finance.StatementParser().parseCsv(
                "Date,Description,Amount\n2026-05-02,Legal Invoice,-1050.00\n",
                account_id="chk",
                currency="CAD",
            )["transactions"][0]
            e_itc, _ = store.recordStatementTx(
                itc_tx,
                asset_account="Assets:Bank:Checking",
                contra_account="Expenses:Business:ProfessionalFees",
                tax_cents=5000,
            )
            self.assertIsNone(rec.extractBankLeg(e_itc))

    def test_matchTransfers(self) -> None:
        """Matcher pairs distinct-account legs within window and skips others."""
        with tempfile.TemporaryDirectory() as tmp:
            _, store, cat, rec = self._makeEnv(pathlib.Path(tmp).resolve())
            parser = finance.StatementParser()
            chk_txs = parser.parseCsv(
                "Date,Description,Amount\n"
                "2026-06-10,Online Payment 4412,-845.25\n"
                "2026-06-01,Stale Outflow,-300.00\n"
                "2026-06-12,Same Account Reversal,-120.00\n"
                "2026-06-12,Same Account Refund,120.00\n",
                account_id="atb_chk",
                currency="CAD",
            )["transactions"]
            store.ingestTransactions(
                chk_txs,
                classify_fn=cat.classifyTx,
                asset_account="Assets:Bank:ATB_Checking",
            )
            visa_txs = parser.parseCsv(
                "Date,Description,Amount\n"
                "2026-06-13,Payment Thank You,845.25\n"
                "2026-06-12,Late Settlement,300.00\n",
                account_id="visa_cad",
                currency="CAD",
            )["transactions"]
            store.ingestTransactions(
                visa_txs,
                classify_fn=cat.classifyTx,
                asset_account="Liabilities:Card:Visa",
            )
            usd_txs = parser.parseCsv(
                "Date,Description,Amount\n2026-06-02,USD Deposit,300.00\n",
                account_id="usd_chk",
                currency="USD",
            )["transactions"]
            store.ingestTransactions(
                usd_txs,
                classify_fn=cat.classifyTx,
                asset_account="Assets:Bank:USD_Checking",
            )
            pairs = rec.matchTransfers()
            self.assertEqual(len(pairs), 1)
            self.assertEqual(pairs[0]["cents"], 84525)
            self.assertEqual(pairs[0]["day_diff"], 3)
            self.assertEqual(
                pairs[0]["from_account"], "Assets:Bank:ATB_Checking"
            )
            self.assertEqual(pairs[0]["to_account"], "Liabilities:Card:Visa")

    def test_isHumanLocked_tx(self) -> None:
        """Transaction-level non-transfer locks block pairing; transfer allows."""
        with tempfile.TemporaryDirectory() as tmp:
            _, store, cat, rec = self._makeEnv(pathlib.Path(tmp).resolve())
            parser = finance.StatementParser()
            out_tx = parser.parseCsv(
                "Date,Description,Amount\n"
                "2026-07-05,Acme Retainer Refund,-1500.00\n",
                account_id="chk",
                currency="CAD",
            )["transactions"][0]
            in_tx = parser.parseCsv(
                "Date,Description,Amount\n"
                "2026-07-06,Client Deposit,1500.00\n",
                account_id="sav",
                currency="CAD",
            )["transactions"][0]
            store.ingestTransactions(
                [out_tx], classify_fn=cat.classifyTx, asset_account="Assets:Bank:A"
            )
            in_entry = store.ingestTransactions(
                [in_tx], classify_fn=cat.classifyTx, asset_account="Assets:Bank:B"
            )["entries"][0]

            cat.setTxOverride(in_tx["tx_id"], "business_revenue", entity="smb")
            self.assertTrue(rec.isHumanLocked(in_entry))
            self.assertEqual(rec.matchTransfers(), [])

            cat.setTxOverride(
                in_tx["tx_id"], "owner_transfer", entity="personal"
            )
            self.assertFalse(rec.isHumanLocked(in_entry))
            self.assertEqual(len(rec.matchTransfers()), 1)

    def test_isHumanLocked_merchant(self) -> None:
        """Merchant-level non-transfer locks block pairing until cleared."""
        with tempfile.TemporaryDirectory() as tmp:
            _, store, cat, rec = self._makeEnv(pathlib.Path(tmp).resolve())
            parser = finance.StatementParser()
            out_tx = parser.parseCsv(
                "Date,Description,Amount\n"
                "2026-07-05,Acme Retainer Refund,-1500.00\n",
                account_id="chk",
                currency="CAD",
            )["transactions"][0]
            in_tx = parser.parseCsv(
                "Date,Description,Amount\n"
                "2026-07-06,Client Deposit,1500.00\n",
                account_id="sav",
                currency="CAD",
            )["transactions"][0]
            out_entry = store.ingestTransactions(
                [out_tx], classify_fn=cat.classifyTx, asset_account="Assets:Bank:A"
            )["entries"][0]
            store.ingestTransactions(
                [in_tx], classify_fn=cat.classifyTx, asset_account="Assets:Bank:B"
            )

            cat.setMerchantOverride(
                "Acme Retainer Refund", "professional_fees", entity="smb"
            )
            self.assertTrue(rec.isHumanLocked(out_entry))
            self.assertEqual(rec.matchTransfers(), [])

            cat.clearOverride(merchant="Acme Retainer Refund")
            self.assertFalse(rec.isHumanLocked(out_entry))
            self.assertEqual(len(rec.matchTransfers()), 1)

    def test_reconcileLedger(self) -> None:
        """Reconciling card payments removes P&L double-counts cleanly."""
        with tempfile.TemporaryDirectory() as tmp:
            paths, store, cat, rec = self._makeEnv(pathlib.Path(tmp).resolve())
            self._seedCardCycle(store, cat)
            compiler = finance.TaxRollupCompiler(paths=paths, ledger=store)
            before_pnl = compiler.compilePnl(currency="CAD", year=2026)
            self.assertEqual(before_pnl["gross_income_cents"], 500000 + 120000)
            self.assertEqual(
                before_pnl["business_expense_cents"], 15000 + 120000
            )

            res = rec.reconcileLedger()
            self.assertEqual(res["matched_pairs"], 1)
            self.assertEqual(res["reclassified_entries"], 2)
            self.assertTrue(res["zero_cent_cleared"])
            self.assertEqual(res["clearing_net_cents"], 0)

            after_pnl = compiler.compilePnl(currency="CAD", year=2026)
            self.assertEqual(after_pnl["gross_income_cents"], 500000)
            self.assertEqual(after_pnl["business_expense_cents"], 15000)
            self.assertEqual(
                after_pnl["non_operating_transfer_cents"], 240000
            )
            self.assertTrue(store.verifyIntegrity()["ok"])
            tb = store.trialBalance(currency="CAD")
            clearing_acct = tb["currencies"]["CAD"]["accounts"][
                "Transfers:InterAccount"
            ]
            self.assertEqual(clearing_acct["net_cents"], 0)

    def test_reconcileLedger_repeat(self) -> None:
        """Running reconcileLedger a second time reclassifies zero entries."""
        with tempfile.TemporaryDirectory() as tmp:
            _, store, cat, rec = self._makeEnv(pathlib.Path(tmp).resolve())
            self._seedCardCycle(store, cat)
            first = rec.reconcileLedger()
            self.assertEqual(first["reclassified_entries"], 2)
            second = rec.reconcileLedger()
            self.assertEqual(second["matched_pairs"], 1)
            self.assertEqual(second["reclassified_entries"], 0)


if __name__ == "__main__":
    unittest.main()
