"""Unit tests for mxy.finance.Paths and PEP 562 package exports."""

import pathlib
import sys
import tempfile
import unittest

_PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[4]
_PROJECTS_ROOT = _PROJECT_ROOT.parent
for _p in (
    _PROJECT_ROOT / "lib" / "python",
    _PROJECTS_ROOT / "core" / "lib" / "python",
):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy import finance  # Paths
from mxy.core import workspace  # PackageExports

_EXPECTED_EXPORTS = [
    "CategoryEngine",
    "LedgerStore",
    "MetafinServer",
    "MonteCarloSim",
    "Paths",
    "PortalPublisher",
    "ReportExporter",
    "ReportHtmlRenderer",
    "StatementParser",
    "TaxRollupCompiler",
    "TransferReconciler",
]


class TestPaths(unittest.TestCase):
    """Single-SUT tests for zero-CWD Metafin path resolution and exports."""

    @classmethod
    def setUpClass(cls) -> None:
        """Initialize shared default Paths instance anchored via __file__."""
        cls.paths = finance.Paths(environ={})

    def test_flow_init(self) -> None:
        """Default constructor resolves projects_root and PEP 562 exports."""
        self.assertEqual(self.paths.projects_root, _PROJECTS_ROOT.resolve())
        self.assertEqual(self.paths.project_root, _PROJECT_ROOT.resolve())
        self.assertIsNone(self.paths.profile)
        self.assertEqual(
            self.paths.dataDir(), (_PROJECT_ROOT / "data").resolve()
        )
        self.assertIsInstance(finance, workspace.PackageExports.ExportModule)
        self.assertEqual(sorted(finance.__all__), _EXPECTED_EXPORTS)
        self.assertTrue(isinstance(finance.Paths, type))
        dir_names = dir(finance)
        for sym in _EXPECTED_EXPORTS:
            self.assertTrue(
                sym in dir_names,
                f"Missing {sym!r} in dir(finance) (count={len(dir_names)})",
            )

    def test_dataDir(self) -> None:
        """Custom projects_root and data_dir overrides resolve cleanly."""
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp).resolve()
            custom_data = root / "isolated_data"
            paths = finance.Paths(
                projects_root=root, data_dir=custom_data, environ={}
            )
            self.assertEqual(paths.projects_root, root)
            self.assertEqual(paths.project_root, (root / "finance").resolve())
            self.assertEqual(paths.dataDir(), custom_data)
            self.assertEqual(
                paths.dataDir("ledger/journal.jsonl"),
                (custom_data / "ledger" / "journal.jsonl").resolve(),
            )

    def test_localDir(self) -> None:
        """localDir honors Option-B symlinks, profiles, and traversal guards."""
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as ext:
            root = pathlib.Path(tmp).resolve()
            data_root = root / "finance" / "data"
            data_root.mkdir(parents=True, exist_ok=True)
            ext_vault = (pathlib.Path(ext) / "wmh_metafin").resolve()
            ext_vault.mkdir(parents=True, exist_ok=True)
            (data_root / "local").symlink_to(
                ext_vault, target_is_directory=True
            )

            base_p = finance.Paths(projects_root=root, environ={})
            self.assertEqual(base_p.localDir(), ext_vault)
            self.assertEqual(
                base_p.localDir("ledger", profile="wmh"),
                ext_vault / "wmh" / "ledger",
            )

            env_p = finance.Paths(
                projects_root=root, environ={"METAFIN_PROFILE": "ccss"}
            )
            self.assertEqual(env_p.profile, "ccss")
            self.assertEqual(env_p.localDir("raw"), ext_vault / "ccss" / "raw")

            with self.assertRaises(ValueError):
                base_p.localDir(profile="../escape")
            with self.assertRaises(ValueError):
                base_p.localDir("../escape.csv", profile="wmh")

    def test_docsDir(self) -> None:
        """docsDir resolves finance/docs and contained children."""
        self.assertEqual(
            self.paths.docsDir("DESIGN.md"),
            (_PROJECT_ROOT / "docs" / "DESIGN.md").resolve(),
        )

    def test_binDir(self) -> None:
        """binDir resolves finance/bin and executable entrypoints."""
        self.assertEqual(
            self.paths.binDir("finance_cli.py"),
            (_PROJECT_ROOT / "bin" / "finance_cli.py").resolve(),
        )

    def test_webDir(self) -> None:
        """webDir resolves static SPA assets under metafin/web."""
        self.assertEqual(
            self.paths.webDir("index.html"),
            (_PROJECT_ROOT / "web" / "index.html").resolve(),
        )

    def test_webDir_escape(self) -> None:
        """Traversal attempts outside webDir raise ValueError."""
        with self.assertRaises(ValueError):
            self.paths.webDir("../secrets.env")

    def test_ledgerDir(self) -> None:
        """ledgerDir resolves finance/data/ledger when local override absent."""
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp).resolve()
            ledger = root / "finance" / "data" / "ledger"
            ledger.mkdir(parents=True, exist_ok=True)
            paths = finance.Paths(projects_root=root, environ={})
            self.assertEqual(paths.ledgerDir(), ledger.resolve())
            self.assertEqual(
                paths.ledgerDir("sub.jsonl"), ledger.resolve() / "sub.jsonl"
            )

    def test_ledgerDir_fallback(self) -> None:
        """ledgerDir prefers profile local -> local/ledger -> data/ledger without hijacking demo."""
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp).resolve()
            data_dir = root / "finance" / "data"
            demo_dir = data_dir / "demo"
            demo_dir.mkdir(parents=True, exist_ok=True)
            paths = finance.Paths(
                projects_root=root, profile="wmh", environ={}
            )
            self.assertEqual(
                paths.ledgerDir(), (data_dir / "ledger").resolve()
            )
            self.assertEqual(paths.demoDir(), demo_dir.resolve())

            tracked_ledger = data_dir / "ledger"
            tracked_ledger.mkdir(parents=True, exist_ok=True)
            self.assertEqual(paths.ledgerDir(), tracked_ledger.resolve())

            unprofiled_local = data_dir / "local" / "ledger"
            unprofiled_local.mkdir(parents=True, exist_ok=True)
            self.assertEqual(paths.ledgerDir(), unprofiled_local.resolve())

            profile_local = data_dir / "local" / "wmh" / "ledger"
            profile_local.mkdir(parents=True, exist_ok=True)
            self.assertEqual(paths.ledgerDir(), profile_local.resolve())
            self.assertEqual(
                paths.journalPath(), profile_local.resolve() / "journal.jsonl"
            )
            self.assertEqual(
                paths.overridesPath(),
                profile_local.resolve() / "overrides.json",
            )

    def test_reportsDir(self) -> None:
        """reportsDir resolves finance/data/reports and contained paths."""
        base = (_PROJECT_ROOT / "data" / "reports").resolve()
        self.assertEqual(self.paths.reportsDir(), base)
        self.assertEqual(self.paths.reportsDir("pnl.json"), base / "pnl.json")

    def test_portalDir(self) -> None:
        """portalDir resolves finance/data/portal and staged catalogs."""
        base = (_PROJECT_ROOT / "data" / "portal").resolve()
        self.assertEqual(
            self.paths.portalDir("catalog/artifacts.json"),
            base / "catalog" / "artifacts.json",
        )

    def test_demoDir(self) -> None:
        """demoDir resolves finance/data/demo synthetic fixture paths."""
        base = (_PROJECT_ROOT / "data" / "demo").resolve()
        self.assertEqual(
            self.paths.demoDir("sample.csv"), base / "sample.csv"
        )

    def test_journalPath(self) -> None:
        """journalPath points to journal.jsonl inside resolved ledgerDir."""
        self.assertEqual(
            self.paths.journalPath(),
            self.paths.ledgerDir("journal.jsonl"),
        )

    def test_overridesPath(self) -> None:
        """overridesPath points to overrides.json inside resolved ledgerDir."""
        self.assertEqual(
            self.paths.overridesPath(),
            self.paths.ledgerDir("overrides.json"),
        )

    def test_formatRel(self) -> None:
        """Paths inside projects_root format as workspace-relative POSIX."""
        in_tree = _PROJECT_ROOT / "data" / "ledger" / "journal.jsonl"
        self.assertEqual(
            self.paths.formatRel(in_tree),
            "finance/data/ledger/journal.jsonl",
        )

    def test_formatRel_outside(self) -> None:
        """Paths outside projects_root fall back to resolved POSIX paths."""
        with tempfile.TemporaryDirectory() as tmp:
            outside = (pathlib.Path(tmp).resolve() / "ext.csv").resolve()
            self.assertEqual(
                self.paths.formatRel(outside), outside.as_posix()
            )


if __name__ == "__main__":
    unittest.main()
