#!/usr/bin/env python3
"""Zero-CWD HTTP server entrypoint for Metafin Borg portal on port 7708."""

import argparse
import os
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

from mxy import finance  # MetafinServer, Paths


def buildParser() -> argparse.ArgumentParser:
    """Build CLI argument parser for serve_finance.py."""
    parser = argparse.ArgumentParser(
        prog="serve_finance.py",
        description="Serve Metafin Borg portal on port 7708 or Cloud Run PORT.",
    )
    parser.add_argument(
        "--projects-root",
        default=None,
        help="Optional projects root override.",
    )
    parser.add_argument(
        "--data-dir",
        default=None,
        help="Optional finance/data directory override.",
    )
    parser.add_argument(
        "--host",
        default="",
        help="Bind host (defaults to 127.0.0.1 or 0.0.0.0 on Cloud Run).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="Bind port (defaults to PORT env or 7708).",
    )
    parser.add_argument(
        "--version",
        default="1.0.0",
        help="Service version string.",
    )
    parser.add_argument(
        "--enable-bridge",
        action="store_true",
        help="Enable local GemX loopback bridge.",
    )
    parser.add_argument(
        "--no-auto-stage",
        action="store_true",
        help="Skip automatic bundle staging on startup.",
    )
    return parser


def main(argv: typing.Optional[typing.Sequence[str]] = None) -> int:
    """Start MetafinServer HTTP listener and print workspace-relative receipt."""
    args = buildParser().parse_args(list(argv) if argv is not None else [])
    env = dict(os.environ)
    env["METAFIN_VERSION"] = str(args.version)
    if args.enable_bridge:
        env["METAFIN_ENABLE_BRIDGE"] = "1"
    paths = finance.Paths(
        projects_root=args.projects_root, data_dir=args.data_dir
    )
    host, port = finance.MetafinServer.resolveHostPort(
        host=args.host, port=args.port, environ=env
    )
    srv = finance.MetafinServer.fromEnv(
        paths=paths, environ=env, auto_stage=not args.no_auto_stage
    )
    httpd = srv.createHttpServer(host=host, port=port)
    web_rel = paths.formatRel(paths.webDir())
    portal_rel = paths.formatRel(paths.portalDir())
    print(
        f"Serving Metafin portal on http://{host}:{port}/ "
        f"(web={web_rel}, data={portal_rel})"
    )
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
