# metafin Changelog

All notable architectural, CLI, verification, and hygiene changes to metafin.

## 2026-12-18 - Sprint SWEEP-METAFIN

- **ReportExporter Decomposition:** Extracted standalone print-ready HTML5 and
  CSS accountant report rendering from 648-line ReportExporter.py into new
  collaborator metafin/lib/python/wmc/metafin/ReportHtmlRenderer.py with 1:1
  TestReportHtmlRenderer.py, reducing ReportExporter.py below 350 lines while
  preserving public method signatures and zero compatibility shims.
- **Default-Deny Data Gitignore Guard:** Hardened metafin/.gitignore and
  metafin/data/.gitignore to default-deny all files under metafin/data/ while
  allowlisting only data/.gitignore and synthetic data/demo/*.csv fixtures
  ahead of public Apache-2.0 metaesque/metafin extraction.
- **TextTable CLI Reports and Output Receipts:** Decomposed buildParser in
  metafin/bin/metafin_cli.py below 65 lines, upgraded reconcile, rollup,
  reports, simulate, and verify to render 80-column wmc.common.log.TextTable
  summaries with dollar-sign cell truncation, and added canonical Output:
  rel_path workspace-relative receipts on every file-writing subcommand.
- **Single-SUT Lock and Slow-Test Optimization:** Enabled
  style.single_sut_tests in metafin/project.json and refactored all 11 test
  suites to strict test_{method} / test_{method}_{1word} naming with zero
  multi-method _and_ names. Baseline suite ran 58 tests in 0.643s (top slowest
  tests: 178ms, 159ms, 107ms, 79ms, 70ms, 42ms, 28ms, 25ms); hoisted shared
  setUpClass ledger/staging fixtures and injected bounded-path Monte Carlo
  collaborators on non-benchmark portal and behavioral tests while keeping one
  full 500-path x 50-year < 150ms speed proof.
