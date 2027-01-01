#!/usr/bin/env python3
"""Materialize immutable native frontend directly from tracked, reviewed source.
No git patch, no worktree text normalization, no changes to public PWA."""
from pathlib import Path
import shutil,hashlib,json,re
root=Path(__file__).resolve().parents[1]
src=root.parent/'public'
native=root/'native'/'frontend-source'
dst=root/'native'/'frontend';dst.mkdir(parents=True,exist_ok=True)
def write(path,raw):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(raw)
    assert path.read_bytes()==raw
# Native assets are canonical UTF-8/LF, independently of CRLF checkout.
# Only known text extensions are normalized; all binary images remain exact.
text_extensions={'.js','.css','.html','.json','.webmanifest','.svg','.txt'}
def text_bytes(raw):
    text=raw.decode('utf-8').replace('\r\n','\n')
    assert '\r' not in text
    return text.encode('utf-8')
# Native uses its independent Rust trust authority. Never embed the PWA
# verifier (including its production public key) or its parser in a native PE.
pwa_only={'forge-platforms.js','strict-json.js'}
for name in pwa_only:
    assert not (dst/name).exists(),f'Stale PWA-only generated file: {name}; use a fresh native output'
for p in sorted(src.rglob('*')):
    if p.is_file() and p.suffix!='.zip' and p.relative_to(src).as_posix() not in pwa_only:
        raw=p.read_bytes()
        write(dst/p.relative_to(src),text_bytes(raw) if p.suffix in text_extensions else raw)
catalog=json.loads((src/'catalog.json').read_bytes())
assert isinstance(catalog,list) and len(catalog)==23
assert len({r['id'] for r in catalog})==23
assert all(r.get('section') in ('production','web','gestion','utilitaires','prototype') for r in catalog)
assert all(isinstance(r.get(k),str) and r[k] for r in catalog for k in ('id','name','description','initials'))
write(dst/'catalog.json',(json.dumps(catalog,ensure_ascii=False,indent=2)+'\n').encode())
write(dst/'native-catalog.js',('window.__ANIMYOU_NATIVE_CATALOG__ = '+json.dumps(catalog,ensure_ascii=True,separators=(',',':'))+';\n').encode())
version=json.loads((root/'native'/'tauri.conf.json').read_bytes())['version']
assert re.fullmatch(r'\d+\.\d+\.\d+',version)
for name in ('app.js','style.css','index.html'):
    raw=(native/name).read_bytes()
    # Canonical LF output even when a Windows checkout uses CRLF. Binary assets are never normalized.
    text=raw.decode('utf-8').replace('\r\n','\n')
    assert '\r' not in text
    if name=='index.html':
        assert text.count('<meta name="version" content="0.92.0">')==1
        text=text.replace('0.92.0',version)
        assert f'<title>Forge V{version}</title>' in text
        assert f'native-catalog.js?v={version}' in text
    write(dst/name,text.encode())
print(f'Forge native materialized; {len(catalog)} exact PWA catalogue rows, version {version}.')
