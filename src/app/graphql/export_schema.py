"""Export the deterministic SDL.

Usage:
    uv run python -m app.graphql.export_schema             # print to stdout
    uv run python -m app.graphql.export_schema schema/schema.graphql
"""

import sys
from pathlib import Path

from app.graphql.schema import build_export_schema


def render_sdl() -> str:
    return str(build_export_schema()) + "\n"


def main() -> int:
    sdl = render_sdl()
    if len(sys.argv) > 1:
        target = Path(sys.argv[1])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(sdl, encoding="utf-8", newline="\n")
        sys.stdout.write(f"wrote {target} ({len(sdl)} bytes)\n")
    else:
        sys.stdout.write(sdl)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
