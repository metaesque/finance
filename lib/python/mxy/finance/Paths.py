"""Zero-CWD workspace and ledger path resolver for mxy.finance."""

import os
import pathlib
import sys
import typing

_COMMON_LIB = (
    pathlib.Path(__file__).resolve().parents[5] / "core" / "lib" / "python"
)
if str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.core import workspace  # BaseWorkspacePaths


class Paths:
    """Resolves metafin directories, local profiles, ledgers, and reports."""

    PROFILE_ENV_VAR = "METAFIN_PROFILE"

    def __init__(
        self,
        projects_root: typing.Optional[str | pathlib.Path] = None,
        data_dir: typing.Optional[str | pathlib.Path] = None,
        profile: typing.Optional[str] = None,
        environ: typing.Optional[typing.Mapping[str, str]] = None,
    ) -> None:
        """Initialize workspace, metafin data root, and optional profile."""
        base = workspace.BaseWorkspacePaths(
            anchor_file=None if projects_root is not None else __file__,
            projects_root=(
                str(projects_root) if projects_root is not None else None
            ),
            project_name="finance",
            environ=environ,
        )
        self.projects_root: pathlib.Path = base.projects_root.resolve()
        self.project_root: pathlib.Path = (
            self.projects_root / "finance"
        ).resolve()
        if data_dir is not None:
            self._data_dir: pathlib.Path = (
                pathlib.Path(data_dir).expanduser().resolve()
            )
        else:
            self._data_dir = (self.project_root / "data").resolve()
        env_map = os.environ if environ is None else environ
        raw_profile = (
            profile
            if profile is not None
            else env_map.get(self.PROFILE_ENV_VAR)
        )
        self.profile: typing.Optional[str] = self._cleanProfile(raw_profile)

    @staticmethod
    def _cleanProfile(
        profile: typing.Optional[str],
    ) -> typing.Optional[str]:
        """Validate optional single-segment profile slug."""
        if profile is None:
            return None
        clean = str(profile).strip()
        if not clean:
            return None
        if (
            "/" in clean
            or "\\" in clean
            or "\x00" in clean
            or clean in (".", "..")
        ):
            raise ValueError(f"Invalid metafin profile: {profile!r}")
        return clean

    @staticmethod
    def _joinRel(base: pathlib.Path, rel: str = "") -> pathlib.Path:
        """Join optional relative POSIX subpath strictly inside base dir."""
        base_resolved = base.resolve()
        clean = str(rel or "").strip().lstrip("/")
        if not clean:
            return base_resolved
        resolved = workspace.BaseWorkspacePaths.resolve_contained_path(
            base_resolved, clean
        )
        if resolved is None:
            raise ValueError(f"Path escapes base directory: {rel!r}")
        return resolved

    def dataDir(self, rel: str = "") -> pathlib.Path:
        """Return active finance/data directory or contained child path."""
        return self._joinRel(self._data_dir, rel)

    def localDir(
        self,
        rel: str = "",
        profile: typing.Optional[str] = None,
    ) -> pathlib.Path:
        """Return finance/data/local (or profile subdir) and child path."""
        eff_prof = (
            self._cleanProfile(profile)
            if profile is not None
            else self.profile
        )
        base = self._data_dir / "local"
        if eff_prof is not None:
            base = base / eff_prof
        return self._joinRel(base, rel)

    def docsDir(self, rel: str = "") -> pathlib.Path:
        """Return finance/docs governance directory or contained child path."""
        return self._joinRel(self.project_root / "docs", rel)

    def binDir(self, rel: str = "") -> pathlib.Path:
        """Return finance/bin executable CLI directory or contained path."""
        return self._joinRel(self.project_root / "bin", rel)

    def webDir(self, rel: str = "") -> pathlib.Path:
        """Return finance/web SPA static directory or contained child path."""
        return self._joinRel(self.project_root / "web", rel)

    def ledgerDir(
        self,
        rel: str = "",
        profile: typing.Optional[str] = None,
    ) -> pathlib.Path:
        """Resolve ledger dir preferring data/local/{profile}/ledger, else data/ledger."""
        eff_prof = (
            self._cleanProfile(profile)
            if profile is not None
            else self.profile
        )
        candidates: list[pathlib.Path] = []
        if eff_prof is not None:
            candidates.append(self._data_dir / "local" / eff_prof / "ledger")
        candidates.extend(
            [
                self._data_dir / "local" / "ledger",
                self._data_dir / "ledger",
            ]
        )
        chosen = self._data_dir / "ledger"
        for cand in candidates:
            if cand.is_dir():
                chosen = cand
                break
        return self._joinRel(chosen, rel)

    def reportsDir(self, rel: str = "") -> pathlib.Path:
        """Return finance/data/reports directory or contained child path."""
        return self._joinRel(self._data_dir / "reports", rel)

    def portalDir(self, rel: str = "") -> pathlib.Path:
        """Return finance/data/portal staged bundle directory or child path."""
        return self._joinRel(self._data_dir / "portal", rel)

    def demoDir(self, rel: str = "") -> pathlib.Path:
        """Return finance/data/demo synthetic fixture directory or path."""
        return self._joinRel(self._data_dir / "demo", rel)

    def journalPath(
        self, profile: typing.Optional[str] = None
    ) -> pathlib.Path:
        """Return canonical double-entry JSONL journal path in ledgerDir."""
        return self.ledgerDir("journal.jsonl", profile=profile)

    def overridesPath(
        self, profile: typing.Optional[str] = None
    ) -> pathlib.Path:
        """Return human category-override lock JSON path inside ledgerDir."""
        return self.ledgerDir("overrides.json", profile=profile)

    def formatRel(self, path: str | pathlib.Path) -> str:
        """Format path relative to projects_root when contained inside it."""
        resolved = pathlib.Path(path).expanduser().resolve()
        try:
            return resolved.relative_to(self.projects_root).as_posix()
        except ValueError:
            return resolved.as_posix()
