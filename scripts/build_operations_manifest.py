"""Rebuild graphql/operations/manifest.json from the example documents.

Deterministic: operations sorted by name, LF newlines, stable JSON layout.
Run after adding or changing any client operation:

    uv run python scripts/build_operations_manifest.py
"""

import hashlib
import json
import re
import sys
from pathlib import Path

OPERATIONS_DIR = Path("graphql/operations/examples")
MANIFEST_PATH = Path("graphql/operations/manifest.json")

_NAME_RE = re.compile(r"^\s*(?:query|mutation|subscription)\s+(\w+)", re.MULTILINE)


def main() -> int:
    entries = []
    for path in sorted(OPERATIONS_DIR.glob("*.graphql")):
        document = path.read_text(encoding="utf-8").replace("\r\n", "\n").strip() + "\n"
        match = _NAME_RE.search(document)
        if not match:
            sys.stderr.write(f"ERROR: {path} has no named operation\n")
            return 1
        entries.append(
            {
                "name": match.group(1),
                "sha256": hashlib.sha256(document.encode()).hexdigest(),
                "document": document,
            }
        )
    manifest = {"version": 1, "operations": entries}
    MANIFEST_PATH.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    sys.stdout.write(f"wrote {MANIFEST_PATH} with {len(entries)} operations\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
