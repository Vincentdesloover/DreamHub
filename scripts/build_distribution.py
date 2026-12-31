#!/usr/bin/env python3
"""Materialize the pinned DreamHub release before Cloudflare asset upload."""
from pathlib import Path
import json
from materialize_distribution import materialize, unique_object, require

ROOT = Path(__file__).resolve().parents[1]
def main():
    config = json.loads((ROOT / "distribution-release.json").read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    require(set(config) == {"tag", "asset", "sha256", "bytes", "sequence"}, "Unexpected release configuration")
    manifest = materialize(ROOT / "public", None, config["sha256"], config["bytes"], config["sequence"], tag=config["tag"], asset=config["asset"])
    print(f"Verified Cloudflare distribution: sequence {manifest['sequence']}, {len(manifest['packages'])} packages")
if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # A redirect can contain a temporary token; never print exception details.
        raise SystemExit(f"Distribution materialization refused ({type(exc).__name__})") from None
