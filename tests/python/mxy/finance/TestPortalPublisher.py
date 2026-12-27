"""Unit tests for mxy.finance.PortalPublisher and metafin_cli receipts."""

import contextlib
import importlib.util
import io
import json
import pathlib
import sys
import tempfile
import typing
import unittest
import unittest.mock

_PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[4]
_PROJECTS_ROOT = _PROJECT_ROOT.parent
for _p in (
    _PROJECT_ROOT / "lib" / "python",
    _PROJECTS_ROOT / "core" / "lib" / "python",
):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy import finance  # MonteCarloSim, Paths, PortalPublisher


class _FastSim(finance.MonteCarloSim):
    """Bounded-path simulator keeping non-benchmark portal staging tests fast."""

    def runSim(
        self, params: typing.Optional[typing.Mapping[str, typing.Any]] = None
    ) -> typing.Dict[str, typing.Any]:
        """Execute a fast 20-path 10-year projection unless caller overrides."""
        cfg = dict(params or {})
        cfg.setdefault("paths", 20)
        cfg.setdefault("horizon_years", 10)
        return super().runSim(cfg)


def _assertInText(case: unittest.TestCase, needle: str, buf: str) -> None:
    """Assert substring presence in multi-KB text without unbounded diffs."""
    case.assertTrue(
        needle in buf,
        f"Missing {needle!r} in {len(buf)}B output (head={buf[:120]!r})",
    )


