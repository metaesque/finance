#!/usr/bin/env python3
"""Zero-CWD CLI for Metafin ingestion, reconciliation, CPA exports, and publishing."""

import argparse
import pathlib
import sys
import typing

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[1]
PROJECTS_ROOT = PROJECT_ROOT.parent
for _lib in (
    PROJECT_ROOT / "lib" / "python",
    PROJECTS_ROOT / "core" / "lib" / "python",
):
    if str(_lib) not in sys.path:
        sys.path.insert(0, str(_lib))

from mxy import finance  # CategoryEngine, LedgerStore, MonteCarloSim, Paths, PortalPublisher, StatementParser, TaxRollupCompiler
from mxy.core import log  # TextTable
from mxy.core import workspace  # AtomicFileWriter


def _addSharedArgs(sub: argparse.ArgumentParser) -> None:
    """Attach zero-CWD workspace root and data-dir override arguments."""
    sub.add_argument(
        "--projects-root",
        default=None,
        help="Optional override for workspace projects root directory.",
    )
    sub.add_argument(
        "--data-dir",
        default=None,
        help="Optional override for finance/data directory.",
    )

def _addCoreCommands(subs: argparse._SubParsersAction) -> None:
    """Register ingest, reconcile, rollup, reports, and simulate parsers."""
    ing = subs.add_parser("ingest", help="Ingest CSV, OFX/QFX, or text-PDF statement.")
    _addSharedArgs(ing)
    ing.add_argument("statement_file", help="Path to .csv, .ofx, .qfx, or .pdf file.")
    ing.add_argument("--account", default="Assets:Bank:Checking", help="Ledger asset/liability account.")
    ing.add_argument("--account-id", default="checking", help="Statement account slug.")
    ing.add_argument("--currency", default="CAD", choices=("CAD", "USD"), help="Statement currency.")
    ing.add_argument("--entity", default="smb", help="Default entity slug.")

    rec = subs.add_parser("reconcile", help="Match and reclassify cross-account transfers.")
    _addSharedArgs(rec)
    rec.add_argument("--window-days", type=int, default=5, help="Settlement window in days.")
    rec.add_argument("--dry-run", action="store_true", help="Preview pairs without writing.")

    rol = subs.add_parser("rollup", help="Compile CAD/USD P&L, CRA T2125, and IRS Sched C JSON.")
    _addSharedArgs(rol)
    rol.add_argument("--year", type=int, default=None, help="Optional 4-digit tax year.")

    rep = subs.add_parser("reports", help="Export JSON, CSV, Markdown, and HTML5 CPA worksheets.")
    _addSharedArgs(rep)
    rep.add_argument("--year", type=int, default=None, help="Optional 4-digit tax year.")
    rep.add_argument("--entity", default="smb", help="Business entity slug for schedules.")
    rep.add_argument("--out-dir", default=None, help="Optional output directory override.")

    sim = subs.add_parser("simulate", help="Run seeded 50-year Monte Carlo projection.")
    _addSharedArgs(sim)
    sim.add_argument("--seed", type=int, default=20261206, help="Deterministic PRNG seed.")
    sim.add_argument("--paths", type=int, default=500, help="Stochastic trajectory count.")
    sim.add_argument("--horizon", type=int, default=50, help="Projection horizon in years.")


def _addPortalCommands(subs: argparse._SubParsersAction) -> None:
    """Register stage, publish, demo, and verify subcommand parsers."""
    stg = subs.add_parser("stage", help="Compile views and stage RBAC portal bundles.")
    _addSharedArgs(stg)
    stg.add_argument("--version", default="1.0.0", help="Bundle version tag.")

    pub = subs.add_parser("publish", help="Stage and publish RBAC portal bundles.")
    _addSharedArgs(pub)
    pub.add_argument("--target", default=None, help="Destination directory or gs:// URI.")
    pub.add_argument("--version", default="1.0.0", help="Bundle version tag.")
    pub.add_argument("--year", type=int, default=None, help="Optional tax year filter.")
    pub.add_argument("--gcp-project", default="", help="Optional GCP project.")
    pub.add_argument("--gcloud-account", default="", help="Optional gcloud operator email.")
    pub.add_argument("--dry-run", action="store_true", help="Validate sync plan only.")

    dem = subs.add_parser("demo", help="Synthesize CAD/USD demo statements, export, and stage.")
    _addSharedArgs(dem)

    ver = subs.add_parser("verify", help="Verify double-entry parity, tax proofs, and sim speed.")
    _addSharedArgs(ver)


