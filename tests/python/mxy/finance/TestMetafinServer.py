"""Unit tests for mxy.finance.MetafinServer and CLI entrypoints."""

import contextlib
import importlib.util
import io
import json
import os
import pathlib
import sys
import tempfile
import typing
import unittest

_PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[4]
_PROJECTS_ROOT = _PROJECT_ROOT.parent
for _p in (
    _PROJECT_ROOT / "lib" / "python",
    _PROJECTS_ROOT / "core" / "lib" / "python",
):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy import finance  # MetafinServer, MonteCarloSim, Paths, StatementParser


class _FastSim(finance.MonteCarloSim):
    """Bounded-path simulator keeping non-benchmark server staging tests fast."""

    def runSim(
        self, params: typing.Optional[typing.Mapping[str, typing.Any]] = None
    ) -> typing.Dict[str, typing.Any]:
        """Run 20-path 10-year simulation unless caller specifies bounds."""
        cfg = dict(params or {})
        cfg.setdefault("paths", 20)
        cfg.setdefault("horizon_years", 10)
        return super().runSim(cfg)


class TestMetafinServer(unittest.TestCase):
    """Verify Port 7708 resolution, Borg endpoints, RBAC exports, and CLIs."""

    @classmethod
    def setUpClass(cls) -> None:
        """Build one shared staged MetafinServer for read-only route tests."""
        cls._tmp = tempfile.TemporaryDirectory()
        cls.shared_paths = cls._seedWebRoot(pathlib.Path(cls._tmp.name).resolve())
        cls.shared_srv = finance.MetafinServer.fromEnv(
            paths=cls.shared_paths,
            environ={"METAFIN_AUTH_SECRET": "unit-test-secret-key-2026"},
            auto_stage=False,
        )
        cls.shared_srv.simulator = _FastSim()
        cls.shared_srv.publisher.simulator = cls.shared_srv.simulator
        cls.shared_srv.stageBundles(version="1.0.0")

    @classmethod
    def tearDownClass(cls) -> None:
        """Release shared temporary web root workspace."""
        cls._tmp.cleanup()

    @staticmethod
    def _seedWebRoot(root: pathlib.Path) -> finance.Paths:
        """Copy finance/web static files into an isolated temporary workspace."""
        paths = finance.Paths(projects_root=root)
        web_dir = paths.webDir()
        web_dir.mkdir(parents=True, exist_ok=True)
        for name in ("index.html", "styles.css", "app.js"):
            src = _PROJECT_ROOT / "web" / name
            (web_dir / name).write_text(
                src.read_text(encoding="utf-8"), encoding="utf-8"
            )
        return paths

    @staticmethod
    def _readJson(resp: tuple) -> tuple[int, dict]:
        """Consume dispatchRequest response iterator and parse JSON body."""
        status, _hdrs, chunks = resp
        raw = b"".join(chunks)
        return status, json.loads(raw.decode("utf-8"))

    @staticmethod
    def _readText(resp: tuple) -> tuple[int, dict, str]:
        """Consume dispatchRequest response iterator and decode UTF-8 text."""
        status, hdrs, chunks = resp
        raw = b"".join(chunks)
        return status, hdrs, raw.decode("utf-8")

    def test_resolveHostPort(self) -> None:
        """Default host/port is 127.0.0.1:7708; Cloud Run PORT binds 0.0.0.0."""
        cls = finance.MetafinServer
        self.assertEqual(cls.resolveHostPort(environ={}), ("127.0.0.1", 7708))
        self.assertEqual(
            cls.resolveHostPort(environ={"PORT": "8080"}),
            ("0.0.0.0", 8080),
        )
        self.assertEqual(
            cls.resolveHostPort(
                host="127.0.0.1", port=7799, environ={"PORT": "8080"}
            ),
            ("127.0.0.1", 7799),
        )

    def test_dispatchRequest_borg(self) -> None:
        """Borg /healthz, /statusz, /artifactz, and /actionz enforce RBAC."""
        srv = self.shared_srv
        st_h, health = self._readJson(srv.dispatchRequest("GET", "/healthz"))
        self.assertEqual(st_h, 200)
        self.assertEqual(health["project"], "finance")

        st_s, status = self._readJson(srv.dispatchRequest("GET", "/statusz"))
        self.assertEqual(st_s, 200)
        roles = status["principal"]["roles"]
        self.assertTrue("public" in roles, f"Missing 'public' in {roles!r}")

        st_a, pub_arts = self._readJson(srv.dispatchRequest("GET", "/artifactz"))
        self.assertEqual(st_a, 200)
        self.assertEqual(pub_arts["count"], 1)
        pub_item = pub_arts["artifacts"][0]
        pub_rel = str(pub_item.get("path") or pub_item.get("id") or "").lstrip("/")
        self.assertTrue(pub_rel.endswith("demo_bundle.json"))

        st_stream, payload = self._readJson(
            srv.dispatchRequest("GET", f"/artifactz/{pub_rel}")
        )
        self.assertEqual(st_stream, 200)
        self.assertTrue("demo_rollup" in payload, f"Keys: {sorted(payload)!r}")

        root_tok = srv.auth.issue_session_token(
            {"sub": "wade@hq.example.com", "roles": ["root"]}
        )
        root_hdr = {"Authorization": f"Bearer {root_tok}"}
        st_ra, root_arts = self._readJson(
            srv.dispatchRequest("GET", "/artifactz", headers=root_hdr)
        )
        self.assertEqual(st_ra, 200)
        self.assertEqual(root_arts["count"], 8)

        priv_rels = [
            str(it.get("path") or it.get("id") or "").lstrip("/")
            for it in root_arts["artifacts"]
            if str(it.get("path") or it.get("id") or "").lstrip("/") != pub_rel
        ]
        st_masked, _ = self._readJson(
            srv.dispatchRequest("GET", f"/artifactz/{priv_rels[0]}")
        )
        self.assertEqual(st_masked, 404)

        st_act, acts = self._readJson(
            srv.dispatchRequest("GET", "/actionz", headers=root_hdr)
        )
        self.assertEqual(st_act, 200)
        self.assertEqual(len(acts["actions"]), 4)

    def test_dispatchRequest_spa(self) -> None:
        """Root SPA route serves HTML5 index with reconcile and CPA hooks."""
        st_idx, idx_hdrs, idx_txt = self._readText(
            self.shared_srv.dispatchRequest("GET", "/")
        )
        self.assertEqual(st_idx, 200)
        ctype = idx_hdrs.get("Content-Type", "")
        self.assertTrue(
            "text/html" in ctype,
            f"Expected text/html Content-Type, got {ctype[:80]!r}",
        )
        for needle in ("reconcile-transfers-btn", "cra_t2125.csv"):
            self.assertTrue(
                needle in idx_txt,
                f"Missing {needle!r} in {len(idx_txt)}B SPA "
                f"(head={idx_txt[:120]!r})",
            )

    def test_dispatchRequest_rbac(self) -> None:
        """Public gets 403 on /api/ledger; advisor gets live summary; family reads."""
        with tempfile.TemporaryDirectory() as tmp:
            paths = self._seedWebRoot(pathlib.Path(tmp).resolve())
            srv = finance.MetafinServer(
                paths=paths, secret_key="rbac-test-secret-key-2026"
            )
            tx = finance.StatementParser().parseCsv(
                "Date,Description,Amount\n"
                "2026-11-03,Secret Household Clinic,-310.00\n",
                account_id="priv_chk",
                currency="CAD",
            )["transactions"][0]
            srv.ledger.recordStatementTx(
                tx,
                contra_account="Expenses:Personal:Living",
                category="personal_living",
                entity="personal",
            )

            st_pub_sum, pub_sum = self._readJson(
                srv.dispatchRequest("GET", "/api/summary")
            )
            self.assertEqual(st_pub_sum, 200)
            self.assertEqual(pub_sum["mode"], "sanitized_demo")

            st_pub_led, _ = self._readJson(
                srv.dispatchRequest("GET", "/api/ledger")
            )
            self.assertEqual(st_pub_led, 403)

            adv_tok = srv.auth.issue_session_token(
                {"sub": "cpa@firm.ca", "roles": ["advisor"]}
            )
            adv_hdr = {"Authorization": f"Bearer {adv_tok}"}
            st_adv_sum, adv_sum = self._readJson(
                srv.dispatchRequest("GET", "/api/summary", headers=adv_hdr)
            )
            self.assertEqual(st_adv_sum, 200)
            self.assertEqual(adv_sum["mode"], "live")
            st_adv_led, _ = self._readJson(
                srv.dispatchRequest("GET", "/api/ledger", headers=adv_hdr)
            )
            self.assertEqual(st_adv_led, 403)

            fam_tok = srv.auth.issue_session_token(
                {"sub": "fam@hq.example.com", "roles": ["family"]}
            )
            fam_hdr = {"Authorization": f"Bearer {fam_tok}"}
            st_fam_led, fam_led = self._readJson(
                srv.dispatchRequest("GET", "/api/ledger", headers=fam_hdr)
            )
            self.assertEqual(st_fam_led, 200)
            self.assertEqual(fam_led["entry_count"], 1)

    def test_dispatchRequest_override(self) -> None:
        """POST /api/override denies family role and succeeds for root role."""
        with tempfile.TemporaryDirectory() as tmp:
            paths = self._seedWebRoot(pathlib.Path(tmp).resolve())
            srv = finance.MetafinServer(
                paths=paths, secret_key="rbac-test-secret-key-2026"
            )
            tx = finance.StatementParser().parseCsv(
                "Date,Description,Amount\n"
                "2026-11-03,Secret Household Clinic,-310.00\n",
                account_id="priv_chk",
                currency="CAD",
            )["transactions"][0]
            srv.ledger.recordStatementTx(
                tx,
                contra_account="Expenses:Personal:Living",
                category="personal_living",
                entity="personal",
            )
            fam_tok = srv.auth.issue_session_token(
                {"sub": "fam@hq.example.com", "roles": ["family"]}
            )
            ov_body = json.dumps(
                {"tx_id": tx["tx_id"], "category": "office_supplies"}
            ).encode("utf-8")
            st_fam, _ = self._readJson(
                srv.dispatchRequest(
                    "POST",
                    "/api/override",
                    headers={"Authorization": f"Bearer {fam_tok}"},
                    body=ov_body,
                )
            )
            self.assertEqual(st_fam, 403)

            root_tok = srv.auth.issue_session_token(
                {"sub": "root@hq.example.com", "roles": ["root"]}
            )
            rt_body = json.dumps(
                {
                    "tx_id": tx["tx_id"],
                    "category": "office_supplies",
                    "entity": "smb",
                }
            ).encode("utf-8")
            st_rt, rt_ov = self._readJson(
                srv.dispatchRequest(
                    "POST",
                    "/api/override",
                    headers={"Authorization": f"Bearer {root_tok}"},
                    body=rt_body,
                )
            )
            self.assertEqual(st_rt, 200)
            self.assertTrue(rt_ov["ok"])

    def test_dispatchRequest_exports(self) -> None:
        """Advisor downloads CPA packs while family reads trial balance CSV."""
        with tempfile.TemporaryDirectory() as tmp:
            paths = self._seedWebRoot(pathlib.Path(tmp).resolve())
            srv = finance.MetafinServer(
                paths=paths, secret_key="export-test-secret-2026"
            )
            chk_tx = finance.StatementParser().parseCsv(
                "Date,Description,Amount\n2026-06-10,Online Card Settlement,-425.00\n",
                account_id="chk",
                currency="CAD",
            )["transactions"][0]
            srv.ledger.recordStatementTx(
                chk_tx, asset_account="Assets:Bank:Checking", entity="smb"
            )

            st_pub, _ = self._readJson(
                srv.dispatchRequest("GET", "/api/export/cra_t2125.csv")
            )
            self.assertEqual(st_pub, 403)

            adv_tok = srv.auth.issue_session_token(
                {"sub": "cpa@firm.ca", "roles": ["advisor"]}
            )
            adv_hdr = {"Authorization": f"Bearer {adv_tok}"}
            st_cra, cra_hdrs, cra_csv = self._readText(
                srv.dispatchRequest(
                    "GET", "/api/export/cra_t2125.csv", headers=adv_hdr
                )
            )
            self.assertEqual(st_cra, 200)
            self.assertTrue("attachment" in cra_hdrs.get("Content-Disposition", ""))
            self.assertTrue("RECONCILIATION_PROOF" in cra_csv)

            st_html, html_hdrs, html_txt = self._readText(
                srv.dispatchRequest(
                    "GET", "/api/export/accountant_pack.html", headers=adv_hdr
                )
            )
            self.assertEqual(st_html, 200)
            self.assertTrue("text/html" in html_hdrs.get("Content-Type", ""))
            self.assertTrue("@media print" in html_txt)

            st_adv_tb, _ = self._readJson(
                srv.dispatchRequest(
                    "GET", "/api/export/trial_balance_cad.csv", headers=adv_hdr
                )
            )
            self.assertEqual(st_adv_tb, 403)

            fam_tok = srv.auth.issue_session_token(
                {"sub": "fam@hq.example.com", "roles": ["family"]}
            )
            st_tb, _, tb_csv = self._readText(
                srv.dispatchRequest(
                    "GET",
                    "/api/export/trial_balance_cad.csv",
                    headers={"Authorization": f"Bearer {fam_tok}"},
                )
            )
            self.assertEqual(st_tb, 200)
            self.assertTrue("Assets:Bank:Checking" in tb_csv)

    def test_dispatchRequest_reconcile(self) -> None:
        """POST /api/reconcile-transfers enforces root role and clears pairs."""
        with tempfile.TemporaryDirectory() as tmp:
            paths = self._seedWebRoot(pathlib.Path(tmp).resolve())
            srv = finance.MetafinServer(
                paths=paths, secret_key="export-test-secret-2026"
            )
            parser = finance.StatementParser()
            chk_tx = parser.parseCsv(
                "Date,Description,Amount\n2026-06-10,Online Card Settlement,-425.00\n",
                account_id="chk",
                currency="CAD",
            )["transactions"][0]
            card_tx = parser.parseCsv(
                "Date,Description,Amount\n2026-06-12,Thank You Payment,425.00\n",
                account_id="card",
                currency="CAD",
            )["transactions"][0]
            srv.ledger.recordStatementTx(
                chk_tx, asset_account="Assets:Bank:Checking", entity="smb"
            )
            srv.ledger.recordStatementTx(
                card_tx, asset_account="Liabilities:Card:Visa", entity="smb"
            )

            adv_tok = srv.auth.issue_session_token(
                {"sub": "cpa@firm.ca", "roles": ["advisor"]}
            )
            st_adv, _ = self._readJson(
                srv.dispatchRequest(
                    "POST",
                    "/api/reconcile-transfers",
                    headers={"Authorization": f"Bearer {adv_tok}"},
                )
            )
            self.assertEqual(st_adv, 403)

            root_tok = srv.auth.issue_session_token(
                {"sub": "root@hq.example.com", "roles": ["root"]}
            )
            st_rec, rec_out = self._readJson(
                srv.dispatchRequest(
                    "POST",
                    "/api/reconcile-transfers",
                    headers={"Authorization": f"Bearer {root_tok}"},
                    body=json.dumps({"window_days": 5}).encode("utf-8"),
                )
            )
            self.assertEqual(st_rec, 200)
            self.assertEqual(rec_out["matched_pairs"], 1)
            self.assertEqual(rec_out["reclassified_entries"], 2)
            self.assertTrue(rec_out["zero_cent_cleared"])

    def test_dispatchRequest_sim(self) -> None:
        """POST /api/monte-carlo returns trajectories and rejects bad JSON."""
        req_body = json.dumps(
            {"seed": 7, "paths": 60, "horizon_years": 25}
        ).encode("utf-8")
        st_ok, mc = self._readJson(
            self.shared_srv.dispatchRequest(
                "POST", "/api/monte-carlo", body=req_body
            )
        )
        self.assertEqual(st_ok, 200)
        self.assertEqual(len(mc["years"]), 26)
        self.assertLess(mc["elapsed_ms"], 150.0)

        st_bad, _ = self._readJson(
            self.shared_srv.dispatchRequest(
                "POST",
                "/api/monte-carlo",
                body=json.dumps({"paths": -5}).encode("utf-8"),
            )
        )
        self.assertEqual(st_bad, 400)

    def test_createHttpServer(self) -> None:
        """createHttpServer binds 127.0.0.1:7708 and serve_metafin parses port."""
        srv_path = _PROJECT_ROOT / "bin" / "serve_finance.py"
        srv_spec = importlib.util.spec_from_file_location(
            "serve_metafin_mod", srv_path
        )
        assert srv_spec is not None and srv_spec.loader is not None
        srv_mod = importlib.util.module_from_spec(srv_spec)
        srv_spec.loader.exec_module(srv_mod)
        parsed_srv = srv_mod.buildParser().parse_args(["--port", "7708"])
        self.assertEqual(parsed_srv.port, 7708)

        httpd = self.shared_srv.createHttpServer(
            host="127.0.0.1", port=7708, bind_activate=False
        )
        self.assertEqual(httpd.server_address, ("127.0.0.1", 7708))
        httpd.server_close()

    def test_flow_cli(self) -> None:
        """Zero-CWD metafin_cli verify runs cleanly outside repository root."""
        cli_path = _PROJECT_ROOT / "bin" / "finance_cli.py"
        spec = importlib.util.spec_from_file_location("metafin_cli_srv", cli_path)
        assert spec is not None and spec.loader is not None
        cli_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli_mod)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = pathlib.Path(tmp).resolve()
            data_dir = tmp_root / "isolated_data"
            prev_cwd = pathlib.Path.cwd()
            try:
                os.chdir(tmp_root)
                ver_buf = io.StringIO()
                with contextlib.redirect_stdout(ver_buf):
                    rc_ver = cli_mod.main(["verify", "--data-dir", str(data_dir)])
                self.assertEqual(rc_ver, 0)
                ver_out = ver_buf.getvalue()
                for needle in ("Metafin Verification Summary", "Verified Metafin"):
                    self.assertTrue(
                        needle in ver_out,
                        f"Missing {needle!r} in {len(ver_out)}B stdout "
                        f"(head={ver_out[:120]!r})",
                    )
            finally:
                os.chdir(prev_cwd)


if __name__ == "__main__":
    unittest.main()
