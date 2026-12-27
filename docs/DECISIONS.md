# metafin Architectural Decisions Log

## MF-D01: Signed Integer Cents and Append-Only JSONL Double-Entry Ledger

- Status: Accepted (2026-12-06)
- Context: Personal and corporate tax worksheets require zero rounding drift
  across thousands of postings, audit-ready provenance, and human-inspectable
  diffability inside a terminal-first workspace without external database
  daemons.
- Decision: Store all monetary quantities as signed 64-bit Python integers in
  minor units (cents) inside append-only UTF-8 JSONL files, enforcing balanced
  debit and credit postings on every journal entry.

### Evaluated Options and Why Rejected or Superseded

- Option A (IEEE-754 binary floats): Rejected because binary float summation
  accumulates representation error (for example 0.1 + 0.2 != 0.3), breaking
  exact zero-cent trial-balance and CRA/IRS worksheet reconciliation.
- Option B (SQLite or ORM database files): Rejected for primary storage
  because binary database files obscure line-by-line forensic inspection,
  complicate atomic Seatbelt-jailed fixture tests, and add schema migration
  overhead unnecessary for household and SMB transaction volumes (< 100k rows).
- Option C (Integer cents in append-only JSONL, chosen): Chosen because 64-bit
  integers represent +/- 92 quadrillion dollars with zero rounding error, JSONL
  streams line-by-line in O(1) memory, andAtomicFileWriter snapshots keep
  compaction and index rebuilds crash-safe.

## MF-D02: Zero-Confabulation PDF Parsing and Injectable Receipt OCR Seam

- Status: Accepted (2026-12-06)
- Context: Bank exports arrive as CSV, OFX 1.x SGML, QFX 2.x XML, digital text
  PDFs, and phone-camera receipt images or scanned PDFs. Scanned PDFs contain
  raster images with zero embedded text operators.
- Decision: Extract digital PDF text via wmc.common.pdf.PdfDocumentReader (with
  an injectable reader callable for tests), return needs_ocr=True with zero
  transactions when extracted text is blank, and isolate multimodal/OCR receipt
  parsing behind an injectable receipt_extractor seam with strict subtotal,
  tax, tip, and line-item cent verification.

### Evaluated Options and Why Rejected or Superseded

- Option A (Raw regex over compressed PDF bytes): Rejected because FlateDecode
  streams and font kerning arrays produce garbled or silently missing numbers.
- Option B (Heuristic fallback values on scanned PDFs): Rejected under the
  workspace Zero-Confabulation directive; inventing placeholder amounts in a
  financial ledger corrupts tax filings.
- Option C (Hardcoded cloud vision SDK dependency): Rejected because unit tests
  and offline van/Starlink sessions must execute deterministically inside
  read-only macOS Seatbelt sandboxes without network access.

## MF-D03: Human-Override > Priority Regex > Injectable LLM Categorization

- Status: Accepted (2026-12-06)
- Context: Recurring merchants (utilities, telecom, fuel, cloud vendors, SaaS,
  airline, grocery) account for > 85% of statement volume and must classify
  identically across runs, while novel merchants benefit from LLM reasoning
  subject to permanent accountant or owner review.
- Decision: Evaluate overrides.json locks (confidence 1.0, source=human)
  before priority-ordered regex/merchant rules, invoking the optional
  llm_classifier callable only when deterministic rules miss or fall below the
  confidence threshold.

### Evaluated Options and Why Rejected or Superseded

- Option A (LLM classification on every transaction): Rejected due to latency,
  token cost, and non-deterministic drift across model upgrades when compiling
  repeatable tax returns.
- Option B (Regex rules without override persistence): Rejected because split
  or ambiguous vendors (such as Amazon or Costco) require per-transaction
  tx_id overrides that survive re-ingestion.

## MF-D04: Seeded Pure-Python 50-Year Monte Carlo Engine (< 150ms)

- Status: Accepted (2026-12-06)
- Context: Interactive retirement stress-testing on the Port 7708 portal needs
  sub-150ms P10/P50/P90 trajectory updates across 50 years and three tax
  buckets without shipping multi-hundred-megabyte native wheels into slim
  Cloud Run containers.
- Decision: Implement MonteCarloSim using pure Python 3 stdlib (random.Random
  and math) with explicit integer seeds, pre-bound local loop variables, and
  sorted-slice percentile extraction.

### Evaluated Options and Why Rejected or Superseded

- Option A (NumPy / SciPy vectorization): Rejected because native C-extension
  dependencies bloat Cloud Build staging trees and violate zero-dependency
  portability for friends and family running standalone Python installs, while
  pure Python executes 500 x 50 = 25,000 bucket-years in ~15-35ms.
