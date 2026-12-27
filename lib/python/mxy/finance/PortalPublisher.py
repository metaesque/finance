"""Role-scoped portal bundle stager and Cloud Run publisher for mxy.finance."""

import pathlib
import sys
import tempfile
import time
import typing

_COMMON_LIB = (
    pathlib.Path(__file__).resolve().parents[5] / "core" / "lib" / "python"
)
if str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.core import web  # CloudRunPortalDeployer, PortalBundlePublisher
from mxy.core import workspace  # AtomicFileWriter
from .CategoryEngine import CategoryEngine
from .LedgerStore import LedgerStore
from .MonteCarloSim import MonteCarloSim
from .Paths import Paths
from .ReportExporter import ReportExporter
from .StatementParser import StatementParser
from .TaxRollupCompiler import TaxRollupCompiler


class PortalPublisher:
    """Composes common.web stager and Cloud Run deployer for Metafin artifacts."""

    def __init__(
        self,
        paths: typing.Optional[Paths] = None,
        ledger: typing.Optional[LedgerStore] = None,
        compiler: typing.Optional[TaxRollupCompiler] = None,
        exporter: typing.Optional[ReportExporter] = None,
        simulator: typing.Optional[MonteCarloSim] = None,
        command_runner: typing.Optional[
            typing.Callable[[typing.List[str]], typing.Tuple[int, str, str]]
        ] = None,
        clock_fn: typing.Callable[[], float] = time.time,
    ) -> None:
        """Bind Paths, Metafin domain collaborators, and common.web seams."""
        self.paths: Paths = paths or (ledger.paths if ledger is not None else Paths())
        self.ledger: LedgerStore = ledger or LedgerStore(paths=self.paths, clock_fn=clock_fn)
        self.compiler: TaxRollupCompiler = compiler or TaxRollupCompiler(
            paths=self.paths, ledger=self.ledger
        )
        self.exporter: ReportExporter = exporter or ReportExporter(
            paths=self.paths, ledger=self.ledger, compiler=self.compiler
        )
        self.simulator: MonteCarloSim = simulator or MonteCarloSim()
        self._command_runner = command_runner
        self._clock_fn = clock_fn

    @staticmethod
    def demoEntries() -> typing.List[typing.Dict[str, typing.Any]]:
        """Build sanitized zero-PII synthetic double-entry rows for public views."""
        parser = StatementParser()
        cat = CategoryEngine()
        cad_txs = parser.parseCsv(
            "Date,Description,Amount\n"
            "2026-03-10,Consulting Retainer,18000.00\n"
            "2026-04-02,Starlink Internet,-157.50\n"
            "2026-05-14,MNP LLP Accounting,-1200.00\n"
            "2026-06-20,Client Bistro Lunch,-120.00\n"
            "2026-07-08,Safeway Household,-450.00\n",
            account_id="demo_cad",
            currency="CAD",
        )["transactions"]
        usd_txs = parser.parseCsv(
            "Date,Description,Amount\n"
            "2026-03-22,US Advisory Invoice,9500.00\n"
            "2026-04-19,AWS Cloud Compute,-380.00\n"
            "2026-06-11,Client Diner Meal,-90.00\n",
            account_id="demo_usd",
            currency="USD",
        )["transactions"]
        entries: typing.List[typing.Dict[str, typing.Any]] = []
        for tx in cad_txs + usd_txs:
            info = cat.classifyTx(tx)
            gross = abs(int(tx["amount_cents"]))
            acct = "Assets:Bank:Demo"
            contra = info["account"]
            legs = (
                [
                    {"account": acct, "side": "debit", "cents": gross},
                    {"account": contra, "side": "credit", "cents": gross},
                ]
                if tx["amount_cents"] > 0
                else [
                    {"account": contra, "side": "debit", "cents": gross},
                    {"account": acct, "side": "credit", "cents": gross},
                ]
            )
            entries.append(
                LedgerStore.validateEntry(
                    {
                        "tx_id": tx["tx_id"],
                        "date": tx["date"],
                        "currency": tx["currency"],
                        "entity": info["entity"],
                        "description": tx["description"],
                        "merchant": tx["merchant"],
                        "category": info["category"],
                        "tax_meta": {
                            "cra_line": info["cra_line"],
                            "gifi_code": info["gifi_code"],
                            "irs_line": info["irs_line"],
                            "deductible_bps": info["deductible_bps"],
                        },
                        "postings": legs,
                    }
                )
            )
        return entries

    @staticmethod
    def _spec(
        art_id: str,
        title: str,
        rel_path: str,
        src_path: pathlib.Path,
        mime: str,
        roles: typing.Sequence[str],
        scope: str,
    ) -> typing.Dict[str, typing.Any]:
        """Construct one PortalBundlePublisher artifact descriptor."""
        return {
            "id": art_id,
            "title": title,
            "path": rel_path,
            "rel_path": rel_path,
            "source_path": str(src_path),
            "content_type": mime,
            "roles": list(roles),
            "read_scope": scope,
        }

    def _roleArtifactSpecs(
        self,
        pub_json: pathlib.Path,
        adv_json: pathlib.Path,
        fam_json: pathlib.Path,
        exported: typing.Mapping[str, pathlib.Path],
    ) -> typing.List[typing.Dict[str, typing.Any]]:
        """Assemble role-scoped artifact descriptors for staged Metafin files."""
        all_roles = ("public", "advisor", "family", "root")
        adv_roles = ("advisor", "family", "root")
        fam_roles = ("family", "root")
        csv_mime = "text/csv; charset=utf-8"
        rows = (
            (
                "public_demo_bundle",
                "Public Sanitized Demo and 50y Monte Carlo",
                "public/demo_bundle.json",
                pub_json,
                "application/json",
                all_roles,
                "metafin:public",
            ),
            (
                "advisor_tax_rollup",
                "Advisor CRA T2125 and IRS Schedule C Rollup",
                "advisor/tax_rollup.json",
                adv_json,
                "application/json",
                adv_roles,
                "metafin:tax",
            ),
            (
                "advisor_cra_t2125_csv",
                "Advisor CRA Form T2125 and GIFI S125 CSV",
                "advisor/cra_t2125.csv",
                exported["cra_t2125_csv"],
                csv_mime,
                adv_roles,
                "metafin:tax",
            ),
            (
                "advisor_irs_sched_c_csv",
                "Advisor IRS Form 1040 Schedule C CSV",
                "advisor/irs_schedule_c.csv",
                exported["irs_schedule_c_csv"],
                csv_mime,
                adv_roles,
                "metafin:tax",
            ),
            (
                "advisor_pack_html",
                "Printable HTML5 Accountant Tax and P&L Pack",
                "advisor/accountant_pack.html",
                exported["worksheets_html"],
                "text/html; charset=utf-8",
                adv_roles,
                "metafin:tax",
            ),
            (
                "advisor_pack_md",
                "Markdown Accountant Tax and P&L Pack",
                "advisor/accountant_pack.md",
                exported["worksheets_md"],
                "text/markdown; charset=utf-8",
                adv_roles,
                "metafin:tax",
            ),
            (
                "family_trial_balance",
                "Family Household Trial Balance JSON",
                "family/trial_balance.json",
                fam_json,
                "application/json",
                fam_roles,
                "metafin:ledger",
            ),
            (
                "family_trial_cad_csv",
                "Family CAD Trial Balance CSV",
                "family/trial_balance_cad.csv",
                exported["trial_balance_cad_csv"],
                csv_mime,
                fam_roles,
                "metafin:ledger",
            ),
        )
        return [self._spec(*row) for row in rows]

    def buildSpecs(
        self,
        year: typing.Optional[int] = None,
        source_dir: typing.Optional[pathlib.Path] = None,
    ) -> typing.Tuple[
        typing.List[typing.Dict[str, typing.Any]],
        typing.Dict[str, pathlib.Path],
    ]:
        """Materialize role-scoped JSON, CSV, Markdown, and HTML5 sources."""
        src_dir = (
            source_dir or self.paths.reportsDir("staged_sources")
        ).resolve()
        demo_rows = self.demoEntries()
        demo_rollup = self.compiler.compileAll(entries=demo_rows, year=2026)
        demo_mc = self.simulator.runSim()
        live_rows = self.ledger.loadEntries(year=year)
        eff_rows = live_rows if live_rows else demo_rows
        live_rollup = self.compiler.compileAll(entries=eff_rows, year=year)
        trial = self.exporter.compileTrial(entries=eff_rows, year=year)

        pub_json = src_dir / "public_demo.json"
        adv_json = src_dir / "advisor_tax_rollup.json"
        fam_json = src_dir / "family_trial_balance.json"
        workspace.AtomicFileWriter.write_json_atomic(
            pub_json,
            {"demo_rollup": demo_rollup, "monte_carlo_default": demo_mc},
        )
        workspace.AtomicFileWriter.write_json_atomic(adv_json, live_rollup)
        workspace.AtomicFileWriter.write_json_atomic(fam_json, trial)
        exported = self.exporter.exportAll(
            year=year, out_dir=src_dir, entries=eff_rows
        )
        specs = self._roleArtifactSpecs(pub_json, adv_json, fam_json, exported)
        sources = {
            "public_bundle": pub_json,
            "advisor_bundle": adv_json,
            "family_bundle": fam_json,
            **exported,
        }
        return specs, sources

    def stageBundles(
        self,
        staging_dir: typing.Optional[pathlib.Path] = None,
        version: str = "1.0.0",
        year: typing.Optional[int] = None,
    ) -> typing.Dict[str, typing.Any]:
        """Compile sources and stage role-partitioned portal catalog bundles."""
        dest = (staging_dir or self.paths.portalDir()).resolve()
        specs, sources = self.buildSpecs(year=year)
        stager = web.PortalBundlePublisher(
            target_uri=dest,
            command_runner=self._command_runner,
            clock_fn=self._clock_fn,
        )
        manifest = stager.stage_role_bundles(
            dest, specs, bundle_version=version
        )
        return {
            "staging_dir": dest,
            "catalog_path": dest / web.PortalBundlePublisher.CATALOG_REL_PATH,
            "public_bundle": sources["public_bundle"],
            "advisor_bundle": sources["advisor_bundle"],
            "family_bundle": sources["family_bundle"],
            "artifact_count": int(manifest["artifact_count"]),
            "manifest": manifest,
        }

    def publishBundles(
        self,
        target_uri: typing.Optional[str | pathlib.Path] = None,
        staging_dir: typing.Optional[pathlib.Path] = None,
        version: str = "1.0.0",
        year: typing.Optional[int] = None,
        gcp_project: str = "",
        gcloud_account: str = "",
        dry_run: bool = True,
    ) -> typing.Dict[str, typing.Any]:
        """Stage and publish Metafin RBAC bundles to local disk or GCS rsync."""
        eff_target = (
            str(target_uri).strip()
            if target_uri is not None and str(target_uri).strip()
            else str(self.paths.portalDir())
        )
        specs, _ = self.buildSpecs(year=year)
        publisher = web.PortalBundlePublisher(
            target_uri=eff_target,
            gcp_project=gcp_project,
            gcloud_account=gcloud_account,
            command_runner=self._command_runner,
            clock_fn=self._clock_fn,
        )
        cat_rel = web.PortalBundlePublisher.CATALOG_REL_PATH
        if staging_dir is not None:
            stage_root = pathlib.Path(staging_dir).expanduser().resolve()
            res = publisher.publish_artifacts(
                specs,
                staging_dir=stage_root,
                bundle_version=version,
                dry_run=dry_run,
            )
            res["staging_dir"] = stage_root
            res["catalog_path"] = stage_root / cat_rel
            return res

        if not publisher.is_gcs and not dry_run:
            dest_root = pathlib.Path(eff_target).expanduser().resolve()
            with tempfile.TemporaryDirectory() as td:
                tmp_stage = pathlib.Path(td).resolve() / "stage"
                res = publisher.publish_artifacts(
                    specs,
                    staging_dir=tmp_stage,
                    bundle_version=version,
                    dry_run=False,
                )
            res["catalog_path"] = dest_root / cat_rel
            return res

        stage_root = self.paths.portalDir()
        res = publisher.publish_artifacts(
            specs,
            staging_dir=stage_root,
            bundle_version=version,
            dry_run=dry_run,
        )
        res["staging_dir"] = stage_root
        res["catalog_path"] = stage_root / cat_rel
        return res

    def planCloudDeploy(
        self,
        gcp_project: str = "metafin-portal-prod",
        bucket_uri: str = "gs://metafin-portal-bundles",
        service_name: str = "metafin-portal",
        region: str = "us-west1",
        gcloud_account: str = "",
        auth_secret: str = "configure-in-secret-manager",
    ) -> typing.Dict[str, typing.Any]:
        """Build idempotent Cloud Run provisioning and redacted deploy plan."""
        deployer = web.CloudRunPortalDeployer(
            project_name="finance",
            projects_root=self.paths.projects_root,
        )
        sa_email = deployer.default_service_account_email(gcp_project)
        infra_steps = deployer.build_infra_provisioning_commands(
            gcp_project=gcp_project,
            bucket_uri=bucket_uri,
            region=region,
            service_account_email=sa_email,
            sa_display_name="Metafin Portal Cloud Run Runtime",
            gcloud_account=gcloud_account,
        )
        env_arg = deployer.format_gcloud_env_arg(
            {
                "METAFIN_AUTH_SECRET": auth_secret,
                "METAFIN_BUNDLE_URI": bucket_uri,
            }
        )
        raw_deploy_cmd = [
            "gcloud",
            "run",
            "deploy",
            service_name.strip(),
            "--project",
            gcp_project.strip(),
            "--region",
            region.strip(),
            "--service-account",
            sa_email,
            "--memory",
            web.CloudRunPortalDeployer.DEFAULT_MEMORY,
            "--set-env-vars",
            env_arg,
            "--allow-unauthenticated",
            "--quiet",
        ]
        if gcloud_account.strip():
            raw_deploy_cmd.extend(["--account", gcloud_account.strip()])
        return {
            "gcp_project": gcp_project.strip(),
            "region": region.strip(),
            "service_name": service_name.strip(),
            "bucket_name": deployer.extract_bucket_name(bucket_uri),
            "service_account": sa_email,
            "cleanup_policy": deployer.build_artifact_cleanup_policy(
                keep_count=2
            ),
            "infra_steps": infra_steps,
            "deploy_cmd_redacted": deployer.redact_command_for_display(
                raw_deploy_cmd
            ),
        }
