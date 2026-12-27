"""Print-ready standalone HTML5 accountant worksheet renderer for mxy.finance."""

import html
import typing


class ReportHtmlRenderer:
    """Renders currency-isolated P&L, CRA/IRS tax, and trial balance HTML5 packs."""

    def __init__(
        self,
        format_dollars: typing.Optional[typing.Callable[[int], str]] = None,
    ) -> None:
        """Bind exact integer-cent dollar formatter callable."""
        self._fmt: typing.Callable[[int], str] = format_dollars or self.formatDollars

    @staticmethod
    def formatDollars(cents: int) -> str:
        """Format signed integer cents as exact two-decimal string."""
        if isinstance(cents, (bool, float)) or not isinstance(cents, int):
            raise ValueError(f"Expected integer cents, got {cents!r}")
        sign = "-" if cents < 0 else ""
        abs_val = abs(cents)
        return f"{sign}{abs_val // 100}.{abs_val % 100:02d}"

    @staticmethod
    def _el(tag: str, body: str, attrs: str = "") -> str:
        """Wrap inner HTML string inside an element with optional attributes."""
        prefix = f" {attrs.strip()}" if attrs.strip() else ""
        return "<" + tag + prefix + ">" + body + "</" + tag + ">"

    @staticmethod
    def _voidEl(tag: str, attrs: str = "") -> str:
        """Emit one HTML5 void element with optional attribute text."""
        prefix = f" {attrs.strip()}" if attrs.strip() else ""
        return "<" + tag + prefix + ">"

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

    @staticmethod
    def _baseCss() -> str:
        """Return compact print-ready stylesheet for accountant HTML5 packs."""
        return (
            "body{font-family:system-ui,-apple-system,sans-serif;"
            "color:#0f172a;margin:24px;line-height:1.45;}"
            "h1,h2{margin:0 0 10px 0;}"
            "section{margin:0 0 24px 0;break-inside:avoid;}"
            "table{width:100%;border-collapse:collapse;font-size:13px;"
            "margin-bottom:8px;}"
            "th,td{border:1px solid #cbd5e1;padding:6px 8px;text-align:left;}"
            "th{background:#f1f5f9;}"
            "td.num{text-align:right;font-variant-numeric:tabular-nums;}"
            "tr.proof-row{font-weight:700;background:#f8fafc;}"
            "@media print{body{margin:10mm;}section{page-break-inside:avoid;}}"
        )

    def renderPnlSection(
        self, rollup: typing.Mapping[str, typing.Any]
    ) -> str:
        """Render CAD and USD Profit and Loss HTML table section."""
        fmt = self._fmt
        pnl_rows: typing.List[str] = []
        for key in ("pnl_cad", "pnl_usd"):
            pnl = rollup[key]
            curr = html.escape(str(pnl["currency"]))
            num_keys = (
                "gross_income_cents",
                "business_expense_cents",
                "personal_expense_cents",
                "net_income_cents",
                "non_operating_transfer_cents",
            )
            cells = self._el("td", curr) + "".join(
                self._el("td", fmt(int(pnl[k])), 'class="num"')
                for k in num_keys
            )
            pnl_rows.append(self._el("tr", cells))
        cols = (
            "Currency",
            "Gross Income",
            "Business Exp",
            "Personal Exp",
            "Net Income",
            "Transfers",
        )
        hdr = self._el("tr", "".join(self._el("th", c) for c in cols))
        tbl = self._el(
            "table",
            self._el("thead", hdr) + self._el("tbody", "".join(pnl_rows)),
        )
        return self._el(
            "section",
            self._el("h2", "Currency-Isolated Profit and Loss Summary") + tbl,
        )

    def renderTaxSection(
        self,
        heading: str,
        sheet: typing.Mapping[str, typing.Any],
        has_gifi: bool = False,
    ) -> str:
        """Render CRA T2125 or IRS Schedule C HTML table with proof row."""
        fmt = self._fmt
        curr = html.escape(str(sheet["currency"]))
        rec = sheet["reconciliation"]
        cols = (
            "Line",
            "Description",
            f"Gross ({curr})",
            f"Allowable ({curr})",
            f"Add-Back ({curr})",
        )
        hdr = self._el("tr", "".join(self._el("th", c) for c in cols))
        body_rows: typing.List[str] = []
        for ln in sheet.get("expense_lines") or ():
            code = (
                f"{ln['line']} / {ln['gifi_code']}"
                if has_gifi
                else str(ln["line"])
            )
            row_html = (
                self._el("td", html.escape(code))
                + self._el("td", html.escape(str(ln["label"])))
                + self._el("td", fmt(int(ln["gross_cents"])), 'class="num"')
                + self._el("td", fmt(int(ln["allowable_cents"])), 'class="num"')
                + self._el("td", fmt(int(ln["addback_cents"])), 'class="num"')
            )
            body_rows.append(self._el("tr", row_html))
        proof_status = "PASS" if rec["reconciled"] else "FAIL"
        proof_desc = (
            f"Operating Net ({fmt(int(rec['operating_net_cents']))}) + "
            f"Add-Back ({fmt(int(rec['nondeductible_addback_cents']))}) = "
            f"Taxable Net ({fmt(int(rec['taxable_net_cents']))}) "
            f"[{proof_status}]"
        )
        proof_row = (
            self._el("td", "RECONCILIATION_PROOF")
            + self._el("td", proof_desc)
            + self._el("td", fmt(int(rec["gross_revenue_cents"])), 'class="num"')
            + self._el("td", fmt(int(rec["taxable_net_cents"])), 'class="num"')
            + self._el(
                "td", fmt(int(rec["reconciled_diff_cents"])), 'class="num"'
            )
        )
        body_rows.append(self._el("tr", proof_row, 'class="proof-row"'))
        tbl = self._el(
            "table",
            self._el("thead", hdr) + self._el("tbody", "".join(body_rows)),
        )
        return self._el("section", self._el("h2", html.escape(heading)) + tbl)

    def renderTrialSection(
        self, trial_balance: typing.Mapping[str, typing.Any]
    ) -> str:
        """Render CAD and USD currency-isolated trial balance HTML tables."""
        fmt = self._fmt
        tables: typing.List[str] = []
        for curr in ("CAD", "USD"):
            blk = self._currencyTrialBlock(trial_balance, curr)
            rows: typing.List[str] = []
            for acct_name, sp in sorted((blk.get("accounts") or {}).items()):
                cells = (
                    self._el("td", html.escape(acct_name))
                    + self._el("td", fmt(int(sp["debit_cents"])), 'class="num"')
                    + self._el("td", fmt(int(sp["credit_cents"])), 'class="num"')
                    + self._el("td", fmt(int(sp["net_cents"])), 'class="num"')
                )
                rows.append(self._el("tr", cells))
            proof_cells = (
                self._el("td", f"{curr} RECONCILIATION_PROOF")
                + self._el(
                    "td", fmt(int(blk["total_debit_cents"])), 'class="num"'
                )
                + self._el(
                    "td", fmt(int(blk["total_credit_cents"])), 'class="num"'
                )
                + self._el("td", fmt(int(blk["imbalance_cents"])), 'class="num"')
            )
            rows.append(self._el("tr", proof_cells, 'class="proof-row"'))
            cols = (f"{curr} Account", "Debit", "Credit", "Net")
            th_row = self._el("tr", "".join(self._el("th", c) for c in cols))
            tables.append(
                self._el(
                    "table",
                    self._el("thead", th_row) + self._el("tbody", "".join(rows)),
                )
            )
        return self._el(
            "section",
            self._el("h2", "Currency-Isolated Trial Balance") + "".join(tables),
        )

    def renderDocument(
        self,
        rollup: typing.Mapping[str, typing.Any],
        trial_balance: typing.Mapping[str, typing.Any],
    ) -> str:
        """Render standalone zero-backtick, print-ready HTML5 accountant report."""
        yr = rollup.get("year")
        yr_label = html.escape(str(yr) if yr is not None else "All Years")
        rec_tag = "PASS" if rollup.get("reconciled") else "FAIL"
        tb_tag = "PASS" if trial_balance.get("balanced") else "FAIL"
        head_html = self._el(
            "head",
            self._voidEl("meta", 'charset="utf-8"')
            + self._el("title", f"Metafin Accountant Pack ({yr_label})")
            + self._el("style", self._baseCss()),
        )
        status_p = self._el(
            "p",
            f"Tax Year: {yr_label} | Reconciled: {rec_tag} | "
            f"Trial Balance: {tb_tag}",
        )
        cra_title = (
            "Canada CRA Form T2125 and Corporate T2 Schedule 125 GIFI (CAD)"
        )
        irs_title = "US IRS Form 1040 Schedule C (USD)"
        body_html = self._el(
            "body",
            self._el(
                "h1",
                f"Metafin Accountant Tax and P&L Worksheet Pack ({yr_label})",
            )
            + status_p
            + self.renderPnlSection(rollup)
            + self.renderTaxSection(cra_title, rollup["cra_t2125"], True)
            + self.renderTaxSection(irs_title, rollup["irs_schedule_c"], False)
            + self.renderTrialSection(trial_balance),
        )
        doctype = "<!" + "DOCTYPE html>\n"
        return doctype + self._el("html", head_html + body_html, 'lang="en"') + "\n"