- Option B (Deterministic constant-return compound table): Rejected because
  constant average returns hide sequence-of-returns ruin risk during early
  retirement withdrawals.

## MF-D05: BorgWebServer Mounting on Port 7708 and Full Data Gitignore

- Status: Accepted (2026-12-06)
- Context: Sibling portals occupy local ports 7701 through 7705; metafin is
  assigned port 7708 locally while requiring standard MetaClaw RBAC, /healthz,
  /statusz, /artifactz, /actionz, and Cloud Run PORT overrides.
- Decision: Compose wmc.common.web.BorgWebServer inside MetafinServer with
  default port 7708, union roles (public, advisor, family, root), and ignore
  100% of metafin/data/ contents except metafin/data/.gitignore.

### Evaluated Options and Why Rejected or Superseded

- Option A (Custom standalone HTTP router or third-party ASGI framework):
  Rejected to preserve uniform RBAC cookie/token verification, uniform 404
  artifact masking, and zero external web server dependencies.
- Option B (Committing sample bank CSVs under metafin/data/): Rejected so
  GitignoreHygieneVerifier guarantees zero risk of accidentally staging live
  household bank exports placed in metafin/data/; deterministic demo fixtures
  are synthesized on demand by metafin_cli.py demo instead.

## MF-D06: Stdlib Integer-Division CSV, Markdown, and Print-HTML5 CPA Exports

- Status: Accepted (2026-12-06)
- Context: External bookkeepers, CPAs, and Windows spreadsheet users cannot
  open raw JSON rollup files directly in Excel or print signed statutory
  schedules for year-end audit binders without manual conversion.
- Decision: Implement ReportExporter using Python stdlib csv, io, and html
  modules with exact base-10 integer-cent formatting (abs_c // 100 and
  abs_c % 100), appending explicit RECONCILIATION_PROOF rows to all six
  currency-isolated CSV worksheets and generating standalone zero-backtick
  Markdown and print-ready HTML5 packs.

### Evaluated Options and Why Rejected or Superseded

- Option A (External pandas, openpyxl, or WeasyPrint binary dependencies):
  Rejected because compiled C/Rust/Cairo wheels break zero-dependency Windows
  and macOS portability and bloat Cloud Run container builds.
- Option B (Formatting cents via cents / 100.0 float formatting): Rejected
  under MF-D01 because IEEE-754 float division introduces binary rounding
  hazards on large corporate balances; integer floor division and modulo
  formatting is exact across arbitrary 64-bit integer magnitudes.
- Option C (Stdlib UTF-8 CSV + standalone print-CSS HTML5 + Markdown, chosen):
  Chosen because UTF-8 CSV opens natively in Excel, LibreOffice, and Google
  Sheets, while standalone HTML5 with @media print page-break rules renders
  clean PDFs from any desktop browser with zero server binaries.

## MF-D07: Windowed Cross-Account Clearing Account Transfer Reconciliation

- Status: Accepted (2026-12-06)
- Context: Importing checking and credit-card statements separately records an
  outflow entry on the bank statement and an equal-cent inflow entry on the
  card statement 0 to 5 days later; when bank memo text lacks standard payment
  keywords, naive single-leg classification books bogus expense and bogus
  revenue, inflating both sides of the P&L.
- Decision: Pair opposite-sign, same-currency, exact-cent two-leg entries
  across distinct asset/liability accounts within a configurable settlement
  window (default 5 calendar days), skipping human-locked non-transfer
  overrides in overrides.json and rewriting both contra legs to
  Transfers:InterAccount (owner_transfer) with partner tx_id linkage.

### Evaluated Options and Why Rejected or Superseded

- Option A (Merging two statement rows into one combined journal entry):
  Rejected because merging destroys per-statement SHA-256 tx_id deduplication
  and obscures the settlement date lag between bank withdrawal and card
  posting.
- Option B (Fuzzy tolerance matching across currencies or unequal cents):
  Rejected because silent FX or fee tolerances violate zero-confabulation
  accounting and break zero-cent clearing account parity.
- Option C (Two linked balanced entries via Transfers:InterAccount, chosen):
  Chosen because each statement retains its immutable SHA-256 tx_id and exact
  posting date, Transfers:InterAccount nets strictly to zero cents across
  matched pairs, and human CategoryEngine locks retain highest priority.

## MF-D08: Read-Only Composition of common.web for Portal Bundle Publishing

- Status: Accepted (2026-12-06)
- Context: Metafin needs local RBAC catalog staging, zero-rebuild GCS rsync
  publishing, and secret-redacted Cloud Run deployment commands while running
  concurrently alongside sibling sprints with zero cross-project lock
  contention.
