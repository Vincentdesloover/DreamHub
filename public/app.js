'use strict';
const $=id=>document.getElementById(id),read=(k,f)=>{try{return JSON.parse(localStorage.getItem(k))??f}catch{return f}},write=(k,v)=>localStorage.setItem(k,JSON.stringify(v));
const API='http://127.0.0.1:47831';
const CATEGORIES=["Image","Vidéo","Animation","Audio","Jeux vidéo","Documents","Web & SEO","Utilitaires","Autres"];
function appCategories(a){const values=Array.isArray(a.categories)?a.categories.filter(c=>CATEGORIES.includes(c)):[];return values.length?values:CATEGORIES.includes(a.category)?[a.category]:['Autres']}
function uninstallInstructions(platform){if(platform==='ios')return 'Sur iPhone ou iPad, appuie longtemps sur l’icône de cette application sur l’écran d’accueil, puis choisis Supprimer l’app ou Supprimer le signet.';if(platform==='android')return 'Sur Android, appuie longtemps sur l’icône de cette application, puis choisis Désinstaller ou Supprimer selon le type de raccourci.';return 'Dans Chrome ou Edge, ouvre l’application installée depuis le menu Démarrer, puis son menu (⋯) et choisis Désinstaller. Tu peux aussi ouvrir le gestionnaire des applications du navigateur (chrome://apps ou edge://apps) et sélectionner cette application.'}
function showAppUninstall(a){$('appUninstallTitle').textContent='Désinstaller '+a.name;const ua=navigator.userAgent||'';const platform=/iPhone|iPad|iPod/i.test(ua)||(/Macintosh/i.test(ua)&&navigator.maxTouchPoints>1)?'ios':/Android/i.test(ua)?'android':'desktop';$('appUninstallInstructions').textContent=uninstallInstructions(platform);$('appUninstallOpen').href=safeURL(a.url);$('appUninstallHelp').showModal()}
let categoryFilter='',discovered=[],catalog=[], favorites=new Set(read('dreamhub-favorites',[])),filter='all',token=read('dreamhub-agent-token',''),connected=false,local={},busy=false,pending=null,checking=false,agentStatus='',agentCatalog={},agentAuto=false,refreshing=false;
function safeURL(value){try{const u=new URL(value);return ['http:','https:'].includes(u.protocol)?u.href:''}catch{return ''}}
const create=(tag,cls,txt)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(txt!=null)e.textContent=txt;return e};
function button(label,cls,fn,disabled=false){const b=create('button',cls,label);b.onclick=fn;b.disabled=disabled;return b}
function link(label,url,cls){const a=create('a',cls,label);a.href=url;a.target='_blank';a.rel='noopener noreferrer';return a}
function dateLabel(s){if(!s)return '';const d=new Date(s);return Number.isNaN(d.valueOf())?'':d.toLocaleDateString('fr-FR',{day:'2-digit',month:'long',year:'numeric',timeZone:'UTC'})}
function newer(a,b){const parse=s=>String(s||'').match(/^v?(\d+(?:\.\d+)*)(?:[-+].*)?$/i)?.[1].split('.').map(Number);const x=parse(a),y=parse(b);if(!x||!y)return false;for(let i=0;i<Math.max(x.length,y.length);i++){const d=(x[i]||0)-(y[i]||0);if(d)return d>0}return false}
function render(){const target=$('cards');target.replaceChildren();const q=$('search').value.trim().toLowerCase();const apps=catalog.filter(a=>(filter!=='favorites'||favorites.has(a.id))&&(filter!=='installed'||local[a.id])&&(filter!=='online'||a.kind==='web')&&(!['desktop','android','project'].includes(filter)||a.kind===filter)&&(!categoryFilter||appCategories(a).includes(categoryFilter))&&`${a.name} ${a.description} ${a.category} ${appCategories(a).join(' ')}`.toLowerCase().includes(q));
$('appCount').textContent=apps.length+' application'+(apps.length===1?'':'s');
for(const a of apps){const record=connected?local[a.id]:null,update=record&&a.packageVersion&&newer(a.packageVersion,record.version);const card=create('article','app'),top=create('div','app-top'),icon=create('div','appicon',a.initials);icon.style.setProperty('--appcolor',a.color);const suiteIcon={"dreamdrive":"DreamDrive","dreammedia":"DreamMedia","medialoot":"DreamMedia","dreamtoon":"DreamToon","dreamgame":"DreamGame","dreamaudio":"DreamAudio","dreamdirector":"DreamDirector","shotmaker":"DreamDirector","dreamhub":"DreamHub","dreamkey":"DreamKey","dreamrythmo":"DreamRythmo","dreamseo":"DreamSEO","dreamstopmotion":"DreamStopMotion","dreamtext":"DreamText","dreamtexte":"DreamText"}[String(a.id||a.name).toLowerCase().replace(/[^a-z0-9]/g,'')];if(suiteIcon){const img=create('img','suite-icon');img.src='icons/'+suiteIcon+'.svg';img.alt='';img.onerror=()=>{icon.classList.remove('has-suite-icon');icon.textContent=a.initials};icon.classList.add('has-suite-icon');icon.replaceChildren(img);}const name=create('div');name.append(create('h3','',a.name),create('div','category',appCategories(a).join(' · ')+' · '+({web:'Web',desktop:'Windows',android:'Android',project:'Framework'}[a.kind]||a.kind)));const star=button(favorites.has(a.id)?'★':'☆','star',()=>{favorites.has(a.id)?favorites.delete(a.id):favorites.add(a.id);write('dreamhub-favorites',[...favorites]);render()});star.title='Favori';star.setAttribute('aria-label',`Favori ${a.name}`);star.setAttribute('aria-pressed',String(favorites.has(a.id)));top.append(icon,name,star);
const meta=create('div','version');meta.append(create('strong','',a.version?'Dernière version : V'+a.version.replace(/^v/i,''):'Dernière version : non renseignée'),create('span','',a.versionOrigin||'Dernière version connue (non vérifiée en ligne)'));if(a.packageVersion)meta.append(create('span','','Package Windows : V'+a.packageVersion));if(a.kind==='desktop'&&connected&&agentStatus)meta.append(create('span','agent-app-status',agentStatus));if(a.channel)meta.append(create('span','',a.channel));if(a.development)meta.append(create('span','dev-label','En développement'));const state=create('div','state '+(update?'available':record?'installed':''),record?(update?'Mise à jour disponible · installée : V'+record.version:'Installée · V'+record.version):a.kind==='web'?'Installation PWA gérée par le navigateur':a.kind==='android'?'APK de développement · installation sur Android':a.kind==='project'?'Framework / projet · pas de PWA':connected?(a.packageVersion?'Prête à installer · package vérifié':'Non installée · package local ou GitHub'):'Gestionnaire Windows requis');
const actions=create('div','actions');if(record){actions.append(button('Ouvrir','primary',()=>action(a,'launch'),busy));actions.append(button('Désinstaller','secondary danger',()=>action(a,'uninstall'),busy));if(update)actions.append(button('Mettre à jour','primary',()=>action(a,'install'),busy));}else if(a.kind==='desktop')actions.append(button('Installer','primary',()=>action(a,'install'),busy));if(safeURL(a.url)){actions.append(link('Ouvrir',safeURL(a.url),'primary'));if(a.kind==='web'&&!record){const uninstall=button('Désinstaller','secondary danger',()=>showAppUninstall(a));uninstall.title='Instructions de désinstallation de '+a.name;actions.append(uninstall)}}if(a.kind==='web')actions.append(create('span','muted tiny','Installation et désinstallation via le navigateur'));if((a.kind==='project'||a.kind==='android')&&safeURL(a.projectUrl))actions.append(link(a.kind==='android'?'Voir les builds Android':'Voir le projet GitHub',safeURL(a.projectUrl),'secondary'));card.append(top,create('p','',a.description),meta,state,actions);target.append(card)}if(!apps.length)target.append(create('p','empty','Aucune application correspondante.'));}
async function localRequest(path,body,credential=token,pair=false){
 const headers=pair?{'X-DreamHub-Pair':'1'}:{'X-DreamHub-Token':credential};
 if(body!==undefined)headers['Content-Type']='application/json';
 const r=await fetch(API+path,{method:body!==undefined?'POST':'GET',headers,...(body!==undefined?{body:JSON.stringify(body)}:{}),cache:'no-store',signal:AbortSignal.timeout(3500)});
 if(!r.ok){const e=new Error('Connexion refusée ou gestionnaire indisponible');e.status=r.status;throw e}
 return r.json();
}
let pairingFlight=null,autoAttempted=false;
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
function pairMessage(message,show=false){$('pairStatus').textContent=message;if(show&&!$('pair').open)$('pair').showModal()}
function forgetToken(){token='';try{localStorage.removeItem('dreamhub-agent-token')}catch{}}
async function connectAgent(interactive=false){
 if(connected)return true;
 if(pairingFlight)return pairingFlight;
 pairingFlight=(async()=>{
   try{
     if(token){
       try{const state=await localRequest('/state',undefined,token);acceptState(state);return true}
       catch(e){if(e.status===403)forgetToken();else if(!interactive)return false}
     }
     let hello;
     try{hello=await localRequest('/hello',undefined,'',true)}catch{
       if(interactive)pairMessage('Gestionnaire indisponible. Lance ou installe DreamHub Desktop V0.85, puis réessaie. Autorise l’accès au réseau local si le navigateur le demande.',true);
       return false
     }
     if(hello.agent!=='DreamHub'||hello.pairing!==true){if(interactive)pairMessage('Mets le gestionnaire Windows à jour vers V0.85.',true);return false}
     if(!interactive&&autoAttempted)return false;
     autoAttempted=true;
     pairMessage('Autorise la connexion dans la fenêtre DreamHub Desktop sur ton PC.',true);
     const req=await localRequest('/pair/request',{},'',true);
     const end=Date.now()+122000;
     while(Date.now()<end){
       await pause(900);
       const result=await localRequest('/pair/status',{challenge:req.challenge},'',true);
       if(result.status==='approved'){
         if(typeof result.token!=='string'||result.token.length<32)throw Error('Autorisation invalide');
         token=result.token;write('dreamhub-agent-token',token);
         const state=await localRequest('/state',undefined,token);acceptState(state);
         $('pairStatus').textContent='Connexion autorisée.';
         return true
       }
       if(result.status==='denied'||result.status==='expired'){pairMessage('Autorisation refusée ou expirée. Tu peux réessayer.',interactive||$('pair').open);return false}
     }
     pairMessage('Autorisation expirée. Réessaie.',interactive||$('pair').open);return false
   }catch(e){if(interactive||$('pair').open)pairMessage('Connexion impossible. Vérifie que le gestionnaire V0.85 est ouvert et réessaie.');return false}
 })().finally(()=>{pairingFlight=null});
 return pairingFlight
}
function acceptState(r){connected=true;local=r.installed||{};busy=!!r.busy;agentStatus=r.status||'';agentCatalog=r.catalog||{};agentAuto=!!r.autoUpdate;applyMetadata();render()}
async function sync(){
 if(checking||pairingFlight)return;checking=true;
 try{
   if(!token){if(!document.hidden&&!autoAttempted&&/Windows/i.test(navigator.userAgent||'')){if(await connectAgent(false)){if(!pending&&$('pair').open)$('pair').close()}}return}
   const previous=JSON.stringify([connected,local,busy,agentStatus,agentCatalog,agentAuto]);
   try{const r=await localRequest('/state');connected=true;local=r.installed||{};busy=!!r.busy;agentStatus=r.status||'';agentCatalog=r.catalog||{};agentAuto=!!r.autoUpdate;applyMetadata()}
   catch(e){connected=false;local={};busy=false;agentStatus='';agentCatalog={};agentAuto=false;if(e.status===403){forgetToken();autoAttempted=true}applyMetadata()}
   if(previous!==JSON.stringify([connected,local,busy,agentStatus,agentCatalog,agentAuto]))render()
 }finally{checking=false}
}
async function runPending(){
 if(!pending||!connected)return;
 const request=pending;pending=null;
 if($('pair').open)$('pair').close();
 await sendAction(request.a,request.op)
}
async function sendAction(a,op){
 try{await localRequest('/action',{id:a.id,op});busy=true;render();setTimeout(sync,450)}
 catch(e){$('notice').textContent=e.message;sync()}
}
async function action(a,op){
 if(connected){await sendAction(a,op);return}
 pending={a,op};if(await connectAgent(true))await runPending()
}
$('pairRetry').onclick=async()=>{if(await connectAgent(true)){if(pending)await runPending();else if($('pair').open)$('pair').close()}};
$('pair').addEventListener('close',()=>{pending=null});
for(const b of document.querySelectorAll('[data-filter]'))b.onclick=()=>{categoryFilter='';filter=b.dataset.filter;document.querySelectorAll('[data-category]').forEach(x=>x.classList.remove('active'));document.querySelectorAll('[data-filter]').forEach(x=>x.classList.toggle('active',x===b));$('sectionTitle').textContent=b.textContent.replace(/^[^\p{L}]+/u,'');render()};$('search').oninput=render;for(const b of document.querySelectorAll('[data-category]'))b.onclick=()=>{categoryFilter=b.dataset.category;filter='all';document.querySelectorAll('[data-filter]').forEach(x=>x.classList.remove('active'));document.querySelectorAll('[data-category]').forEach(x=>x.classList.toggle('active',x===b));$('sectionTitle').textContent=categoryFilter;render()};
let baseCatalog=[],remote={};
function applyMetadata(){
 catalog=[...baseCatalog,...discovered.filter(a=>!baseCatalog.some(b=>b.id===a.id))].map(a=>{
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
   try{const response=await fetch('/api/catalog',{cache:'no-store',signal:AbortSignal.timeout(16000)});if(!response.ok)throw Error();const d=await response.json();remote=Object.fromEntries(d.apps.map(a=>[a.id,a]));discovered=Array.isArray(d.discovered)?d.discovered:[];$('notice').textContent='Versions vérifiées quand accessibles · '+discovered.length+' nouveau(x) programme(s) découvert(s).';}
   catch{$('notice').textContent='Vérification en ligne indisponible · dernières informations conservées.';}
   applyMetadata();render();
 }catch{$('notice').textContent='Catalogue indisponible. Réessaie.'}finally{refreshing=false;sync()}
}
window.addEventListener('focus',load);document.addEventListener('visibilitychange',()=>{if(!document.hidden)load()});
setInterval(()=>{if(!document.hidden)load()},300000);
if('serviceWorker'in navigator)navigator.serviceWorker.register('sw.js').catch(()=>{});load();sync();setInterval(sync,2500);
