import pathlib, sys, zipfile
sys.path.insert(0,str(pathlib.Path('desktop').resolve()))
import updates
assert updates.version('{"version":"1.6.17"}','json')=={'version':'1.6.17'}
assert updates.version('<title>DreamGame V7.08 Beta</title>','title')=={'version':'7.08','channel':'Beta'}
assert updates.version("version:'7.08',channel:'Beta'",'release')=={'version':'7.08','channel':'Beta'}
assert updates.version('{"version":"bad"}','json') is None
r=updates.request('https://api.github.com/repos/a/b','SECRET','application/octet-stream')
assert 'Authorization' not in r.headers and r.unredirected_hdrs.get('Authorization')=='Bearer SECRET'
assert updates.public_metadata({'x':{'pack':{'version':'1.2','releasedAt':'','assetId':1,'digest':'private'}}})=={'x':{'pack':{'version':'1.2','releasedAt':''}}}
with zipfile.ZipFile('public/DreamHub-Desktop.zip') as z:
    assert z.testzip() is None
    for name in ['dreamhub.py','updates.py','catalog.json','README.txt','START-DREAMHUB.bat','icon-192.png']:
        assert z.read(name)==(pathlib.Path('desktop')/name).read_bytes(),name
assert updates.version('{"version":"0.0.10"}','jsonCompact')=={'version':'0.010'}
assert updates.version('# DreamDrive V0.012 — prototype','readme')=={'version':'0.012'}
print('Desktop metadata and ZIP: OK')

assert all(a.get('categories') for a in __import__('json').loads(pathlib.Path('desktop/catalog.json').read_text(encoding='utf-8')))