def _printTable(
    title: str,
    columns: typing.Sequence[typing.Tuple[str, str, int, str]],
    rows: typing.Sequence[typing.Mapping[str, typing.Any]],
) -> None:
    """Render an aligned 80-column TextTable with '$' cell truncation."""
    col_specs = [
        {"key": key, "label": label, "width": width, "align": align}
        for key, label, width, align in columns
    ]
    table = log.TextTable(
        columns=col_specs,
        title=title,
        max_width=80,
        truncate_marker="$",
    )
    print(table.render(rows))


def _emitOutput(paths: finance.Paths, target: str | pathlib.Path) -> None:
    """Emit canonical workspace-relative Output receipt for a written file."""
    print(f"Output: {paths.formatRel(target)}")


def _seedDemoCsvs(
    paths: finance.Paths,
) -> typing.Tuple[pathlib.Path, pathlib.Path, pathlib.Path]:
    """Write synthetic CAD/USD demo CSV statements into finance/data/demo."""
    cad_csv = paths.demoDir("demo_cad_checking.csv")
    visa_csv = paths.demoDir("demo_cad_visa.csv")
    usd_csv = paths.demoDir("demo_usd_card.csv")
    writer = workspace.AtomicFileWriter
    writer.write_text_atomic(
        cad_csv,
        "Date,Description,Amount\n"
        "2026-02-15,Client Advisory Retainer,24000.00\n"
        "2026-03-01,Starlink Internet,-157.50\n"
        "2026-04-10,Stringam LLP Legal,-1800.00\n"
        "2026-05-19,Calgary Bistro Client Lunch,-115.01\n"
        "2026-06-10,Online Bill Pay Visa,-650.00\n"
        "2026-07-12,Safeway Groceries,-340.00\n",
    )
    writer.write_text_atomic(
        visa_csv,
        "Date,Description,Amount\n"
        "2026-06-04,Petro-Canada Fuel,-92.40\n"
        "2026-06-12,Payment Thank You,650.00\n",
    )
    writer.write_text_atomic(
        usd_csv,
        "Date,Description,Amount\n"
        "2026-03-18,US Consulting Invoice,14500.00\n"
        "2026-04-22,AWS Cloud Cluster,-420.00\n"
        "2026-05-28,Austin Steakhouse Client Meal,-95.01\n"
        "2026-06-15,GitHub Pro Subscription,-48.00\n",
    )
    return cad_csv, visa_csv, usd_csv

def buildParser() -> argparse.ArgumentParser:
    """Build command-line argument parser for finance_cli.py."""
    parser = argparse.ArgumentParser(
        prog="finance_cli.py",
        description=(
            "Ingest statements, reconcile transfers, export CPA worksheets, "
            "and publish bundles."
        ),
    )
    subs = parser.add_subparsers(dest="subcommand")
    _addCoreCommands(subs)
    _addPortalCommands(subs)
    return parser


def _makePaths(args: argparse.Namespace) -> finance.Paths:
    """Instantiate Paths strictly from CLI flags without Path.cwd()."""
    return finance.Paths(
        projects_root=args.projects_root, data_dir=args.data_dir
    )


