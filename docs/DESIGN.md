# metafin Architecture and Domain Design

## 1. System Scope and Objectives

Metafin is a self-contained personal and small-business financial ledger,
cross-border Canadian and US tax worksheet compiler, and 50-year stochastic
retirement cash-flow simulator inside the MetaClaw workspace. It serves local
desktop workflows on port 7708 and stateless Cloud Run deployments while
keeping private statements, receipts, and journals strictly outside git.

Primary capabilities:

- Multi-format statement and receipt ingestion across CSV, OFX/QFX, text PDF,
  and multimodal or OCR receipt JSON payloads with SHA-256 deduplication.
- Integer-cent double-entry JSONL bookkeeping with strict CAD and USD currency
  isolation and immutable source provenance.
- Priority merchant-regex categorization paired with an injectable LLM
  fallback seam and human-override locks.
- Statutory income and expense rollups for Canadian CRA Form T2125 and T2 GIFI
  Schedule 125 plus US IRS Form 1040 Schedule C with zero-cent reconciliation.
- Seeded pure-Python 50-year Monte Carlo simulation across taxable,
  tax-deferred, and tax-free accounts completing in under 150 milliseconds.

## 2. Package Layout and Collaborator Graph

All 11 Python classes reside in the bounded flat package mxy.finance under
finance/lib/python/mxy/finance/ (within the implicit PEP 420 wmc namespace,
with zero __init__.py files above mxy/metafin/ or inside finance/tests/).
Leaf finance/lib/python/mxy/finance/__init__.py binds PEP 549 and PEP 562
lazy class exports via workspace.PackageExports.bindPackage with zero
compatibility shims. Library modules reference same-package siblings via
level-1 relative imports (for example, from .Paths import Paths) and import
shared mxy.core collaborators via enclosing subpackage modules (from
mxy.core import log, pdf, web, workspace), while finance/bin/ CLIs and 1:1
unit tests under finance/tests/python/mxy/finance/ import the package via
from mxy import metafin. Style, Option 1B TitleCase acronyms, and single-SUT
unit test naming are opted in via finance/project.json and verified by
OrwStyleVerifier:

- **Paths:** Zero-CWD resolver anchored via module file path, exposing
  contained helpers for data, docs, bin, web, ledger, reports, portal, and
  demo trees via workspace.BaseWorkspacePaths.
- **StatementParser:** Stateless parser normalizing bank/card CSV, OFX 1.x
  SGML, OFX/QFX 2.x XML, text PDFs (via pdf.PdfDocumentReader), and
  structured receipt extractions into integer-cent canonical records.
- **LedgerStore:** Append-only JSONL double-entry journal enforcing balanced
  debit and credit postings, currency homogeneity per entry, trial balances,
  and atomic transfer reconciliation.
- **CategoryEngine:** Three-tier classifier evaluating human overrides first,
  deterministic merchant/regex rules second, and an injectable LLM seam third.
- **TransferReconciler:** Cross-account bipartite matcher pairing equal-cent,
  same-currency, opposite-sign bank and credit-card legs within a configurable
  settlement window (default 5 calendar days) into neutral transfers.
- **TaxRollupCompiler:** Entity and currency-scoped P&L and statutory
  worksheet engine for CRA T2125/GIFI and IRS Schedule C with add-back proofs.
- **ReportExporter:** Accountant worksheet exporter rendering exact base-10
  UTF-8 CSVs with RECONCILIATION_PROOF rows and zero-backtick Markdown packs,
  delegating print-ready HTML5 rendering to ReportHtmlRenderer.
- **ReportHtmlRenderer:** Focused collaborator extracted from ReportExporter
  to render standalone, print-ready HTML5 and CSS accountant packs with
  escaped table cells and zero inline backticks.
- **MonteCarloSim:** Seeded stdlib Box-Muller simulator modeling 50-year
  returns, inflation, savings, withdrawals, and tax drag with P10/P50/P90
  percentiles.
