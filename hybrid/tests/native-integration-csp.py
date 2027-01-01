#!/usr/bin/env python3
"""Focused native frontend regression; real Chromium, scoped IPC fixtures only."""
import argparse,functools,json,threading
from pathlib import Path
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright
p=argparse.ArgumentParser();p.add_argument('--chromium',required=True);p.add_argument('--report',type=Path);a=p.parse_args()
root=Path(__file__).resolve().parents[1]
assets=root/'native/frontend'
catalog=json.loads((assets/'catalog.json').read_text())
csp=json.loads((root/'native/tauri.conf.json').read_text())['app']['security']['csp']
checks=[]
class Handler(SimpleHTTPRequestHandler):
 def end_headers(self):self.send_header('Content-Security-Policy',csp);self.send_header('Cache-Control','no-store');super().end_headers()
 def log_message(self,*args):pass
srv=ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=str(assets)));threading.Thread(target=srv.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{srv.server_port}/'
def check(msg,condition):assert condition,msg;checks.append(msg);print('PASS',msg)
fixture=r'''
if(!localStorage.getItem('dreamhub-favorites')){localStorage.setItem('dreamhub-favorites','["project"]');localStorage.setItem('dreamhub-view','"list"');localStorage.setItem('dreamhub-sort','"za"')}
window.__calls=[];window.__bad=false;window.__newRowMode='none';
const rows=__CATALOG__;
const state={installed:{photolab:{version:'0.0.3',display_version:'0.003',channel:'stable',healthy:true}},available:{photolab:{version:'0.0.3',display_version:'0.003',channel:'stable'},vectorlab:{version:'0.0.3',display_version:'0.003',channel:'stable'}},history:{photolab:[]},standalone:{vectorlab:'0.0.3'},hub_version:'0.92.0',hub_latest_version:'0.92.0',hub_updates:[],hub_update_message:'',hub_auto_update:false,hub_update_history:[],hub_check_at:1760000000,channel:'stable',auto_update:false,store:'C:\\QA',message:'',release_key:true};
window.__TAURI__={event:{listen:async()=>{}},core:{invoke:async(cmd,args)=>{window.__calls.push({cmd,args});
 if(cmd==='native_catalog_snapshot'||cmd==='native_catalog_refresh'){
  if(window.__bad)throw Error('fixture catalogue failure');
  const stale=window.__newRowMode==='stale';const next=window.__newRowMode==='none'?rows:[...rows,{id:'qa-newapp',name:'QA nouvelle app',initials:'QA',description:'Donnée fictive',category:'Animation',categories:['Animation'],section:'production',kind:'web',version:'1.0',published:true,pwa:true,url:'https://qa-newapp.animyou.workers.dev/'}];
  return {rows:next,status:{source:stale?'signed-cache-stale':'signed-cache',sequence:2,issued_at:1760000000,expires_at:1761000000,stale,message:stale?'Catalogue signé expiré':'Catalogue signé vérifié'}}
 }
 if(cmd==='native_update_ready')return false;if(cmd==='native_open_web')return null;
 return JSON.parse(JSON.stringify(state));
}}};
'''.replace('__CATALOG__',json.dumps(catalog,ensure_ascii=True))
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=a.chromium,headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
  ctx=b.new_context(viewport={'width':1280,'height':940});page=ctx.new_page();page.add_init_script(fixture);errors=[];external=[];page.on('pageerror',lambda e: errors.append(str(e)));page.on('request',lambda r:external.append(r.url) if not r.url.startswith(url) else None)
  page.goto(url);page.wait_for_function("()=>document.getElementById('hubUpdateTop').textContent==='Mise à jour · À jour'")
  check('legacy favorite and layout keys retained with Anvil visible',page.locator('.app').first.get_attribute('data-id')=='project' and page.locator('#listBtn').get_attribute('aria-pressed')=='true' and page.locator('#sort').input_value()=='za')
  bitmap=page.locator('[data-id=photolab]');vector=page.locator('[data-id=vectorlab]')
  bitmap.locator('.forge-card-install').click();win=page.locator('#menu [data-platform=Windows]')
  check('Bitmap PWA V0.004 distinguished from managed Windows V0.003',bitmap.locator('.version-line').inner_text()=='V0.004' and 'V0.003 · Ouvrir' in win.inner_text())
  win.click();page.wait_for_function("()=>window.__calls.some(x=>x.cmd==='native_launch')")
  check('managed launch uses only stable app ID',page.evaluate("window.__calls.find(x=>x.cmd==='native_launch').args")=={'id':'photolab'})
  vector.locator('.forge-card-install').click();win=page.locator('#menu [data-platform=Windows]')
  check('external Vector explicitly unverified and no duplicate install',vector.locator('.card-state').inner_text()=='Windows externe · non vérifiée' and win.is_disabled() and 'Installation externe' in win.inner_text());page.keyboard.press('Escape')
  bitmap.locator('.forge-card-web').click();page.wait_for_function("()=>window.__calls.some(x=>x.cmd==='native_open_web')")
  check('native web launch submits only stable app ID',page.evaluate("window.__calls.find(x=>x.cmd==='native_open_web').args")=={'id':'photolab'})
  page.locator('#settingsBtn').click();page.locator('#nativeAboutBtn').click();check('native About visible exact Forge identity and Windows version','FORGE' in page.locator('#about').inner_text() and 'Windows V0.92.0' in page.locator('#about').inner_text() and 'ForgeCore' in page.locator('#about').inner_text())
  page.locator('[data-close=about]').click();page.locator('#settingsBtn').click()
  page.evaluate('window.__bad=true');page.locator('#nativeCatalogueRefresh').click();page.wait_for_function("()=>!document.getElementById('nativeCatalogueRefresh').disabled&&document.getElementById('nativeCatalogueStatus').textContent.includes('indisponible')")
  check('independent catalogue error reported in settings while last rows retained',page.locator('#nativeCatalogueStatus').inner_text().endswith('dernier catalogue conservé.') and page.locator('[data-id=project]').count()==1)
  page.locator('#nativeSettings').get_by_role('button',name='Annuler').click();bitmap.locator('.forge-card-install').click();win=page.locator('#menu [data-platform=Windows]')
  check('catalogue failure did not change Windows verified state','V0.003 · Ouvrir' in win.inner_text() and page.locator('#hubUpdateTop').inner_text()=='Mise à jour · À jour');page.keyboard.press('Escape')
  page.locator('#settingsBtn').click();page.evaluate("window.__bad=false;window.__newRowMode='fresh'");page.locator('#nativeCatalogueRefresh').click();page.wait_for_function("()=>!document.getElementById('nativeCatalogueRefresh').disabled&&catalogueStatus?.sequence===2")
  check('fresh authenticated new WEB row appears without rebuild (IPC fixture)',page.locator('[data-id=qa-newapp] .forge-card-web').is_enabled())
  page.evaluate("window.__newRowMode='stale'");page.locator('#nativeCatalogueRefresh').click();page.wait_for_function("()=>!document.getElementById('nativeCatalogueRefresh').disabled&&catalogueStatus?.stale===true")
  check('expired unknown WEB row disabled but known Anvil retained',page.locator('[data-id=qa-newapp] .forge-card-web').is_disabled() and page.locator('[data-id=project] .forge-card-web').is_enabled())
  check('no external WebView HTTP or uncaught errors',not errors and not external)
  b.close()
 if a.report:a.report.write_text(json.dumps({'status':'passed','scope':'actual Chromium DOM/entry points, IPC fixtures only','checks':checks},ensure_ascii=False,indent=2))
finally:srv.shutdown();srv.server_close()
