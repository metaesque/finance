"""Accountant-ready CSV, Markdown, and print-ready HTML5 worksheet exporter."""

import html
import csv
import io
import pathlib
import sys
import typing

_COMMON_LIB = (
    pathlib.Path(__file__).resolve().parents[5] / "core" / "lib" / "python"
)
if str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.core import workspace  # AtomicFileWriter
from .LedgerStore import LedgerStore
from .Paths import Paths
from .ReportHtmlRenderer import ReportHtmlRenderer
from .TaxRollupCompiler import TaxRollupCompiler


class ReportExporter:
    """Exports currency-isolated CSV, Markdown, and HTML5 tax and P&L worksheets."""

    def __init__(
        self,
        paths: typing.Optional[Paths] = None,
        ledger: typing.Optional[LedgerStore] = None,
        compiler: typing.Optional[TaxRollupCompiler] = None,
        html_renderer: typing.Optional[ReportHtmlRenderer] = None,
    ) -> None:
        """Bind Paths, LedgerStore, TaxRollupCompiler, and HTML renderer."""
        self.paths: Paths = paths or (
            ledger.paths if ledger is not None else Paths()
        )
        self.ledger: LedgerStore = ledger or (
            compiler.ledger
            if compiler is not None
            else LedgerStore(paths=self.paths)
        )
        self.compiler: TaxRollupCompiler = compiler or TaxRollupCompiler(
            paths=self.paths, ledger=self.ledger
        )
        self.html_renderer: ReportHtmlRenderer = (
            html_renderer
            or ReportHtmlRenderer(format_dollars=self.formatDollars)
        )

    @staticmethod
    def formatDollars(cents: int) -> str:
        """Format signed integer cents as exact two-decimal string without floats."""
        if isinstance(cents, (bool, float)) or not isinstance(cents, int):
            raise ValueError(f"Expected integer cents, got {cents!r}")
        sign = "-" if cents < 0 else ""
        abs_val = abs(cents)
        return f"{sign}{abs_val // 100}.{abs_val % 100:02d}"

    @staticmethod
    def _csvRows(rows: typing.Sequence[typing.Sequence[typing.Any]]) -> str:
        """Serialize tabular rows to deterministic LF-terminated UTF-8 CSV text."""
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        for row in rows:
            writer.writerow(["" if cell is None else str(cell) for cell in row])
        return buf.getvalue()

    def compileTrial(
        self,
        entries: typing.Optional[
            typing.Sequence[typing.Mapping[str, typing.Any]]
        ] = None,
        year: typing.Optional[int] = None,
    ) -> typing.Dict[str, typing.Any]:
        """Compute currency-isolated trial balance from entries or ledger."""
        if entries is None:
            return self.ledger.trialBalance(year=year)
        year_prefix = f"{int(year):04d}-" if year is not None else ""
        buckets: typing.Dict[str, typing.Dict[str, typing.Dict[str, int]]] = {}
        counts: typing.Dict[str, int] = {}
        matched = 0
        for entry in entries:
            if year_prefix and not str(entry.get("date", "")).startswith(
                year_prefix
            ):
                continue
            matched += 1
            curr = str(entry.get("currency") or "CAD").upper()
            counts[curr] = counts.get(curr, 0) + 1
            acct_map = buckets.setdefault(curr, {})
            for leg in entry.get("postings") or ():
                slot = acct_map.setdefault(
                    str(leg["account"]), {"debit_cents": 0, "credit_cents": 0}
                )
                slot[f"{leg['side']}_cents"] += int(leg["cents"])
        currencies_out: typing.Dict[str, typing.Any] = {}
        all_balanced = True
        for curr in sorted(buckets):
            acct_out: typing.Dict[str, typing.Dict[str, int]] = {}
            tot_dr = 0
            tot_cr = 0
            for acct_name in sorted(buckets[curr]):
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
            all_balanced = all_balanced and (imbalance == 0)
            currencies_out[curr] = {
                "entry_count": counts[curr],
                "total_debit_cents": tot_dr,
                "total_credit_cents": tot_cr,
                "imbalance_cents": imbalance,
                "balanced": imbalance == 0,
                "accounts": acct_out,
            }
        return {
            "entry_count": matched,
            "balanced": all_balanced,
            "currencies": currencies_out,
        }

    @staticmethod
    def _currencyTrialBlock(
        trial_balance: typing.Mapping[str, typing.Any],
        currency: str,
    ) -> typing.Dict[str, typing.Any]:
        """Extract one currency trial block or return an empty balanced block."""
        curr = currency.strip().upper()
        currencies = trial_balance.get("currencies") or {}
        if curr in currencies:
            return dict(currencies[curr])
        return {
            "entry_count": 0,
            "total_debit_cents": 0,
            "total_credit_cents": 0,
            "imbalance_cents": 0,
            "balanced": True,
            "accounts": {},
        }

    def renderTrialCsv(
        self,
        trial_balance: typing.Mapping[str, typing.Any],
        currency: str = "CAD",
    ) -> str:
        """Render one currency-isolated Trial Balance CSV with proof row."""
        curr = currency.strip().upper()
        block = self._currencyTrialBlock(trial_balance, curr)
        fmt = self.formatDollars
        rows: typing.List[typing.List[str]] = [
            ["currency", "account", "debit", "credit", "net", "status"]
        ]
        for acct_name, spec in sorted((block.get("accounts") or {}).items()):
            rows.append([
                curr,
                acct_name,
                fmt(int(spec["debit_cents"])),
                fmt(int(spec["credit_cents"])),
                fmt(int(spec["net_cents"])),
                "ACCOUNT",
            ])
        tot_dr = int(block["total_debit_cents"])
        tot_cr = int(block["total_credit_cents"])
        imb = int(block["imbalance_cents"])
        ok = bool(block["balanced"]) and (tot_dr - tot_cr == 0) and imb == 0
        rows.append([
            curr, "TOTAL", fmt(tot_dr), fmt(tot_cr), fmt(imb),
            "BALANCED" if ok else "UNBALANCED",
        ])
        rows.append([
            curr, "RECONCILIATION_PROOF", fmt(tot_dr), fmt(tot_cr),
            fmt(tot_dr - tot_cr), "PASS" if ok else "FAIL",
        ])
        return self._csvRows(rows)

    def renderPnlCsv(self, pnl: typing.Mapping[str, typing.Any]) -> str:
        """Render currency-isolated Profit and Loss CSV with proof row."""
        curr = str(pnl.get("currency") or "CAD").upper()
        entity = str(pnl.get("entity") or "all")
        yr = "" if pnl.get("year") is None else str(pnl["year"])
        fmt = self.formatDollars
        rows: typing.List[typing.List[str]] = [
            ["currency", "entity", "year", "section", "category", "amount", "status"]
        ]
        sections = (
            ("INCOME", "income_categories"),
            ("BUSINESS_EXPENSE", "business_expense_categories"),
            ("PERSONAL_EXPENSE", "personal_expense_categories"),
        )
        for section, map_key in sections:
            for cat, val in sorted((pnl.get(map_key) or {}).items()):
                rows.append([curr, entity, yr, section, cat, fmt(int(val)), "DETAIL"])
        gross_inc = int(pnl["gross_income_cents"])
        tot_exp = int(pnl["total_expense_cents"])
        net_inc = int(pnl["net_income_cents"])
        summary_pairs = (
            ("gross_income", gross_inc),
            ("business_expenses", int(pnl["business_expense_cents"])),
            ("personal_expenses", int(pnl["personal_expense_cents"])),
            ("total_expenses", tot_exp),
            ("net_income", net_inc),
            ("recoverable_tax_itc", int(pnl["recoverable_tax_cents"])),
            ("non_operating_transfers", int(pnl["non_operating_transfer_cents"])),
        )
        for code, val in summary_pairs:
            rows.append([curr, entity, yr, "SUMMARY", code, fmt(val), "TOTAL"])
        diff = (gross_inc - tot_exp) - net_inc
        ok = bool(pnl.get("reconciled")) and diff == 0
        rows.append([
            curr, entity, yr, "RECONCILIATION_PROOF",
            "gross_minus_total_expense_eq_net", fmt(diff),
            "PASS" if ok else "FAIL",
        ])
        return self._csvRows(rows)

    def _taxProofRows(
        self,
        prefix: typing.Sequence[str],
        rec: typing.Mapping[str, typing.Any],
    ) -> typing.List[typing.List[str]]:
        """Build SUMMARY and RECONCILIATION_PROOF footer rows for renderTaxCsv."""
        fmt = self.formatDollars
        op_net = int(rec["operating_net_cents"])
        addback = int(rec["nondeductible_addback_cents"])
        tax_net = int(rec["taxable_net_cents"])
        diff = int(rec["reconciled_diff_cents"])
        ok = bool(rec["reconciled"]) and diff == 0 and (op_net + addback == tax_net)
        return [
            [
                *prefix, "SUMMARY", "",
                "Operating net vs allowable expense summary", "100.00",
                fmt(int(rec["ledger_expense_cents"])),
                fmt(int(rec["allowable_expense_cents"])),
                fmt(addback), "TOTAL",
            ],
            [
                *prefix, "RECONCILIATION_PROOF", "",
                "operating_net_plus_addback_eq_taxable_net", "100.00",
                fmt(op_net), fmt(tax_net), fmt(diff),
                "PASS" if ok else "FAIL",
            ],
        ]

    def renderTaxCsv(self, sheet: typing.Mapping[str, typing.Any]) -> str:
        """Render CRA T2125/GIFI S125 or IRS Schedule C CSV with proof."""
        fmt = self.formatDollars
        prefix = [
            str(sheet.get("jurisdiction") or ""),
            "/".join(str(f) for f in (sheet.get("forms") or ())),
            str(sheet.get("currency") or "CAD").upper(),
            "" if sheet.get("year") is None else str(sheet["year"]),
        ]
        inc = sheet.get("income") or {}
        inc_str = fmt(int(inc.get("gross_cents", 0)))
        rows: typing.List[typing.List[str]] = [
            [
                "jurisdiction", "forms", "currency", "year", "line",
                "gifi_code", "description", "deductible_pct", "gross",
                "allowable", "addback", "status",
            ],
            [
                *prefix, str(inc.get("line") or ""),
                str(inc.get("gifi_code") or ""),
                "Gross business revenue or receipts", "100.00",
                inc_str, inc_str, "0.00", "INCOME",
            ],
        ]
        if "recoverable_gst_itc_cents" in sheet:
            itc_str = fmt(int(sheet["recoverable_gst_itc_cents"]))
            rows.append([
                *prefix, "GST_ITC", "",
                "Recoverable GST/HST Input Tax Credits (asset)", "100.00",
                itc_str, "0.00", "0.00", "MEMO_ASSET",
            ])
        for ln in sheet.get("expense_lines") or ():
            rows.append([
                *prefix, str(ln["line"]), str(ln.get("gifi_code") or ""),
                str(ln["label"]), fmt(int(ln["deductible_bps"])),
                fmt(int(ln["gross_cents"])), fmt(int(ln["allowable_cents"])),
                fmt(int(ln["addback_cents"])), "EXPENSE",
            ])
        rows.extend(self._taxProofRows(prefix, sheet["reconciliation"]))
        return self._csvRows(rows)

    def _mdTaxLines(
        self,
        title: str,
        sheet: typing.Mapping[str, typing.Any],
        has_gifi: bool,
    ) -> typing.List[str]:
        """Format one statutory tax worksheet section as zero-backtick Markdown."""
        fmt = self.formatDollars
        curr = str(sheet["currency"])
        rec = sheet["reconciliation"]
        status = "PASS" if rec["reconciled"] else "FAIL"
        out = [
            f"## {title} ({curr})", "",
            f"- Gross Business Revenue: {fmt(int(rec['gross_revenue_cents']))} {curr}",
            f"- Ledger Operating Expenses: {fmt(int(rec['ledger_expense_cents']))} {curr}",
            f"- Nondeductible Meals Add-Back: {fmt(int(rec['nondeductible_addback_cents']))} {curr}",
            f"- Allowable Deductible Expenses: {fmt(int(rec['allowable_expense_cents']))} {curr}",
            f"- Taxable Net Business Income: {fmt(int(rec['taxable_net_cents']))} {curr}",
            f"- Reconciliation Drift: {fmt(int(rec['reconciled_diff_cents']))} {curr} ({status})",
            "",
            "| Line | Description | Gross | Allowable | Add-Back |",
            "| :--- | :--- | ---: | ---: | ---: |",
        ]
        for ln in sheet.get("expense_lines") or ():
            code = f"{ln['line']} / {ln['gifi_code']}" if has_gifi else str(ln["line"])
            out.append(
                f"| {code} | {ln['label']} | {fmt(int(ln['gross_cents']))} | "
                f"{fmt(int(ln['allowable_cents']))} | {fmt(int(ln['addback_cents']))} |"
            )
        if not (sheet.get("expense_lines") or ()):
            out.append("| NONE | Zero recorded business expenses | 0.00 | 0.00 | 0.00 |")
        out.append("")
        return out

    def renderMarkdown(
        self,
        rollup: typing.Mapping[str, typing.Any],
        trial_balance: typing.Mapping[str, typing.Any],
    ) -> str:
        """Render standalone zero-backtick Markdown accountant worksheet pack."""
        fmt = self.formatDollars
        yr = rollup.get("year")
        yr_label = str(yr) if yr is not None else "All Years"
        lines: typing.List[str] = [
            f"# Metafin Accountant Tax and Profit-and-Loss Pack ({yr_label})", "",
            f"- Overall Reconciliation Status: {'PASS' if rollup.get('reconciled') else 'FAIL'}",
            f"- Trial Balance Status: {'PASS' if trial_balance.get('balanced') else 'FAIL'}",
            "", "## Currency-Isolated Profit and Loss Summary", "",
            "| Currency | Gross Income | Business Expenses | Personal Expenses | Net Income | Transfers |",
            "| :--- | ---: | ---: | ---: | ---: | ---: |",
        ]
        for key in ("pnl_cad", "pnl_usd"):
            pnl = rollup[key]
            lines.append(
                f"| {pnl['currency']} | {fmt(int(pnl['gross_income_cents']))} | "
                f"{fmt(int(pnl['business_expense_cents']))} | "
                f"{fmt(int(pnl['personal_expense_cents']))} | "
                f"{fmt(int(pnl['net_income_cents']))} | "
                f"{fmt(int(pnl['non_operating_transfer_cents']))} |"
            )
        lines.append("")
        lines.extend(
            self._mdTaxLines(
                "Canada CRA Form T2125 and Corporate T2 Schedule 125 GIFI",
                rollup["cra_t2125"], True,
            )
        )
        lines.extend(
            self._mdTaxLines("US IRS Form 1040 Schedule C", rollup["irs_schedule_c"], False)
        )
        lines.extend(["## Currency-Isolated Trial Balance", ""])
        for curr in ("CAD", "USD"):
            blk = self._currencyTrialBlock(trial_balance, curr)
            lines.extend([
                f"### {curr} Trial Balance (Imbalance: {fmt(int(blk['imbalance_cents']))})", "",
                "| Account | Debit | Credit | Net |",
                "| :--- | ---: | ---: | ---: |",
            ])
            for acct_name, sp in sorted((blk.get("accounts") or {}).items()):
                lines.append(
                    f"| {acct_name} | {fmt(int(sp['debit_cents']))} | "
                    f"{fmt(int(sp['credit_cents']))} | {fmt(int(sp['net_cents']))} |"
                )
            lines.append(
                f"| TOTAL | {fmt(int(blk['total_debit_cents']))} | "
                f"{fmt(int(blk['total_credit_cents']))} | {fmt(int(blk['imbalance_cents']))} |"
            )
            lines.append("")
        return "\n".join(lines).rstrip() + "\n"

    def renderHtml(
        self,
        rollup: typing.Mapping[str, typing.Any],
        trial_balance: typing.Mapping[str, typing.Any],
    ) -> str:
        """Render standalone zero-backtick, print-ready HTML5 accountant report."""
        return self.html_renderer.renderDocument(rollup, trial_balance)

    def exportAll(
        self,
        year: typing.Optional[int] = None,
        out_dir: typing.Optional[str | pathlib.Path] = None,
        smb_entity: str = "smb",
        entries: typing.Optional[
            typing.Sequence[typing.Mapping[str, typing.Any]]
        ] = None,
    ) -> typing.Dict[str, pathlib.Path]:
        """Materialize UTF-8 CSV, Markdown, and HTML5 worksheets atomically."""
        dest = (
            pathlib.Path(out_dir).expanduser().resolve()
            if out_dir is not None
            else self.paths.reportsDir()
        )
        rollup = self.compiler.compileAll(
            entries=entries, year=year, smb_entity=smb_entity
        )
        trial = self.compileTrial(entries=entries, year=year)
        sfx = f"_{int(year):04d}" if year is not None else ""
        specs = (
            ("trial_balance_cad_csv", f"trial_balance_cad{sfx}.csv", self.renderTrialCsv(trial, "CAD")),
            ("trial_balance_usd_csv", f"trial_balance_usd{sfx}.csv", self.renderTrialCsv(trial, "USD")),
            ("pnl_cad_csv", f"pnl_cad{sfx}.csv", self.renderPnlCsv(rollup["pnl_cad"])),
            ("pnl_usd_csv", f"pnl_usd{sfx}.csv", self.renderPnlCsv(rollup["pnl_usd"])),
            ("cra_t2125_csv", f"cra_t2125{sfx}.csv", self.renderTaxCsv(rollup["cra_t2125"])),
            ("irs_schedule_c_csv", f"irs_schedule_c{sfx}.csv", self.renderTaxCsv(rollup["irs_schedule_c"])),
            ("worksheets_md", f"accountant_pack{sfx}.md", self.renderMarkdown(rollup, trial)),
            ("worksheets_html", f"accountant_pack{sfx}.html", self.renderHtml(rollup, trial)),
        )
        written: typing.Dict[str, pathlib.Path] = {}
        for key, filename, content in specs:
            target = dest / filename
            workspace.AtomicFileWriter.write_text_atomic(target, content)
            written[key] = target
        return written
