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
    for name in ['dreamhub.py','updates.py','catalog.json','README.txt','START-DREAMHUB.bat','icon-192.png','pairing.py','setup_windows.py','INSTALL-DREAMHUB.bat']:
        assert z.read(name)==(pathlib.Path('desktop')/name).read_bytes(),name
    # The downloadable desktop ZIP intentionally contains the full official 192 px
    # PWA icons; the standalone desktop source contains its pinned 38 px thumbnails.
    for legacy,official in [('photolab.png','Bitmap.png'),('vectorlab.png','Vector.png')]:
        assert z.read(legacy)==(pathlib.Path('public/icons')/official).read_bytes(),legacy
assert updates.version('{"version":"0.0.10"}','jsonCompact')=={'version':'0.010'}
assert updates.version('# DreamDrive V0.012 — prototype','readme')=={'version':'0.012'}
print('Desktop metadata and ZIP: OK')

assert all(a.get('categories') for a in __import__('json').loads(pathlib.Path('desktop/catalog.json').read_text(encoding='utf-8')))

from pairing import Pairing,trusted_request,ORIGIN,HOST
now=[100.0]; p=Pairing(lambda:now[0])
assert trusted_request(HOST,ORIGIN) and not trusted_request(HOST,'https://evil.example') and not trusted_request('localhost:47831',ORIGIN) and not trusted_request(HOST,None)
k=p.request(); assert k and p.request() is None
assert p.status(k,'secret')=={'status':'pending'}
assert p.next_prompt()==k and p.next_prompt() is None
p.decide(k,True); assert p.status(k,'secret')=={'status':'approved','token':'secret'}
assert p.status(k,'secret')=={'status':'expired'}
now[0]+=4;k=p.request();p.next_prompt();p.decide(k,False);assert p.status(k,'secret')=={'status':'denied'}
now[0]+=4;k=p.request();now[0]+=121;assert p.status(k,'secret')=={'status':'expired'}
print('Pairing security: OK')


# Exercise the real loopback handler without opening a GUI.
import http.client, json, os, queue, tempfile, threading
from types import SimpleNamespace
from http.server import ThreadingHTTPServer
with tempfile.TemporaryDirectory() as tmp:
    os.environ['LOCALAPPDATA']=tmp
    from dreamhub import BridgeHandler
    hub=SimpleNamespace(token='secret-token',pairing=Pairing(),snapshot={'agentVersion':'0.85'},catalog=[{'id':'dreamstopmotion','kind':'desktop'},{'id':'dreamkey','kind':'web'}],requests=queue.Queue(maxsize=1),busy=False,bridge_busy=False,pending_install=None)
    server=ThreadingHTTPServer(('127.0.0.1',0),BridgeHandler);server.hub=hub
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    def call(method,path,origin=ORIGIN,body=None,token=None,pair=False,host=HOST):
        conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=3)
        headers={'Host':host,'Origin':origin}
        if token is not None:headers['X-DreamHub-Token']=token
        if pair:headers['X-DreamHub-Pair']='1'
        if body is not None:headers['Content-Type']='application/json'
        conn.request(method,path,body=json.dumps(body) if body is not None else None,headers=headers)
        response=conn.getresponse();data=response.read();out=(response.status,response.getheader('Access-Control-Allow-Origin'),json.loads(data) if data else None);conn.close();return out
    try:
        assert call('GET','/hello',origin='https://evil.example',pair=True)[:2]==(403,None)
        assert call('GET','/hello',host='evil.example',pair=True)[:2]==(403,None)
        assert call('GET','/hello',pair=True)[0]==200
        assert call('GET','/state',token='wrong')[0]==403
        assert call('POST','/pair/request',origin='https://evil.example',pair=True,body={})[0]==403
        k=call('POST','/pair/request',pair=True,body={})[2]['challenge']
        assert call('POST','/pair/status',pair=True,body={'challenge':k})[2]=={'status':'pending'}
        assert hub.pairing.next_prompt()==k;hub.pairing.decide(k,True)
        assert call('POST','/pair/status',pair=True,body={'challenge':k})[2]['token']=='secret-token'
        assert call('POST','/pair/status',pair=True,body={'challenge':k})[2]=={'status':'expired'}
        assert call('GET','/state',token='secret-token')[0]==200
        assert call('POST','/action',origin='https://evil.example',token='secret-token',body={'id':'dreamstopmotion','op':'install'})[0]==403
        assert call('POST','/action',token='secret-token',body={'id':'dreamkey','op':'install'})[0]==400
        assert call('POST','/action',token='secret-token',body={'id':'dreamstopmotion','op':'install','download':'https://evil.example'})[0]==202
        assert hub.requests.get_nowait()=={'id':'dreamstopmotion','op':'install'}
    finally:
        server.shutdown();server.server_close();thread.join()
print('Loopback authorization and allowlist: OK')
