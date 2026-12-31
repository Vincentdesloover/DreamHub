#!/usr/bin/env python3
"""Actual PWA entrypoint and service worker migration, local metadata fixture only.
No external application login/open, installation or deployment. Native UI is tested by native-catalog-csp.py.
"""
import argparse,functools,json,threading,urllib.parse
from pathlib import Path
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from playwright.sync_api import sync_playwright
p=argparse.ArgumentParser();p.add_argument('--chromium',required=True);p.add_argument('--baseline',required=True,type=Path);p.add_argument('--report',type=Path);p.add_argument('--screens',type=Path);a=p.parse_args()
root=Path(__file__).resolve().parents[2];current=root/'public';baseline=a.baseline.resolve();phase={'dir':baseline};checks=[]
rows=json.loads((current/'catalog.json').read_text(encoding='utf-8'));expected={s:{r['id'] for r in rows if r['section']==s} for s in ('production','web','gestion','utilitaires','prototype')};expected['all']={r['id'] for r in rows}
class Handler(SimpleHTTPRequestHandler):
 def __init__(self,*args,**kwargs):super().__init__(*args,directory=str(phase['dir']),**kwargs)
 def end_headers(self):self.send_header('Cache-Control','no-store');super().end_headers()
 def log_message(self,*args):pass
 def do_GET(self):
  if urllib.parse.urlsplit(self.path).path=='/api/catalog':
   source=json.loads((phase['dir']/'catalog.json').read_text(encoding='utf-8'))
   # Isolated endpoint fixture: no private data, no actual app sign-in, no fabricated deployment claim.
   body=json.dumps({'apps':[{'id':r['id'],'web':{'version':r['version']} if r.get('published') and r.get('version') else None,'available':bool(r.get('published'))} for r in source],'discovered':[]}).encode()
   self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body);return
  super().do_GET()
