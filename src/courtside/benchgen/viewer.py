"""Write a local HTML viewer for a generated benchmark (co-dev only, never for the rules author).

    uv run python -m courtside.benchgen.viewer --out benchmark/output

Reads packets/ and labels.json from --out and writes viewer.html next to them. The page is
self-contained (data embedded, no network), so it opens straight from disk.
"""

import argparse
import json
from pathlib import Path

from courtside.packetset import load_packet_dir

TEMPLATE = Path(__file__).with_name("viewer.html")


def build(out: Path) -> Path:
    packets = [p.model_dump(mode="json") for p in load_packet_dir(out / "packets")]
    labels = json.loads((out / "labels.json").read_text(encoding="utf-8"))
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    data = json.dumps({"packets": packets, "labels": labels, "manifest": manifest})
    # "</" inside a script tag would end it early
    html = TEMPLATE.read_text(encoding="utf-8").replace("__DATA__", data.replace("</", "<\\/"))
    path = out / "viewer.html"
    path.write_text(html, encoding="utf-8")
    return path


def main() -> None:
    parser = argparse.ArgumentParser(prog="courtside.benchgen.viewer")
    parser.add_argument("--out", type=Path, default=Path("benchmark/output"))
    print(build(parser.parse_args().out))


if __name__ == "__main__":
    main()
