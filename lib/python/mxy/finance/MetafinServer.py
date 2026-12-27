"""Multi-role BorgWebServer portal on port 7708 for mxy.finance."""

import http.server
import json
import os
import pathlib
import sys
import time
import typing
import urllib.parse

_COMMON_LIB = (
    pathlib.Path(__file__).resolve().parents[5] / "core" / "lib" / "python"
)
if str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.core import web  # BlobStoreAdapter, BorgWebServer, OidcAndMagicLinkAuth, RolePolicyEngine
from .CategoryEngine import CategoryEngine
from .LedgerStore import LedgerStore
from .MonteCarloSim import MonteCarloSim
from .Paths import Paths
from .PortalPublisher import PortalPublisher
from .ReportExporter import ReportExporter
from .TaxRollupCompiler import TaxRollupCompiler

DEFAULT_PORT = 7708
_DEMO_SECRET = "metafin-local-dev-secret-change-in-prod"


class MetafinServer:
    """Serves Metafin SPA, RBAC JSON APIs, and Borg endpoints on port 7708."""

    def __init__(
        self,
        paths: typing.Optional[Paths] = None,
        blob_store: typing.Optional[web.BlobStoreAdapter] = None,
        auth: typing.Optional[web.OidcAndMagicLinkAuth] = None,
        policy: typing.Optional[web.RolePolicyEngine] = None,
        secret_key: str = "",
        version: str = "1.0.0",
        build_timestamp: str = "",
        enable_bridge: bool = False,
        cli_runner: typing.Optional[typing.Callable[..., typing.Any]] = None,
        clock_fn: typing.Callable[[], float] = time.time,
    ) -> None:
        """Bind Metafin domain engines, RBAC policy, auth, and BorgWebServer."""
        self.paths: Paths = paths or Paths()
        self.ledger = LedgerStore(paths=self.paths, clock_fn=clock_fn)
        self.categorizer = CategoryEngine(paths=self.paths)
        self.compiler = TaxRollupCompiler(paths=self.paths, ledger=self.ledger)
        self.exporter = ReportExporter(
            paths=self.paths, ledger=self.ledger, compiler=self.compiler
        )
        self.simulator = MonteCarloSim()
        self.publisher = PortalPublisher(
            paths=self.paths,
            ledger=self.ledger,
            compiler=self.compiler,
            exporter=self.exporter,
            simulator=self.simulator,
            clock_fn=clock_fn,
        )
        self.policy: web.RolePolicyEngine = policy or self.buildPolicy()
        eff_secret = str(secret_key or _DEMO_SECRET)
        self.auth: web.OidcAndMagicLinkAuth = (
            auth
            or web.OidcAndMagicLinkAuth(
                secret_key=eff_secret,
                policy=self.policy,
                profile_id="metafin",
                clock_fn=clock_fn,
                allow_anonymous_public=True,
            )
        )
        self.blob_store: web.BlobStoreAdapter = (
            blob_store or web.BlobStoreAdapter(self.paths.portalDir())
        )
        self.borg = web.BorgWebServer(
            project_name="finance",
            projects_root=self.paths.projects_root,
            web_root=self.paths.webDir(),
            blob_store=self.blob_store,
            auth=self.auth,
            policy=self.policy,
            version=version,
            build_timestamp=build_timestamp,
            actions=self.buildActions(),
            freshness_paths=(self.paths.journalPath(),),
            enable_gemx_bridge=enable_bridge,
            cli_runner=cli_runner,
            clock_fn=clock_fn,
        )

    @staticmethod
    def buildPolicy(
        user_roles: typing.Optional[
            typing.Mapping[str, typing.Sequence[str]]
        ] = None,
    ) -> web.RolePolicyEngine:
        """Construct union RBAC policy across public, advisor, family, root."""
        roles = {
            "public": {
                "read_scopes": ["metafin:public", "metafin:sim"],
                "write_scopes": [],
                "inherits": [],
            },
            "advisor": {
                "read_scopes": [
                    "metafin:advisor",
                    "metafin:tax",
                    "metafin:pnl",
                ],
                "write_scopes": [],
                "inherits": ["public"],
            },
            "family": {
                "read_scopes": [
                    "metafin:family",
                    "metafin:ledger",
                    "metafin:tax",
                    "metafin:pnl",
                ],
                "write_scopes": ["metafin:scenarios"],
                "inherits": ["advisor"],
            },
            "root": {
                "read_scopes": ["*"],
                "write_scopes": ["*"],
                "inherits": ["family"],
            },
        }
        return web.RolePolicyEngine(
            roles=roles,
            user_roles=user_roles or {},
            default_roles=("public",),
        )

    def buildActions(self) -> typing.List[typing.Dict[str, typing.Any]]:
        """Build root-scoped declarative Borg /actionz descriptors for metafin."""
        cli = self.paths.formatRel(self.paths.binDir("finance_cli.py"))
        return [
            {
                "id": "verify_ledger",
                "title": "Verify Metafin Ledger & Tax Reconciliation",
                "description": "Audit JSONL double-entry balance, CRA/IRS reconciliation, and sim latency.",
                "kind": "cli",
                "bin_script": cli,
                "write_roles": ["root"],
                "write_scope": "metafin:admin",
                "params": [],
                "timeout_sec": 30.0,
            },
            {
                "id": "reconcile_transfers",
                "title": "Reconcile Cross-Account Internal Transfers",
                "description": "Pair bank and credit-card legs within settlement window to prevent P&L inflation.",
                "kind": "cli",
                "bin_script": cli,
                "write_roles": ["root"],
                "write_scope": "metafin:admin",
                "params": [],
                "timeout_sec": 30.0,
            },
            {
                "id": "export_reports",
                "title": "Export Accountant CSV, Markdown, and HTML5 Worksheets",
                "description": "Materialize Trial Balance, P&L, CRA T2125/GIFI, and IRS Schedule C exports.",
                "kind": "cli",
                "bin_script": cli,
                "write_roles": ["root"],
                "write_scope": "metafin:admin",
                "params": [],
                "timeout_sec": 30.0,
            },
            {
                "id": "stage_portal",
                "title": "Compile Tax Rollups & Stage Portal Bundles",
                "description": "Compile P&L and tax worksheets and stage role-partitioned portal artifacts.",
                "kind": "cli",
                "bin_script": cli,
                "write_roles": ["root"],
                "write_scope": "metafin:admin",
                "params": [
                    {
                        "name": "version",
                        "flag": "--version",
                        "type": "str",
                        "required": False,
                        "default": "1.0.0",
                        "description": "Portal bundle version tag.",
                    }
                ],
                "timeout_sec": 30.0,
            },
        ]

    @classmethod
    def resolveHostPort(
        cls,
        host: str = "",
        port: typing.Optional[int] = None,
        environ: typing.Optional[typing.Mapping[str, str]] = None,
    ) -> typing.Tuple[str, int]:
        """Resolve local 127.0.0.1:7708 default while honoring Cloud Run PORT env."""
        env = environ if environ is not None else os.environ
        env_port = str(env.get("PORT") or env.get("METAFIN_PORT") or "").strip()
        eff_port = int(port) if port is not None else (int(env_port) if env_port else DEFAULT_PORT)
        if host:
            eff_host = host
        elif env.get("PORT") or env.get("K_SERVICE"):
            eff_host = "0.0.0.0"
        else:
            eff_host = str(env.get("METAFIN_HOST") or "127.0.0.1")
        return eff_host, eff_port

    @classmethod
    def fromEnv(
        cls,
        paths: typing.Optional[Paths] = None,
        environ: typing.Optional[typing.Mapping[str, str]] = None,
        auto_stage: bool = True,
        cli_runner: typing.Optional[typing.Callable[..., typing.Any]] = None,
    ) -> "MetafinServer":
        """Build MetafinServer from environment variables and optionally stage bundles."""
        env = environ if environ is not None else os.environ
        eff_paths = paths or Paths(
            projects_root=env.get("METAFIN_PROJECTS_ROOT") or None,
            data_dir=env.get("METAFIN_DATA_DIR") or None,
        )
        secret = str(env.get("METAFIN_AUTH_SECRET") or _DEMO_SECRET)
        ver = str(env.get("METAFIN_VERSION") or "1.0.0")
        enable_br = str(env.get("METAFIN_ENABLE_BRIDGE") or "").strip() in ("1", "true", "yes")
        srv = cls(
            paths=eff_paths,
            secret_key=secret,
            version=ver,
            enable_bridge=enable_br,
            cli_runner=cli_runner,
        )
        if auto_stage:
            srv.stageBundles(version=ver)
        return srv

    @staticmethod
    def _syntheticDemoEntries() -> typing.List[typing.Dict[str, typing.Any]]:
        """Return sanitized zero-PII synthetic double-entry rows for public views."""
        return PortalPublisher.demoEntries()

    def stageBundles(
        self,
        staging_dir: typing.Optional[pathlib.Path] = None,
        version: str = "1.0.0",
    ) -> typing.Dict[str, typing.Any]:
        """Compile public demo, advisor CPA packs, and family catalog bundles."""
        return self.publisher.stageBundles(staging_dir=staging_dir, version=version)

    def authenticate(
        self,
        headers: typing.Optional[typing.Mapping[str, str]] = None,
        query_params: typing.Optional[typing.Mapping[str, typing.Any]] = None,
    ) -> typing.Dict[str, typing.Any]:
        """Authenticate request headers or query tokens into union RBAC claims."""
        return self.auth.authenticate_request(headers=headers or {}, query_params=query_params or {})

    @staticmethod
    def _jsonResponse(
        status: int,
        payload: typing.Mapping[str, typing.Any],
    ) -> typing.Tuple[int, typing.Dict[str, str], typing.Iterator[bytes]]:
        """Serialize JSON response tuple matching BorgWebServer.dispatch_request."""
        raw = json.dumps(payload, ensure_ascii=True).encode("utf-8")
        hdrs = {
            "Content-Type": "application/json; charset=utf-8",
            "Content-Length": str(len(raw)),
            "Cache-Control": "no-store",
        }
        return status, hdrs, iter((raw,))

    @staticmethod
    def _textDownload(
        content: str,
        content_type: str,
        filename: str,
    ) -> typing.Tuple[int, typing.Dict[str, str], typing.Iterator[bytes]]:
        """Serialize UTF-8 attachment download response for CSV, HTML5, or Markdown."""
        raw = content.encode("utf-8")
        hdrs = {
            "Content-Type": content_type,
            "Content-Length": str(len(raw)),
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        }
        return 200, hdrs, iter((raw,))

    def _handleExport(
        self,
        slug: str,
        year_val: typing.Optional[int],
        roles: typing.Sequence[str],
    ) -> typing.Tuple[int, typing.Dict[str, str], typing.Iterator[bytes]]:
        """Authorize and render /api/export/{slug} CSV, Markdown, or HTML5 downloads."""
        ledger_exports = {"trial_balance_cad.csv": "CAD", "trial_balance_usd.csv": "USD"}
        tax_exports = {
            "pnl_cad.csv",
            "pnl_usd.csv",
            "cra_t2125.csv",
            "irs_schedule_c.csv",
            "accountant_pack.html",
            "accountant_pack.md",
        }
        if slug in ledger_exports:
            if not self.policy.can_read(roles, "metafin:ledger"):
                return self._jsonResponse(
                    403, {"error": "family or root role required for trial balance export"}
                )
            rows = self.ledger.loadEntries(year=year_val) or self._syntheticDemoEntries()
            trial = self.exporter.compileTrial(entries=rows, year=year_val)
            csv_txt = self.exporter.renderTrialCsv(trial, ledger_exports[slug])
            return self._textDownload(csv_txt, "text/csv; charset=utf-8", slug)

        if slug not in tax_exports:
            return self._jsonResponse(404, {"error": f"Unknown export artifact {slug!r}"})
        if not self.policy.can_read(roles, "metafin:tax"):
            return self._jsonResponse(
                403, {"error": "advisor, family, or root role required for tax/P&L exports"}
            )
        rows = self.ledger.loadEntries(year=year_val) or self._syntheticDemoEntries()
        rollup = self.compiler.compileAll(entries=rows, year=year_val)
        if slug == "pnl_cad.csv":
            return self._textDownload(
                self.exporter.renderPnlCsv(rollup["pnl_cad"]), "text/csv; charset=utf-8", slug
            )
        if slug == "pnl_usd.csv":
            return self._textDownload(
                self.exporter.renderPnlCsv(rollup["pnl_usd"]), "text/csv; charset=utf-8", slug
            )
        if slug == "cra_t2125.csv":
            return self._textDownload(
                self.exporter.renderTaxCsv(rollup["cra_t2125"]), "text/csv; charset=utf-8", slug
            )
        if slug == "irs_schedule_c.csv":
            return self._textDownload(
                self.exporter.renderTaxCsv(rollup["irs_schedule_c"]),
                "text/csv; charset=utf-8",
                slug,
            )
        trial = self.exporter.compileTrial(entries=rows, year=year_val)
        if slug == "accountant_pack.html":
            return self._textDownload(
                self.exporter.renderHtml(rollup, trial), "text/html; charset=utf-8", slug
            )
        return self._textDownload(
            self.exporter.renderMarkdown(rollup, trial), "text/markdown; charset=utf-8", slug
        )

    def _handleWriteApi(
        self,
        path: str,
        roles: typing.Sequence[str],
        body: bytes,
    ) -> typing.Tuple[int, typing.Dict[str, str], typing.Iterator[bytes]]:
        """Dispatch root-scoped POST /api/override and /api/reconcile-transfers."""
        if not self.policy.can_write(roles, "metafin:admin"):
            return self._jsonResponse(403, {"error": "root write scope required"})
        try:
            req = json.loads(body.decode("utf-8") or "{}") if body else {}
            if path == "/api/override":
                tx_id = str(req.get("tx_id") or "").strip()
                category = str(req.get("category") or "").strip()
                entity = str(req.get("entity") or "").strip()
                decision = self.categorizer.setTxOverride(tx_id, category, entity=entity)
                self.ledger.updateCategory(
                    tx_id,
                    decision["category"],
                    decision["account"],
                    tax_meta=decision,
                    entity=decision["entity"],
                )
                return self._jsonResponse(200, {"ok": True, "decision": decision})
            win = int(req.get("window_days", 5))
            dry_run = bool(req.get("dry_run", False))
            res = self.ledger.reconcileTransfers(window_days=win, dry_run=dry_run)
            return self._jsonResponse(200, {"ok": True, **res})
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            return self._jsonResponse(400, {"error": str(exc)})

    def _selectAuthorizedEntries(
        self,
        roles: typing.Iterable[str],
    ) -> typing.Tuple[str, typing.List[typing.Dict[str, typing.Any]]]:
        """Return live ledger entries for advisor/family/root, or sanitized demo rows."""
        if self.policy.can_read(roles, "metafin:pnl"):
            live = self.ledger.loadEntries()
            if live:
                return "live", live
        return "sanitized_demo", self._syntheticDemoEntries()

    def _handleApi(
        self,
        method: str,
        path: str,
        query: typing.Mapping[str, str],
        principal: typing.Mapping[str, typing.Any],
        body: bytes,
    ) -> typing.Tuple[int, typing.Dict[str, str], typing.Iterator[bytes]]:
        """Dispatch /api/* JSON and download endpoints enforcing union RBAC scopes."""
        roles = list(principal.get("roles") or ["public"])
        year_val = int(query["year"]) if query.get("year", "").isdigit() else None

        if path.startswith("/api/export/") and method == "GET":
            slug = path[len("/api/export/") :].strip("/")
            return self._handleExport(slug, year_val, roles)

        if path == "/api/summary" and method == "GET":
            mode, rows = self._selectAuthorizedEntries(roles)
            pnl_cad = self.compiler.compilePnl(entries=rows, currency="CAD", year=year_val)
            pnl_usd = self.compiler.compilePnl(entries=rows, currency="USD", year=year_val)
            return self._jsonResponse(
                200,
                {"mode": mode, "roles": roles, "pnl_cad": pnl_cad, "pnl_usd": pnl_usd},
            )

        if path == "/api/tax-rollup" and method == "GET":
            mode, rows = self._selectAuthorizedEntries(roles)
            rollup = self.compiler.compileAll(entries=rows, year=year_val)
            rollup["mode"] = mode
            return self._jsonResponse(200, rollup)

        if path == "/api/monte-carlo":
            if method == "GET":
                return self._jsonResponse(200, self.simulator.runSim())
            if method == "POST":
                try:
                    req = json.loads(body.decode("utf-8") or "{}") if body else {}
                    return self._jsonResponse(200, self.simulator.runSim(req))
                except (ValueError, json.JSONDecodeError) as exc:
                    return self._jsonResponse(400, {"error": str(exc)})

        if path == "/api/ledger" and method == "GET":
            if not self.policy.can_read(roles, "metafin:ledger"):
                return self._jsonResponse(
                    403, {"error": "family or root role required for ledger access"}
                )
            entries = self.ledger.loadEntries(
                currency=query.get("currency", ""),
                entity=query.get("entity", ""),
                year=year_val,
            )
            return self._jsonResponse(200, {"entry_count": len(entries), "entries": entries})

        if path in ("/api/override", "/api/reconcile-transfers") and method == "POST":
            return self._handleWriteApi(path, roles, body)

        return self._jsonResponse(404, {"error": f"Unknown API endpoint {method} {path}"})

    def dispatchRequest(
        self,
        method: str,
        raw_target: str,
        headers: typing.Optional[typing.Mapping[str, str]] = None,
        body: bytes = b"",
    ) -> typing.Tuple[int, typing.Dict[str, str], typing.Iterator[bytes]]:
        """Route /api/* JSON endpoints and delegate Borg + SPA assets to BorgWebServer."""
        parsed = urllib.parse.urlsplit(raw_target or "/")
        path = parsed.path or "/"
        if path.startswith("/api/"):
            q_map = {k: v[-1] for k, v in urllib.parse.parse_qs(parsed.query).items() if v}
            principal = self.authenticate(headers=headers, query_params=q_map)
            return self._handleApi(method.upper(), path, q_map, principal, body)
        return self.borg.dispatch_request(method, raw_target, headers=headers, body=body)

    def createHttpServer(
        self,
        host: str = "127.0.0.1",
        port: int = DEFAULT_PORT,
        bind_activate: bool = True,
    ) -> http.server.ThreadingHTTPServer:
        """Create a ThreadingHTTPServer bound to MetafinServer.dispatchRequest."""
        outer = self

        class _Handler(http.server.BaseHTTPRequestHandler):
            def _run(self) -> None:
                length = int(self.headers.get("Content-Length") or "0")
                raw_body = self.rfile.read(length) if length > 0 else b""
                hdr_dict = {k: v for k, v in self.headers.items()}
                status, resp_hdrs, chunks = outer.dispatchRequest(
                    self.command, self.path, headers=hdr_dict, body=raw_body
                )
                self.send_response(status)
                for hk, hv in resp_hdrs.items():
                    self.send_header(hk, hv)
                self.end_headers()
                if self.command != "HEAD":
                    for chunk in chunks:
                        self.wfile.write(chunk)

            def do_GET(self) -> None:  # noqa: N802
                self._run()

            def do_POST(self) -> None:  # noqa: N802
                self._run()

            def do_HEAD(self) -> None:  # noqa: N802
                self._run()

            def log_message(self, fmt: str, *args: typing.Any) -> None:
                return

        return http.server.ThreadingHTTPServer((host, int(port)), _Handler, bind_and_activate=bind_activate)