srv=ThreadingHTTPServer(('127.0.0.1',0),Handler);threading.Thread(target=srv.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{srv.server_port}/'
def check(msg,condition):assert condition,msg;checks.append(msg);print('PASS',msg,flush=True)
def ids(pg):return pg.locator('.app').evaluate_all('(rows)=>rows.map(a=>a.dataset.id)')
def tab(pg,s):pg.locator('[data-filter='+s+']').click();pg.wait_for_function('(s)=>document.querySelector(`[data-filter=${s}]`).getAttribute("aria-pressed")==="true"',arg=s)
def screen(pg,n):
 if a.screens:a.screens.mkdir(parents=True,exist_ok=True);pg.screenshot(path=str(a.screens/n),full_page=True)
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=a.chromium,headless=True,args=['--no-sandbox','--disable-dev-shm-usage']);ctx=b.new_context(viewport={'width':1440,'height':900},locale='fr-FR');pg=ctx.new_page();errors=[];pg.on('pageerror',lambda e:errors.append(str(e)));ctx.route('http://127.0.0.1:47831/**',lambda route:route.abort())
  pg.goto(url);pg.locator('.app[data-id=vectorlab]').wait_for();pg.wait_for_function('document.querySelectorAll(".app").length===20')
  for i in ('vectorlab','dreamrythmo','dreammail'):
   pg.locator(f'[data-id={i}] .star').click();assert pg.locator(f'[data-id={i}] .star').get_attribute('aria-pressed')=='true'
  pg.wait_for_function('navigator.serviceWorker.controller !== null');check('actual previous 20-app PWA and real stored favorites',set(pg.evaluate('JSON.parse(localStorage.getItem("dreamhub-favorites"))'))=={'vectorlab','dreamrythmo','dreammail'})
  phase['dir']=current;pg.reload(wait_until='domcontentloaded');pg.wait_for_function('document.querySelector("meta[name=version]")?.content==="0.91"');pg.locator('.app[data-id=vectorlab]').wait_for();pg.wait_for_function('document.querySelectorAll(".app").length===6')
  check('six exact tabs, Production by default and no Favorites/category dropdown',pg.locator('.tabs button').all_text_contents()==['Production','Web','Gestion','Utilitaires','Prototype','Toutes'] and pg.locator('[data-filter=production]').get_attribute('aria-pressed')=='true' and pg.locator('#category,[data-filter=favorites]').count()==0)
  check('migration: Vector favorite first in default Production',ids(pg)[0]=='vectorlab' and set(ids(pg))==expected['production'])
  for section in ('web','gestion','utilitaires','prototype','all'):
   tab(pg,section);check('exact unique cards '+section,set(ids(pg))==expected[section] and len(ids(pg))==len(expected[section]))
   if section=='utilitaires':check('legacy Rythmo favorite pinned',ids(pg)[0]=='dreamrythmo' and pg.locator('[data-id=dreamrythmo] .name').inner_text()=='Rythmo')
   if section=='prototype':check('prototype section preserves favorite only',ids(pg)[0]=='dreammail')
  check('all favorites pinned above other apps',set(ids(pg)[:3])=={'vectorlab','dreammail','dreamrythmo'})
  pg.wait_for_function('Array.from(document.querySelectorAll(".suite-icon")).every(x=>x.complete&&x.naturalWidth>0)');check('existing official logos still load, fallback for three new cards',pg.locator('.suite-icon').count()==20)
  pg.locator('#statusFilter').select_option('installed');check('PWA unknown install never shown as installed',not ids(pg) and pg.locator('.empty').is_visible());pg.locator('#statusFilter').select_option('updates');check('no unverified update',not ids(pg));pg.locator('#statusFilter').select_option('available');check('unavailable prototypes not falsely available','dreammovie' not in ids(pg) and 'dreamdrive' not in ids(pg));pg.locator('#statusFilter').select_option('all')
  for query,id,name in [('DreamRythmo','dreamrythmo','Rythmo'),('DreamDirector','shotmaker','ShotDirector'),('Animyou Gestion','animyougestion','Animyou'),('VectorLab','vectorlab','Vector')]:
   pg.locator('#search').fill(query);check('historical search alias '+query,ids(pg)==[id] and pg.locator(f'[data-id={id}] .name').inner_text()==name)
  pg.locator('#search').fill('');tab(pg,'production');pg.locator('[data-id=vectorlab] .star').click();check('unfavorite restores default alphabetic order',ids(pg)[0]=='dreamtoon' and ids(pg)[-1]=='vectorlab')
  pg.locator('[data-id=project] .star').click();pg.locator('#sort').select_option('za');check('favorite remains pinned even descending sort',ids(pg)[0]=='project');pg.locator('#sort').select_option('az')
  pg.locator('[data-id=photolab]').get_by_role('button',name='Installer',exact=True).click();check('PWA install guide retains exact official URL',pg.locator('#installApp').is_visible() and pg.locator('#openInstallSite').get_attribute('href')=='https://bitmap.animyou.workers.dev/');pg.locator('#installApp').get_by_role('button',name='Annuler').click()
  pg.locator('[data-id=vectorlab] .more').click();check('context menu remains functional',pg.get_by_role('menuitem',name='Informations sur l’application').is_visible());pg.keyboard.press('Escape');check('Escape closes menu',pg.locator('#menu').is_hidden())
  pg.locator('#listBtn').click();check('list view enabled','list-view' in pg.locator('#cards').get_attribute('class'));pg.reload();pg.locator('.app[data-id=project]').wait_for();check('list view persists after reload','list-view' in pg.locator('#cards').get_attribute('class'));pg.locator('#gridBtn').click()
  pg.locator('#settingsBtn').click();pg.locator('#aboutBtn').click();check('settings/About V0.91',pg.locator('#about').is_visible() and 'V0.91' in pg.locator('#about').inner_text());pg.locator('#about').get_by_role('button',name='Fermer').click()
  pg.wait_for_function('caches.keys().then(keys=>keys.includes("dreamhub-v0.91-launcher")&&!keys.includes("dreamhub-v0.89-launcher"))');check('real service worker replaced old cache without changing origin',True)
  ctx.set_offline(True);pg.reload(wait_until='domcontentloaded');pg.locator('.app[data-id=project]').wait_for();check('offline real PWA default six cards and persisted favorite',len(ids(pg))==6 and ids(pg)[0]=='project');tab(pg,'all');check('offline all 23 unique cards',set(ids(pg))==expected['all']);ctx.set_offline(False)
  for w,h in ((1440,900),(768,1024),(320,720)):
   pg.set_viewport_size({'width':w,'height':h});tab(pg,'production');pg.wait_for_timeout(100);dims=pg.evaluate('({doc:document.documentElement.scrollWidth,width:innerWidth,tabs:document.querySelector(".tabs").scrollWidth,client:document.querySelector(".tabs").clientWidth})');check('viewport no horizontal document overflow '+str(w),dims['doc']<=dims['width']+2);screen(pg,f'v091-{w}.png')
   if w==320:
    check('mobile category rail scrolls internally',dims['tabs']>dims['client']);tab(pg,'all');check('mobile reach Toutes',set(ids(pg))==expected['all'])
  ctx.unroute('http://127.0.0.1:47831/**')
  def authorized(route):
   req=route.request;headers={'Access-Control-Allow-Origin':url[:-1],'Access-Control-Allow-Headers':'X-DreamHub-Token,Content-Type','Content-Type':'application/json','Access-Control-Allow-Methods':'GET,POST,OPTIONS'}
   if req.method=='OPTIONS':return route.fulfill(status=204,headers=headers)
   if req.headers.get('x-dreamhub-token')!='test-credential-only':return route.fulfill(status=403,headers=headers,body='{}')
   return route.fulfill(status=200,headers=headers,body=json.dumps({'installed':{'dreamstopmotion':{'version':'0.40'}},'catalog':{'dreamstopmotion':{'pack':{'version':'0.41'}}},'busy':False}))
  ctx.route('http://127.0.0.1:47831/**',authorized);pg.evaluate("localStorage.setItem('dreamhub-agent-token',JSON.stringify('test-credential-only'))");pg.reload();pg.locator('[data-id=dreamstopmotion] .card-state.update').wait_for();check('authorized isolated legacy bridge known local package/version only',pg.locator('[data-id=dreamstopmotion]').get_by_role('button',name='Mettre à jour').is_visible());pg.locator('#statusFilter').select_option('updates');check('updates filter only verified local version',ids(pg)==['dreamstopmotion']);pg.locator('#statusFilter').select_option('all');pg.evaluate("localStorage.removeItem('dreamhub-agent-token')")
  check('no uncaught page errors',not errors);b.close()
 report={'status':'passed','scope':'actual local Chromium PWA and real service worker, previous exact PWA assets, isolated version metadata endpoint; no external app action','checks':checks,'catalog_count':23}
 if a.report:a.report.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
finally:srv.shutdown();srv.server_close()
