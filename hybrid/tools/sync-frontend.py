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
# Native-only update affordance: PWA public markup is unchanged.
html,n=re.subn(r'(<button id="settingsBtn"[^>]*></button>)',r'<button id="hubUpdateTop" class="primary hub-update-top" hidden>Mettre à jour</button>\1',html);assert n==1
html,n=re.subn(r'(</header>)',r'\1<div id="hubUpdateBar" class="hub-update-bar"><span id="hubUpdateStatus" role="status" aria-live="polite" hidden></span><progress id="hubUpdateProgress" aria-label="Progression de la mise à jour DreamHub" hidden></progress></div>',html);assert n==1
html,n=re.subn(r'(<section id="hubVersions" hidden><h3>DreamHub Windows</h3>)',r'\1<label class="hub-update-optin"><input id="nativeHubAuto" type="checkbox"> Mettre à jour DreamHub automatiquement au démarrage</label>',html);assert n==1
(dst/'index.html').write_text(html,encoding='utf-8')
css=(dst/'style.css').read_text(encoding='utf-8')
css+='\n/* Native-only DreamHub signed update controls. */\n.hub-update-top{background:#315CA8;border:1px solid #4874C1;color:#fff;white-space:nowrap;min-height:28px;padding:4px 10px}.hub-update-top:hover:not(:disabled){background:#3E6DB8}.hub-update-top[hidden],.hub-update-bar [hidden]{display:none!important}.hub-update-bar{display:flex;align-items:center;gap:8px;padding:0 12px;color:#A5ADB8;background:#25272B;font-size:12px}.hub-update-bar:has(#hubUpdateStatus:not([hidden])){min-height:22px}.hub-update-bar progress{width:min(30vw,300px);height:10px;accent-color:#75A6EA}.hub-update-optin{display:flex;align-items:center;gap:6px;margin:6px 0 10px}\n'
(dst/'style.css').write_text(css,encoding='utf-8')
print(f'Native assets synchronized; embedded catalogue {len(base)} original + {len(extra)} verified web links, version {version}.')
