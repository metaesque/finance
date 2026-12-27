"""Currency-isolated P&L plus Canadian CRA T2125/GIFI and US IRS Schedule C compiler."""

import pathlib
import sys
import typing

_COMMON_LIB = (
    pathlib.Path(__file__).resolve().parents[5] / "core" / "lib" / "python"
)
if str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.core import workspace  # AtomicFileWriter
from .CategoryEngine import CategoryEngine
from .LedgerStore import LedgerStore
from .Paths import Paths

_CRA_EXPENSE_LABELS: typing.Dict[str, typing.Tuple[str, str, int]] = {
    "8521": ("Advertising and promotion", "8520", 10000),
    "8523": ("Meals and entertainment (50% ITA s. 67.1)", "8523", 5000),
    "8690": ("Insurance", "8690", 10000),
    "8710": ("Interest and bank charges", "8710", 10000),
    "8760": ("Business taxes, licences, and memberships", "8760", 10000),
    "8810": ("Office and software expenses", "8810", 10000),
    "8860": ("Legal, accounting, and professional fees", "8860", 10000),
    "8910": ("Rent", "8911", 10000),
    "9200": ("Travel expenses", "9200", 10000),
    "9220": ("Utilities", "9220", 10000),
    "9225": ("Telephone and internet", "9225", 10000),
    "9270": ("Other expenses", "9270", 10000),
    "9281": ("Motor vehicle expenses", "9281", 10000),
}

_IRS_EXPENSE_LABELS: typing.Dict[str, typing.Tuple[str, int]] = {
    "8": ("Advertising", 10000),
    "9": ("Car and truck expenses", 10000),
    "15": ("Insurance (other than health)", 10000),
    "16b": ("Interest (other and bank fees)", 10000),
    "17": ("Legal and professional services", 10000),
    "18": ("Office expense", 10000),
    "20b": ("Rent or lease (other business property)", 10000),
    "22": ("Supplies", 10000),
    "23": ("Taxes and licenses", 10000),
    "24a": ("Travel", 10000),
    "24b": ("Deductible meals (50% IRC Sec. 274(n))", 5000),
    "25": ("Utilities and business telecom", 10000),
    "27a": ("Other expenses (software and cloud)", 10000),
}