def _runIngest(args: argparse.Namespace, paths: finance.Paths) -> int:
    """Parse statement file, classify rows, and append balanced entries."""
    parser = finance.StatementParser()
    ledger = finance.LedgerStore(paths=paths)
    cat = finance.CategoryEngine(paths=paths)
    src_path = pathlib.Path(args.statement_file).expanduser().resolve()
    parsed = parser.parseFile(
        src_path,
        account_id=args.account_id,
        currency=args.currency,
        seen_ids=ledger.knownTxIds(),
    )
    if parsed["needs_ocr"]:
        print(
            f"OCR required (zero text extracted) -> {paths.formatRel(src_path)}"
        )
        return 2
    res = ledger.ingestTransactions(
        parsed["transactions"],
        classify_fn=cat.classifyTx,
        asset_account=args.account,
        entity=args.entity,
    )
    skipped = parsed["duplicates_skipped"] + res["duplicates"]
    print(
        f"Ingested {res['recorded']} tx ({skipped} skipped) "
        f"-> {paths.formatRel(ledger.journal_path)}"
    )
    _emitOutput(paths, ledger.journal_path)
    return 0


def _runReconcile(args: argparse.Namespace, paths: finance.Paths) -> int:
    """Detect and reclassify cross-account internal transfers in the ledger."""
    ledger = finance.LedgerStore(paths=paths)
    res = ledger.reconcileTransfers(
        window_days=args.window_days, dry_run=args.dry_run
    )
    mode = "dry-run" if res["dry_run"] else "applied"
    _printTable(
        "Metafin Transfer Reconciliation",
        (
            ("metric", "Metric", 26, "left"),
            ("value", "Value", 48, "right"),
        ),
        (
            {"metric": "mode", "value": mode},
            {"metric": "matched_pairs", "value": res["matched_pairs"]},
            {"metric": "reclassified_entries", "value": res["reclassified_entries"]},
            {"metric": "clearing_net_cents", "value": f"{res['clearing_net_cents']}c"},
            {"metric": "journal", "value": paths.formatRel(ledger.journal_path)},
        ),
    )
    print(
        f"Reconciled {res['matched_pairs']} transfer pair(s) "
        f"({res['reclassified_entries']} entries {mode}, "
        f"clearing_net={res['clearing_net_cents']}c) "
        f"-> {paths.formatRel(ledger.journal_path)}"
    )
    if not res["dry_run"]:
        _emitOutput(paths, ledger.journal_path)
    return 0


def _runRollup(args: argparse.Namespace, paths: finance.Paths) -> int:
    """Materialize CAD/USD P&L plus CRA T2125 and IRS Schedule C JSON."""
    compiler = finance.TaxRollupCompiler(paths=paths)
    written = compiler.writeReports(year=args.year)
    rows = [
        {"artifact": key, "status": "OK", "path": paths.formatRel(out_path)}
        for key, out_path in written.items()
    ]
    _printTable(
        "Metafin Tax Rollup Artifacts",
        (
            ("artifact", "Artifact", 22, "left"),
            ("status", "Status", 8, "left"),
            ("path", "Output Path", 46, "left"),
        ),
        rows,
    )
    for key, out_path in written.items():
        print(f"Compiled {key} -> {paths.formatRel(out_path)}")
        _emitOutput(paths, out_path)
    return 0


def _runReports(args: argparse.Namespace, paths: finance.Paths) -> int:
    """Export JSON rollups alongside UTF-8 CSV, Markdown, and HTML5 packs."""
    compiler = finance.TaxRollupCompiler(paths=paths)
    written = compiler.exportReports(
        year=args.year, out_dir=args.out_dir, smb_entity=args.entity
    )
    rows = [
        {
            "report": key,
            "fmt": out_path.suffix.lstrip(".").upper() or "FILE",
            "path": paths.formatRel(out_path),
        }
        for key, out_path in written.items()
    ]
    _printTable(
        "Metafin Accountant Worksheet Exports",
        (
            ("report", "Report", 24, "left"),
            ("fmt", "Format", 6, "left"),
            ("path", "Output Path", 46, "left"),
        ),
        rows,
    )
    for key, out_path in written.items():
        print(f"Exported {key} -> {paths.formatRel(out_path)}")
        _emitOutput(paths, out_path)
    return 0


