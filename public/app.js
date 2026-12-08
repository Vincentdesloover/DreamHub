'use strict';
const $=id=>document.getElementById(id),read=(k,f)=>{try{return JSON.parse(localStorage.getItem(k))??f}catch{return f}},write=(k,v)=>localStorage.setItem(k,JSON.stringify(v));
const API='http://127.0.0.1:47831';
let catalog=[], favorites=new Set(read('dreamhub-favorites',[])),filter='all',promptInstall=null,token=read('dreamhub-agent-token',''),connected=false,local={},busy=false,pending=null,checking=false,agentStatus='',agentCatalog={},agentAuto=false,refreshing=false;
function safeURL(value){try{const u=new URL(value);return ['http:','https:'].includes(u.protocol)?u.href:''}catch{return ''}}
const create=(tag,cls,txt)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(txt!=null)e.textContent=txt;return e};
function button(label,cls,fn,disabled=false){const b=create('button',cls,label);b.onclick=fn;b.disabled=disabled;return b}
function link(label,url,cls){const a=create('a',cls,label);a.href=url;a.target='_blank';a.rel='noopener noreferrer';return a}
function dateLabel(s){if(!s)return '';const d=new Date(s);return Number.isNaN(d.valueOf())?'':d.toLocaleDateString('fr-FR',{day:'2-digit',month:'long',year:'numeric',timeZone:'UTC'})}
function newer(a,b){const parse=s=>String(s||'').match(/^v?(\d+(?:\.\d+)*)(?:[-+].*)?$/i)?.[1].split('.').map(Number);const x=parse(a),y=parse(b);if(!x||!y)return false;for(let i=0;i<Math.max(x.length,y.length);i++){const d=(x[i]||0)-(y[i]||0);if(d)return d>0}return false}
function render(){const target=$('cards');target.replaceChildren();const q=$('search').value.trim().toLowerCase();const apps=catalog.filter(a=>(filter!=='favorites'||favorites.has(a.id))&&(filter!=='installed'||local[a.id])&&(filter!=='online'||safeURL(a.url))&&`${a.name} ${a.description} ${a.category}`.toLowerCase().includes(q));
for(const a of apps){const record=connected?local[a.id]:null,update=record&&a.packageVersion&&newer(a.packageVersion,record.version);const card=create('article','app'),top=create('div','app-top'),icon=create('div','appicon',a.initials);icon.style.setProperty('--appcolor',a.color);const name=create('div');name.append(create('h3','',a.name),create('div','category',a.category||'Application'));const star=button(favorites.has(a.id)?'★':'☆','star',()=>{favorites.has(a.id)?favorites.delete(a.id):favorites.add(a.id);write('dreamhub-favorites',[...favorites]);render()});star.title='Favori';star.setAttribute('aria-label',`Favori ${a.name}`);star.setAttribute('aria-pressed',String(favorites.has(a.id)));top.append(icon,name,star);
const meta=create('div','version');meta.append(create('strong','',a.version?'Dernière version : V'+a.version.replace(/^v/i,''):'Dernière version : non renseignée'),create('span','',a.versionOrigin||'Dernière version connue (non vérifiée en ligne)'));if(a.packageVersion)meta.append(create('span','','Package Windows : V'+a.packageVersion));if(a.channel)meta.append(create('span','',a.channel));const state=create('div','state '+(update?'available':record?'installed':''),record?(update?'Mise à jour disponible · installée : V'+record.version:'Installée · V'+record.version):a.kind==='web'?'Installation PWA gérée par le navigateur':connected?'Non installée':'Gestionnaire Windows non connecté');
const actions=create('div','actions');if(record){actions.append(button('Ouvrir','primary',()=>action(a,'launch'),busy));if(update)actions.append(button('Mettre à jour','primary',()=>action(a,'install'),busy));actions.append(button('Désinstaller','secondary danger',()=>action(a,'uninstall'),busy));}else if(a.kind!=='web')actions.append(button('Installer Windows','secondary',()=>action(a,'install'),busy));if(safeURL(a.url))actions.append(link('Ouvrir l’application',safeURL(a.url),'primary'));if(a.kind==='web')actions.append(create('span','muted tiny','Installation depuis l’application'));card.append(top,create('p','',a.description),meta,state,actions);target.append(card)}if(!apps.length)target.append(create('p','empty','Aucune application correspondante.'));$('agentState').textContent=connected?'Gestionnaire Windows connecté'+(busy?' · opération en cours':''):'Gestionnaire Windows non connecté';$('connect').textContent=connected?'Déconnecter':'Connecter';$('agentStatus').textContent=connected?agentStatus:'';$('updateAll').disabled=!connected||busy||!catalog.some(a=>local[a.id]&&a.packageVersion&&newer(a.packageVersion,local[a.id].version));$('autoState').textContent=connected?(agentAuto?'Mises à jour Windows automatiques activées':'Mises à jour Windows manuelles'):'Ouvre DreamHub Desktop pour gérer les mises à jour Windows';}
async function call(path,body){const r=await fetch(API+path,{method:body?'POST':'GET',headers:{'X-DreamHub-Token':token,...(body?{'Content-Type':'application/json'}:{})},...(body?{body:JSON.stringify(body)}:{}),cache:'no-store',signal:AbortSignal.timeout(4000)});if(!r.ok)throw Error('Connexion refusée ou gestionnaire indisponible');return r.json()}
async function sync(){if(!token||checking)return;checking=true;const previous=JSON.stringify([connected,local,busy,agentStatus,agentCatalog,agentAuto]);const oldToken=token;try{const r=await call('/state');if(token!==oldToken)return;connected=true;local=r.installed||{};busy=!!r.busy;agentStatus=r.status||'';agentCatalog=r.catalog||{};agentAuto=!!r.autoUpdate;applyMetadata();}catch{if(token===oldToken){connected=false;local={};busy=false;agentStatus='';agentCatalog={};agentAuto=false;applyMetadata();}}finally{checking=false;if(previous!==JSON.stringify([connected,local,busy,agentStatus,agentCatalog,agentAuto]))render()}}
async function action(a,op){if(!connected){pending={a,op};$('pair').showModal();return;}try{await call('/action',{id:a.id,op});busy=true;render();setTimeout(sync,350)}catch(e){$('notice').textContent=e.message;sync()}}
$('connect').onclick=()=>{if(connected){token='';write('dreamhub-agent-token','');connected=false;local={};agentCatalog={};agentAuto=false;pending=null;applyMetadata();render()}else $('pair').showModal()};
$('pairForm').onsubmit=async e=>{e.preventDefault();token=$('pairToken').value.trim();if(!token)return;await sync();if(!connected){$('pairError').textContent='Connexion impossible. Lance le gestionnaire Windows, vérifie le code et autorise l’accès au réseau local si demandé.';return;}write('dreamhub-agent-token',token);$('pair').close();$('pairToken').value='';$('pairError').textContent='';if(pending){const {a,op}=pending;pending=null;action(a,op)}};
$('pair').addEventListener('close',()=>{pending=null});
for(const b of document.querySelectorAll('[data-filter]'))b.onclick=()=>{filter=b.dataset.filter;document.querySelectorAll('[data-filter]').forEach(x=>x.classList.toggle('active',x===b));$('sectionTitle').textContent=b.textContent.replace(/^[^\p{L}]+/u,'');render()};$('search').oninput=render;
let baseCatalog=[],remote={};
function applyMetadata(){
 catalog=baseCatalog.map(a=>{
   const d=remote[a.id]||{}, l=agentCatalog[a.id]||{};
   const web=d.web, source=l.source||d.source, pkg=l.pack||d.pack;
   const best=a.kind==='desktop'?(source||pkg):(web||source);
   return {...a,version:best?.version||a.version,channel:best?.channel??a.channel,versionOrigin:web&&best===web?'Version web déployée':best?'Version GitHub (pas forcément déployée)':'Dernière version connue · non vérifiée',packageVersion:connected?l.pack?.version:undefined};
 });
}
async function load(){
 if(refreshing)return;refreshing=true;
 try{
   const r=await fetch('catalog.json',{cache:'no-store'});if(!r.ok)throw Error();
   const list=await r.json();if(!Array.isArray(list))throw Error();baseCatalog=list;
   applyMetadata();render();
   try{const response=await fetch('/api/catalog',{cache:'no-store',signal:AbortSignal.timeout(16000)});if(!response.ok)throw Error();const d=await response.json();remote=Object.fromEntries(d.apps.map(a=>[a.id,a]));$('notice').textContent='Versions web vérifiées automatiquement quand accessibles.';}
   catch{$('notice').textContent='Vérification en ligne indisponible · dernières informations conservées.';}
   applyMetadata();render();
 }catch{$('notice').textContent='Catalogue indisponible. Réessaie.'}finally{refreshing=false;sync()}
}
$('refresh').onclick=load;
$('updateAll').onclick=async()=>{if(!connected)return;try{await call('/action',{id:'all',op:'update_all'});sync()}catch(e){$('notice').textContent=e.message}};
$('settings').onclick=()=>$('settingsDialog').showModal();
window.addEventListener('focus',load);document.addEventListener('visibilitychange',()=>{if(!document.hidden)load()});
setInterval(()=>{if(!document.hidden)load()},300000);
const standalone=window.matchMedia('(display-mode: standalone)');let installedThisSession=false;
function updateInstallButton(){const installed=standalone.matches||navigator.standalone===true||installedThisSession;$('installLabel').textContent=installed?'Désinstaller':'Installer';$('installHub').title=installed?'Instructions de désinstallation de DreamHub':'Installer DreamHub sur cet appareil';}
window.addEventListener('beforeinstallprompt',e=>{e.preventDefault();promptInstall=e;updateInstallButton()});$('installHub').onclick=async()=>{if(standalone.matches||navigator.standalone===true||installedThisSession){$('uninstallHelp').showModal();return;}if(!promptInstall){$('help').showModal();return;}const event=promptInstall;promptInstall=null;try{await event.prompt();const result=await event.userChoice;if(result.outcome==='accepted')installedThisSession=true;}catch{$('help').showModal()}finally{updateInstallButton()}};
window.addEventListener('appinstalled',()=>{promptInstall=null;installedThisSession=true;updateInstallButton()});standalone.addEventListener?.('change',updateInstallButton);updateInstallButton();if('serviceWorker'in navigator)navigator.serviceWorker.register('sw.js').catch(()=>{});load();setInterval(sync,2500);