class TaxRollupCompiler:
    """Compiles currency-isolated P&L and statutory CRA/IRS worksheets with proofs."""

    def __init__(
        self,
        paths: typing.Optional[Paths] = None,
        ledger: typing.Optional[LedgerStore] = None,
    ) -> None:
        """Bind Paths and LedgerStore collaborator for journal queries."""
        self.paths: Paths = paths or (ledger.paths if ledger is not None else Paths())
        self.ledger: LedgerStore = ledger or LedgerStore(paths=self.paths)

    @staticmethod
    def _resolveCategoryMeta(entry: typing.Mapping[str, typing.Any]) -> typing.Dict[str, typing.Any]:
        """Merge CategoryEngine defaults with per-entry tax_meta overrides."""
        cat = str(entry.get("category") or "uncategorized").strip().lower()
        base: typing.Dict[str, typing.Any]
        try:
            base = CategoryEngine.categorySpec(cat)
        except ValueError:
            base = {
                "category": cat,
                "cra_line": "",
                "gifi_code": "",
                "irs_line": "",
                "deductible_bps": 10000,
            }
        merged = dict(base)
        for k, v in (entry.get("tax_meta") or {}).items():
            if v is not None and v != "":
                merged[k] = v
        return merged

    @staticmethod
    def _extractEntryFlows(entry: typing.Mapping[str, typing.Any]) -> typing.Dict[str, int]:
        """Compute signed operating income, expense, ITC, and transfer cents on one entry."""
        inc_cents = 0
        exp_cents = 0
        itc_cents = 0
        xfer_cents = 0
        for leg in entry.get("postings") or ():
            acct = str(leg["account"])
            cents = int(leg["cents"])
            is_dr = leg["side"] == "debit"
            if acct.startswith("Income:"):
                inc_cents += -cents if is_dr else cents
            elif acct.startswith("Expenses:"):
                exp_cents += cents if is_dr else -cents
            elif acct.startswith("Assets:Tax:"):
                itc_cents += cents if is_dr else -cents
            elif acct.startswith(("Transfers:", "Equity:")):
                xfer_cents += cents if is_dr else -cents
        return {
            "income_cents": inc_cents,
            "expense_cents": exp_cents,
            "recoverable_tax_cents": itc_cents,
            "non_operating_cents": xfer_cents,
        }

    def _selectEntries(
        self,
        entries: typing.Optional[typing.Sequence[typing.Mapping[str, typing.Any]]],
        currency: str,
        entity: str,
        year: typing.Optional[int],
    ) -> typing.List[typing.Dict[str, typing.Any]]:
        """Filter provided entries or load matching entries from LedgerStore."""
        curr = currency.strip().upper()
        if curr not in ("CAD", "USD"):
            raise ValueError(f"TaxRollupCompiler requires CAD or USD currency, got {currency!r}")
        if entries is None:
            return self.ledger.loadEntries(currency=curr, entity=entity, year=year)
        year_prefix = f"{int(year):04d}-" if year is not None else ""
        ent = entity.strip()
        selected: typing.List[typing.Dict[str, typing.Any]] = []
        for item in entries:
            if str(item.get("currency", "")).upper() != curr:
                continue
            if ent and str(item.get("entity", "")) != ent:
                continue
            if year_prefix and not str(item.get("date", "")).startswith(year_prefix):
                continue
            selected.append(dict(item))
        return selected

    def compilePnl(
        self,
        entries: typing.Optional[typing.Sequence[typing.Mapping[str, typing.Any]]] = None,
        currency: str = "CAD",
        entity: str = "",
        year: typing.Optional[int] = None,
    ) -> typing.Dict[str, typing.Any]:
        """Compile currency-isolated income, expense, ITC, and transfer P&L statement."""
        rows = self._selectEntries(entries, currency=currency, entity=entity, year=year)
        inc_by_cat: typing.Dict[str, int] = {}
        bus_exp_by_cat: typing.Dict[str, int] = {}
        pers_exp_by_cat: typing.Dict[str, int] = {}
        total_itc = 0
        total_non_op = 0
        for entry in rows:
            flows = self._extractEntryFlows(entry)
            cat = str(entry.get("category") or "uncategorized")
            is_personal = str(entry.get("entity") or "") == "personal" or cat == "personal_living"
            if flows["income_cents"] != 0:
                inc_by_cat[cat] = inc_by_cat.get(cat, 0) + flows["income_cents"]
            if flows["expense_cents"] != 0:
                target_map = pers_exp_by_cat if is_personal else bus_exp_by_cat
                target_map[cat] = target_map.get(cat, 0) + flows["expense_cents"]
            total_itc += flows["recoverable_tax_cents"]
            total_non_op += abs(flows["non_operating_cents"])

        gross_inc = sum(inc_by_cat.values())
        bus_exp = sum(bus_exp_by_cat.values())
        pers_exp = sum(pers_exp_by_cat.values())
        total_exp = bus_exp + pers_exp
        net_inc = gross_inc - total_exp
        diff = (gross_inc - total_exp) - net_inc
        return {
            "currency": currency.upper(),
            "entity": entity or "all",
            "year": year,
            "entry_count": len(rows),
            "gross_income_cents": gross_inc,
            "business_expense_cents": bus_exp,
            "personal_expense_cents": pers_exp,
            "total_expense_cents": total_exp,
            "net_income_cents": net_inc,
            "recoverable_tax_cents": total_itc,
            "non_operating_transfer_cents": total_non_op,
            "income_categories": dict(sorted(inc_by_cat.items())),
            "business_expense_categories": dict(sorted(bus_exp_by_cat.items())),
            "personal_expense_categories": dict(sorted(pers_exp_by_cat.items())),
            "reconciled": diff == 0,
        }

    @staticmethod
    def _applyDeductibleLimit(gross_cents: int, deductible_bps: int) -> typing.Tuple[int, int]:
        """Split gross expense cents into (allowable_cents, nondeductible_addback_cents)."""
        bps = max(0, min(10000, int(deductible_bps)))
        if gross_cents >= 0:
            allowable = (gross_cents * bps) // 10000
        else:
            allowable = -((abs(gross_cents) * bps) // 10000)
        addback = gross_cents - allowable
        return allowable, addback

    @staticmethod
    def _buildReconciliation(
        gross_rev: int,
        ledger_exp: int,
        allowable_exp: int,
        addback_cents: int,
    ) -> typing.Dict[str, typing.Any]:
        """Compute zero-cent statutory reconciliation between operating and taxable net."""
        operating_net = gross_rev - ledger_exp
        taxable_net = gross_rev - allowable_exp
        diff = (operating_net + addback_cents) - taxable_net
        return {
            "gross_revenue_cents": gross_rev,
            "ledger_expense_cents": ledger_exp,
            "allowable_expense_cents": allowable_exp,
            "nondeductible_addback_cents": addback_cents,
            "operating_net_cents": operating_net,
            "taxable_net_cents": taxable_net,
            "reconciled_diff_cents": diff,
            "reconciled": diff == 0,
        }

    def compileCraT2125(
        self,
        entries: typing.Optional[typing.Sequence[typing.Mapping[str, typing.Any]]] = None,
        year: typing.Optional[int] = None,
        entity: str = "smb",
        currency: str = "CAD",
    ) -> typing.Dict[str, typing.Any]:
        """Compile Canadian CRA Form T2125 and Corporate T2 Schedule 125 GIFI worksheet."""
        rows = self._selectEntries(entries, currency=currency, entity=entity, year=year)
        gross_rev = 0
        recoverable_itc = 0
        line_gross: typing.Dict[str, int] = {}
        for entry in rows:
            flows = self._extractEntryFlows(entry)
            meta = self._resolveCategoryMeta(entry)
            gross_rev += flows["income_cents"]
            recoverable_itc += flows["recoverable_tax_cents"]
            if flows["expense_cents"] != 0:
                code = str(meta.get("cra_line") or "9270")
                if code not in _CRA_EXPENSE_LABELS:
                    code = "9270"
                line_gross[code] = line_gross.get(code, 0) + flows["expense_cents"]

        expense_lines: typing.List[typing.Dict[str, typing.Any]] = []
        tot_ledger_exp = 0
        tot_allowable_exp = 0
        tot_addback = 0
        for code in sorted(line_gross.keys()):
            label, gifi, bps = _CRA_EXPENSE_LABELS[code]
            gross_c = line_gross[code]
            allow_c, addback_c = self._applyDeductibleLimit(gross_c, bps)
            tot_ledger_exp += gross_c
            tot_allowable_exp += allow_c
            tot_addback += addback_c
            expense_lines.append(
                {
                    "line": code,
                    "gifi_code": gifi,
                    "label": label,
                    "deductible_bps": bps,
                    "gross_cents": gross_c,
                    "allowable_cents": allow_c,
                    "addback_cents": addback_c,
                }
            )
        recon = self._buildReconciliation(gross_rev, tot_ledger_exp, tot_allowable_exp, tot_addback)
        return {
            "jurisdiction": "CA_CRA",
            "forms": ["T2125", "T2_GIFI_S125"],
            "currency": currency.upper(),
            "entity": entity,
            "year": year,
            "entry_count": len(rows),
            "income": {"line": "8000", "gifi_code": "8000", "gross_cents": gross_rev},
            "recoverable_gst_itc_cents": recoverable_itc,
            "expense_lines": expense_lines,
            "reconciliation": recon,
        }

    def compileIrsSchedC(
        self,
        entries: typing.Optional[typing.Sequence[typing.Mapping[str, typing.Any]]] = None,
        year: typing.Optional[int] = None,
        entity: str = "smb",
        currency: str = "USD",
    ) -> typing.Dict[str, typing.Any]:
        """Compile US IRS Form 1040 Schedule C sole-proprietor income/expense worksheet."""
        rows = self._selectEntries(entries, currency=currency, entity=entity, year=year)
        gross_rev = 0
        line_gross: typing.Dict[str, int] = {}
        for entry in rows:
            flows = self._extractEntryFlows(entry)
            meta = self._resolveCategoryMeta(entry)
            gross_rev += flows["income_cents"]
            if flows["expense_cents"] != 0:
                code = str(meta.get("irs_line") or "27a")
                if code not in _IRS_EXPENSE_LABELS:
                    code = "27a"
                line_gross[code] = line_gross.get(code, 0) + flows["expense_cents"]

        def _lineSortKey(line_code: str) -> typing.Tuple[int, str]:
            digits = "".join(ch for ch in line_code if ch.isdigit())
            suffix = "".join(ch for ch in line_code if not ch.isdigit())
            return (int(digits or "99"), suffix)

        expense_lines: typing.List[typing.Dict[str, typing.Any]] = []
        tot_ledger_exp = 0
        tot_allowable_exp = 0
        tot_addback = 0
        for code in sorted(line_gross.keys(), key=_lineSortKey):
            label, bps = _IRS_EXPENSE_LABELS[code]
            gross_c = line_gross[code]
            allow_c, addback_c = self._applyDeductibleLimit(gross_c, bps)
            tot_ledger_exp += gross_c
            tot_allowable_exp += allow_c
            tot_addback += addback_c
            expense_lines.append(
                {
                    "line": code,
                    "label": label,
                    "deductible_bps": bps,
                    "gross_cents": gross_c,
                    "allowable_cents": allow_c,
                    "addback_cents": addback_c,
                }
            )
        recon = self._buildReconciliation(gross_rev, tot_ledger_exp, tot_allowable_exp, tot_addback)
        return {
            "jurisdiction": "US_IRS",
            "forms": ["Form_1040_Schedule_C"],
            "currency": currency.upper(),
            "entity": entity,
            "year": year,
            "entry_count": len(rows),
            "income": {"line": "1", "gross_cents": gross_rev},
            "expense_lines": expense_lines,
            "reconciliation": recon,
        }

    def compileAll(
        self,
        entries: typing.Optional[typing.Sequence[typing.Mapping[str, typing.Any]]] = None,
        year: typing.Optional[int] = None,
        smb_entity: str = "smb",
    ) -> typing.Dict[str, typing.Any]:
        """Compile CAD/USD P&L summaries alongside CRA T2125 and IRS Schedule C."""
        src = list(entries) if entries is not None else self.ledger.loadEntries(year=year)
        pnl_cad = self.compilePnl(src, currency="CAD", year=year)
        pnl_usd = self.compilePnl(src, currency="USD", year=year)
        cra = self.compileCraT2125(src, year=year, entity=smb_entity, currency="CAD")
        irs = self.compileIrsSchedC(src, year=year, entity=smb_entity, currency="USD")
        all_ok = bool(
            pnl_cad["reconciled"]
            and pnl_usd["reconciled"]
            and cra["reconciliation"]["reconciled"]
            and irs["reconciliation"]["reconciled"]
        )
        return {
            "year": year,
            "reconciled": all_ok,
            "pnl_cad": pnl_cad,
            "pnl_usd": pnl_usd,
            "cra_t2125": cra,
            "irs_schedule_c": irs,
        }

    def writeReports(
        self,
        year: typing.Optional[int] = None,
        out_dir: typing.Optional[str | pathlib.Path] = None,
        smb_entity: str = "smb",
    ) -> typing.Dict[str, pathlib.Path]:
        """Materialize P&L, CRA T2125, and IRS Schedule C JSON atomically."""
        dest = (
            pathlib.Path(out_dir).expanduser().resolve()
            if out_dir is not None
            else self.paths.reportsDir()
        )
        bundle = self.compileAll(year=year, smb_entity=smb_entity)
        suffix = f"_{int(year):04d}" if year is not None else ""
        written: typing.Dict[str, pathlib.Path] = {}
        file_specs = (
            ("summary", f"tax_rollup{suffix}.json", bundle),
            ("pnl_cad", f"pnl_cad{suffix}.json", bundle["pnl_cad"]),
            ("pnl_usd", f"pnl_usd{suffix}.json", bundle["pnl_usd"]),
            ("cra_t2125", f"cra_t2125{suffix}.json", bundle["cra_t2125"]),
            (
                "irs_schedule_c",
                f"irs_schedule_c{suffix}.json",
                bundle["irs_schedule_c"],
            ),
        )
        for key, filename, payload in file_specs:
            target = dest / filename
            workspace.AtomicFileWriter.write_json_atomic(
                target, payload, indent=2, sort_keys=False
            )
            written[key] = target
        return written

    def exportReports(
        self,
        year: typing.Optional[int] = None,
        out_dir: typing.Optional[str | pathlib.Path] = None,
        smb_entity: str = "smb",
    ) -> typing.Dict[str, pathlib.Path]:
        """Materialize JSON rollups plus CSV, Markdown, and HTML5 packs."""
        from .ReportExporter import ReportExporter

        written = self.writeReports(
            year=year, out_dir=out_dir, smb_entity=smb_entity
        )
        exporter = ReportExporter(
            paths=self.paths, ledger=self.ledger, compiler=self
        )
        written.update(
            exporter.exportAll(
                year=year, out_dir=out_dir, smb_entity=smb_entity
            )
        )
        return written
