# finance Project Interface Index

Auto-generated on 2026-12-27 12:16:49. Attach alongside CLI scripts or WORKSPACE_INTERFACE.md
so AI collaborators can pinpoint exact class files before requesting source.

## 1. CLI Entrypoints (bin/)

- See finance/docs/CLI.md and WORKSPACE_CLI.md for CLI flags, subcommands, and Make targets.
- Entrypoints (2): finance_cli.py, serve_finance.py

## 2. Python Library Classes (lib/python/mxy/)

### finance/lib/python/mxy/finance/CategoryEngine.py (469 lines, 19,809 bytes | Test: OK (finance/tests/python/mxy/finance/TestCategoryEngine.py))

- Summary: Deterministic merchant/regex + LLM fallback categorizer with human overrides.
- WMC Imports: mxy.core (workspace)
- Class CategoryEngine - Classifies statement transactions via human locks, regex rules, and LLM seam.
  - __init__(self, paths: typing.Optional[Paths] = None, overrides_path: typing.Optional[str | pathlib.Path] = None, extra_rules: typing.Optional[typing.Sequence[typing.Mapping[str, typing.Any]]] = None, llm_classifier: typing.Optional[typing.Callable[[typing.Mapping[str, typing.Any]], typing.Optional[typing.Mapping[str, typing.Any]]]] = None, min_confidence: float = 0.75) -> None - Bind Paths, override store, compiled regex rules, and optional LLM seam.
  - normalizeMerchant(raw: str) -> str - Canonicalize merchant text for stable merchant-level human overrides.
  - categorySpec(category: str) -> typing.Dict[str, typing.Any] - Return canonical account and tax-line metadata for a category slug.
  - listCategories() -> typing.List[str] - Return sorted canonical category slugs supported by CategoryEngine.
  - addRule(self, spec: typing.Mapping[str, typing.Any]) -> None - Compile and insert a priority-ordered deterministic regex rule.
  - loadOverrides(self) -> typing.Dict[str, typing.Dict[str, typing.Dict[str, typing.Any]]] - Load human-locked tx_id and normalized-merchant override dictionaries.
  - setTxOverride(self, tx_id: str, category: str, entity: str = '', note: str = '') -> typing.Dict[str, typing.Any] - Lock a specific transaction SHA-256 ID to a human-verified category.
  - setMerchantOverride(self, merchant: str, category: str, entity: str = '', note: str = '') -> typing.Dict[str, typing.Any] - Lock a normalized merchant string to a human-verified category.
  - clearOverride(self, tx_id: str = '', merchant: str = '') -> bool - Remove a human lock by tx_id or merchant; return True if mutated.
  - classifyTx(self, tx: typing.Mapping[str, typing.Any], overrides: typing.Optional[typing.Mapping[str, typing.Any]] = None) -> typing.Dict[str, typing.Any] - Classify one transaction honoring human lock > regex rule > LLM seam.
  - classifyBatch(self, txs: typing.Sequence[typing.Mapping[str, typing.Any]]) -> typing.List[typing.Dict[str, typing.Any]] - Classify a batch of transactions while loading overrides.json only once.

### finance/lib/python/mxy/finance/LedgerStore.py (495 lines, 21,659 bytes | Test: OK (finance/tests/python/mxy/finance/TestLedgerStore.py))