- **PortalPublisher:** Role-scoped artifact stager and Cloud Run deployment
  planner composing web.PortalBundlePublisher and web.CloudRunPortalDeployer
  read-only from mxy.core.
- **MetafinServer:** Multi-role HTTP portal delegating Borg endpoints
  (/healthz, /statusz, /artifactz, /actionz) and SPA delivery to
  web.BorgWebServer while serving RBAC JSON, worksheet export, and transfer
  reconciliation routes.

## 3. Double-Entry Accounting, Ingestion, and Transfer Reconciliation

Every monetary value in metafin is stored and summed as a signed 64-bit Python
integer representing minor currency units (cents). Decimal string parsing uses
exact base-10 arithmetic and rejects sub-cent fractional remainders rather than
coercing through binary floating-point numbers.

Each LedgerStore journal entry contains an entry_id, tx_id, ISO date, currency
code (CAD or USD), entity slug, provenance block (source_name, source_sha256,
parser_kind, receipt_sha256, recorded_at), and two or more postings. Every
posting specifies an account path, side (debit or credit), positive integer
cents, and optional memo. LedgerStore rejects any entry whose total debit
cents do not equal total credit cents or whose tx_id already exists in the
journal unless explicitly recorded as a reversing adjustment entry.

When StatementParser inspects a PDF statement through PdfDocumentReader and
finds zero non-whitespace text across all pages, it sets needs_ocr=True and
emits zero fabricated transactions. Multimodal or OCR receipt extraction is
routed through an injectable receipt_extractor callable and verified so line
items plus tax and tip reconcile to total_cents with zero cent drift.

Because bank checking exports and credit-card exports are ingested from
separate files, credit-card bill payments and inter-account transfers often
carry opaque memo text that single-leg regex rules leave uncategorized.
TransferReconciler inspects two-leg entries across distinct Assets and
Liabilities accounts, skips any entry locked to a non-transfer category in
overrides.json, and pairs opposite-sign equal-cent legs in the same currency
within window_days (default 5 days). Paired contra legs are rewritten to
Transfers:InterAccount (owner_transfer) with partner tx_id metadata so
Transfers:InterAccount nets to zero cents and P&L operating totals are never
double-counted.

## 4. Statutory CA/US Tax Mapping and Accountant Worksheet Exports

TaxRollupCompiler separates non-operating balance-sheet movements (inter-bank
transfers, owner contributions/draws, credit-card bill settlements, and
recoverable GST/HST Input Tax Credits) from operating revenue and expenses.
CAD and USD ledgers are compiled independently so foreign-exchange assumptions
are never silently fabricated.

Canadian business schedules map categories to CRA Form T2125 and Corporate T2
Schedule 125 GIFI codes:

- **Gross business revenue:** Line 8000 / GIFI 8000.
- **Advertising and promotion:** Line 8521 / GIFI 8520.
- **Meals and entertainment:** Line 8523 / GIFI 8523 (50% deductible limit
  under Income Tax Act s. 67.1; non-deductible 50% tracked as tax add-back).
- **Insurance and bank charges:** Line 8690 and Line 8710.
- **Business taxes, licences, and memberships:** Line 8760.
- **Office expenses and software/cloud:** Line 8810 / GIFI 8810 and 8811.
- **Legal, accounting, and professional fees:** Line 8860.
- **Rent, travel, and utilities:** Lines 8910 (GIFI 8911), 9200, and 9220.
- **Telephone, internet, and motor vehicle:** Lines 9225 and 9281.

US sole-proprietor schedules map USD business activity to IRS Form 1040
Schedule C lines:

