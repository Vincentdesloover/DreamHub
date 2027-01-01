#!/usr/bin/env python3
"""Real Chromium GUI checks. Native IPC is synthetic; PWA verifies actual signed seq3 bytes."""
import argparse,json,threading,hashlib
from pathlib import Path
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright
p=argparse.ArgumentParser();p.add_argument('--chromium',required=True);p.add_argument('--official-seq3',type=Path,required=True);p.add_argument('--old-pwa',type=Path,required=True);p.add_argument('--report',type=Path);p.add_argument('--screenshot',type=Path);p.add_argument('--offline-continuation',action='store_true');args=p.parse_args()
root=Path(__file__).resolve().parents[2];public=root/'public';native=root/'hybrid/native/frontend';catalog=json.loads((public/'catalog.json').read_text());csp=json.loads((root/'hybrid/native/tauri.conf.json').read_text())['app']['security']['csp'];checks=[]
assert len(catalog)==23
known_web={r['id'] for r in catalog if r.get('published') and r.get('url')};assert len(known_web)==19
names={r['id']:r['name'] for r in catalog}
def check(name,condition=True):assert condition,name;checks.append(name);print('PASS',name)
class Handler(SimpleHTTPRequestHandler):
 def __init__(self,*args,**kwargs):super().__init__(*args,directory=str(self.server.assets) if getattr(self,'server',None) else None,**kwargs)
 def translate_path(self,path):
  path=urlparse(path).path
  rel=path.lstrip('/') or 'index.html'
  return str(self.server.assets/rel)
 def end_headers(self):
  if self.server.native:self.send_header('Content-Security-Policy',csp)
  self.send_header('Cache-Control','no-store');super().end_headers()
 def do_GET(self):
  path=urlparse(self.path).path
  if path=='/api/catalog':
   # Deliberately adversarial pack hint not a signed package.
   data=json.dumps({'apps':[{'id':'pvp','pack':{'version':'99.99.99'},'available':False},{'id':'dreamtoon','pack':{'version':'99.99.99'},'available':True}],'discovered':[]}).encode()
   self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data);return
  if path.startswith('/distribution/'):
   q=args.official_seq3/path.rsplit('/',1)[1]
   if q.name not in {'index.json','index.sig','hub-integrity.json','hub-integrity.sig'} or not q.is_file():self.send_error(404);return
   data=q.read_bytes();self.send_response(200);self.send_header('Content-Type','application/octet-stream');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data);return
  if path.startswith('/catalogue/'):self.send_error(404);return
  return super().do_GET()
 def log_message(self,*a):pass
servers=[]
def server(assets,native_mode):
 srv=ThreadingHTTPServer(('127.0.0.1',0),Handler);srv.assets=assets;srv.native=native_mode;servers.append(srv);threading.Thread(target=srv.serve_forever,daemon=True).start();return srv,f'http://127.0.0.1:{srv.server_port}/'
# Native IPC fixture. All UI interactions below use actual buttons; no Windows installation claim.
fixture=r'''
window.calls=[];window.mode='online';
const rows=__CATALOG__;
const pkg=(v,d)=>({version:v,display_version:d,channel:'stable',bytes:100,restore:false});
window.state={installed:{vectorlab:{...pkg('0.0.3','0.003'),healthy:true}},available:{photolab:pkg('0.0.3','0.003'),vectorlab:pkg('0.0.3','0.003')},history:{},standalone:{},hub_version:'0.92.0',hub_latest_version:'0.92.0',hub_updates:[],hub_update_message:'',hub_auto_update:false,hub_update_history:[],hub_check_at:1760000000,channel:'stable',auto_update:false,store:'C:\\QA',message:'',release_key:true};
window.__TAURI__={event:{listen:async()=>{}},core:{invoke:async(cmd,a)=>{window.calls.push({cmd,a});
 if(cmd==='native_catalog_snapshot'||cmd==='native_catalog_refresh')return {rows,status:{source:'bundled',sequence:0,stale:true,message:'Catalogue embarqué (fixture)'}};
 if(cmd==='native_update_ready')return false;if(cmd==='native_open_web')return null;
 if(cmd==='native_refresh'&&window.mode==='offline'){state.available={};state.hub_latest_version=null;state.hub_update_message='Catalogue inaccessible';throw Error('Catalogue inaccessible')}
 if(cmd==='native_install'){const p=state.available[a.id];if(!p)throw Error('No signed fixture package');state.installed[a.id]={...p,healthy:true};}
 return JSON.parse(JSON.stringify(state));
}}};
'''.replace('__CATALOG__',json.dumps(catalog,ensure_ascii=True))
def guard(ctx,origin,opened):
 def route(r):
  if r.request.url.startswith(origin):r.continue_()
  elif r.request.url.startswith('https://'):opened.append(r.request.url);r.fulfill(status=200,content_type='text/plain',body='synthetic local target')
  else:r.abort()
 ctx.route('**/*',route)