def _runSimulate(args: argparse.Namespace, paths: finance.Paths) -> int:
    """Execute 50-year Monte Carlo simulation and persist report JSON."""
    sim = finance.MonteCarloSim()
    result = sim.runSim(
        {"seed": args.seed, "paths": args.paths, "horizon_years": args.horizon}
    )
    out_path = paths.reportsDir("monte_carlo_50y.json")
    workspace.AtomicFileWriter.write_json_atomic(out_path, result, indent=2)
    rows = [
        {"metric": "seed", "value": result.get("seed", args.seed)},
        {"metric": "paths", "value": result["paths"]},
        {"metric": "horizon_years", "value": result["horizon_years"]},
        {"metric": "survival_rate", "value": f"{result['survival_rate']:.1%}"},
        {"metric": "elapsed_ms", "value": f"{result['elapsed_ms']}ms"},
        {"metric": "output", "value": paths.formatRel(out_path)},
    ]
    _printTable(
        "Metafin Monte Carlo Projection",
        (
            ("metric", "Metric", 22, "left"),
            ("value", "Value", 52, "right"),
        ),
        rows,
    )
    print(
        f"Simulated {result['paths']}x{result['horizon_years']}y "
        f"(survival={result['survival_rate']:.1%}, {result['elapsed_ms']}ms) "
        f"-> {paths.formatRel(out_path)}"
    )
    _emitOutput(paths, out_path)
    return 0


def _runStage(args: argparse.Namespace, paths: finance.Paths) -> int:
    """Stage role-partitioned portal artifacts and print workspace receipts."""
    pub = finance.PortalPublisher(paths=paths)
    res = pub.stageBundles(version=getattr(args, "version", "1.0.0"))
    for label, key in (
        ("public bundle", "public_bundle"),
        ("advisor bundle", "advisor_bundle"),
        ("family bundle", "family_bundle"),
    ):
        print(f"Staged {label} -> {paths.formatRel(res[key])}")
        _emitOutput(paths, res[key])
    print(
        f"Staged portal catalog ({res['artifact_count']} artifacts) "
        f"-> {paths.formatRel(res['catalog_path'])}"
    )
    _emitOutput(paths, res["catalog_path"])
    return 0


def _runPublish(args: argparse.Namespace, paths: finance.Paths) -> int:
    """Stage and publish Metafin portal bundles in dry-run or live mode."""
    pub = finance.PortalPublisher(paths=paths)
    res = pub.publishBundles(
        target_uri=args.target,
        version=args.version,
        year=args.year,
        gcp_project=args.gcp_project,
        gcloud_account=args.gcloud_account,
        dry_run=bool(args.dry_run),
    )
    label = "Dry-run staged" if res["dry_run"] else "Published"
    count = res["manifest"]["artifact_count"]
    print(
        f"{label} {count} portal artifacts ({res['mode']}) "
        f"-> {paths.formatRel(res['catalog_path'])}"
    )
    _emitOutput(paths, res["catalog_path"])
    return 0


