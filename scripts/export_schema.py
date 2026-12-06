#!/usr/bin/env python3
"""Write (or check) docs/schema.json from the dictionary.

    python3 scripts/export_schema.py            # rewrite docs/schema.json
    python3 scripts/export_schema.py --check    # exit 1 if the file is stale
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.schema import build_schema  # noqa: E402
from app.taxonomy import load_taxonomy  # noqa: E402

TARGET = ROOT / "docs" / "schema.json"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    arguments = parser.parse_args(argv)
    rendered = json.dumps(build_schema(load_taxonomy()), ensure_ascii=False, indent=2) + "\n"
    if arguments.check:
        if not TARGET.exists() or TARGET.read_text(encoding="utf-8") != rendered:
            print("docs/schema.json is stale: run python3 scripts/export_schema.py", file=sys.stderr)
            return 1
        print("docs/schema.json matches the dictionary")
        return 0
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(rendered, encoding="utf-8")
    print(f"wrote {TARGET.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
