#!/usr/bin/env python3
"""Actual Chromium UI under exact native CSP. IPC is a fixture; Windows worker execution is a separate qualification."""
import argparse,functools,json,threading
from pathlib import Path
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright
p=argparse.ArgumentParser();p.add_argument('--chromium',required=True);p.add_argument('--report',type=Path);a=p.parse_args()
root=Path(__file__).resolve().parents[1];assets=root/'native/frontend';catalog=json.loads((assets/'catalog.json').read_text());csp=json.loads((root/'native/tauri.conf.json').read_text())['app']['security']['csp'];checks=[]
class Handler(SimpleHTTPRequestHandler):
 def end_headers(self):self.send_header('Content-Security-Policy',csp);self.send_header('Cache-Control','no-store');super().end_headers()
 def log_message(self,*args):pass
srv=ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=str(assets)));threading.Thread(target=srv.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{srv.server_port}/'
def check(msg,condition):assert condition,msg;checks.append(msg);print('PASS',msg)
fixture=r'''window.__calls=[];window.__errors=[];window.__events={};window.__mode=localStorage.getItem('qa-mode')||'offline';window.__auto=localStorage.getItem('qa-auto')==='1';window.__failed=localStorage.getItem('qa-failed')||null;
window.__state={installed:{},available:{},history:{},store:'C:\\QA',channel:'stable',auto_update:false,hub_auto_update:window.__auto,hub_version:'0.91.0',hub_updates:[],hub_update_message:'',hub_failed_version:window.__failed,hub_relaunch_pending:false,message:'',release_key:true};
window.__TAURI__={event:{listen:async(name,cb)=>{window.__events[name]=cb}},core:{invoke:async(cmd,args)=>{window.__calls.push({cmd,args});
if(cmd==='native_catalog')return __CATALOG__;
if(cmd==='native_update_ready')return localStorage.getItem('qa-relaunch')==='1';
if(cmd==='native_update_result')return {status:'installed',running:'0.91.0',target:'0.91.0',message:'DreamHub mis à jour et redémarré (IPC fixture)'};
if(cmd==='native_refresh'){if(window.__mode==='offline'){window.__state.hub_updates=[];window.__state.hub_update_message='Mise à jour de DreamHub indisponible : preuve signée absente';window.__state.message='Catalogue signé indisponible';}else{window.__state.hub_updates=[{version:'0.91.1',display_version:'V0.91.1',channel:'stable',restore:false},{version:'0.90.2',display_version:'0.90.2',channel:'stable',restore:true}];window.__state.hub_update_message='Mises à jour de DreamHub vérifiées';window.__state.message='Catalogue Windows signé vérifié';}}
if(cmd==='native_hub_settings'){window.__state.hub_auto_update=args.enabled;localStorage.setItem('qa-auto',args.enabled?'1':'0');}
if(cmd==='native_settings'){window.__state.channel=args.channel;window.__state.auto_update=args.autoUpdate;}
if(cmd==='native_self_update'){if(window.__events['native-progress'])window.__events['native-progress']({payload:{app:'dreamhub',phase:'Téléchargement de DreamHub',done:50,total:100}});await new Promise(r=>setTimeout(r,500));throw Error('Échec vérifié du paquet (IPC fixture)');}
return JSON.parse(JSON.stringify(window.__state));}}};'''.replace('__CATALOG__',json.dumps(catalog,ensure_ascii=True))
try:
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=a.chromium,headless=True,args=['--no-sandbox','--disable-dev-shm-usage']);ctx=browser.new_context(viewport={'width':1028,'height':749});page=ctx.new_page();page.add_init_script(fixture);page.on('pageerror',lambda e: print('PAGE ERROR',e));requests=[];page.on('request',lambda r:requests.append(r.url));page.goto(url);page.locator('.app').first.wait_for();page.wait_for_function("()=>window.__calls.some(x=>x.cmd==='native_update_ready')")
  check('offline default Production contains six cards and no unsigned self-update',page.locator('.app').count()==6 and page.locator('#hubUpdateTop').is_hidden())
  page.locator('[data-filter=all]').click();check('all 23 native cards retained offline',page.locator('.app').count()==23)
  page.evaluate("window.__mode='signed';localStorage.setItem('qa-mode','signed')")
  page.get_by_role('button',name='Paramètres').click();page.locator('#nativeRefresh').click();page.locator('#hubUpdateTop').wait_for();check('signed update top button version and position before settings',page.locator('#hubUpdateTop').inner_text()=='Mettre à jour · V0.91.1' and page.locator('#hubUpdateTop + #settingsBtn').count()==1)
  page.locator('#hubUpdateTop').click();page.locator('#nativeConfirm').wait_for();check('explicit manual update confirmation', 'V0.91.1' in page.locator('#nativeConfirmTitle').inner_text())
  page.locator('#nativeConfirm').get_by_role('button',name='Annuler').click();check('cancel never requests install',page.evaluate("window.__calls.filter(x=>x.cmd==='native_self_update').length") ==0)
  page.locator('#hubUpdateTop').click();page.locator('#nativeConfirmYes').click();page.locator('#hubUpdateProgress').wait_for();check('actual native UI displays genuine event progress',page.locator('#hubUpdateProgress').get_attribute('value')=='50' and '50 %' in page.locator('#hubUpdateStatus').inner_text())
  page.wait_for_function("()=>document.getElementById('hubUpdateStatus').textContent.includes('Échec vérifié')")
  check('manual dispatch exact version, restore=false, confirmed=true; failure visible and catalogue retained',page.evaluate("window.__calls.filter(x=>x.cmd==='native_self_update').at(-1).args") =={'version':'0.91.1','restore':False,'confirmed':True} and page.locator('.app').count()==23 and page.locator('#hubUpdateTop').is_enabled())
  page.get_by_role('button',name='Paramètres').click();check('self-update default opt-in false',not page.locator('#nativeHubAuto').is_checked())
  page.locator('#nativeHubAuto').check();page.locator('#nativeSave').click();page.wait_for_function("()=>window.__calls.some(x=>x.cmd==='native_hub_settings')")
  check('separate opt-in leaves managed preferences API unchanged',page.evaluate("window.__calls.filter(x=>x.cmd==='native_settings').at(-1).args")=={'channel':'stable','autoUpdate':False} and page.evaluate("window.__calls.filter(x=>x.cmd==='native_hub_settings').at(-1).args")=={'enabled':True})
  page.reload();page.wait_for_function("()=>window.__calls.some(x=>x.cmd==='native_self_update')")
  check('opted-in startup triggers exact update not restore, once',page.evaluate("window.__calls.filter(x=>x.cmd==='native_self_update').map(x=>x.args)")==[{'version':'0.91.1','restore':False,'confirmed':False}])
  page.wait_for_function("()=>document.getElementById('hubUpdateStatus').textContent.includes('Échec vérifié')")
  page.evaluate("localStorage.setItem('qa-failed','0.91.1')");page.reload();page.wait_for_function("()=>window.__calls.some(x=>x.cmd==='native_update_ready')");page.wait_for_timeout(200)
  check('failed version not automatically retried on next startup',page.evaluate("window.__calls.filter(x=>x.cmd==='native_self_update').length")==0)
  page.get_by_role('button',name='Paramètres').click();page.get_by_role('button',name='Restaurer V0.90.2').click();check('rollback always explicit confirmation', 'Restaurer V0.90.2' in page.locator('#nativeConfirmTitle').inner_text());page.locator('#nativeConfirmYes').click();page.wait_for_function("()=>window.__calls.some(x=>x.cmd==='native_self_update')");check('rollback dispatch exact older version with explicit confirmation', page.evaluate("window.__calls.filter(x=>x.cmd==='native_self_update').at(-1).args")=={'version':'0.90.2','restore':True,'confirmed':True})
  page.evaluate("localStorage.setItem('qa-relaunch','1')");page.reload();page.wait_for_function("()=>document.getElementById('hubUpdateStatus').textContent.includes('mis à jour et redémarré')");check('post-ACK result rendered independently of network refresh',page.evaluate("window.__calls.some(x=>x.cmd==='native_update_result')"))
  check('no external WebView HTTP or catalogue fetch',all(x.startswith(url) for x in requests) and not any(x.endswith('/catalog.json') for x in requests));browser.close()
 report={'status':'passed','scope':'actual Chromium DOM/entry points, exact CSP, mocked IPC only; no Windows installer claim','checks':checks,'production_csp':csp}
 if a.report:a.report.write_text(json.dumps(report,ensure_ascii=False,indent=2))
finally:srv.shutdown();srv.server_close()