def _runDemo(paths: finance.Paths) -> int:
    """Seed gitignored CAD/USD statements, reconcile, export, and stage."""
    cad_csv, visa_csv, usd_csv = _seedDemoCsvs(paths)
    parser = finance.StatementParser()
    ledger = finance.LedgerStore(paths=paths)
    cat = finance.CategoryEngine(paths=paths)
    for csv_path, acct_id, acct, curr in (
        (cad_csv, "cad_chk", "Assets:Bank:CAD_Checking", "CAD"),
        (visa_csv, "cad_visa", "Liabilities:Card:CAD_Visa", "CAD"),
        (usd_csv, "usd_chk", "Assets:Bank:USD_Checking", "USD"),
    ):
        parsed = parser.parseFile(
            csv_path,
            account_id=acct_id,
            currency=curr,
            seen_ids=ledger.knownTxIds(),
        )
        ledger.ingestTransactions(
            parsed["transactions"],
            classify_fn=cat.classifyTx,
            asset_account=acct,
        )
    rec = ledger.reconcileTransfers(window_days=5)
    print(
        f"Seeded balanced demo journal ({rec['matched_pairs']} transfer pair "
        f"reconciled) -> {paths.formatRel(ledger.journal_path)}"
    )
    _emitOutput(paths, ledger.journal_path)
    compiler = finance.TaxRollupCompiler(paths=paths, ledger=ledger)
    for key, rpt_path in compiler.exportReports(year=2026).items():
        print(f"Exported demo {key} -> {paths.formatRel(rpt_path)}")
        _emitOutput(paths, rpt_path)
    mc_out = paths.reportsDir("monte_carlo_50y.json")
    mc_res = finance.MonteCarloSim().runSim()
    workspace.AtomicFileWriter.write_json_atomic(mc_out, mc_res, indent=2)
    print(
        f"Compiled 50y Monte Carlo ({mc_res['elapsed_ms']}ms) "
        f"-> {paths.formatRel(mc_out)}"
    )
    _emitOutput(paths, mc_out)
    st_res = finance.PortalPublisher(
        paths=paths, ledger=ledger, compiler=compiler
    ).stageBundles()
    print(f"Staged portal catalog -> {paths.formatRel(st_res['catalog_path'])}")
    _emitOutput(paths, st_res["catalog_path"])
    return 0


def _runVerify(paths: finance.Paths) -> int:
    """Verify journal double-entry balance, zero-cent tax proofs, and sim."""
    ledger = finance.LedgerStore(paths=paths)
    audit = ledger.verifyIntegrity()
    if not audit["ok"]:
        for err in audit["errors"]:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1
    compiler = finance.TaxRollupCompiler(paths=paths, ledger=ledger)
    entries = ledger.loadEntries() or finance.PortalPublisher.demoEntries()
    rollup = compiler.compileAll(entries=entries)
    if not rollup["reconciled"]:
        print(
            "ERROR: TaxRollupCompiler zero-cent reconciliation failed.",
            file=sys.stderr,
        )
        return 1
    mc = finance.MonteCarloSim().runSim(
        {"seed": 20261206, "paths": 500, "horizon_years": 50}
    )
    if mc["elapsed_ms"] >= 150.0:
        print(
            f"ERROR: MonteCarloSim exceeded 150ms ({mc['elapsed_ms']}ms).",
            file=sys.stderr,
        )
        return 1
    _printTable(
        "Metafin Verification Summary",
        (
            ("check", "Check", 24, "left"),
            ("status", "Status", 8, "left"),
            ("detail", "Detail", 44, "left"),
        ),
        (
            {"check": "ledger_integrity", "status": "PASS", "detail": f"entries={audit['entry_count']}"},
            {"check": "tax_reconciliation", "status": "PASS", "detail": "zero-cent CAD/USD proofs"},
            {"check": "monte_carlo_50y", "status": "PASS", "detail": f"{mc['elapsed_ms']}ms (<150ms)"},
        ),
    )
    print(
        f"Verified Metafin (entries={audit['entry_count']}, reconciled=True, "
        f"mc_50y={mc['elapsed_ms']}ms) -> {paths.formatRel(paths.dataDir())}"
    )
    return 0


def main(argv: typing.Optional[typing.Sequence[str]] = None) -> int:
    """Dispatch metafin_cli subcommands and emit workspace-relative receipts."""
    raw = list(argv) if argv is not None else ["verify"]
    args = buildParser().parse_args(raw)
    cmd = args.subcommand or "verify"
    paths = _makePaths(args)
    dispatch = {
        "ingest": lambda: _runIngest(args, paths),
        "reconcile": lambda: _runReconcile(args, paths),
        "rollup": lambda: _runRollup(args, paths),
        "reports": lambda: _runReports(args, paths),
        "simulate": lambda: _runSimulate(args, paths),
        "stage": lambda: _runStage(args, paths),
        "publish": lambda: _runPublish(args, paths),
        "demo": lambda: _runDemo(paths),
    }
    handler = dispatch.get(cmd)
    return handler() if handler is not None else _runVerify(paths)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
