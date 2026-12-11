"""Command line: `python -m kb.cli ingest | status`."""

from __future__ import annotations

import json
import sys
from dataclasses import asdict

from .config import Settings, configure_logging, load_env
from .ingest import IngestError, index_is_current, ingest


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    load_env()
    settings = Settings.from_env()
    configure_logging(settings.log_level)
    cmd = args[0] if args else "status"
    if cmd == "ingest":
        try:
            report = ingest(settings)
        except IngestError as exc:
            print(f"INGEST FAILED: {exc}", file=sys.stderr)
            return 1
        print(json.dumps({k: v for k, v in asdict(report).items() if k != "source_sha256"}, indent=2))
        return 0
    if cmd == "status":
        print("index current" if index_is_current(settings) else "index missing or stale: run `ingest`")
        return 0
    print("usage: python -m kb.cli [ingest|status]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