class TestPortalPublisher(unittest.TestCase):
    """Single-SUT tests for role-scoped portal staging, publishing, and CLI."""

    @classmethod
    def setUpClass(cls) -> None:
        """Stage one shared PortalPublisher fixture with bounded-path sim."""
        cls._tmp = tempfile.TemporaryDirectory()
        cls.root = pathlib.Path(cls._tmp.name).resolve()
        cls.paths = finance.Paths(projects_root=cls.root)
        cls.pub = finance.PortalPublisher(
            paths=cls.paths,
            simulator=_FastSim(),
            clock_fn=lambda: 1796515200.0,
        )
        cls.staged = cls.pub.stageBundles(version="1.2.0", year=2026)

    @classmethod
    def tearDownClass(cls) -> None:
        """Release shared temporary portal staging workspace."""
        cls._tmp.cleanup()

    def test_demoEntries(self) -> None:
        """demoEntries produces balanced CAD and USD synthetic journal rows."""
        entries = finance.PortalPublisher.demoEntries()
        currencies = {row["currency"] for row in entries}
        self.assertGreaterEqual(len(entries), 6)
        self.assertEqual(currencies, {"CAD", "USD"})

    def test_buildSpecs(self) -> None:
        """buildSpecs materializes 8 role-scoped artifact descriptors."""
        specs, sources = self.pub.buildSpecs(year=2026)
        self.assertEqual(len(specs), 8)
        for key in ("public_bundle", "advisor_bundle", "family_bundle"):
            self.assertTrue(sources[key].is_file())

    def test_stageBundles(self) -> None:
        """stageBundles writes role-partitioned catalog and 8 portal artifacts."""
        self.assertEqual(self.staged["artifact_count"], 8)
        self.assertTrue(self.staged["catalog_path"].is_file())
        catalog = json.loads(
            self.staged["catalog_path"].read_text(encoding="utf-8")
        )
        self.assertEqual(catalog["bundle_version"], "1.2.0")
        ids = {row["id"] for row in catalog["artifacts"]}
        sorted_ids = sorted(ids)
        for exp_id in (
            "public_demo_bundle",
            "advisor_cra_t2125_csv",
            "advisor_irs_sched_c_csv",
            "advisor_pack_html",
            "family_trial_cad_csv",
        ):
            self.assertTrue(
                exp_id in ids,
                f"Missing {exp_id!r} in catalog ids {sorted_ids!r}",
            )

    def test_publishBundles_gcs(self) -> None:
        """publishBundles supports GCS rsync dry-run and live execution."""
        calls: typing.List[typing.List[str]] = []

        def _runner(cmd: typing.List[str]) -> typing.Tuple[int, str, str]:
            calls.append(list(cmd))
            return 0, "synced\n", ""

        pub = finance.PortalPublisher(
            paths=self.paths,
            simulator=_FastSim(),
            command_runner=_runner,
            clock_fn=lambda: 1796515200.0,
        )
        gcs_stage = self.root / "gcs_stage"
        dry_gcs = pub.publishBundles(
            target_uri="gs://metafin-test-bucket/v1",
            staging_dir=gcs_stage,
            gcp_project="hcip-test",
            gcloud_account="ops@example.com",
            dry_run=True,
        )
        self.assertTrue(dry_gcs["ok"])
        self.assertTrue(dry_gcs["dry_run"])
        self.assertEqual(dry_gcs["mode"], "gcs_rsync")
        self.assertEqual(len(calls), 0)

        live_gcs = pub.publishBundles(
            target_uri="gs://metafin-test-bucket/v1",
            staging_dir=gcs_stage,
            gcp_project="hcip-test",
            dry_run=False,
        )
        self.assertFalse(live_gcs["dry_run"])
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][:3], ["gcloud", "storage", "rsync"])

    def test_publishBundles_local(self) -> None:
        """publishBundles copies staged RBAC artifacts to local disk."""
        local_dest = self.root / "finance" / "data" / "published_local"
        live_local = self.pub.publishBundles(
            target_uri=local_dest, dry_run=False
        )
        self.assertEqual(live_local["mode"], "local_copy")
        self.assertTrue((local_dest / "catalog" / "artifacts.json").is_file())

    def test_planCloudDeploy(self) -> None:
        """Cloud Run deployment plan provisions infra and masks secrets."""
        plan = self.pub.planCloudDeploy(
            gcp_project="metafin-prod",
            bucket_uri="gs://metafin-bundles",
            auth_secret="top-secret-hmac-token",
        )
        self.assertEqual(plan["bucket_name"], "metafin-bundles")
        self.assertEqual(
            plan["service_account"],
            "portal-runner@metafin-prod.iam.gserviceaccount.com",
        )
        joined = " ".join(plan["deploy_cmd_redacted"])
        self.assertTrue(
            "top-secret-hmac-token" not in joined,
            f"Unredacted secret found in {len(joined)}B deploy command",
        )
        _assertInText(self, "METAFIN_AUTH_SECRET=<REDACTED>", joined)

    def test_flow_cli(self) -> None:
        """metafin_cli emits TextTable summaries and canonical Output receipts."""
        cli_path = _PROJECT_ROOT / "bin" / "finance_cli.py"
        spec = importlib.util.spec_from_file_location("metafin_cli_b5", cli_path)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        orig_defaults = finance.MonteCarloSim.defaultParams()
        fast_defaults = {**orig_defaults, "paths": 20, "horizon_years": 10}
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp).resolve()
            buf = io.StringIO()
            with unittest.mock.patch.object(
                finance.MonteCarloSim,
                "defaultParams",
                classmethod(lambda _cls: dict(fast_defaults)),
            ):
                with contextlib.redirect_stdout(buf):
                    rcs = (
                        mod.main(["demo", "--projects-root", str(root)]),
                        mod.main(["reconcile", "--projects-root", str(root)]),
                        mod.main(
                            ["rollup", "--projects-root", str(root), "--year", "2026"]
                        ),
                        mod.main(
                            ["reports", "--projects-root", str(root), "--year", "2026"]
                        ),
                        mod.main(
                            [
                                "simulate",
                                "--projects-root",
                                str(root),
                                "--paths",
                                "40",
                                "--horizon",
                                "10",
                            ]
                        ),
                        mod.main(
                            ["publish", "--projects-root", str(root), "--dry-run"]
                        ),
                        mod.main(["verify", "--projects-root", str(root)]),
                    )
            self.assertEqual(rcs, (0, 0, 0, 0, 0, 0, 0))
            out = buf.getvalue()
            for needle in (
                "Metafin Transfer Reconciliation",
                "Metafin Tax Rollup Artifacts",
                "Metafin Accountant Worksheet Exports",
                "Metafin Monte Carlo Projection",
                "Metafin Verification Summary",
                "Output: finance/data/ledger/journal.jsonl",
                "Output: finance/data/reports/tax_rollup_2026.json",
                "Output: finance/data/reports/cra_t2125_2026.csv",
                "Output: finance/data/reports/accountant_pack_2026.html",
                "Output: finance/data/reports/monte_carlo_50y.json",
                "Output: finance/data/portal/catalog/artifacts.json",
            ):
                _assertInText(self, needle, out)


if __name__ == "__main__":
    unittest.main()