- **Gross receipts or sales:** Part I Line 1.
- **Advertising, vehicle, and insurance:** Lines 8, 9, and 15.
- **Interest and legal/professional services:** Lines 16b and 17.
- **Office, rent/lease, supplies, and taxes/licenses:** Lines 18, 20b, 22, 23.
- **Travel and 50% deductible meals:** Line 24a and Line 24b (IRC Sec. 274(n)).
- **Utilities/telecom and software/cloud:** Lines 25 and 27a.

Every tax worksheet includes a reconciliation block proving:
operating_net_cents + nondeductible_addback_cents == taxable_net_cents.
ReportExporter formats signed cents via integer division and modulo 100 into
clean UTF-8 CSV files (CAD/USD Trial Balance, CAD/USD P&L, CRA T2125/GIFI, and
IRS Schedule C) ending with explicit RECONCILIATION_PROOF rows alongside
zero-backtick Markdown packs, and delegates standalone print-ready HTML5
rendering to ReportHtmlRenderer. CLI reporting subcommands in
finance/bin/finance_cli.py (reconcile, rollup, reports, simulate, and verify)
render 80-column mxy.core.log.TextTable summaries with dollar-sign cell
truncation, and every file-writing subcommand emits canonical Output: rel_path
workspace-relative receipts.

## 5. 50-Year Monte Carlo Engine, RBAC Portal, and Cloud Publisher

MonteCarloSim simulates N seeded trajectories (default 500 paths) over a
50-year horizon across three account buckets: taxable brokerage, tax-deferred
registered (RRSP or 401k), and tax-free registered (TFSA or Roth). Annual real
or nominal evolution applies Gaussian shocks via random.Random.gauss,
inflation indexing of contributions and retirement spending,
sequence-of-withdrawals ordering (taxable first, tax-deferred second with
marginal tax gross-up, tax-free last), and exact percentile interpolation for
P10, P50, and P90 balances.

MetafinServer binds 127.0.0.1:7708 locally and honors PORT on Cloud Run across
four union RBAC roles managed by RolePolicyEngine:

- **public:** Sanitized demo summary and interactive 50-year Monte Carlo
  simulator with zero private merchant names, account IDs, or live balances.
- **advisor:** Compiled entity P&L reports, CRA T2125/GIFI and IRS Schedule C
  worksheets, and authenticated /api/export/* CSV, Markdown, and HTML5 CPA
  pack downloads.
- **family:** Full household P&L, CAD/USD trial balance CSV exports,
  categorized ledger browser, and saved retirement scenarios.
- **root:** Statement ingestion, category override locks, 1-click
  /api/reconcile-transfers execution, bundle staging, and Borg /actionz jobs.

PortalPublisher stages eight role-tagged artifacts into finance/data/portal/
and supports zero-rebuild GCS rsync publishing and secret-redacted Cloud Run
deployment planning via mxy.core.web.

## 6. Tracked vs. Gitignored Artifacts

- **Tracked Artifacts:** Project manifest finance/project.json, governance
  Markdown in finance/docs/ (including CHANGELOG.md), Python classes in
  finance/lib/, 1:1 unit tests in finance/tests/, static SPA assets in
  finance/web/, zero-CWD CLI entrypoints in finance/bin/, finance/Makefile,
  finance/.gitignore, finance/data/.gitignore, and synthetic zero-PII fixtures
  under finance/data/demo/*.csv.
- **Gitignored Artifacts:** Default-deny rules in finance/.gitignore and
  finance/data/.gitignore protect all personal bank and tax statements,
  receipts, CSV/OFX/QFX/PDF/JSONL drops, JSONL ledgers, overrides.json locks,
  exported JSON/CSV/MD/HTML5 reports, staged RBAC portal catalogs, and
  data/.trash/ directories ahead of public Apache-2.0 metaesque/metafin
  extraction, alongside local *.env and .env* files, .build_stage/ and
  _cloud_build_stage/ trees, .trash/, byte-compiled caches, Mode B backup or
  partial shards (*.bak, *.tmp, *~), and generated finance_bundle*.txt and
  finance_data.txt packs.
