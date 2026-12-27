# metafin Agent Directives

Agents modifying metafin MUST enforce these project-specific invariants:

- **Strict Sibling Isolation & Read-Only Common Reuse:** Keep 100% of
  mutations inside metafin/. Import shared workspace, PDF, and web packages
  read-only via module-qualified imports with class comments (from mxy.core
  import pdf, web, workspace) without editing common/ or sibling projects.
- **Bounded 10-Class Flat Namespace & PEP 549 PackageExports:** Keep the 10
  domain classes (CategoryEngine, LedgerStore, MetafinServer, MonteCarloSim,
  Paths, PortalPublisher, ReportExporter, StatementParser, TaxRollupCompiler,
  and TransferReconciler) flat under finance/lib/python/mxy/finance/. Bind
  lazy exports strictly via workspace.PackageExports.bindPackage in leaf
  __init__.py with zero __init__.py files above mxy/metafin/ or in tests/.
- **Relative Sibling vs. Module-Qualified External Imports:** Inside
  finance/lib/python/mxy/finance/*.py, import sibling classes strictly via
  level-1 relative imports (from .Paths import Paths) and reference bare
  sibling class names. In finance/bin/*.py and finance/tests/, import
  mxy.finance strictly via module qualification (from mxy import metafin) as
  enforced by finance/project.json and OrwStyleVerifier.
- **Option 1B TitleCase Acronyms & Context-Safe Unit Tests:** Keep PascalCase
  classes <= 20 characters and camelCase methods/functions <= 18 characters
  with TitleCase acronyms (Csv, Ofx, Qfx, Pdf, Ocr, Pnl, Cra, Irs, Html, Md,
  Smb). Mirror every library class 1:1 under finance/tests/python/mxy/finance/
  using <= 45-char test_{camelMethod} names, tempfile.TemporaryDirectory, and
  bounded assertTrue(needle in buf, ...) diagnostics rather than multi-KB
  assertIn or assertNotIn calls.
- **Integer-Cent Double-Entry & Transfer Double-Count Guard:** Represent all
  monetary quantities as signed 64-bit Python integer cents with zero binary
  floats, balanced debits and credits per entry, and strict CAD/USD currency
  isolation. Pair opposite-sign, equal-cent cross-account legs within the
  settlement window via TransferReconciler into Transfers:InterAccount while
  preserving human-locked non-transfer overrides in overrides.json.
- **Statutory CA/US Tax Reconciliation & Sub-150ms Sim:** Anchor Canadian
  rollups to CRA Form T2125 and Corporate T2 Schedule 125 GIFI codes (50%
  meals limit on Line 8523 under ITA s. 67.1) and US rollups to IRS Form 1040
  Schedule C lines (50% meals limit on Line 24b under IRC Section 274(n))
  with RECONCILIATION_PROOF CSV rows, zero-backtick Markdown, and print-ready
  HTML5 packs. Keep seeded 500 x 50-year MonteCarloSim runs pure-Python stdlib
  and deterministic under 150ms.
- **Port 7708 Borg Portal, Zero-Var Makefile & Private OPSEC:** Serve metafin
  on 127.0.0.1:7708 locally (honoring PORT on Cloud Run) across public,
  advisor, family, and root RBAC roles. Maintain zero-variable targets in
  finance/Makefile (serve, stage, export, demo, reports, reconcile,
  publish-dry, verify, test), keep runtime finance/data/ trees and
  data/.trash/ gitignored, and wrap finance/docs/ at 80 columns with zero
  inline backticks and zero em-dashes.
