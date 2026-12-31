#!/usr/bin/env python3
"""Copy shared PWA assets, then generate native-only embedded catalogue and version.
The restrictive WebView CSP remains unchanged. Never modify public source assets."""
from pathlib import Path
import shutil,hashlib,json,re
root=Path(__file__).resolve().parents[1]
src=root/'web-common' if (root/'web-common').is_dir() else root.parent/'public'
dst=root/'native'/'frontend';dst.mkdir(parents=True,exist_ok=True)
for p in src.rglob('*'):
 if p.is_file() and p.suffix!='.zip':
  rel=p.relative_to(src);out=dst/rel;out.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,out)
  assert hashlib.sha256(out.read_bytes()).digest()==hashlib.sha256(p.read_bytes()).digest()
base=json.loads((src/'catalog.json').read_text(encoding='utf-8'))
extra=json.loads((root/'native'/'catalog-additions.json').read_text(encoding='utf-8'))
assert isinstance(base,list) and base and isinstance(extra,list)
assert [row['id'] for row in extra]==['dreamweb','dwcdb','animyougestion']
catalog=base+extra
assert len({row['id'] for row in catalog})==len(catalog)
assert all(isinstance(row.get('name'),str) and row['name'] and isinstance(row.get('description'),str) and isinstance(row.get('initials'),str) for row in catalog)
# Both the same exact Rust include_str! catalogue and bootstrap script come from
# one object at build time. The bootstrap is local, immutable inside the PE.
(dst/'catalog.json').write_text(json.dumps(catalog,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
(dst/'native-catalog.js').write_text('window.__ANIMYOU_NATIVE_CATALOG__ = '+json.dumps(catalog,ensure_ascii=True,separators=(',',':'))+';\n',encoding='utf-8')
config=json.loads((root/'native'/'tauri.conf.json').read_text(encoding='utf-8'))
version=config['version'];assert re.fullmatch(r'\d+\.\d+\.\d+',version)
html=(dst/'index.html').read_text(encoding='utf-8')
for pattern,replacement in [
 (r'<meta name="version" content="[^"]+">',f'<meta name="version" content="{version}">'),
 (r'<title>DreamHub V[^<]+</title>',f'<title>DreamHub V{version}</title>'),
 (r'<p>V[\d.]+ · Animyou</p>',f'<p>V{version} · Animyou</p>'),
 (r'<script defer src="app\.js\?v=\d+"></script>',f'<script defer src="native-catalog.js?v={version}"></script><script defer src="app.js?v={version}"></script>'),
]:
 html,n=re.subn(pattern,replacement,html);assert n==1,pattern
(dst/'index.html').write_text(html,encoding='utf-8')
print(f'Native assets synchronized; embedded catalogue {len(base)} original + {len(extra)} verified web links, version {version}.')