- Summary: Integer-cent balanced double-entry JSONL ledger store for mxy.finance.
- WMC Imports: mxy.core (workspace)
- Class LedgerStore - Manages append-only integer-cent double-entry JSONL journals with provenance.
  - __init__(self, paths: typing.Optional[Paths] = None, journal_path: typing.Optional[str | pathlib.Path] = None, clock_fn: typing.Callable[[], float] = time.time) -> None - Bind Paths, target JSONL journal file, and deterministic clock seam.
  - validateEntry(cls, raw: typing.Mapping[str, typing.Any], default_recorded_at: str = '2026-01-01T00:00:00Z') -> typing.Dict[str, typing.Any] - Validate and canonicalize a balanced double-entry journal record.
  - loadEntries(self, currency: str = '', entity: str = '', year: typing.Optional[int] = None) -> typing.List[typing.Dict[str, typing.Any]] - Load validated journal entries with optional currency, entity, and year filters.
  - knownTxIds(self) -> typing.Set[str] - Return set of non-adjustment transaction SHA-256 identifiers in the ledger.
  - appendEntry(self, raw_entry: typing.Mapping[str, typing.Any], allow_adjustment: bool = False) -> typing.Tuple[typing.Dict[str, typing.Any], bool] - Validate and append one balanced entry, skipping duplicate tx_id when not adjusting.
  - recordStatementTx(self, tx: typing.Mapping[str, typing.Any], asset_account: str = 'Assets:Bank:Checking', contra_account: str = '', category: str = 'uncategorized', entity: str = 'personal', tax_cents: int = 0, tax_account: str = 'Assets:Tax:InputTaxCredit', receipt_sha256: str = '', tax_meta: typing.Optional[typing.Mapping[str, typing.Any]] = None) -> typing.Tuple[typing.Dict[str, typing.Any], bool] - Convert a signed-cent StatementParser record into a balanced journal entry.
  - ingestTransactions(self, txs: typing.Sequence[typing.Mapping[str, typing.Any]], classify_fn: typing.Optional[typing.Callable[[typing.Mapping[str, typing.Any]], typing.Mapping[str, typing.Any]]] = None, asset_account: str = 'Assets:Bank:Checking', entity: str = 'personal') -> typing.Dict[str, typing.Any] - Batch-ingest StatementParser records with optional classifier and single atomic write.
  - updateCategory(self, tx_id: str, category: str, contra_account: str, tax_meta: typing.Optional[typing.Mapping[str, typing.Any]] = None, entity: str = '') -> typing.Optional[typing.Dict[str, typing.Any]] - Update category, contra account leg, and tax_meta for a recorded tx_id.
  - reconcileTransfers(self, window_days: int = 5, dry_run: bool = False) -> typing.Dict[str, typing.Any] - Match cross-account internal transfers and reclassify contra legs.
  - trialBalance(self, currency: str = '', entity: str = '', year: typing.Optional[int] = None) -> typing.Dict[str, typing.Any] - Compute currency-isolated account debits, credits, and zero-cent balance proof.
  - verifyIntegrity(self) -> typing.Dict[str, typing.Any] - Audit every JSONL line, entry_id/tx_id uniqueness, and trial-balance parity.

### finance/lib/python/mxy/finance/MetafinServer.py (510 lines, 21,198 bytes | Test: OK (finance/tests/python/mxy/finance/TestMetafinServer.py))

