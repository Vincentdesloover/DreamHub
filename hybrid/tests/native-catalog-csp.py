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
window.__TAURI__={event:{listen:async(name,cb)=>{window.__qaProgress=cb}},core:{invoke:async(cmd,args)=>{
 window.__qaCalls.push({cmd,args});
 if(cmd==='native_catalog'){if(window.__qaCatalogBroken)throw Error('IPC fixture unavailable');return """+fixture+""";}
 if(cmd==='native_refresh'){
  if(window.__qaMode==='offline'){window.__qaState.available={};window.__qaState.message='Vérification des paquets Windows indisponible ; catalogue local conservé';throw Error(window.__qaState.message);}
  window.__qaState.available={photolab:{version:window.__qaNextBitmap||'0.0.3',display_version:window.__qaNextBitmap?'0.004':'0.003',channel:'stable'},vectorlab:{version:'0.0.3',display_version:'0.003',channel:'stable'}};
  window.__qaState.message='Catalogue Windows signé vérifié (IPC fixture uniquement)';
 }
 if(cmd==='native_install'){const p=window.__qaState.available[args.id];if(!p)throw Error('No signed fixture package');window.__qaState.installed[args.id]={...p,healthy:true};}
 if(cmd==='native_uninstall'){if(!args.confirmed)throw Error('Missing fixture confirmation');delete window.__qaState.installed[args.id];}
 if(cmd==='native_rollback'){if(!args.confirmed)throw Error('Missing fixture confirmation');window.__qaState.installed[args.id].version=args.version;}
 if(cmd==='native_open_web')return;
 if(cmd==='native_launch')return JSON.parse(JSON.stringify(window.__qaState));
 return JSON.parse(JSON.stringify(window.__qaState));
}}};""")
  page.goto(url);page.locator('.app[data-id=photolab]').wait_for()
  page.wait_for_function("window.__qaCalls.some(x=>x.cmd==='native_refresh')")
  page.wait_for_function("document.getElementById('notice').textContent.includes('indisponible')")
  check('Production opens by default with six native cards',page.locator('.app').count()==6 and page.locator('[data-filter=production]').get_attribute('aria-pressed')=='true')
  page.locator('[data-filter=all]').click()
  check('same production CSP renders all 23 embedded native cards when signed network fails',page.locator('.app').count()==23)
  for section,count in [('web',2),('gestion',2),('utilitaires',9),('prototype',4),('production',6),('all',23)]:
   page.locator('[data-filter='+section+']').click();check('native section '+section,page.locator('.app').count()==count and page.locator('[data-filter='+section+']').get_attribute('aria-pressed')=='true')
  check('offline catalogue never exposes unauthenticated Windows install',page.get_by_role('button',name='Installer Windows').count()==0)
  for id,name in [('photolab','Bitmap'),('vectorlab','Vector'),('dreamweb','DreamWeb'),('dwcdb','DWCDB'),('animyougestion','Animyou Gestion')]:
   page.locator('#search').fill('VectorLab' if name=='Vector' else name);check('real search '+name,page.locator('.app').count()==1 and page.locator('.app[data-id="'+id+'"]').is_visible())
  page.locator('#search').fill('')
  check('clearing filters restores exact 23 entries',page.locator('.app').count()==23)
  page.locator('[data-id="photolab"] .star').click();check('existing favorite identity preserved and pinned in all',page.locator('[data-id="photolab"] .star').get_attribute('aria-pressed')=='true' and page.locator('.app').first.get_attribute('data-id')=='photolab')
  page.locator('[data-filter=production]').click();check('favorite pins in native Production',page.locator('.app').first.get_attribute('data-id')=='photolab');page.locator('[data-filter=all]').click()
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
  card=page.locator('[data-id=photolab]');card.get_by_role('button',name='Ouvrir Windows').click();page.wait_for_function("window.__qaCalls.some(x=>x.cmd==='native_launch'&&x.args.id==='photolab')");check('managed launch keeps exact ID',True)
  card.get_by_role('button',name='PWA',exact=True).click();page.wait_for_function("window.__qaCalls.some(x=>x.cmd==='native_open_web'&&x.args.id==='photolab')");check('PWA remains directly usable from native card',True)
  page.evaluate("window.__qaState.history.photolab=['0.0.2']");page.locator('#settingsBtn').click();page.locator('#nativeRefresh').click();page.wait_for_function("nativeState.history.photolab?.length===1")
  card.locator('.more').click();page.get_by_role('menuitem',name='Historique / Restaurer').click();page.get_by_role('button',name='Restaurer',exact=True).click();check('rollback requires explicit confirmation',page.locator('#nativeConfirm').is_visible());page.locator('#nativeConfirm').get_by_role('button',name='Annuler').click();check('cancel rollback never sends IPC',not page.evaluate("window.__qaCalls.some(x=>x.cmd==='native_rollback')"))
  card.locator('.more').click();page.get_by_role('menuitem',name='Historique / Restaurer').click();page.get_by_role('button',name='Restaurer',exact=True).click();page.locator('#nativeConfirmYes').click();page.wait_for_function("window.__qaCalls.some(x=>x.cmd==='native_rollback'&&x.args.id==='photolab'&&x.args.version==='0.0.2'&&x.args.confirmed)");check('confirmed managed rollback exact ID and version',True)
  page.evaluate("window.__qaNextBitmap='0.0.4'");page.locator('#settingsBtn').click();page.locator('#nativeRefresh').click();card.get_by_role('button',name='Mettre à jour').wait_for();check('new verified managed version visible',True);page.evaluate("window.__qaProgress({payload:{app:'photolab',phase:'Teneur test',done:50,total:100}})");check('managed download progress displays event',page.locator('#notice progress').get_attribute('value')=='50')
  card.locator('.more').click();page.get_by_role('menuitem',name='Désinstaller').click();check('uninstall confirmation',page.locator('#nativeConfirm').is_visible());page.locator('#nativeConfirm').get_by_role('button',name='Annuler').click();check('cancel uninstall never sends IPC',not page.evaluate("window.__qaCalls.some(x=>x.cmd==='native_uninstall')"))
  card.locator('.more').click();page.get_by_role('menuitem',name='Désinstaller').click();page.locator('#nativeConfirmYes').click();card.get_by_role('button',name='Installer Windows').wait_for();check('confirmed uninstall dispatches exact ID',page.evaluate("window.__qaCalls.some(x=>x.cmd==='native_uninstall'&&x.args.id==='photolab'&&x.args.confirmed)"))
  page.evaluate("window.__qaState.standalone={photolab:'0.0.3'}");page.locator('#settingsBtn').click();page.locator('#nativeRefresh').click();card.get_by_text('Windows V0.0.3 · externe, non vérifiée',exact=True).wait_for();check('standalone remains unverified with no duplicate install or launch',card.get_by_role('button',name='Installer Windows').count()==0 and card.get_by_role('button',name='Ouvrir Windows').count()==0);page.locator('#statusFilter').select_option('installed');check('detected standalone included installed filter',card.is_visible());page.locator('#statusFilter').select_option('all')
  page.evaluate("window.__qaState.standalone={}");page.locator('#settingsBtn').click();page.locator('#nativeRefresh').click();card.get_by_role('button',name='Installer Windows').wait_for();card.get_by_role('button',name='Installer Windows').click();card.get_by_role('button',name='Ouvrir Windows').wait_for()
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
  page2.locator('[data-filter=all]').click()
  check('no IPC bridge still renders native static catalogue',page2.locator('.app').count()==23)
  check('no IPC bridge never exposes Windows install',page2.get_by_role('button',name='Installer Windows').count()==0)
  b.close()
 finally_report={'status':'passed','scope':'actual Chromium DOM with exact production CSP and mocked IPC only, not Windows installation verification','checks':checks,'catalog_count':23,'production_csp':csp}
 if a.report:a.report.write_text(json.dumps(finally_report,ensure_ascii=False,indent=2))
finally:server.shutdown();server.server_close()
