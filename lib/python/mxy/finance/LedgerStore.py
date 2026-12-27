"""Integer-cent balanced double-entry JSONL ledger store for mxy.finance."""

import datetime
import hashlib
import json
import pathlib
import sys
import time
import typing

_COMMON_LIB = (
    pathlib.Path(__file__).resolve().parents[5] / "core" / "lib" / "python"
)
if str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.core import workspace  # AtomicFileWriter
from .Paths import Paths

_VALID_CURRENCIES = ("CAD", "USD")
_VALID_SIDES = ("debit", "credit")


class LedgerStore:
    """Manages append-only integer-cent double-entry JSONL journals with provenance."""

    def __init__(
        self,
        paths: typing.Optional[Paths] = None,
        journal_path: typing.Optional[str | pathlib.Path] = None,
        clock_fn: typing.Callable[[], float] = time.time,
    ) -> None:
        """Bind Paths, target JSONL journal file, and deterministic clock seam."""
        self.paths: Paths = paths or Paths()
        self.journal_path: pathlib.Path = (
            pathlib.Path(journal_path).expanduser().resolve()
            if journal_path is not None
            else self.paths.journalPath()
        )
        self._clock_fn = clock_fn

    def _nowIso(self) -> str:
        """Format current clock_fn epoch timestamp as UTC ISO-8601 string."""
        dt = datetime.datetime.fromtimestamp(self._clock_fn(), tz=datetime.timezone.utc)
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    @staticmethod
    def _requirePositiveCents(val: typing.Any, label: str = "cents") -> int:
        """Validate strictly positive integer minor units, rejecting bool and float."""
        if isinstance(val, (bool, float)) or not isinstance(val, int):
            raise ValueError(f"{label} must be an integer cent value, got {val!r}")
        if val <= 0:
            raise ValueError(f"{label} must be > 0 integer cents, got {val}")
        return val

    @classmethod
    def _normalizePostings(
        cls,
        raw_postings: typing.Sequence[typing.Mapping[str, typing.Any]],
    ) -> typing.Tuple[typing.List[typing.Dict[str, typing.Any]], int, int]:
        """Validate postings list and return (normalized_postings, debits, credits)."""
        if not isinstance(raw_postings, typing.Sequence) or len(raw_postings) < 2:
            raise ValueError("Double-entry journal entry requires at least 2 postings.")
        norm: typing.List[typing.Dict[str, typing.Any]] = []
        debit_sum = 0
        credit_sum = 0
        for idx, leg in enumerate(raw_postings):
            acct = str(leg.get("account") or "").strip()
            side = str(leg.get("side") or "").strip().lower()
            if not acct:
                raise ValueError(f"Posting #{idx} has an empty account name.")
            if side not in _VALID_SIDES:
                raise ValueError(f"Posting #{idx} side must be debit or credit, got {side!r}")
            cents = cls._requirePositiveCents(leg.get("cents"), f"posting[{idx}].cents")
            if side == "debit":
                debit_sum += cents
            else:
                credit_sum += cents
            norm.append(
                {
                    "account": acct,
                    "side": side,
                    "cents": cents,
                    "memo": str(leg.get("memo") or "").strip(),
                }
            )
        if debit_sum != credit_sum:
            raise ValueError(
                f"Unbalanced journal entry: debit_cents={debit_sum} != credit_cents={credit_sum}"
            )
        return norm, debit_sum, credit_sum

    @classmethod
    def validateEntry(
        cls,
        raw: typing.Mapping[str, typing.Any],
        default_recorded_at: str = "2026-01-01T00:00:00Z",
    ) -> typing.Dict[str, typing.Any]:
        """Validate and canonicalize a balanced double-entry journal record."""
        tx_id = str(raw.get("tx_id") or "").strip()
        if not tx_id:
            raise ValueError("Journal entry requires non-empty tx_id.")
        date_iso = str(raw.get("date") or "").strip()
        try:
            datetime.date.fromisoformat(date_iso)
        except ValueError as exc:
            raise ValueError(f"Journal entry requires YYYY-MM-DD date, got {date_iso!r}") from exc
        curr = str(raw.get("currency") or "").strip().upper()
        if curr not in _VALID_CURRENCIES:
            raise ValueError(f"Unsupported ledger currency {curr!r}; expected CAD or USD.")
        postings, debit_sum, _ = cls._normalizePostings(raw.get("postings") or ())
        prov_in = raw.get("provenance") or {}
        prov = {
            "source_name": str(prov_in.get("source_name") or "manual").strip(),
            "source_sha256": str(prov_in.get("source_sha256") or "").strip(),
            "parser_kind": str(prov_in.get("parser_kind") or "manual").strip(),
            "receipt_sha256": str(prov_in.get("receipt_sha256") or "").strip(),
            "recorded_at": str(prov_in.get("recorded_at") or default_recorded_at).strip(),
        }
        is_adj = bool(raw.get("is_adjustment", False))
        entry_id = str(raw.get("entry_id") or "").strip()
        if not entry_id:
            seed = f"{tx_id}|{date_iso}|{curr}|{debit_sum}|{len(postings)}|{is_adj}|{prov['recorded_at']}"
            entry_id = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:24]
        return {
            "entry_id": entry_id,
            "tx_id": tx_id,
            "date": date_iso,
            "currency": curr,
            "entity": str(raw.get("entity") or "personal").strip(),
            "description": str(raw.get("description") or "").strip(),
            "merchant": str(raw.get("merchant") or raw.get("description") or "").strip(),
            "category": str(raw.get("category") or "uncategorized").strip(),
            "is_adjustment": is_adj,
            "tax_meta": dict(raw.get("tax_meta") or {}),
            "postings": postings,
            "provenance": prov,
        }

    def loadEntries(
        self,
        currency: str = "",
        entity: str = "",
        year: typing.Optional[int] = None,
    ) -> typing.List[typing.Dict[str, typing.Any]]:
        """Load validated journal entries with optional currency, entity, and year filters."""
        if not self.journal_path.is_file():
            return []
        curr_filter = currency.strip().upper()
        ent_filter = entity.strip()
        year_prefix = f"{int(year):04d}-" if year is not None else ""
        out: typing.List[typing.Dict[str, typing.Any]] = []
        raw_text = self.journal_path.read_text(encoding="utf-8")
        for line_no, raw_line in enumerate(raw_text.splitlines(), start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue
            try:
                parsed = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Corrupt JSONL at line {line_no} in {self.journal_path}") from exc
            entry = self.validateEntry(parsed)
            if curr_filter and entry["currency"] != curr_filter:
                continue
            if ent_filter and entry["entity"] != ent_filter:
                continue
            if year_prefix and not entry["date"].startswith(year_prefix):
                continue
            out.append(entry)
        return out

    def _writeEntries(
        self, entries: typing.Sequence[typing.Mapping[str, typing.Any]]
    ) -> None:
        """Persist full sequence of validated entries atomically as JSONL."""
        lines = [
            json.dumps(item, separators=(",", ":"), ensure_ascii=True)
            for item in entries
        ]
        body = ("\n".join(lines) + "\n") if lines else ""
        workspace.AtomicFileWriter.write_text_atomic(self.journal_path, body)

    def knownTxIds(self) -> typing.Set[str]:
        """Return set of non-adjustment transaction SHA-256 identifiers in the ledger."""
        return {
            entry["tx_id"]
            for entry in self.loadEntries()
            if not entry.get("is_adjustment", False)
        }

    def appendEntry(
        self,
        raw_entry: typing.Mapping[str, typing.Any],
        allow_adjustment: bool = False,
    ) -> typing.Tuple[typing.Dict[str, typing.Any], bool]:
        """Validate and append one balanced entry, skipping duplicate tx_id when not adjusting."""
        payload = dict(raw_entry)
        if allow_adjustment:
            payload["is_adjustment"] = True
        entry = self.validateEntry(payload, default_recorded_at=self._nowIso())
        existing = self.loadEntries()
        if not entry["is_adjustment"]:
            for prior in existing:
                if not prior.get("is_adjustment", False) and prior["tx_id"] == entry["tx_id"]:
                    return prior, False
        existing.append(entry)
        self._writeEntries(existing)
        return entry, True

    def recordStatementTx(
        self,
        tx: typing.Mapping[str, typing.Any],
        asset_account: str = "Assets:Bank:Checking",
        contra_account: str = "",
        category: str = "uncategorized",
        entity: str = "personal",
        tax_cents: int = 0,
        tax_account: str = "Assets:Tax:InputTaxCredit",
        receipt_sha256: str = "",
        tax_meta: typing.Optional[typing.Mapping[str, typing.Any]] = None,
    ) -> typing.Tuple[typing.Dict[str, typing.Any], bool]:
        """Convert a signed-cent StatementParser record into a balanced journal entry."""
        signed_cents = tx.get("amount_cents")
        if isinstance(signed_cents, (bool, float)) or not isinstance(signed_cents, int) or signed_cents == 0:
            raise ValueError(f"Statement transaction requires non-zero integer amount_cents, got {signed_cents!r}")
        gross_cents = abs(signed_cents)
        if isinstance(tax_cents, (bool, float)) or not isinstance(tax_cents, int) or tax_cents < 0:
            raise ValueError(f"Invalid tax_cents: {tax_cents!r}")
        if tax_cents >= gross_cents and gross_cents > 0 and tax_cents != 0:
            raise ValueError(f"tax_cents ({tax_cents}) must be smaller than gross_cents ({gross_cents})")
        desc = str(tx.get("description") or "").strip()
        if signed_cents > 0:
            target_contra = contra_account or "Income:Uncategorized"
            postings = [
                {"account": asset_account, "side": "debit", "cents": gross_cents, "memo": desc},
                {"account": target_contra, "side": "credit", "cents": gross_cents, "memo": desc},
            ]
        else:
            target_contra = contra_account or "Expenses:Uncategorized"
            net_expense = gross_cents - tax_cents
            postings = [
                {"account": target_contra, "side": "debit", "cents": net_expense, "memo": desc},
            ]
            if tax_cents > 0:
                postings.append(
                    {"account": tax_account, "side": "debit", "cents": tax_cents, "memo": "Recoverable tax"}
                )
            postings.append(
                {"account": asset_account, "side": "credit", "cents": gross_cents, "memo": desc}
            )
        raw_entry = {
            "tx_id": str(tx["tx_id"]),
            "date": str(tx["date"]),
            "currency": str(tx.get("currency") or "CAD").upper(),
            "entity": entity,
            "description": desc,
            "merchant": str(tx.get("merchant") or desc),
            "category": category,
            "tax_meta": dict(tax_meta or {}),
            "postings": postings,
            "provenance": {
                "source_name": str(tx.get("source_name") or "statement"),
                "source_sha256": str(tx.get("source_sha256") or ""),
                "parser_kind": str(tx.get("parser_kind") or "csv"),
                "receipt_sha256": receipt_sha256 or str(tx.get("receipt_sha256") or ""),
                "recorded_at": self._nowIso(),
            },
        }
        return self.appendEntry(raw_entry)

    def ingestTransactions(
        self,
        txs: typing.Sequence[typing.Mapping[str, typing.Any]],
        classify_fn: typing.Optional[
            typing.Callable[[typing.Mapping[str, typing.Any]], typing.Mapping[str, typing.Any]]
        ] = None,
        asset_account: str = "Assets:Bank:Checking",
        entity: str = "personal",
    ) -> typing.Dict[str, typing.Any]:
        """Batch-ingest StatementParser records with optional classifier and single atomic write."""
        existing = self.loadEntries()
        seen = {e["tx_id"] for e in existing if not e.get("is_adjustment", False)}
        added: typing.List[typing.Dict[str, typing.Any]] = []
        dups = 0
        for tx in txs:
            tx_id = str(tx.get("tx_id") or "").strip()
            if tx_id in seen:
                dups += 1
                continue
            signed = int(tx["amount_cents"])
            cls_info = dict(classify_fn(tx)) if classify_fn is not None else {}
            cat = str(cls_info.get("category") or "uncategorized")
            default_contra = "Income:Uncategorized" if signed > 0 else "Expenses:Uncategorized"
            contra = str(cls_info.get("account") or default_contra)
            entry = self._buildBatchTxEntry(tx, asset_account, contra, cat, entity, cls_info)
            existing.append(entry)
            added.append(entry)
            seen.add(entry["tx_id"])
        if added:
            self._writeEntries(existing)
        return {"recorded": len(added), "duplicates": dups, "entries": added}

    def _buildBatchTxEntry(
        self,
        tx: typing.Mapping[str, typing.Any],
        asset_account: str,
        contra_account: str,
        category: str,
        entity: str,
        cls_info: typing.Mapping[str, typing.Any],
    ) -> typing.Dict[str, typing.Any]:
        """Construct one validated double-entry dict for ingestTransactions."""
        signed = tx.get("amount_cents")
        if isinstance(signed, (bool, float)) or not isinstance(signed, int) or signed == 0:
            raise ValueError(f"Invalid transaction amount_cents: {signed!r}")
        gross = abs(signed)
        desc = str(tx.get("description") or "").strip()
        if signed > 0:
            postings = [
                {"account": asset_account, "side": "debit", "cents": gross, "memo": desc},
                {"account": contra_account, "side": "credit", "cents": gross, "memo": desc},
            ]
        else:
            postings = [
                {"account": contra_account, "side": "debit", "cents": gross, "memo": desc},
                {"account": asset_account, "side": "credit", "cents": gross, "memo": desc},
            ]
        eff_entity = str(cls_info.get("entity") or entity)
        tax_meta = {
            k: v
            for k, v in cls_info.items()
            if k not in ("category", "account", "entity")
        }
        return self.validateEntry(
            {
                "tx_id": str(tx["tx_id"]),
                "date": str(tx["date"]),
                "currency": str(tx.get("currency") or "CAD").upper(),
                "entity": eff_entity,
                "description": desc,
                "merchant": str(tx.get("merchant") or desc),
                "category": category,
                "tax_meta": tax_meta,
                "postings": postings,
                "provenance": {
                    "source_name": str(tx.get("source_name") or "statement"),
                    "source_sha256": str(tx.get("source_sha256") or ""),
                    "parser_kind": str(tx.get("parser_kind") or "csv"),
                    "receipt_sha256": str(tx.get("receipt_sha256") or ""),
                    "recorded_at": self._nowIso(),
                },
            }
        )

    def updateCategory(
        self,
        tx_id: str,
        category: str,
        contra_account: str,
        tax_meta: typing.Optional[typing.Mapping[str, typing.Any]] = None,
        entity: str = "",
    ) -> typing.Optional[typing.Dict[str, typing.Any]]:
        """Update category, contra account leg, and tax_meta for a recorded tx_id."""
        entries = self.loadEntries()
        updated: typing.Optional[typing.Dict[str, typing.Any]] = None
        for idx, entry in enumerate(entries):
            if entry["tx_id"] != tx_id or entry.get("is_adjustment", False):
                continue
            new_postings = []
            replaced = False
            for leg in entry["postings"]:
                acct = leg["account"]
                is_contra = acct.startswith(("Expenses:", "Income:", "Equity:", "Transfers:"))
                if not replaced and is_contra:
                    new_leg = dict(leg, account=contra_account)
                    replaced = True
                else:
                    new_leg = dict(leg)
                new_postings.append(new_leg)
            mutated = dict(entry, category=category, postings=new_postings)
            if entity:
                mutated["entity"] = entity
            if tax_meta is not None:
                mutated["tax_meta"] = dict(tax_meta)
            validated = self.validateEntry(mutated)
            entries[idx] = validated
            updated = validated
            break
        if updated is not None:
            self._writeEntries(entries)
        return updated

    def reconcileTransfers(
        self,
        window_days: int = 5,
        dry_run: bool = False,
    ) -> typing.Dict[str, typing.Any]:
        """Match cross-account internal transfers and reclassify contra legs."""
        from .TransferReconciler import TransferReconciler

        reconciler = TransferReconciler(
            paths=self.paths,
            ledger=self,
            window_days=window_days,
        )
        return reconciler.reconcileLedger(
            window_days=window_days, dry_run=dry_run
        )

    def trialBalance(
        self,
        currency: str = "",
        entity: str = "",
        year: typing.Optional[int] = None,
    ) -> typing.Dict[str, typing.Any]:
        """Compute currency-isolated account debits, credits, and zero-cent balance proof."""
        entries = self.loadEntries(currency=currency, entity=entity, year=year)
        buckets: typing.Dict[str, typing.Dict[str, typing.Dict[str, int]]] = {}
        counts: typing.Dict[str, int] = {}
        for entry in entries:
            curr = entry["currency"]
            counts[curr] = counts.get(curr, 0) + 1
            acct_map = buckets.setdefault(curr, {})
            for leg in entry["postings"]:
                slot = acct_map.setdefault(leg["account"], {"debit_cents": 0, "credit_cents": 0})
                slot[f"{leg['side']}_cents"] += leg["cents"]
        currencies_out: typing.Dict[str, typing.Any] = {}
        all_balanced = True
        for curr in sorted(buckets.keys()):
            acct_out: typing.Dict[str, typing.Dict[str, int]] = {}
            tot_dr = 0
            tot_cr = 0
            for acct_name in sorted(buckets[curr].keys()):
                dr = buckets[curr][acct_name]["debit_cents"]
                cr = buckets[curr][acct_name]["credit_cents"]
                tot_dr += dr
                tot_cr += cr
                acct_out[acct_name] = {
                    "debit_cents": dr,
                    "credit_cents": cr,
                    "net_cents": dr - cr,
                }
            imbalance = tot_dr - tot_cr
            if imbalance != 0:
                all_balanced = False
            currencies_out[curr] = {
                "entry_count": counts[curr],
                "total_debit_cents": tot_dr,
                "total_credit_cents": tot_cr,
                "imbalance_cents": imbalance,
                "balanced": imbalance == 0,
                "accounts": acct_out,
            }
        return {
            "entry_count": len(entries),
            "balanced": all_balanced,
            "currencies": currencies_out,
        }

    def verifyIntegrity(self) -> typing.Dict[str, typing.Any]:
        """Audit every JSONL line, entry_id/tx_id uniqueness, and trial-balance parity."""
        errors: typing.List[str] = []
        if not self.journal_path.is_file():
            return {"ok": True, "entry_count": 0, "currencies": {}, "errors": []}
        seen_entry_ids: typing.Set[str] = set()
        seen_tx_ids: typing.Set[str] = set()
        valid_count = 0
        raw_lines = self.journal_path.read_text(encoding="utf-8").splitlines()
        for line_no, raw_line in enumerate(raw_lines, start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue
            try:
                parsed = json.loads(stripped)
                entry = self.validateEntry(parsed)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"Line {line_no}: {exc}")
                continue
            valid_count += 1
            if entry["entry_id"] in seen_entry_ids:
                errors.append(f"Line {line_no}: duplicate entry_id {entry['entry_id']}")
            seen_entry_ids.add(entry["entry_id"])
            if not entry.get("is_adjustment", False):
                if entry["tx_id"] in seen_tx_ids:
                    errors.append(f"Line {line_no}: duplicate non-adjustment tx_id {entry['tx_id']}")
                seen_tx_ids.add(entry["tx_id"])
        tb = self.trialBalance() if not errors else {"currencies": {}, "balanced": False}
        if not errors and not tb["balanced"]:
            errors.append("Trial balance imbalance detected across journal currencies.")
        return {
            "ok": len(errors) == 0,
            "entry_count": valid_count,
            "currencies": tb.get("currencies", {}),
            "errors": errors,
        }