- Summary: Multi-role BorgWebServer portal on port 7708 for mxy.finance.
- WMC Imports: mxy.core (web)
- Class MetafinServer - Serves Metafin SPA, RBAC JSON APIs, and Borg endpoints on port 7708.
  - __init__(self, paths: typing.Optional[Paths] = None, blob_store: typing.Optional[web.BlobStoreAdapter] = None, auth: typing.Optional[web.OidcAndMagicLinkAuth] = None, policy: typing.Optional[web.RolePolicyEngine] = None, secret_key: str = '', version: str = '1.0.0', build_timestamp: str = '', enable_bridge: bool = False, cli_runner: typing.Optional[typing.Callable[..., typing.Any]] = None, clock_fn: typing.Callable[[], float] = time.time) -> None - Bind Metafin domain engines, RBAC policy, auth, and BorgWebServer.
  - buildPolicy(user_roles: typing.Optional[typing.Mapping[str, typing.Sequence[str]]] = None) -> web.RolePolicyEngine - Construct union RBAC policy across public, advisor, family, root.
  - buildActions(self) -> typing.List[typing.Dict[str, typing.Any]] - Build root-scoped declarative Borg /actionz descriptors for metafin.
  - resolveHostPort(cls, host: str = '', port: typing.Optional[int] = None, environ: typing.Optional[typing.Mapping[str, str]] = None) -> typing.Tuple[str, int] - Resolve local 127.0.0.1:7708 default while honoring Cloud Run PORT env.
  - fromEnv(cls, paths: typing.Optional[Paths] = None, environ: typing.Optional[typing.Mapping[str, str]] = None, auto_stage: bool = True, cli_runner: typing.Optional[typing.Callable[..., typing.Any]] = None) -> 'MetafinServer' - Build MetafinServer from environment variables and optionally stage bundles.
  - stageBundles(self, staging_dir: typing.Optional[pathlib.Path] = None, version: str = '1.0.0') -> typing.Dict[str, typing.Any] - Compile public demo, advisor CPA packs, and family catalog bundles.
  - authenticate(self, headers: typing.Optional[typing.Mapping[str, str]] = None, query_params: typing.Optional[typing.Mapping[str, typing.Any]] = None) -> typing.Dict[str, typing.Any] - Authenticate request headers or query tokens into union RBAC claims.
  - dispatchRequest(self, method: str, raw_target: str, headers: typing.Optional[typing.Mapping[str, str]] = None, body: bytes = b'') -> typing.Tuple[int, typing.Dict[str, str], typing.Iterator[bytes]] - Route /api/* JSON endpoints and delegate Borg + SPA assets to BorgWebServer.
  - createHttpServer(self, host: str = '127.0.0.1', port: int = DEFAULT_PORT, bind_activate: bool = True) -> http.server.ThreadingHTTPServer - Create a ThreadingHTTPServer bound to MetafinServer.dispatchRequest.

### finance/lib/python/mxy/finance/MonteCarloSim.py (322 lines, 12,593 bytes | Test: OK (finance/tests/python/mxy/finance/TestMonteCarloSim.py))

- Summary: Seeded pure-Python 50-year stochastic cash-flow and tax Monte Carlo engine.
- Class MonteCarloSim - Simulates 50-year multi-bucket returns, inflation, withdrawals, and taxes.
  - __init__(self, clock_fn: typing.Callable[[], float] = time.perf_counter) -> None - Bind high-resolution clock seam for sub-150ms latency telemetry.
  - defaultParams(cls) -> typing.Dict[str, typing.Any] - Return baseline 50-year three-bucket household simulation parameters.
  - validateParams(cls, raw: typing.Optional[typing.Mapping[str, typing.Any]] = None) -> typing.Dict[str, typing.Any] - Validate and normalize Monte Carlo simulation inputs with safe bounds.
  - percentileCents(sorted_vals: typing.Sequence[int], q: float) -> int - Compute linearly interpolated integer-cent quantile on sorted values.
  - runSim(self, params: typing.Optional[typing.Mapping[str, typing.Any]] = None) -> typing.Dict[str, typing.Any] - Run seeded 50-year simulation and return P10/P50/P90 trajectories.
  - compareScenarios(self, scenarios: typing.Mapping[str, typing.Mapping[str, typing.Any]]) -> typing.Dict[str, typing.Any] - Run named parameter scenarios and summarize survival and terminal medians.

### finance/lib/python/mxy/finance/Paths.py (178 lines, 6,469 bytes | Test: OK (finance/tests/python/mxy/finance/TestPaths.py))

- Summary: Zero-CWD workspace and ledger path resolver for mxy.finance.
- WMC Imports: mxy.core (workspace)
- Class Paths - Resolves metafin directories, local profiles, ledgers, and reports.
  - __init__(self, projects_root: typing.Optional[str | pathlib.Path] = None, data_dir: typing.Optional[str | pathlib.Path] = None, profile: typing.Optional[str] = None, environ: typing.Optional[typing.Mapping[str, str]] = None) -> None - Initialize workspace, metafin data root, and optional profile.
  - dataDir(self, rel: str = '') -> pathlib.Path - Return active finance/data directory or contained child path.
  - localDir(self, rel: str = '', profile: typing.Optional[str] = None) -> pathlib.Path - Return finance/data/local (or profile subdir) and child path.
  - docsDir(self, rel: str = '') -> pathlib.Path - Return finance/docs governance directory or contained child path.
  - binDir(self, rel: str = '') -> pathlib.Path - Return finance/bin executable CLI directory or contained path.
  - webDir(self, rel: str = '') -> pathlib.Path - Return finance/web SPA static directory or contained child path.
  - ledgerDir(self, rel: str = '', profile: typing.Optional[str] = None) -> pathlib.Path - Resolve ledger dir preferring data/local/{profile}/ledger, else data/ledger.
  - reportsDir(self, rel: str = '') -> pathlib.Path - Return finance/data/reports directory or contained child path.
  - portalDir(self, rel: str = '') -> pathlib.Path - Return finance/data/portal staged bundle directory or child path.
  - demoDir(self, rel: str = '') -> pathlib.Path - Return finance/data/demo synthetic fixture directory or path.
  - journalPath(self, profile: typing.Optional[str] = None) -> pathlib.Path - Return canonical double-entry JSONL journal path in ledgerDir.
  - overridesPath(self, profile: typing.Optional[str] = None) -> pathlib.Path - Return human category-override lock JSON path inside ledgerDir.
  - formatRel(self, path: str | pathlib.Path) -> str - Format path relative to projects_root when contained inside it.

### finance/lib/python/mxy/finance/PortalPublisher.py (417 lines, 15,672 bytes | Test: OK (finance/tests/python/mxy/finance/TestPortalPublisher.py))

- Summary: Role-scoped portal bundle stager and Cloud Run publisher for mxy.finance.
- WMC Imports: mxy.core (web), mxy.core (workspace)
- Class PortalPublisher - Composes common.web stager and Cloud Run deployer for Metafin artifacts.
  - __init__(self, paths: typing.Optional[Paths] = None, ledger: typing.Optional[LedgerStore] = None, compiler: typing.Optional[TaxRollupCompiler] = None, exporter: typing.Optional[ReportExporter] = None, simulator: typing.Optional[MonteCarloSim] = None, command_runner: typing.Optional[typing.Callable[[typing.List[str]], typing.Tuple[int, str, str]]] = None, clock_fn: typing.Callable[[], float] = time.time) -> None - Bind Paths, Metafin domain collaborators, and common.web seams.
  - demoEntries() -> typing.List[typing.Dict[str, typing.Any]] - Build sanitized zero-PII synthetic double-entry rows for public views.
  - buildSpecs(self, year: typing.Optional[int] = None, source_dir: typing.Optional[pathlib.Path] = None) -> typing.Tuple[typing.List[typing.Dict[str, typing.Any]], typing.Dict[str, pathlib.Path]] - Materialize role-scoped JSON, CSV, Markdown, and HTML5 sources.
  - stageBundles(self, staging_dir: typing.Optional[pathlib.Path] = None, version: str = '1.0.0', year: typing.Optional[int] = None) -> typing.Dict[str, typing.Any] - Compile sources and stage role-partitioned portal catalog bundles.
  - publishBundles(self, target_uri: typing.Optional[str | pathlib.Path] = None, staging_dir: typing.Optional[pathlib.Path] = None, version: str = '1.0.0', year: typing.Optional[int] = None, gcp_project: str = '', gcloud_account: str = '', dry_run: bool = True) -> typing.Dict[str, typing.Any] - Stage and publish Metafin RBAC bundles to local disk or GCS rsync.
  - planCloudDeploy(self, gcp_project: str = 'metafin-portal-prod', bucket_uri: str = 'gs://metafin-portal-bundles', service_name: str = 'metafin-portal', region: str = 'us-west1', gcloud_account: str = '', auth_secret: str = 'configure-in-secret-manager') -> typing.Dict[str, typing.Any] - Build idempotent Cloud Run provisioning and redacted deploy plan.

### finance/lib/python/mxy/finance/ReportExporter.py (424 lines, 18,385 bytes | Test: OK (finance/tests/python/mxy/finance/TestReportExporter.py))

- Summary: Accountant-ready CSV, Markdown, and print-ready HTML5 worksheet exporter.
- WMC Imports: mxy.core (workspace)
- Class ReportExporter - Exports currency-isolated CSV, Markdown, and HTML5 tax and P&L worksheets.
  - __init__(self, paths: typing.Optional[Paths] = None, ledger: typing.Optional[LedgerStore] = None, compiler: typing.Optional[TaxRollupCompiler] = None, html_renderer: typing.Optional[ReportHtmlRenderer] = None) -> None - Bind Paths, LedgerStore, TaxRollupCompiler, and HTML renderer.
  - formatDollars(cents: int) -> str - Format signed integer cents as exact two-decimal string without floats.
  - compileTrial(self, entries: typing.Optional[typing.Sequence[typing.Mapping[str, typing.Any]]] = None, year: typing.Optional[int] = None) -> typing.Dict[str, typing.Any] - Compute currency-isolated trial balance from entries or ledger.
  - renderTrialCsv(self, trial_balance: typing.Mapping[str, typing.Any], currency: str = 'CAD') -> str - Render one currency-isolated Trial Balance CSV with proof row.
  - renderPnlCsv(self, pnl: typing.Mapping[str, typing.Any]) -> str - Render currency-isolated Profit and Loss CSV with proof row.
  - renderTaxCsv(self, sheet: typing.Mapping[str, typing.Any]) -> str - Render CRA T2125/GIFI S125 or IRS Schedule C CSV with proof.
  - renderMarkdown(self, rollup: typing.Mapping[str, typing.Any], trial_balance: typing.Mapping[str, typing.Any]) -> str - Render standalone zero-backtick Markdown accountant worksheet pack.
  - renderHtml(self, rollup: typing.Mapping[str, typing.Any], trial_balance: typing.Mapping[str, typing.Any]) -> str - Render standalone zero-backtick, print-ready HTML5 accountant report.
  - exportAll(self, year: typing.Optional[int] = None, out_dir: typing.Optional[str | pathlib.Path] = None, smb_entity: str = 'smb', entries: typing.Optional[typing.Sequence[typing.Mapping[str, typing.Any]]] = None) -> typing.Dict[str, pathlib.Path] - Materialize UTF-8 CSV, Markdown, and HTML5 worksheets atomically.

### finance/lib/python/mxy/finance/ReportHtmlRenderer.py (248 lines, 10,029 bytes | Test: OK (finance/tests/python/mxy/finance/TestReportHtmlRenderer.py))

- Summary: Print-ready standalone HTML5 accountant worksheet renderer for mxy.finance.
- Class ReportHtmlRenderer - Renders currency-isolated P&L, CRA/IRS tax, and trial balance HTML5 packs.
  - __init__(self, format_dollars: typing.Optional[typing.Callable[[int], str]] = None) -> None - Bind exact integer-cent dollar formatter callable.
  - formatDollars(cents: int) -> str - Format signed integer cents as exact two-decimal string.
  - renderPnlSection(self, rollup: typing.Mapping[str, typing.Any]) -> str - Render CAD and USD Profit and Loss HTML table section.
  - renderTaxSection(self, heading: str, sheet: typing.Mapping[str, typing.Any], has_gifi: bool = False) -> str - Render CRA T2125 or IRS Schedule C HTML table with proof row.
  - renderTrialSection(self, trial_balance: typing.Mapping[str, typing.Any]) -> str - Render CAD and USD currency-isolated trial balance HTML tables.
  - renderDocument(self, rollup: typing.Mapping[str, typing.Any], trial_balance: typing.Mapping[str, typing.Any]) -> str - Render standalone zero-backtick, print-ready HTML5 accountant report.

### finance/lib/python/mxy/finance/StatementParser.py (457 lines, 19,119 bytes | Test: OK (finance/tests/python/mxy/finance/TestStatementParser.py))

- Summary: SHA-256 deduplicated CSV, OFX/QFX, text-PDF, and receipt parser for metafin.
- WMC Imports: mxy.core (pdf)
- Class StatementParser - Parses CSV, OFX/QFX, and text-PDF statements plus OCR receipt payloads.
  - __init__(self, pdf_reader_fn: typing.Optional[typing.Callable[[bytes], typing.Sequence[str]]] = None, receipt_extractor: typing.Optional[typing.Callable[[typing.Any], typing.Mapping[str, typing.Any]]] = None) -> None - Bind optional PDF text reader and multimodal/OCR receipt extractor seams.
  - computeSha256(data: bytes | str) -> str - Compute lowercase 64-hex SHA-256 digest for raw bytes or UTF-8 text.
  - parseAmountCents(raw: typing.Any) -> int - Parse exact decimal currency text or integer string into signed cents.
  - parseDateIso(raw: str) -> str - Normalize ISO, North American, or OFX DTPOSTED date string to YYYY-MM-DD.
  - parseCsv(self, content: str | bytes, account_id: str = 'checking', currency: str = 'CAD', source_name: str = 'statement.csv', seen_ids: typing.Optional[typing.Set[str]] = None) -> typing.Dict[str, typing.Any] - Parse bank or credit-card CSV text into deduplicated integer-cent records.
  - parseOfx(self, content: str | bytes, account_id: str = '', currency: str = '', source_name: str = 'statement.ofx', seen_ids: typing.Optional[typing.Set[str]] = None) -> typing.Dict[str, typing.Any] - Parse OFX 1.x SGML or OFX/QFX 2.x XML STMTTRN blocks into canonical records.
  - parsePdfText(self, pages_text: typing.Sequence[str], account_id: str = 'statement_pdf', currency: str = 'CAD', source_name: str = 'statement.pdf', source_sha256: str = '', seen_ids: typing.Optional[typing.Set[str]] = None) -> typing.Dict[str, typing.Any] - Parse extracted PDF page text lines or flag needs_ocr on blank image scans.
  - parsePdfBytes(self, pdf_bytes: bytes, account_id: str = 'statement_pdf', currency: str = 'CAD', source_name: str = 'statement.pdf', seen_ids: typing.Optional[typing.Set[str]] = None) -> typing.Dict[str, typing.Any] - Extract PDF pages via reader seam and parse transactions with SHA-256 digest.
  - parseFile(self, file_path: str | pathlib.Path, account_id: str = 'default', currency: str = 'CAD', seen_ids: typing.Optional[typing.Set[str]] = None) -> typing.Dict[str, typing.Any] - Dispatch .csv, .ofx/.qfx, or .pdf statement file into canonical records.
  - extractReceipt(self, payload: typing.Any, default_currency: str = 'CAD', source_name: str = 'receipt') -> typing.Dict[str, typing.Any] - Normalize a structured or extractor-derived receipt with integer-cent checks.

### finance/lib/python/mxy/finance/TaxRollupCompiler.py (419 lines, 17,513 bytes | Test: OK (finance/tests/python/mxy/finance/TestTaxRollupCompiler.py))

- Summary: Currency-isolated P&L plus Canadian CRA T2125/GIFI and US IRS Schedule C compiler.
- WMC Imports: mxy.core (workspace)
- Class TaxRollupCompiler - Compiles currency-isolated P&L and statutory CRA/IRS worksheets with proofs.
  - __init__(self, paths: typing.Optional[Paths] = None, ledger: typing.Optional[LedgerStore] = None) -> None - Bind Paths and LedgerStore collaborator for journal queries.
  - compilePnl(self, entries: typing.Optional[typing.Sequence[typing.Mapping[str, typing.Any]]] = None, currency: str = 'CAD', entity: str = '', year: typing.Optional[int] = None) -> typing.Dict[str, typing.Any] - Compile currency-isolated income, expense, ITC, and transfer P&L statement.
  - compileCraT2125(self, entries: typing.Optional[typing.Sequence[typing.Mapping[str, typing.Any]]] = None, year: typing.Optional[int] = None, entity: str = 'smb', currency: str = 'CAD') -> typing.Dict[str, typing.Any] - Compile Canadian CRA Form T2125 and Corporate T2 Schedule 125 GIFI worksheet.
  - compileIrsSchedC(self, entries: typing.Optional[typing.Sequence[typing.Mapping[str, typing.Any]]] = None, year: typing.Optional[int] = None, entity: str = 'smb', currency: str = 'USD') -> typing.Dict[str, typing.Any] - Compile US IRS Form 1040 Schedule C sole-proprietor income/expense worksheet.
  - compileAll(self, entries: typing.Optional[typing.Sequence[typing.Mapping[str, typing.Any]]] = None, year: typing.Optional[int] = None, smb_entity: str = 'smb') -> typing.Dict[str, typing.Any] - Compile CAD/USD P&L summaries alongside CRA T2125 and IRS Schedule C.
  - writeReports(self, year: typing.Optional[int] = None, out_dir: typing.Optional[str | pathlib.Path] = None, smb_entity: str = 'smb') -> typing.Dict[str, pathlib.Path] - Materialize P&L, CRA T2125, and IRS Schedule C JSON atomically.
  - exportReports(self, year: typing.Optional[int] = None, out_dir: typing.Optional[str | pathlib.Path] = None, smb_entity: str = 'smb') -> typing.Dict[str, pathlib.Path] - Materialize JSON rollups plus CSV, Markdown, and HTML5 packs.

### finance/lib/python/mxy/finance/TransferReconciler.py (295 lines, 12,174 bytes | Test: OK (finance/tests/python/mxy/finance/TestTransferReconciler.py))

- Summary: Cross-account internal transfer matcher and P&L double-count guard.
- Class TransferReconciler - Pairs cross-account bank and credit-card legs into neutral transfers.
  - __init__(self, paths: typing.Optional[Paths] = None, ledger: typing.Optional[LedgerStore] = None, categorizer: typing.Optional[CategoryEngine] = None, window_days: int = 5) -> None - Bind Paths, LedgerStore, CategoryEngine, and settlement window days.
  - extractBankLeg(cls, entry: typing.Mapping[str, typing.Any]) -> typing.Optional[typing.Dict[str, typing.Any]] - Extract signed bank or card leg from a non-adjustment 2-leg entry.
  - isHumanLocked(self, entry: typing.Mapping[str, typing.Any], overrides: typing.Optional[typing.Mapping[str, typing.Any]] = None) -> bool - Return True when a human override locks entry to a non-transfer category.
  - matchTransfers(self, entries: typing.Optional[typing.Sequence[typing.Mapping[str, typing.Any]]] = None, window_days: typing.Optional[int] = None, overrides: typing.Optional[typing.Mapping[str, typing.Any]] = None) -> typing.List[typing.Dict[str, typing.Any]] - Match opposite-sign, same-currency, equal-cent legs across accounts.
  - reconcileLedger(self, window_days: typing.Optional[int] = None, dry_run: bool = False) -> typing.Dict[str, typing.Any] - Match cross-account transfers and reclassify paired contra legs atomically.