- Decision: Build PortalPublisher inside wmc.metafin composing
  PortalBundlePublisher and CloudRunPortalDeployer strictly read-only from
  wmc.common.web, and expose self-contained zero-variable Make targets (serve,
  stage, demo, reports, reconcile, publish-dry, verify) in metafin/Makefile.

### Evaluated Options and Why Rejected or Superseded

- Option A (Duplicating GCS rsync and Cloud Run command builders in metafin):
  Rejected because duplicating infrastructure logic drifts from workspace
  Artifact Registry retention policies and secret-redaction safeguards.
- Option B (Modifying shared common/lib/python/wmc/common/web classes):
  Rejected because common.web already exposes clean staging, rsync, and
  secret-redaction seams, and touching common/ would cause lock contention
  with parallel workspace sprints.
- Option C (Read-only composition in PortalPublisher + zero-var Make, chosen):
  Chosen to keep 100% of file mutations inside metafin/ while inheriting
  battle-tested catalog SHA-256 manifests and Cloud Run IAM hygiene.

## MF-D09: Flat 10-Class PEP 549 PackageExports and Option 1B Style Gate

- Status: Accepted (2026-12-09)
- Context: Metafin spans exactly 10 single-domain classes and originally used
  a custom PEP 562 loader in leaf __init__.py, direct non-local class imports,
  and raw assertIn checks over multi-kilobyte HTML5, CSV, and Markdown report
  buffers that risk dumping large repr payloads on test failure.
- Decision: Keep wmc.metafin flat under metafin/lib/python/wmc/metafin/ backed
  by workspace.PackageExports.bindPackage (PEP 549 and PEP 562), use level-1
  relative imports for same-package siblings and module-qualified imports for
  wmc.common and external callers, replace multi-KB assertIn/assertNotIn calls
  with bounded assertTrue diagnostics, and enable style.module_imports and
  style.option_1b in metafin/project.json.

### Evaluated Options and Why Rejected or Superseded

- Option A (Splitting 10 classes into 2-to-3-file subpackages): Rejected under
  the workspace 5-to-10-file subpackage law because artificial micro-packages
  fragment immediate locality for a bounded 10-class domain.
- Option B (Retaining bespoke __init__.py loader and direct class imports):
  Rejected because bespoke loaders drift from PEP 549 submodule reload
  semantics in PackageExports and direct non-local class imports violate
  OrwStyleVerifier module-qualification rules.
- Option C (Flat 10-class PackageExports + relative/module imports, chosen):
  Chosen to preserve flat single-directory cohesion, guarantee PEP 549 class
  unwrapping, enforce Option 1B TitleCase acronyms via OrwStyleVerifier, and
  bound unit-test failure output size.

## MF-D10: ReportHtmlRenderer Extraction, TextTable Receipts, and Single-SUT Gate

- Status: Accepted (2026-12-18)
- Context: ReportExporter had grown to 648 lines (above the 580-line near-cap
  extraction threshold), metafin/bin/metafin_cli.py printed free-form arrow
  lines without aligned tables or canonical Output receipts, metafin/.gitignore
  listed only five data subdirectories rather than a strict default-deny
  allowlist ahead of Apache-2.0 extraction, and legacy multi-method unit tests
  repeated full 500x50 Monte Carlo runs per test.
- Decision: Extract standalone print-ready HTML5/CSS rendering into
  ReportHtmlRenderer.py (keeping ReportExporter.py <= 350 lines with zero
  compatibility shims), upgrade metafin_cli.py to wmc.common.log.TextTable
  with dollar-sign truncation plus canonical Output: rel_path receipts,
  harden metafin/.gitignore and metafin/data/.gitignore to default-deny
  everything under metafin/data/ except data/.gitignore and data/demo/*.csv,
  enable style.single_sut_tests in metafin/project.json, and optimize slow
  tests using shared setUpClass fixtures and bounded-path simulation seams
  while preserving one full 500x50 < 150ms performance proof.

### Evaluated Options and Why Rejected or Superseded

- Option A (Retaining monolithic 648-line ReportExporter with inline HTML):
  Rejected because mixing CSV/Markdown serialization with HTML5/CSS template
  assembly approached the 750-line ceiling and coupled unrelated rendering tests.
- Option B (Allowing arbitrary files inside metafin/data/ with directory
  denylists): Rejected because dropping a personal bank CSV or tax PDF at the
  root of metafin/data/ could be staged into public Apache-2.0 commits;
  explicit default-deny with a narrow data/demo/*.csv allowlist eliminates
  accidental leakage.
- Option C (Removing the 500x50 Monte Carlo latency benchmark to speed up
  tests): Rejected because sub-150ms 50-year simulation speed is a core portal
  invariant; retaining one full 500x50 speed test while injecting bounded-path
  simulators into behavioral and portal staging tests cuts wall time without
  weakening performance verification.
