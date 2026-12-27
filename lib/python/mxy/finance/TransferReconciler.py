"""Cross-account internal transfer matcher and P&L double-count guard."""

import datetime
import pathlib
import sys
import typing

_COMMON_LIB = (
    pathlib.Path(__file__).resolve().parents[5] / "core" / "lib" / "python"
)
if str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from .CategoryEngine import CategoryEngine
from .LedgerStore import LedgerStore
from .Paths import Paths

_CLEARING_ACCOUNT = "Transfers:InterAccount"
_TRANSFER_CATEGORY = "owner_transfer"


class TransferReconciler:
    """Pairs cross-account bank and credit-card legs into neutral transfers."""

    def __init__(
        self,
        paths: typing.Optional[Paths] = None,
        ledger: typing.Optional[LedgerStore] = None,
        categorizer: typing.Optional[CategoryEngine] = None,
        window_days: int = 5,
    ) -> None:
        """Bind Paths, LedgerStore, CategoryEngine, and settlement window days."""
        if isinstance(window_days, bool) or not isinstance(window_days, int) or window_days < 0:
            raise ValueError(f"window_days must be a non-negative integer, got {window_days!r}")
        self.paths: Paths = paths or (ledger.paths if ledger is not None else Paths())
        self.ledger: LedgerStore = ledger or LedgerStore(paths=self.paths)
        self.categorizer: CategoryEngine = categorizer or CategoryEngine(paths=self.paths)
        self.window_days: int = window_days

    @staticmethod
    def _isAccountLeg(account: str) -> bool:
        """Return True for bank, cash, or card asset/liability accounts."""
        return account.startswith(("Assets:", "Liabilities:")) and not account.startswith(
            "Assets:Tax:"
        )

    @staticmethod
    def _isContraLeg(account: str) -> bool:
        """Return True for P&L, equity, or inter-account clearing contra legs."""
        return account.startswith(("Income:", "Expenses:", "Transfers:", "Equity:"))

    @classmethod
    def extractBankLeg(
        cls,
        entry: typing.Mapping[str, typing.Any],
    ) -> typing.Optional[typing.Dict[str, typing.Any]]:
        """Extract signed bank or card leg from a non-adjustment 2-leg entry."""
        if entry.get("is_adjustment", False):
            return None
        postings = entry.get("postings") or ()
        if len(postings) != 2:
            return None
        acct_legs = [p for p in postings if cls._isAccountLeg(str(p.get("account") or ""))]
        contra_legs = [p for p in postings if cls._isContraLeg(str(p.get("account") or ""))]
        if len(acct_legs) != 1 or len(contra_legs) != 1:
            return None
        acct_leg = acct_legs[0]
        contra_leg = contra_legs[0]
        cents = int(acct_leg["cents"])
        signed = cents if acct_leg["side"] == "debit" else -cents
        date_iso = str(entry["date"])
        return {
            "tx_id": str(entry["tx_id"]),
            "date": date_iso,
            "date_obj": datetime.date.fromisoformat(date_iso),
            "currency": str(entry["currency"]).upper(),
            "account": str(acct_leg["account"]),
            "contra_account": str(contra_leg["account"]),
            "cents": cents,
            "signed_cents": signed,
            "category": str(entry.get("category") or "uncategorized"),
            "description": str(entry.get("description") or ""),
        }

    def isHumanLocked(
        self,
        entry: typing.Mapping[str, typing.Any],
        overrides: typing.Optional[typing.Mapping[str, typing.Any]] = None,
    ) -> bool:
        """Return True when a human override locks entry to a non-transfer category."""
        ov = overrides if overrides is not None else self.categorizer.loadOverrides()
        tx_map = ov.get("tx") if "tx" in ov else (ov.get("tx_overrides") or {})
        merch_map = (
            ov.get("merchant") if "merchant" in ov else (ov.get("merchant_overrides") or {})
        )
        tx_id = str(entry.get("tx_id") or "").strip()
        if tx_id and tx_map and tx_id in tx_map:
            return str(tx_map[tx_id].get("category") or "").strip().lower() != _TRANSFER_CATEGORY

        for raw_field in (entry.get("merchant"), entry.get("description")):
            merch_key = CategoryEngine.normalizeMerchant(str(raw_field or ""))
            if merch_key and merch_map and merch_key in merch_map:
                locked_cat = str(merch_map[merch_key].get("category") or "").strip().lower()
                return locked_cat != _TRANSFER_CATEGORY

        cat = str(entry.get("category") or "").strip().lower()
        meta = entry.get("tax_meta") or {}
        if str(meta.get("source") or "") == "human" and cat != _TRANSFER_CATEGORY:
            return True
        return False

    def _resolveWindow(self, window_days: typing.Optional[int]) -> int:
        """Validate optional window_days override or return bound default."""
        win = self.window_days if window_days is None else window_days
        if isinstance(win, bool) or not isinstance(win, int) or win < 0:
            raise ValueError(f"window_days must be a non-negative integer, got {win!r}")
        return win

    def matchTransfers(
        self,
        entries: typing.Optional[typing.Sequence[typing.Mapping[str, typing.Any]]] = None,
        window_days: typing.Optional[int] = None,
        overrides: typing.Optional[typing.Mapping[str, typing.Any]] = None,
    ) -> typing.List[typing.Dict[str, typing.Any]]:
        """Match opposite-sign, same-currency, equal-cent legs across accounts."""
        win = self._resolveWindow(window_days)
        rows = list(entries) if entries is not None else self.ledger.loadEntries()
        ov = overrides if overrides is not None else self.categorizer.loadOverrides()

        outflows: typing.List[typing.Dict[str, typing.Any]] = []
        inflows_by_key: typing.Dict[
            typing.Tuple[str, int], typing.List[typing.Dict[str, typing.Any]]
        ] = {}
        for entry in rows:
            if self.isHumanLocked(entry, overrides=ov):
                continue
            leg = self.extractBankLeg(entry)
            if leg is None:
                continue
            if leg["signed_cents"] < 0:
                outflows.append(leg)
            else:
                inflows_by_key.setdefault((leg["currency"], leg["cents"]), []).append(leg)

        candidates: typing.List[
            typing.Tuple[
                int,
                str,
                str,
                str,
                str,
                typing.Dict[str, typing.Any],
                typing.Dict[str, typing.Any],
            ]
        ] = []
        for out_leg in outflows:
            pool = inflows_by_key.get((out_leg["currency"], out_leg["cents"])) or ()
            for in_leg in pool:
                if out_leg["account"] == in_leg["account"]:
                    continue
                if out_leg["tx_id"] == in_leg["tx_id"]:
                    continue
                day_diff = abs((in_leg["date_obj"] - out_leg["date_obj"]).days)
                if day_diff <= win:
                    candidates.append(
                        (
                            day_diff,
                            out_leg["date"],
                            in_leg["date"],
                            out_leg["tx_id"],
                            in_leg["tx_id"],
                            out_leg,
                            in_leg,
                        )
                    )
        candidates.sort(key=lambda item: item[:5])
        used_tx_ids: typing.Set[str] = set()
        matched: typing.List[typing.Dict[str, typing.Any]] = []
        for day_diff, _, _, out_id, in_id, out_leg, in_leg in candidates:
            if out_id in used_tx_ids or in_id in used_tx_ids:
                continue
            used_tx_ids.add(out_id)
            used_tx_ids.add(in_id)
            matched.append(
                {
                    "currency": out_leg["currency"],
                    "cents": out_leg["cents"],
                    "day_diff": day_diff,
                    "outflow_tx_id": out_id,
                    "outflow_date": out_leg["date"],
                    "from_account": out_leg["account"],
                    "inflow_tx_id": in_id,
                    "inflow_date": in_leg["date"],
                    "to_account": in_leg["account"],
                }
            )
        return matched

    @classmethod
    def _reclassifyEntry(
        cls,
        entry: typing.Mapping[str, typing.Any],
        partner_tx_id: str,
        partner_account: str,
        day_diff: int,
    ) -> typing.Tuple[typing.Dict[str, typing.Any], bool]:
        """Rewrite contra leg to Transfers:InterAccount with partner linkage."""
        old_meta = dict(entry.get("tax_meta") or {})
        already_linked = (
            entry.get("category") == _TRANSFER_CATEGORY
            and old_meta.get("transfer_pair_tx_id") == partner_tx_id
            and any(p.get("account") == _CLEARING_ACCOUNT for p in (entry.get("postings") or ()))
        )
        if already_linked:
            return dict(entry), False
        new_postings = []
        for leg in entry["postings"]:
            acct = str(leg["account"])
            if cls._isContraLeg(acct):
                new_postings.append(dict(leg, account=_CLEARING_ACCOUNT))
            else:
                new_postings.append(dict(leg))
        new_meta = {
            "cra_line": "",
            "gifi_code": "",
            "irs_line": "",
            "deductible_bps": 0,
            "source": "transfer_reconciler",
            "transfer_pair_tx_id": partner_tx_id,
            "transfer_partner_account": partner_account,
            "transfer_day_diff": day_diff,
        }
        updated = LedgerStore.validateEntry(
            dict(entry, category=_TRANSFER_CATEGORY, postings=new_postings, tax_meta=new_meta)
        )
        return updated, True

    def reconcileLedger(
        self,
        window_days: typing.Optional[int] = None,
        dry_run: bool = False,
    ) -> typing.Dict[str, typing.Any]:
        """Match cross-account transfers and reclassify paired contra legs atomically."""
        win = self._resolveWindow(window_days)
        entries = self.ledger.loadEntries()
        pairs = self.matchTransfers(entries=entries, window_days=win)
        pair_lookup: typing.Dict[str, typing.Tuple[str, str, int]] = {}
        for pair in pairs:
            pair_lookup[pair["outflow_tx_id"]] = (
                pair["inflow_tx_id"],
                pair["to_account"],
                pair["day_diff"],
            )
            pair_lookup[pair["inflow_tx_id"]] = (
                pair["outflow_tx_id"],
                pair["from_account"],
                pair["day_diff"],
            )

        reclassified = 0
        updated_entries: typing.List[typing.Dict[str, typing.Any]] = []
        for entry in entries:
            tx_id = str(entry["tx_id"])
            if tx_id in pair_lookup and not entry.get("is_adjustment", False):
                partner_id, partner_acct, day_diff = pair_lookup[tx_id]
                new_entry, changed = self._reclassifyEntry(
                    entry, partner_id, partner_acct, day_diff
                )
                if changed:
                    reclassified += 1
                updated_entries.append(new_entry)
            else:
                updated_entries.append(dict(entry))

        if reclassified > 0 and not dry_run:
            self.ledger._writeEntries(updated_entries)

        clearing_net = 0
        for entry in updated_entries:
            if str(entry["tx_id"]) not in pair_lookup:
                continue
            for leg in entry["postings"]:
                if leg["account"] == _CLEARING_ACCOUNT:
                    clearing_net += (
                        int(leg["cents"]) if leg["side"] == "debit" else -int(leg["cents"])
                    )
        return {
            "window_days": win,
            "dry_run": bool(dry_run),
            "matched_pairs": len(pairs),
            "reclassified_entries": reclassified,
            "clearing_net_cents": clearing_net,
            "zero_cent_cleared": clearing_net == 0,
            "pairs": pairs,
        }