def all_cards(page):
 page.locator('[data-filter=all]').click();page.locator('.app').last.wait_for();assert page.locator('.app').count()==23
def assert_layout(page,mode,width):
 page.set_viewport_size({'width':width,'height':900})
 page.locator('#listBtn' if mode=='list' else '#gridBtn').click();all_cards(page)
 result=page.evaluate("""()=>[...document.querySelectorAll('.app')].map(c=>{const row=c.querySelector('.forge-card-actions'),b=[...row.querySelectorAll('button')],r=c.getBoundingClientRect();return {id:c.dataset.id,count:b.length,labels:b.map(x=>x.textContent.trim()),enabled:!b[0].disabled,widths:b.map(x=>Math.round(x.getBoundingClientRect().width)),heights:b.map(x=>Math.round(x.getBoundingClientRect().height)),contained:b.every(x=>{const z=x.getBoundingClientRect();return z.left>=r.left-1&&z.right<=r.right+1&&z.top>=r.top-1&&z.bottom<=r.bottom+1}),redundant:c.querySelector('.card-state').textContent.includes('Windows non publié')||c.querySelector('.card-state').textContent.includes('Windows indisponible')}})""")
 assert all(r['count']==2 and r['labels']==['WEB','Installer▾'] and r['contained'] and not r['redundant'] for r in result),result
 assert {r['id'] for r in result if r['enabled']}==known_web
 assert len({tuple(r['widths']) for r in result})==1 and len({tuple(r['heights']) for r in result})==1
def open_menu(page,id):
 b=page.locator(f'[data-id="{id}"] .forge-card-install');b.click()
 menu=page.locator('#menu');assert menu.is_visible()
 rows=menu.locator('[role=menuitem]');assert rows.count()==3
 assert rows.evaluate_all("(a)=>a.map(x=>x.dataset.platform)")==['Windows','macOS','Linux']
 assert rows.nth(1).is_disabled() and rows.nth(2).is_disabled()
 return b,rows.nth(0)
def sweep(page,enabled,label):
 for id in names:
  b,win=open_menu(page,id)
  assert win.is_enabled()==(id in enabled),(label,id,win.inner_text())
  page.keyboard.press('Escape');assert not page.locator('#menu').is_visible()
  assert b.evaluate('(e)=>document.activeElement===e')
 check(label+' 23/23 actual dropdowns, three platforms, Escape/focus')
def native_refresh(page):
 page.locator('#settingsBtn').click();page.locator('#nativeRefresh').click();page.wait_for_function("()=>!nativeFlight&&!hubChecking")
