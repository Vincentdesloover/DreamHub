#!/usr/bin/env python3
"""Real Chromium regression with exact production CSP, mocked IPC only.
Native launch/real signed installation must pass independent Windows qualification."""
import argparse,functools,json,threading,os
from pathlib import Path
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright
p=argparse.ArgumentParser()
p.add_argument('--chromium',required=True)
p.add_argument('--report',type=Path)
a=p.parse_args()
root=Path(__file__).resolve().parents[1]
assets=root/'native/frontend'
catalog=json.loads((assets/'catalog.json').read_text(encoding='utf-8'))
assert len(catalog)==23 and [x['id'] for x in catalog[-3:]]==['dreamweb','dwcdb','animyougestion']
csp=json.loads((root/'native/tauri.conf.json').read_text())['app']['security']['csp']
assert "connect-src ipc: http://ipc.localhost;" in csp
class Handler(SimpleHTTPRequestHandler):
 def end_headers(self):
  self.send_header('Content-Security-Policy',csp);self.send_header('Cache-Control','no-store');super().end_headers()
 def log_message(self,*args):pass
server=ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=str(assets)))
threading.Thread(target=server.serve_forever,daemon=True).start()
url=f'http://127.0.0.1:{server.server_port}/'
checks=[]
def check(name,proof):
 assert proof,name
 checks.append(name);print('PASS',name)
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=a.chromium,headless=True,args=['--no-sandbox','--disable-dev-shm-usage','--use-gl=angle','--use-angle=swiftshader'])
  ctx=b.new_context(viewport={'width':1280,'height':850})
  page=ctx.new_page();errors=[];requests=[]
  page.on('pageerror',lambda e: errors.append(str(e)))
  page.on('request',lambda r:requests.append(r.url))
  fixture=json.dumps(catalog,ensure_ascii=True)
  page.add_init_script("""window.__qaCalls=[];window.__qaViolations=[];window.__qaMode='offline';window.__qaCatalogBroken=false;
window.addEventListener('securitypolicyviolation',e=>window.__qaViolations.push({directive:e.violatedDirective,blocked:e.blockedURI}));
window.__qaState={installed:{},available:{},history:{},store:'C:\\\\QA\\\\Animyou-Applications',channel:'stable',auto_update:false,message:'',release_key:true};
window.__TAURI__={event:{listen:async()=>{}},core:{invoke:async(cmd,args)=>{
 window.__qaCalls.push({cmd,args});
 if(cmd==='native_catalog'){if(window.__qaCatalogBroken)throw Error('IPC fixture unavailable');return """+fixture+""";}
 if(cmd==='native_refresh'){
  if(window.__qaMode==='offline'){window.__qaState.available={};window.__qaState.message='Vérification des paquets Windows indisponible ; catalogue local conservé';throw Error(window.__qaState.message);}
  window.__qaState.available={photolab:{version:'0.0.3',display_version:'0.003',channel:'stable'},vectorlab:{version:'0.0.3',display_version:'0.003',channel:'stable'}};
  window.__qaState.message='Catalogue Windows signé vérifié (IPC fixture uniquement)';
 }
 if(cmd==='native_install'){const p=window.__qaState.available[args.id];if(!p)throw Error('No signed fixture package');window.__qaState.installed[args.id]={...p,healthy:true};}
 return JSON.parse(JSON.stringify(window.__qaState));
}}};""")
  page.goto(url);page.locator('.app[data-id=photolab]').wait_for()
  page.wait_for_function("window.__qaCalls.some(x=>x.cmd==='native_refresh')")
  page.wait_for_function("document.getElementById('notice').textContent.includes('indisponible')")
  check('same production CSP renders all 23 embedded native cards when signed network fails',page.locator('.app').count()==23)
  check('offline catalogue never exposes unauthenticated Windows install',page.get_by_role('button',name='Installer Windows').count()==0)
  for id,name in [('photolab','Bitmap'),('vectorlab','Vector'),('dreamweb','DreamWeb'),('dwcdb','DWCDB'),('animyougestion','Animyou Gestion')]:
   page.locator('#search').fill('VectorLab' if name=='Vector' else name);check('real search '+name,page.locator('.app').count()==1 and page.locator('.app[data-id="'+id+'"]').is_visible())
  page.locator('#search').fill('')
  check('clearing filters restores exact 23 entries',page.locator('.app').count()==23)
  page.locator('[data-id="photolab"] .star').click();check('existing favorite identity preserved',page.locator('[data-id="photolab"] .star').get_attribute('aria-pressed')=='true')
  page.evaluate("window.__qaCatalogBroken=true")
  page.locator('#settingsBtn').click();page.locator('#nativeRefresh').click()
  page.wait_for_function("document.getElementById('notice').textContent.includes('lecture du moteur Windows indisponible')")
  check('failed embedded catalogue IPC retains packaged static catalogue',page.locator('.app').count()==23)
  page.evaluate("window.__qaMode='signed';window.__qaCatalogBroken=false")
  page.locator('#settingsBtn').click();page.locator('#nativeRefresh').click()
  for id,name in [('photolab','Bitmap'),('vectorlab','Vector')]:
   page.locator('#search').fill('VectorLab' if name=='Vector' else name)
   card=page.locator('.app[data-id="'+id+'"]')
   card.get_by_role('button',name='Installer Windows').wait_for()
   card.get_by_role('button',name='Installer Windows').click()
   card.get_by_role('button',name='Ouvrir Windows').wait_for()
   check('actual rendered install button dispatches expected local application id '+id,page.evaluate("(id)=>window.__qaCalls.some(x=>x.cmd==='native_install'&&x.args.id===id)",id))
  page.locator('#search').fill('')
  page.evaluate("window.__qaMode='offline'")
  page.locator('#settingsBtn').click();page.locator('#nativeRefresh').click()
  page.wait_for_function("document.getElementById('notice').textContent.includes('indisponible')")
  check('later signed-index failure does not empty catalogue or remove installed-state cards',page.locator('.app').count()==23 and page.get_by_role('button',name='Ouvrir Windows').count()==2)
  check('no native HTTP catalogue fetch under unchanged CSP',not any(x.endswith('/catalog.json') for x in requests) and not page.evaluate("window.__qaViolations"))
  check('no remote WebView HTTP traffic',all(x.startswith(url) for x in requests if x.startswith('http')))
  page.reload();page.locator('[data-id="photolab"]').wait_for()
  check('favorite persisted across reload',page.locator('[data-id="photolab"] .star').get_attribute('aria-pressed')=='true')
  check('no uncaught page errors',not errors)
  page2=b.new_page()
  page2.goto(url);page2.locator('.app[data-id=photolab]').wait_for()
  check('no IPC bridge still renders native static catalogue',page2.locator('.app').count()==23)
  check('no IPC bridge never exposes Windows install',page2.get_by_role('button',name='Installer Windows').count()==0)
  b.close()
 finally_report={'status':'passed','scope':'actual Chromium DOM with exact production CSP and mocked IPC only, not Windows installation verification','checks':checks,'catalog_count':23,'production_csp':csp}
 if a.report:a.report.write_text(json.dumps(finally_report,ensure_ascii=False,indent=2))
finally:server.shutdown();server.server_close()
