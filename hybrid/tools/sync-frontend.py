#!/usr/bin/env python3
"""One shared frontend; copy only the exact PWA assets into the native build."""
from pathlib import Path
import shutil,hashlib
root=Path(__file__).resolve().parents[1];src=root/'web-common' if (root/'web-common').is_dir() else root.parent/'public';dst=root/'native'/'frontend';dst.mkdir(parents=True,exist_ok=True)
for p in src.rglob('*'):
 if p.is_file() and p.suffix!='.zip':
  rel=p.relative_to(src);out=dst/rel;out.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,out)
  assert hashlib.sha256(out.read_bytes()).digest()==hashlib.sha256(p.read_bytes()).digest()
print('Native assets synchronized from common PWA source')
