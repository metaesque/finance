# finance CLI & Make Target Reference

Auto-generated Zero-CWD CLI and Make target index for finance.

## 1. Make Targets

- **make -C finance serve** - Serve Metafin Borg portal locally on http://127.0.0.1:7708
- **make -C finance stage** - Compile tax rollups and stage role-scoped Metafin portal bundles
- **make -C finance export** - Export JSON, UTF-8 CSV, Markdown, and HTML5 accountant worksheets
- **make -C finance demo** - Seed synthetic CAD/USD statements, reconcile, export CPA pack, and stage
- **make -C finance reports** - Export JSON, UTF-8 CSV, Markdown, and HTML5 accountant worksheets
- **make -C finance reconcile** - Match and reclassify cross-account bank and card internal transfers
- **make -C finance publish-dry** - Stage RBAC portal catalog and validate dry-run publish plan
- **make -C finance verify** - Verify double-entry balance, zero-cent CRA/IRS proofs, and 150ms sim
- **Inherited (.Makefile.inherit):** help, test, index, bundle, bundle-dl, bundle-tests, scan, build, version-check, release-preflight, clean-temp, clean

## 2. CLI Entrypoints (bin/)

### finance/bin/finance_cli.py

- **Summary:** Zero-CWD CLI for Metafin ingestion, reconciliation, CPA exports, and publishing.
- **Invoke:** python3 finance/bin/finance_cli.py
- **Options:**
  - --projects-root - Optional override for workspace projects root directory.
  - --data-dir - Optional override for finance/data directory.
  - statement_file - Path to .csv, .ofx, .qfx, or .pdf file.
  - --account - Ledger asset/liability account.
  - --account-id - Statement account slug.
  - --currency - Statement currency.
  - --entity - Default entity slug.
  - --window-days - Settlement window in days.
  - --dry-run - Preview pairs without writing.
  - --year - Optional 4-digit tax year.
  - --out-dir - Optional output directory override.
  - --seed - Deterministic PRNG seed.
  - --paths - Stochastic trajectory count.
  - --horizon - Projection horizon in years.
  - --version - Bundle version tag.
  - --target - Destination directory or gs:// URI.
  - --gcp-project - Optional GCP project.
  - --gcloud-account - Optional gcloud operator email.
- **Subcommands:**
  - **ingest** - Ingest CSV, OFX/QFX, or text-PDF statement.
  - **reconcile** - Match and reclassify cross-account transfers.
  - **rollup** - Compile CAD/USD P&L, CRA T2125, and IRS Sched C JSON.
  - **reports** - Export JSON, CSV, Markdown, and HTML5 CPA worksheets.
  - **simulate** - Run seeded 50-year Monte Carlo projection.
  - **stage** - Compile views and stage RBAC portal bundles.
  - **publish** - Stage and publish RBAC portal bundles.
  - **demo** - Synthesize CAD/USD demo statements, export, and stage.
  - **verify** - Verify double-entry parity, tax proofs, and sim speed.

### finance/bin/serve_finance.py

- **Summary:** Zero-CWD HTTP server entrypoint for Metafin Borg portal on port 7708.
- **Invoke:** python3 finance/bin/serve_finance.py
- **Options:**
  - --projects-root - Optional projects root override.
  - --data-dir - Optional finance/data directory override.
  - --host - Bind host (defaults to 127.0.0.1 or 0.0.0.0 on Cloud Run).
  - --port - Bind port (defaults to PORT env or 7708).
  - --version - Service version string.
  - --enable-bridge - Enable local GemX loopback bridge.
  - --no-auto-stage - Skip automatic bundle staging on startup.