try:
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=args.chromium,headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
  if not args.offline_continuation:
   srv,url=server(native,True);ctx=browser.new_context(viewport={'width':1280,'height':900});guard(ctx,url,[]);page=ctx.new_page();page.add_init_script(fixture);errors=[];page.on('pageerror',lambda e: errors.append(str(e)))
   page.goto(url);page.wait_for_function("()=>document.getElementById('hubUpdateTop').textContent==='Mise à jour · À jour'")
   for mode in ('grid','list'):
    for width in (600,1028,1440):assert_layout(page,mode,width)
    sweep(page,{'photolab','vectorlab'},'Native '+mode+' online')
   check('native 19 published WEB links and fixed two-button geometry at 600/1028/1440 grid/list')
   page.locator('[data-id=photolab] .forge-card-web').click();page.wait_for_function("()=>calls.some(x=>x.cmd==='native_open_web')")
   check('native WEB action passes stable ID only',page.evaluate("calls.find(x=>x.cmd==='native_open_web').a")=={'id':'photolab'})
   b,win=open_menu(page,'photolab');assert 'V0.003 · Installer' in win.inner_text();win.click();page.wait_for_function("()=>calls.some(x=>x.cmd==='native_install')&&!nativeFlight")
   b,win=open_menu(page,'photolab');check('native installed current offers opening', 'V0.003 · Ouvrir' in win.inner_text());win.click();page.wait_for_function("()=>calls.some(x=>x.cmd==='native_launch')")
   page.evaluate("state.available.photolab={version:'0.0.4',display_version:'0.004',channel:'stable',bytes:100,restore:false}");native_refresh(page)
   b,win=open_menu(page,'photolab');check('native verified update displays new version and action','V0.004 · Mettre à jour' in win.inner_text());win.click();page.wait_for_function("()=>calls.filter(x=>x.cmd==='native_install').length===2&&!nativeFlight")
   page.evaluate("state.standalone.vectorlab='0.0.3';delete state.installed.vectorlab");native_refresh(page)
   b,win=open_menu(page,'vectorlab');check('external standalone prevents duplicate managed install',win.is_disabled() and 'Installation externe' in win.inner_text());page.keyboard.press('Escape')
   page.evaluate("mode='offline'");native_refresh(page)
   for mode in ('grid','list'):page.locator('#listBtn' if mode=='list' else '#gridBtn').click();sweep(page,{'photolab'},'Native '+mode+' offline')
   check('native updater remains permanently visible offline',page.locator('#hubUpdateTop').is_visible() and 'Réessayer' in page.locator('#hubUpdateTop').inner_text())
   assert not errors,errors;ctx.close()
  # Actual old PWA to new PWA on same origin, same profile/storage and real service worker.
  srv,url=server(args.old_pwa.resolve(),False);ctx=browser.new_context(viewport={'width':1440,'height':900});opened=[];guard(ctx,url,opened);page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  page.goto(url,wait_until='domcontentloaded');page.locator('.app').first.wait_for()
  page.wait_for_function("()=>navigator.serviceWorker.controller?.state==='activated'")
  all_cards(page);page.locator('[data-id=project] button.star').click();page.locator('#sort').select_option('za');page.locator('#listBtn').click()
  prefs=page.evaluate("()=>Object.fromEntries(['dreamhub-favorites','dreamhub-sort','dreamhub-view'].map(k=>[k,localStorage.getItem(k)]))")
  oldmanifest=json.loads((args.old_pwa/'manifest-blue-20261210.webmanifest').read_text());assert oldmanifest==json.loads((public/'manifest-blue-20261210.webmanifest').read_text())
  srv.assets=public
  page.evaluate("async()=>await (await navigator.serviceWorker.getRegistration()).update()")
  page.wait_for_function("async()=>{const r=await navigator.serviceWorker.getRegistration(),keys=await caches.keys();return navigator.serviceWorker.controller===r.active&&keys.includes('dreamhub-v0.93-launcher')}")
  page.reload(wait_until='domcontentloaded');page.wait_for_function("()=>document.title==='Forge V0.93'&&browserPlatformView?.windowsStatus?.sequence===3")
  check('actual 0.92→0.93 service worker/profile upgrade and exact manifest identity',page.evaluate("()=>Object.fromEntries(['dreamhub-favorites','dreamhub-sort','dreamhub-view'].map(k=>[k,localStorage.getItem(k)]))")==prefs)
  if not args.offline_continuation:
   for mode in ('grid','list'):
    for width in (320,600,1028,1440):assert_layout(page,mode,width)
    sweep(page,{'photolab','vectorlab'},'PWA '+mode+' actual signed seq3')
   check('PWA 19 WEB and fixed geometry mobile/desktop grid/list; unverified package hints do not activate DreamToon/PVP')
   b,win=open_menu(page,'photolab');check('PWA shows actual published signed Windows 0.003', 'V0.003' in win.inner_text() and 'Installer via Forge Windows' in win.inner_text())
   win.click();page.locator('#windowsInstallGuide').wait_for();check('PWA gives truthful native installation guide, no direct app installer', 'ne peut pas vérifier les logiciels Windows installés' in page.locator('#windowsInstallGuide').inner_text() and 'V0.003' in page.locator('#windowsGuideText').inner_text())
   page.locator('[data-close=windowsInstallGuide]').click()
   with ctx.expect_page() as popup:page.locator('[data-id=project] .forge-card-web').click()
   target=popup.value;target.wait_for_load_state('domcontentloaded');check('PWA WEB opened exact official destination (network isolated)',target.url=='https://project.animyou.workers.dev/');target.close()
   if args.screenshot:page.set_viewport_size({'width':1280,'height':900});page.locator('#gridBtn').click();all_cards(page);open_menu(page,'photolab');page.screenshot(path=str(args.screenshot));page.keyboard.press('Escape')
  # Actual offline reopen, reverify persisted signed feed and all rows.
  ctx.set_offline(True);page.reload(wait_until='domcontentloaded');page.wait_for_function("()=>document.title==='Forge V0.93'&&browserPlatformView?.windowsStatus?.sequence===3")
  check('actual offline controller/cache and no PWA data loss',page.evaluate('()=>navigator.onLine') is False and page.evaluate("()=>JSON.parse(localStorage.getItem('dreamhub-favorites')).includes('project')"))
  all_cards(page)
  for mode in ('grid','list'):page.locator('#listBtn' if mode=='list' else '#gridBtn').click();sweep(page,{'photolab','vectorlab'},'PWA '+mode+' offline cached authenticated seq3')
  assert not errors,errors;ctx.close();browser.close()
 if args.report:args.report.write_text(json.dumps({'status':'passed','scope':'actual Chromium UI; native IPC fixtures, PWA authentic signed seq3 bytes, no Windows installation or external fetch','checks':checks,'officialIndexSHA256':hashlib.sha256((args.official_seq3/'index.json').read_bytes()).hexdigest()},ensure_ascii=False,indent=2))
finally:
 for srv in servers:srv.shutdown();srv.server_close()
