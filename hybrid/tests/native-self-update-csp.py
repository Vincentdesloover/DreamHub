#!/usr/bin/env python3
"""Actual Chromium UI under exact native CSP. IPC is a fixture; Windows worker execution is a separate qualification."""
import argparse,functools,json,threading
from pathlib import Path
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright
p=argparse.ArgumentParser();p.add_argument('--chromium',required=True);p.add_argument('--report',type=Path);p.add_argument('--screenshot',type=Path);a=p.parse_args()
root=Path(__file__).resolve().parents[1];assets=root/'native/frontend';catalog=json.loads((assets/'catalog.json').read_text());csp=json.loads((root/'native/tauri.conf.json').read_text())['app']['security']['csp'];checks=[]
class Handler(SimpleHTTPRequestHandler):
 def end_headers(self):self.send_header('Content-Security-Policy',csp);self.send_header('Cache-Control','no-store');super().end_headers()
 def log_message(self,*args):pass
srv=ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=str(assets)));threading.Thread(target=srv.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{srv.server_port}/'
def check(msg,condition):assert condition,msg;checks.append(msg);print('PASS',msg)
fixture=r'''window.__calls=[];window.__errors=[];window.__events={};window.__mode=localStorage.getItem('qa-mode')||'offline';window.__auto=localStorage.getItem('qa-auto')==='1';window.__failed=localStorage.getItem('qa-failed')||null;
window.__state={hub_check_at:null,hub_latest_version:null,hub_update_history:[{at:null,result:{status:'installed',target:'0.90.2',message:'Installation précédente attestée (fixture IPC)'}}],installed:{},available:{},history:{},store:'C:\\QA',channel:'stable',auto_update:false,hub_auto_update:window.__auto,hub_version:'0.92.0',hub_updates:[],hub_update_message:'',hub_failed_version:window.__failed,hub_relaunch_pending:false,message:'',release_key:true};
window.__TAURI__={event:{listen:async(name,cb)=>{window.__events[name]=cb}},core:{invoke:async(cmd,args)=>{window.__calls.push({cmd,args});
if(cmd==='native_catalog')return __CATALOG__;
if(cmd==='native_catalog_snapshot')return {rows:__CATALOG__,status:{source:'bundled',sequence:0,stale:true,message:'Catalogue embarqué (fixture IPC)'}};
if(cmd==='native_catalog_refresh'){
 const rows=__CATALOG__;
 if(window.__catalogMode==='signed'){rows.find(r=>r.id==='project').version='0.011.13';return {rows,status:{source:'signed-cache',sequence:7,stale:false,message:'Catalogue signé vérifié'}};}
 return {rows,status:{source:'bundled',sequence:0,stale:true,message:'Catalogue distant indisponible (fixture IPC)'}};
}
if(cmd==='native_update_ready')return localStorage.getItem('qa-relaunch')==='1';
if(cmd==='native_update_result')return {status:'installed',running:'0.92.0',target:'0.92.0',message:'Forge mis à jour et redémarré (IPC fixture)'};
if(cmd==='native_refresh'){await new Promise(r=>setTimeout(r,80));window.__state.hub_check_at=Math.floor(Date.now()/1000);
if(window.__mode==='offline'){window.__state.hub_updates=[];window.__state.hub_latest_version=null;window.__state.hub_update_message='Catalogue signé inaccessible';window.__state.message='Catalogue signé indisponible';throw Error(window.__state.message);}
else if(window.__mode==='current'){window.__state.hub_updates=[];window.__state.hub_latest_version='0.92.0';window.__state.hub_update_message='';window.__state.message='Catalogue Windows signé vérifié';}
else if(window.__mode==='invalid'){window.__state.hub_updates=[];window.__state.hub_latest_version=null;window.__state.hub_update_message='Preuve signée refusée';window.__state.message='Signature invalide';}
else if(window.__mode==='blocked'){window.__state.hub_updates=[];window.__state.hub_latest_version='0.92.1';window.__state.hub_update_message='Version de secours absente';}
else{window.__state.hub_updates=[{version:'0.92.1',display_version:'V0.92.1',channel:'stable',restore:false},{version:'0.90.2',display_version:'0.90.2',channel:'stable',restore:true}];window.__state.hub_latest_version='0.92.1';window.__state.hub_update_message='';window.__state.message='Catalogue Windows signé vérifié';}}
if(cmd==='native_hub_settings'){window.__state.hub_auto_update=args.enabled;localStorage.setItem('qa-auto',args.enabled?'1':'0');}
if(cmd==='native_settings'){window.__state.channel=args.channel;window.__state.auto_update=args.autoUpdate;}
if(cmd==='native_self_update'){if(window.__events['native-progress'])window.__events['native-progress']({payload:{app:'dreamhub',phase:'Téléchargement de DreamHub',done:50,total:100}});await new Promise(r=>setTimeout(r,500));throw Error('Échec vérifié du paquet (IPC fixture)');}
return JSON.parse(JSON.stringify(window.__state));}}};'''.replace('__CATALOG__',json.dumps(catalog,ensure_ascii=True))
try:
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=a.chromium,headless=True,args=['--no-sandbox','--disable-dev-shm-usage']);ctx=browser.new_context(viewport={'width':1028,'height':749});page=ctx.new_page();page.add_init_script(fixture);page.on('pageerror',lambda e: print('PAGE ERROR',e));requests=[];page.on('request',lambda r:requests.append(r.url));page.goto(url);page.locator('.app').first.wait_for();page.wait_for_function("()=>window.__calls.some(x=>x.cmd==='native_update_ready')")
  page.wait_for_function("()=>document.getElementById('hubUpdateTop').textContent==='Mise à jour · Réessayer'")
  check('offline button permanent, no unsigned install, default production 6',page.locator('.app').count()==6 and page.locator('#hubUpdateTop').is_visible() and page.locator('#hubUpdateTop').is_enabled())
  check('brand identifies actually installed Windows version',page.locator('#hubBrandVersion').inner_text()=='V0.92.0')
  page.locator('[data-filter=all]').click();check('all 23 native cards retained offline',page.locator('.app').count()==23)
  for cat,n in {'production':6,'web':2,'gestion':2,'utilitaires':9,'prototype':4,'all':23}.items():
   page.locator(f'[data-filter={cat}]').click();check(f'actual native category {cat}: {n} cards',page.locator('.app').count()==n)
  page.locator('[data-id=project] button.star').click();page.locator('[data-id=dreamrythmo] button.star').click()
  page.locator('#sort').select_option('za');page.locator('#listBtn').click()
  prefs=page.evaluate("()=>Object.fromEntries(['dreamhub-favorites','dreamhub-sort','dreamhub-view'].map(k=>[k,localStorage.getItem(k)]))")
  check('favorite IDs use historical project and dreamrythmo',json.loads(prefs['dreamhub-favorites'])==['project','dreamrythmo'])
  page.locator('[data-filter=production]').click();check('favorited Anvil pinned in Production',page.locator('.app').first.get_attribute('data-id')=='project')
  page.locator('[data-filter=all]').click()
  check('same favorites in All',set(page.locator('.app').all()[:2][i].get_attribute('data-id') for i in range(2))=={'project','dreamrythmo'})
  page.locator('#search').fill('Project');check('legacy Project alias finds Anvil',page.locator('[data-id=project] .name').inner_text()=='Anvil')
  page.locator('#search').fill('')
  page.get_by_role('button',name='Paramètres').click()
  initial_packages=page.evaluate("window.__calls.filter(x=>x.cmd==='native_refresh').length")
  page.evaluate("window.__catalogMode='signed'")
  page.locator('#nativeCatalogueRefresh').click();page.wait_for_function("()=>document.getElementById('nativeCatalogueStatus').textContent.includes('séquence 7')")
  check('independent verified catalogue fixture updates visible metadata without package refresh',page.locator('[data-id=project] .version-line').inner_text()=='V0.011.13' and page.evaluate("window.__calls.filter(x=>x.cmd==='native_refresh').length")==initial_packages)
  check('catalogue update preserves favorites/grid sort prefs',page.evaluate("()=>Object.fromEntries(['dreamhub-favorites','dreamhub-sort','dreamhub-view'].map(k=>[k,localStorage.getItem(k)]))")==prefs)
  page.locator('#nativeSettings').get_by_role('button',name='Annuler').click()
  page.locator('#gridBtn').click();page.locator('#sort').select_option('az')
  page.evaluate("window.__mode='current'")
  page.locator('#hubUpdateTop').click();page.wait_for_function("()=>document.getElementById('hubUpdateTop').textContent==='Mise à jour · À jour'")
  check('up-to-date requires signed current version, remains clickable',page.locator('#hubUpdateTop').is_enabled() and page.locator('#hubUpdateTop').is_visible())
  page.evaluate("window.__mode='invalid'");page.locator('#hubUpdateTop').click();page.wait_for_function("()=>document.getElementById('hubUpdateStatus').textContent.includes('Preuve signée refusée')")
  check('invalid proof not misreported up-to-date',page.locator('#hubUpdateTop').inner_text()=='Mise à jour · Réessayer')
  page.evaluate("window.__mode='blocked'");page.locator('#hubUpdateTop').click();page.wait_for_function("()=>document.getElementById('hubUpdateStatus').textContent.includes('Version de secours absente')")
  check('newer signed package without recovery is not installable',page.locator('#hubUpdateTop').inner_text()=='Mise à jour · Réessayer' and page.evaluate("window.__calls.filter(x=>x.cmd==='native_self_update').length")==0)
  page.evaluate("window.__mode='signed';localStorage.setItem('qa-mode','signed')")
  page.locator('#hubUpdateTop').click();page.wait_for_function("()=>document.getElementById('hubUpdateTop').textContent==='Mise à jour · V0.92.1'")
  check('signed update blue, right of search before settings',page.locator('#hubUpdateTop').evaluate("(e)=>e.classList.contains('primary')&&e.previousElementSibling.classList.contains('search-wrap')") and page.locator('#hubUpdateTop + #settingsBtn').count()==1)
  if a.screenshot:page.set_viewport_size({'width':1280,'height':749});page.screenshot(path=str(a.screenshot))
  refresh_count=page.evaluate("window.__calls.filter(x=>x.cmd==='native_refresh').length")
  page.evaluate("window.dispatchEvent(new Event('focus'));document.dispatchEvent(new Event('visibilitychange'));window.dispatchEvent(new Event('focus'))");page.wait_for_timeout(150)
  check('repeated focus/visibility events do not repeat signed check',page.evaluate("window.__calls.filter(x=>x.cmd==='native_refresh').length")==refresh_count)
  page.get_by_role('button',name='Paramètres').click()
  check('settings installed/latest/check date/channel/legacy history', 'V0.92.0' in page.locator('#hubCurrent').inner_text() and 'V0.92.1' in page.locator('#hubLatest').inner_text() and 'Non renseignée' not in page.locator('#hubChecked').inner_text() and 'V0.90.2' in page.locator('#hubHistory').inner_text() and page.locator('#nativeChannel').input_value()=='stable')
  page.locator('#hubCheckNow').click();page.wait_for_function("()=>!document.getElementById('hubCheckNow').disabled")
  check('explicit settings check performs one refresh',page.evaluate("window.__calls.filter(x=>x.cmd==='native_refresh').length")==refresh_count+1)
  page.locator('#nativeSettings').get_by_role('button',name='Annuler').click()
  page.locator('#hubUpdateTop').click();page.locator('#hubUpdateProgress').wait_for()
  check('one deliberate top click dispatches exact install and real event display',not page.locator('#nativeConfirm').is_visible() and page.locator('#hubUpdateProgress').get_attribute('value')=='50' and '50 %' in page.locator('#hubUpdateStatus').inner_text() and page.evaluate("window.__calls.filter(x=>x.cmd==='native_self_update').at(-1).args")=={'version':'0.92.1','restore':False,'confirmed':True})
  page.wait_for_function("()=>document.getElementById('hubUpdateStatus').textContent.includes('Échec vérifié')")
  check('failed transfer visible and direct retry available',page.locator('.app').count()==23 and page.locator('#hubUpdateTop').is_enabled() and 'Réessayer' in page.locator('#hubUpdateTop').inner_text())
  page.get_by_role('button',name='Paramètres').click();check('self-update default opt-in false',not page.locator('#nativeHubAuto').is_checked())
  page.locator('#nativeHubAuto').check();page.locator('#nativeSave').click();page.wait_for_function("()=>window.__calls.some(x=>x.cmd==='native_hub_settings')")
  check('separate opt-in leaves managed preferences API unchanged',page.evaluate("window.__calls.filter(x=>x.cmd==='native_settings').at(-1).args")=={'channel':'stable','autoUpdate':False} and page.evaluate("window.__calls.filter(x=>x.cmd==='native_hub_settings').at(-1).args")=={'enabled':True})
  page.reload();page.wait_for_function("()=>window.__calls.some(x=>x.cmd==='native_self_update')")
  check('opted-in startup exact update once',page.evaluate("window.__calls.filter(x=>x.cmd==='native_self_update').map(x=>x.args)")==[{'version':'0.92.1','restore':False,'confirmed':False}])
  page.wait_for_function("()=>document.getElementById('hubUpdateStatus').textContent.includes('Échec vérifié')")
  page.evaluate("localStorage.setItem('qa-failed','0.92.1')");page.reload();page.wait_for_function("()=>document.getElementById('hubUpdateTop').textContent==='Mise à jour · V0.92.1'")
  check('failed version not automatically retried on restart',page.evaluate("window.__calls.filter(x=>x.cmd==='native_self_update').length")==0)
  page.get_by_role('button',name='Paramètres').click();page.get_by_role('button',name='Restaurer V0.90.2').click()
  check('rollback explicit confirmation', 'Restaurer V0.90.2' in page.locator('#nativeConfirmTitle').inner_text())
  page.locator('#nativeConfirmYes').click();page.wait_for_function("()=>window.__calls.some(x=>x.cmd==='native_self_update')")
  check('rollback dispatch exact older version with explicit confirmation',page.evaluate("window.__calls.filter(x=>x.cmd==='native_self_update').at(-1).args")=={'version':'0.90.2','restore':True,'confirmed':True})
  page.evaluate("localStorage.setItem('qa-relaunch','1')");page.reload();page.wait_for_function("()=>document.getElementById('hubUpdateStatus').textContent.includes('mis à jour et redémarré')")
  check('post-ACK result rendered independently of network refresh',page.evaluate("window.__calls.some(x=>x.cmd==='native_update_result')"))
  # Actual layout of the new permanent controls at supported Windows widths.
  for width in (600,1028,1280,1920):
   page.set_viewport_size({'width':width,'height':749})
   check(f'header no horizontal overflow at {width}px',page.locator('.topbar').evaluate('(e)=>e.scrollWidth<=e.clientWidth+1') and page.locator('#hubUpdateTop').is_visible())
  # Browser virtual clock exercises the actual scheduled setTimeout without waiting 30 real minutes.
  clockpage=ctx.new_page();clockpage.add_init_script(fixture);clockpage.clock.install()
  clockpage.goto(url);clockpage.wait_for_function("()=>document.getElementById('hubUpdateTop').textContent==='Mise à jour · V0.92.1'")
  c0=clockpage.evaluate("window.__calls.filter(x=>x.cmd==='native_refresh').length")
  clockpage.clock.fast_forward(29*60*1000)
  check('no periodic refresh before 30 minutes',clockpage.evaluate("window.__calls.filter(x=>x.cmd==='native_refresh').length")==c0)
  clockpage.clock.fast_forward(60*1000+1000);clockpage.wait_for_function(f"()=>window.__calls.filter(x=>x.cmd==='native_refresh').length==={c0+1}")
  check('actual 30-minute scheduler performs one new signed check',clockpage.evaluate("window.__calls.filter(x=>x.cmd==='native_refresh').length")==c0+1)
  clockpage.close()
  check('no external WebView HTTP or catalogue fetch',all(x.startswith(url) for x in requests) and not any(x.endswith('/catalog.json') for x in requests));browser.close()
 report={'status':'passed','scope':'actual Chromium DOM/entry points, exact CSP, mocked IPC only; no Windows installer claim','checks':checks,'production_csp':csp}
 if a.report:a.report.write_text(json.dumps(report,ensure_ascii=False,indent=2))
finally:srv.shutdown();srv.server_close()
