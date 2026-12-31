"""Only on disposable Windows CI checkout. Never changes published version."""
from pathlib import Path
import json
root = Path(__file__).resolve().parents[1] / "native"
p = root/"Cargo.toml"
s = p.read_text(encoding="utf-8")
assert 'version = "0.90.0"' in s
p.write_text(s.replace('version = "0.90.0"', 'version = "0.90.1"', 1), encoding="utf-8")
p = root/"Cargo.lock"
s = p.read_text(encoding="utf-8")
old = 'name = "dreamhub-windows"\nversion = "0.90.0"'
assert old in s
p.write_text(s.replace(old, old.replace("0.90.0", "0.90.1"), 1), encoding="utf-8")
p = root/"tauri.conf.json"
d = json.loads(p.read_text(encoding="utf-8"))
d["version"] = "0.90.1"
d["app"]["windows"][0]["title"] = "DreamHub V0.90.1"
p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
