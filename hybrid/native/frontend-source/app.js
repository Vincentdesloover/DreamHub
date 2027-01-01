'use strict';
const $=id=>document.getElementById(id),read=(k,f)=>{try{return JSON.parse(localStorage.getItem(k))??f}catch{return f}},write=(k,v)=>localStorage.setItem(k,JSON.stringify(v));
const API='http://127.0.0.1:47831';
// Native-only bootstrap is generated from the same catalogue compiled into Rust.
// Keep the restrictive Win32 WebView CSP: no local HTTP fetch or widened connect-src.
const nativeBridge=typeof window.__TAURI__?.core?.invoke==='function',nativeBoot=window.__ANIMYOU_NATIVE_CATALOG__,native=nativeBridge||Array.isArray(nativeBoot);
const invoke=(name,args={})=>nativeBridge?window.__TAURI__.core.invoke(name,args):Promise.reject(Error('Moteur Windows indisponible'));
function catalogRowsOK(rows){return Array.isArray(rows)&&rows.length>0&&rows.every(a=>a&&typeof a.id==='string'&&a.id&&typeof a.name==='string'&&a.name&&typeof a.description==='string'&&typeof a.initials==='string')&&new Set(rows.map(a=>a.id)).size===rows.length}
let baseCatalog=native&&catalogRowsOK(nativeBoot)?nativeBoot:[],remote={},nativeCatalogWarning='';
let catalogueStatus=null,catalogueFlight=null,catalogueLastAttempt=0;
function showCatalogueStatus(){
 const status=$('nativeCatalogueStatus'),btn=$('nativeCatalogueRefresh');if(!status||!btn)return;
 const x=catalogueStatus;
 status.textContent=catalogueFlight?'Vérification indépendante du catalogue signé…':x?(x.source==='bundled'?'Catalogue embarqué':x.source==='signed-cache-stale'?'Catalogue signé expiré, conservé hors ligne':'Catalogue signé · séquence '+x.sequence)+((nativeCatalogWarning||x.message)?' · '+(nativeCatalogWarning||x.message):''):(nativeCatalogWarning||'Catalogue embarqué');
 btn.disabled=!!catalogueFlight;
}
function acceptNativeCatalogue(snapshot){
 if(!snapshot||!catalogRowsOK(snapshot.rows)||!snapshot.status||!['bundled','signed-cache','signed-cache-stale'].includes(snapshot.status.source))throw Error('Catalogue natif invalide');
 const changed=JSON.stringify(baseCatalog)!==JSON.stringify(snapshot.rows)||catalogueStatus?.stale!==snapshot.status.stale||catalogueStatus?.source!==snapshot.status.source;
 baseCatalog=snapshot.rows;catalogueStatus=snapshot.status;
 nativeCatalogWarning=catalogueStatus.stale||catalogueStatus.source==='bundled'?catalogueStatus.message||'Catalogue de secours':(catalogueStatus.message==='Catalogue signé vérifié'?'':catalogueStatus.message||'');
 if(changed){applyMetadata();render();}
 showCatalogueStatus();nativeNotice(nativeState.message||'');
}
async function loadCachedCatalogue(){
 try{acceptNativeCatalogue(await invoke('native_catalog_snapshot'))}
 catch(error){nativeCatalogWarning='Catalogue local conservé ; lecture du moteur Windows indisponible.';showCatalogueStatus();nativeNotice(nativeState.message||'')}
}
function refreshNativeCatalogue(force=false){
 if(!native||catalogueFlight||!force&&catalogueLastAttempt&&Date.now()-catalogueLastAttempt<HUB_CHECK_INTERVAL)return catalogueFlight||Promise.resolve(false);
 catalogueLastAttempt=Date.now();
 catalogueFlight=(async()=>{try{acceptNativeCatalogue(await invoke('native_catalog_refresh'));return true}catch(error){nativeCatalogWarning='Catalogue distant indisponible ; dernier catalogue conservé.';nativeNotice(nativeState.message||'');return false}})().finally(()=>{catalogueFlight=null;showCatalogueStatus()});
 showCatalogueStatus();return catalogueFlight;
}
function nativeNotice(message=''){const notes=[nativeCatalogWarning,message].filter(Boolean);$('notice').textContent=notes.join(' · ')}
let nativeState={installed:{},available:{},history:{},channel:'stable',message:'',store:null},nativeFlight=false,nativeUpdating=false,hubUpdateError='',hubUpdateResultText='',hubAutoConsidered=false,hubChecking=false,hubLastAttempt=0;
const HUB_CHECK_INTERVAL=30*60*1000;
function nativeMetadata(){local=nativeState.installed||{};connected=true;agentCatalog=Object.fromEntries(Object.entries(nativeState.available||{}).map(([id,p])=>[id,{pack:{version:p.version,display:p.display_version}}]));busy=nativeFlight;applyMetadata();render();nativeNotice(nativeState.message||'');renderHubUpdate();}
async function nativeCall(cmd,args={}){if(nativeFlight)return;nativeFlight=true;busy=true;render();try{nativeState=await invoke(cmd,args);nativeMetadata();return true;}catch(e){const message=String(e);nativeNotice(message);try{const current=await invoke('native_status');nativeState={...current,message};nativeMetadata()}catch{}return false;}finally{nativeFlight=false;busy=false;render();renderHubUpdate();}}
const nativeLaunch=a=>invoke('native_launch',{id:a.id}).then(r=>{if(!nativeFlight){nativeState=r;nativeMetadata()}}).catch(e=>$('notice').textContent=String(e));
const nativeWeb=a=>invoke('native_open_web',{id:a.id}).catch(e=>$('notice').textContent=String(e));
async function nativeInstall(a){if(!nativeState.store){await nativeCall('native_choose_store');if(!nativeState.store)return;}await nativeCall('native_install',{id:a.id});}
function nativeConfirm(title,body,callback){const d=$('nativeConfirm');$('nativeConfirmTitle').textContent=title;$('nativeConfirmText').textContent=body;$('nativeConfirmYes').onclick=()=>{d.close();callback()};d.showModal();}
function nativeUninstall(a){nativeConfirm('Désinstaller '+a.name,'Les fichiers installés vérifiés seront retirés. Tes documents et préférences resteront intacts.',()=>nativeCall('native_uninstall',{id:a.id,confirmed:true}));}
function nativeHistory(a){const d=$('nativeHistory'),list=$('nativeHistoryList');list.replaceChildren();for(const version of nativeState.history?.[a.id]||[]){const row=create('div','dialog-row');row.append(create('span','',version),button('Restaurer','secondary',()=>{d.close();nativeConfirm('Restaurer V'+version,'Les fichiers de travail et préférences ne seront pas modifiés.',()=>nativeCall('native_rollback',{id:a.id,version,confirmed:true}));}));list.append(row);}if(!list.children.length)list.append(create('p','muted','Aucune version de secours disponible.'));$('nativeHistoryTitle').textContent='Versions · '+a.name;d.showModal();}
async function nativeUpdateAll(){for(const a of catalog.filter(a=>updateAvailable(a))){await nativeInstall(a);if(nativeState.message?.includes('corrompue'))break;}}

function nextHubUpdate(){return (nativeState.hub_updates||[]).find(u=>!u.restore)||null;}
function hubDate(at){return Number.isSafeInteger(at)&&at>0?new Date(at*1000).toLocaleString('fr-LU'):'Non renseignée';}
function hubUpToDate(){return !!nativeState.hub_latest_version&&nativeState.hub_latest_version===nativeState.hub_version&&!nativeState.hub_update_message&&!hubUpdateError;}
function versionDisplay(v){return 'V'+String(v||'').replace(/^v/i,'');}
function renderHubUpdate(){
 const control=$('hubUpdateTop'),status=$('hubUpdateStatus');if(!control||!status||!native)return;
 const update=nextHubUpdate();control.hidden=false;control.disabled=nativeFlight||nativeUpdating||hubChecking;
 const waiting=nativeUpdating||hubChecking,failed=!!hubUpdateError||!!nativeState.hub_update_message;
 control.classList.toggle('primary',!!update&&!waiting&&!failed);control.classList.toggle('secondary',!update||waiting||failed);
 control.textContent=nativeUpdating?'Mise à jour en cours…':hubChecking?'Mise à jour · Vérification…':update?(failed?'Mise à jour · Réessayer · ':'Mise à jour · ')+versionDisplay(update.display_version||update.version):hubUpToDate()?'Mise à jour · À jour':failed?'Mise à jour · Réessayer':'Mise à jour';
 control.title=update?'Installer Forge Windows '+versionDisplay(update.display_version||update.version):'Vérifier les mises à jour de Forge Windows';
 control.setAttribute('aria-busy',String(waiting));$('hubBrandVersion').textContent=versionDisplay(nativeState.hub_version||document.querySelector('meta[name=version]')?.content);
 if(!nativeUpdating){status.textContent=hubChecking?'Vérification du catalogue Windows signé…':hubUpdateError||hubUpdateResultText||nativeState.hub_update_message||(hubUpToDate()?'Forge Windows est à jour.':nativeState.hub_latest_version&&!update?'Aucune transition signée sûre disponible.':'');status.hidden=!status.textContent;const bar=$('hubUpdateProgress');if(bar)bar.hidden=true;}
 if($('nativeSettings').open)nativeHubVersions();
}
function askHubUpdate(update){if(!update||nativeFlight||nativeUpdating)return;const label=(update.restore?'Restaurer ':'Mettre à jour vers ')+versionDisplay(update.display_version||update.version);if($('nativeSettings').open)$('nativeSettings').close();nativeConfirm(label+' de Forge','L’installateur officiel et la version de secours seront téléchargés et vérifiés. Forge se fermera, l’installation affichera sa progression, puis le programme redémarrera automatiquement. En cas d’échec, la version précédente sera restaurée lorsque possible. Les projets et préférences sont conservés.',()=>nativeHubUpdate(update,true));}
function nativeHubVersions(){
 const box=$('hubVersions'),list=$('hubVersionList');if(!box||!list)return;box.hidden=false;
 $('hubCurrent').textContent='Version installée : '+versionDisplay(nativeState.hub_version||document.querySelector('meta[name=version]')?.content);
 $('hubLatest').textContent='Dernière version Windows signée ('+(nativeState.channel==='beta'?'Beta':'Stable')+') : '+(nativeState.hub_latest_version?versionDisplay(nativeState.hub_latest_version):'Non vérifiée');
 $('hubChecked').textContent='Dernière vérification : '+hubDate(nativeState.hub_check_at);
 $('hubCheckNow').disabled=nativeFlight||nativeUpdating||hubChecking;showCatalogueStatus();
 list.replaceChildren();for(const update of nativeState.hub_updates||[]){const row=create('div','dialog-row'),label=(update.restore?'Restaurer ':'Mettre à jour vers ')+versionDisplay(update.display_version||update.version);row.append(create('span','',update.channel==='beta'?'Beta':'Stable'),button(label,'secondary',()=>askHubUpdate(update),nativeFlight||nativeUpdating||hubChecking));list.append(row);}
 if(!list.children.length)list.append(create('p','muted',hubUpToDate()?'Version Windows à jour.':'Aucune transition signée sûre disponible pour ce canal.'));
 if(nativeState.hub_update_message)list.append(create('p','muted',nativeState.hub_update_message));
 const history=$('hubHistory');history.replaceChildren();
 for(const entry of nativeState.hub_update_history||[]){const r=entry.result;if(!r||!['installed','rolled_back','failed','rollback_pending'].includes(r.status))continue;history.append(create('p','muted',hubDate(entry.at)+' · '+versionDisplay(r.target)+' · '+r.message));}
 if(!history.children.length)history.append(create('p','muted','Aucun résultat de mise à jour enregistré.'));
}
async function nativeHubUpdate(update,confirmed){if(!update||nativeFlight||nativeUpdating)return;nativeFlight=true;nativeUpdating=true;busy=true;hubUpdateError='';hubUpdateResultText='';render();renderHubUpdate();const status=$('hubUpdateStatus');if(status){status.hidden=false;status.textContent='Préparation de Forge '+versionDisplay(update.display_version||update.version)+'…';}try{await invoke('native_self_update',{version:update.version,restore:!!update.restore,confirmed:!!confirmed});if(status)status.textContent='Installation Windows en cours. Forge se relancera après vérification.';}catch(e){hubUpdateError=String(e);nativeUpdating=false;if(status){status.hidden=false;status.textContent=hubUpdateError;}try{nativeState=await invoke('native_status');nativeMetadata();}catch{}}finally{nativeFlight=false;busy=nativeUpdating;render();renderHubUpdate();}}
async function pollHubResult(){const v=document.querySelector('meta[name=version]')?.content;for(let i=0;i<30;i++){try{const result=await invoke('native_update_result');if(result&&result.running===v&&['installed','rolled_back','failed'].includes(result.status)){hubUpdateResultText=result.message||'';renderHubUpdate();return;}}catch{}await new Promise(r=>setTimeout(r,500));}}
async function nativeStartup(){applyMetadata();render();try{if(baseCatalog.length&&$('cards').children.length){const relaunch=await invoke('native_update_ready');if(relaunch===true)pollHubResult();}}catch(e){hubUpdateError=String(e);renderHubUpdate();}await loadCachedCatalogue();await sync();await load(true);if(nativeState.hub_relaunch_pending)setTimeout(()=>sync(),1000);
 if(hubAutoConsidered)return;hubAutoConsidered=true;const u=nextHubUpdate();if(nativeState.hub_auto_update&&u&&!nativeState.hub_relaunch_pending&&u.version!==nativeState.hub_failed_version&&document.visibilityState==='visible'&&!document.querySelector('dialog[open]'))await nativeHubUpdate(u,false);}


const CATEGORIES=["Image","Vidéo","Animation","Audio","Jeux vidéo","Documents","Web & SEO","Utilitaires","Autres"];
const SECTIONS=Object.freeze({production:'Production',web:'Web',gestion:'Gestion',utilitaires:'Utilitaires',prototype:'Prototype',all:'Toutes'});
function appSection(a){return Object.hasOwn(SECTIONS,a.section)&&a.section!=='all'?a.section:'utilitaires'}
function orderedApps(rows,favs,order){return [...rows].sort((a,b)=>Number(favs.has(b.id))-Number(favs.has(a.id))||(order==='za'?-1:1)*a.name.localeCompare(b.name,'fr',{sensitivity:'base'}));}
function appCategories(a){const values=Array.isArray(a.categories)?a.categories.filter(c=>CATEGORIES.includes(c)):[];return values.length?values:CATEGORIES.includes(a.category)?[a.category]:['Autres']}
let statusFilter='all',sort=read('dreamhub-sort','az'),view=read('dreamhub-view','grid'),discovered=[],catalog=native?[...baseCatalog]:[],favorites=new Set(read('dreamhub-favorites',[])),filter='production',token=read('dreamhub-agent-token',''),connected=false,local={},busy=false,pending=null,checking=false,agentStatus='',agentCatalog={},agentAuto=false,refreshing=false;
function safeURL(value){try{const u=new URL(value);return ['http:','https:'].includes(u.protocol)&&!u.username&&!u.password?u.href:''}catch{return ''}}
const create=(tag,cls,txt)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(txt!=null)e.textContent=txt;return e};
function button(label,cls,fn,disabled=false){const b=create('button',cls,label);b.type='button';b.onclick=fn;b.disabled=disabled;return b}
function link(label,url,cls){const a=create('a',cls,label);a.href=url;a.target='_blank';a.rel='noopener noreferrer';return a}
function newer(a,b){const parse=s=>String(s||'').match(/^v?(\d+(?:\.\d+)*)(?:[-+].*)?$/i)?.[1].split('.').map(Number);const x=parse(a),y=parse(b);if(!x||!y)return false;for(let i=0;i<Math.max(x.length,y.length);i++){const d=(x[i]||0)-(y[i]||0);if(d)return d>0}return false}
const icons={star:'<path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2-5.6-2.9-5.6 2.9 1.1-6.2L3 9.6l6.2-.9L12 3z"/>',more:'<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>',settings:'<path d="M12 8.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7zM10 3h4l.7 2.7 2 .8L19 5l2 3.5-2.1 1.7v3.6l2.1 1.7-2 3.5-2.3-1.5-2 .8L14 21h-4l-.7-2.7-2-.8L5 19l-2-3.5 2.1-1.7v-3.6L3 8.5 5 5l2.3 1.5 2-.8L10 3z"/>',grid:'<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',list:'<path d="M8 5h13M8 12h13M8 19h13"/><path d="M3 5h1M3 12h1M3 19h1"/>',open:'<path d="M13 4h7v7m0-7-11 11"/><path d="M10 4H4v16h16v-6"/>',download:'<path d="M12 3v12m-5-5 5 5 5-5M4 17v4h16v-4"/>',info:'<circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-8h.01"/>',refresh:'<path d="M20 6v5h-5M20 11a8 8 0 1 0-2 7"/>',folder:'<path d="M3 5h7l2 3h9v12H3z"/>'};
function drawIcon(el,id){el.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true">'+icons[id]+'</svg>'}
const suiteIcons={dreamphoto:'DreamPhoto.png',evolution:'Evolution.png',pvp:'PVP.svg',dreammovie:'DreamMovie.svg',dreamdrive:'DreamDrive.svg',dreammedia:'DreamMedia.svg',medialoot:'DreamMedia.svg',dreamtoon:'AniToon.png',dreamgame:'DreamGame.svg',dreamaudio:'DreamAudio.svg',dreamdirector:'DreamDirector.svg',shotmaker:'DreamDirector.svg',dreamhub:'DreamHub.svg',dreamkey:'DreamKey.svg',dreamrythmo:'DreamRythmo.svg',dreamseo:'DreamSEO.svg',dreamstopmotion:'DreamStopMotion.svg',dreamtext:'DreamText.svg',dreamtexte:'DreamText.svg',motioneffect:'MotionEffect.png',project:'Project.png',photolab:'Bitmap.png',vectorlab:'Vector.png',dreammail:'DreamMail.png'};
function applicationIcon(a){const el=create('span','appicon',a.initials);el.setAttribute('aria-hidden','true');const file=suiteIcons[a.id];if(file){const img=create('img','suite-icon');img.src='icons/'+file;img.alt='';img.onerror=()=>el.replaceChildren(document.createTextNode(a.initials));el.replaceChildren(img)}return el}
function externalInstall(a){return native?nativeState.standalone?.[a.id]:null}
function rec(a){return connected&&local[a.id]?local[a.id]:null}
function updateAvailable(a){const record=rec(a);return !!(native&&record?.healthy&&a.packageVersion&&newer(a.packageVersion,record.version))}
let browserPlatformView=null,browserPlatformReader=null,browserPlatformFlight=null;
function browserPlatform(a,platform){return browserPlatformView?.platforms?.[a.id]?.[platform]||null;}
function webChoice(a){
 const verified=!native&&browserPlatform(a,'web');
 if(verified)return {available:verified.available===true&&!!safeURL(verified.url)&&safeURL(verified.url)===safeURL(a.url),url:safeURL(verified.url),message:verified.verified?'Ouvrir la version web officielle':'Ouvrir la dernière adresse web publiée connue'};
 const url=safeURL(a.url);
 const known=Array.isArray(nativeBoot)&&nativeBoot.find(r=>r.id===a.id);
 const published=a.kind==='web'&&!!url&&a.published===true;
 if(native&&(!catalogueStatus||catalogueStatus.stale))return {available:published&&known?.published===true&&safeURL(known.url)===url,url,message:'Dernière adresse officielle embarquée ; actualisation non vérifiée'};
 return {available:published,url,message:published?'Ouvrir la version web officielle':'Aucune version web publiée'};
}
function onlineAvailable(a){return webChoice(a).available}
function openOfficialWeb(a){const web=webChoice(a);if(!web.available)return;if(native)nativeWeb(a);else window.open(web.url,'_blank','noopener,noreferrer')}
function nativeWindowsPackage(a){return native&&Object.hasOwn(nativeState.available||{},a.id)?nativeState.available[a.id]:null;}
function platformChoices(a){
 const rows=[];
 if(native){
   const record=rec(a),pkg=nativeWindowsPackage(a),external=externalInstall(a),pkgVersion=pkg?.display_version||pkg?.version||'',installed=record?.display_version||record?.version||'';
   if(external)rows.push({platform:'Windows',enabled:false,version:pkgVersion||external,action:'Installation externe',reason:'Installation indépendante non vérifiée. Utilise son propre gestionnaire.'});
   else if(record&&!record.healthy)rows.push({platform:'Windows',enabled:false,version:installed,action:'Intégrité en échec',reason:'Exécutable installé non authentifié.'});
   else if(record&&record.healthy){const update=!!pkg&&newer(pkg.version,record.version);rows.push({platform:'Windows',enabled:!busy&&!nativeFlight&&!nativeUpdating,version:update?pkgVersion:installed,action:update?'Mettre à jour':pkg?'Ouvrir':'Ouvrir installé',kind:update?'update':'open',reason:pkg?'Version locale authentifiée':'Version installée authentifiée ; dernière version distante non vérifiée'});}
   else if(pkg)rows.push({platform:'Windows',enabled:!busy&&!nativeFlight&&!nativeUpdating,version:pkgVersion,action:'Installer',kind:'install',reason:'Paquet Windows x86-64 signé et vérifié par Forge'});
   else rows.push({platform:'Windows',enabled:false,version:'',action:'Indisponible',reason:'Aucune version Windows compatible signée et vérifiée.'});
 }else{
   const pkg=browserPlatform(a,'windows'),valid=pkg?.available===true&&pkg?.verified===true;
   rows.push({platform:'Windows',enabled:valid,version:pkg?.displayVersion||pkg?.version||'',action:valid?'Installer via Forge Windows':'Indisponible',kind:valid?'guide':null,reason:valid?'Paquet Windows x86-64 signé ; installation par Forge Windows':'Aucune version Windows compatible vérifiée.'});
 }
 // No signed macOS/Linux distribution exists yet. Metadata alone cannot authorize code.
 rows.push({platform:'macOS',enabled:false,version:'',action:'Indisponible',reason:'Aucune version native macOS validée et publiée.'});
 rows.push({platform:'Linux',enabled:false,version:'',action:'Indisponible',reason:'Aucune version native Linux validée et publiée.'});
 return rows;
}
async function platformAction(a,chosen){
 if(!native&&chosen.kind==='guide'){
  try{const latest=await browserPlatformReader.snapshot();if(!latest||!catalogRowsOK(latest.rows)||!latest.platforms)throw Error('Catalogue invalide');browserPlatformView=latest;}
  catch(error){$('notice').textContent='Version Windows non vérifiée ; ouvre Forge Windows pour vérifier.';return;}
 }
 const current=platformChoices(a).find(r=>r.platform===chosen.platform);
 if(!current?.enabled||current.kind!==chosen.kind||current.version!==chosen.version){$('notice').textContent='Disponibilité modifiée ; vérifie les versions puis réessaie.';render();return;}
 if(native){if(current.kind==='open')nativeLaunch(a);else if(['install','update'].includes(current.kind))nativeInstall(a);return;}
 if(current.kind==='guide'){
  $('windowsGuideTitle').textContent='Installer '+a.name+' sur Windows';
  $('windowsGuideText').textContent='Version Windows x86-64 publiée et signée : V'+String(current.version).replace(/^v/i,'')+'.';
  $('windowsInstallGuide').showModal();
 }
}
function cardActions(a){return ForgeCards.actions(a.name,webChoice(a),()=>openOfficialWeb(a),trigger=>showInstallerMenu(a,trigger));}
function cardState(a){
 if(native){const record=rec(a);if(record&&!record.healthy)return 'Intégrité Windows en échec';if(externalInstall(a))return 'Windows externe · non vérifiée';}
 else if(rec(a))return 'Gestionnaire historique · installation non vérifiée';
 return '';
}
function available(a){return onlineAvailable(a)||platformChoices(a).some(x=>x.enabled)||!!rec(a)}
function versionLabel(a){return a.version?'V'+String(a.version).replace(/^v/i,'')+(a.channel?' · '+a.channel:''):'Version non renseignée'}
function stateLabel(a){const record=rec(a);if(native){const pkg=nativeState.available?.[a.id];if(record)return 'Windows V'+record.display_version+(!record.healthy?' · intégrité en échec':'')+(pkg&&updateAvailable(a)?' · V'+pkg.display_version+' disponible':'');if(externalInstall(a))return 'Windows V'+externalInstall(a)+' · externe, non vérifiée';if(pkg)return 'Windows V'+pkg.display_version+' disponible';if(a.url)return a.pwa?'PWA · Windows non publié':a.published?'Web · Windows non publié':'Adresse web documentée · disponibilité non vérifiée';return a.kind==='project'?'Prototype local':a.manualInstall?'Installateur indépendant':'Windows indisponible';}if(updateAvailable(a))return 'Mise à jour vérifiée';if(record)return 'Installée · V'+record.version;if(a.kind==='project')return 'Prototype local';if(a.kind==='android')return 'Prototype Android';if(a.kind==='desktop')return a.manualInstall?'Installateur privé':a.packageVersion?'Package vérifié':'Installation non vérifiée';if(a.webVerified||a.published)return a.webVerified?'En ligne':'Dernière publication vérifiée';return 'État non vérifié'}
function favorite(a){if(favorites.has(a.id))favorites.delete(a.id);else favorites.add(a.id);write('dreamhub-favorites',[...favorites]);closeMenu();render()}
function installApp(a){if(native||a.kind!=='web'||a.pwa!==true||!onlineAvailable(a))return;const url=webChoice(a).url;if(!url)return;$('installTitle').textContent='Installer la PWA '+a.name;$('openInstallSite').href=url;$('installApp').showModal();}
function closeMenu(){const menu=$('menu');if(menu&&!menu.hidden){menu.hidden=true;menu.classList.remove('forge-platform-menu');menu.removeAttribute('aria-label');menu.replaceChildren();if(menuTrigger)menuTrigger.setAttribute('aria-expanded','false');menuTrigger=null}}
function setupMenu(trigger,label,platform=false){
 const menu=$('menu');if(menuTrigger===trigger&&!menu.hidden){closeMenu();return null}
 closeMenu();menuTrigger=trigger;trigger.setAttribute('aria-expanded','true');menu.setAttribute('aria-label',label);menu.classList.toggle('forge-platform-menu',platform);return menu;
}
function positionMenu(menu,trigger,focus=true){
 menu.hidden=false;const r=trigger.getBoundingClientRect();
 menu.style.left=Math.max(8,Math.min(innerWidth-menu.offsetWidth-8,r.right-menu.offsetWidth))+'px';
 menu.style.top=Math.max(8,Math.min(innerHeight-menu.offsetHeight-8,r.bottom+4))+'px';
 if(focus)ForgeCards.focusMenu(menu);
}
function repositionOpenMenu(){
 const menu=$('menu');if(!menuTrigger||menu.hidden)return;
 if(!menu.classList.contains('forge-platform-menu')){closeMenu();return;}
 const r=menuTrigger.getBoundingClientRect();if(!menuTrigger.isConnected||r.bottom<=0||r.top>=innerHeight||r.right<=0||r.left>=innerWidth){closeMenu();return;}
 positionMenu(menu,menuTrigger,false);
}
function showInstallerMenu(a,trigger){
 const menu=setupMenu(trigger,'Installer '+a.name,true);if(!menu)return;
 menu.append(...ForgeCards.options(platformChoices(a),option=>{closeMenu();platformAction(a,option)}));
 positionMenu(menu,trigger);
}
let menuTrigger=null;
function menuAction(label,icon,fn){const b=button('', '',()=>{closeMenu();fn()});b.setAttribute('role','menuitem');const ic=create('span','menu-icon');drawIcon(ic,icon);b.append(ic,create('span','',label));return b}
function showMenu(a,trigger){const menu=setupMenu(trigger,'Options de '+a.name);if(!menu)return;
 if(onlineAvailable(a))menu.append(menuAction('Site officiel','open',()=>openOfficialWeb(a)));
 if(native&&rec(a)){if(rec(a).healthy)menu.append(menuAction('Ouvrir Windows','open',()=>nativeLaunch(a)));menu.append(menuAction('Historique / Restaurer','refresh',()=>nativeHistory(a)),menuAction('Désinstaller','folder',()=>nativeUninstall(a)));}
 if(!native&&rec(a))menu.append(menuAction('Ouvrir (gestionnaire historique)','open',()=>action(a,'launch')));
 if(a.kind==='web'&&a.pwa===true&&onlineAvailable(a)&&!native)menu.append(menuAction('Installer la PWA via le navigateur','download',()=>installApp(a)));
 if(safeURL(a.projectUrl))menu.append(menuAction('Voir le projet','open',()=>native?nativeWeb(a):window.open(safeURL(a.projectUrl),'_blank','noopener,noreferrer')));
 if(a.manualInstall&&safeURL(a.download))menu.append(menuAction('Lien historique (non vérifié)','folder',()=>native?nativeWeb(a):window.open(safeURL(a.download),'_blank','noopener,noreferrer')));
 if(!native&&a.kind==='desktop'&&!a.manualInstall&&!rec(a))menu.append(menuAction('Avancé : gestionnaire historique','folder',()=>{$('managerStatus').textContent='Archives locales : utilise la commande ZIP local dans le gestionnaire historique. Aucun paquet non qualifié n’est proposé par Forge.';$('settings').showModal()}));
 menu.append(menuAction(favorites.has(a.id)?'Retirer des favoris':'Ajouter aux favoris','star',()=>favorite(a)),menuAction('Vérifier les mises à jour','refresh',()=>load(true)),menuAction('Informations sur l’application','info',()=>showInfo(a)));positionMenu(menu,trigger);}
function showInfo(a){closeMenu();$('infoHead').replaceChildren(applicationIcon(a));$('infoTitle').textContent=a.name;const body=$('infoBody');body.replaceChildren(create('p','',a.description),create('p','',versionLabel(a)),create('p','muted',a.versionOrigin||a.knownOrigin||'Version non vérifiée'),create('p','muted',appCategories(a).join(' · ')+' · '+stateLabel(a)));if(a.kind==='web')body.append(create('p','muted',a.pwa?'L’installation et la mise à jour de la PWA sont gérées par son navigateur.':'Application web : aucune installation Windows vérifiée.'));if(externalInstall(a))body.append(create('p','muted','Installation indépendante détectée dans Windows. Forge ne l’exécute, ne la met à jour et ne la désinstalle pas sans preuve signée. Utilise son propre gestionnaire Windows.'));if(a.kind==='desktop'&&a.manualInstall)body.append(create('p','muted','L’installation est manuelle ; Forge ne confirme pas son résultat.'));const actions=$('infoActions');actions.replaceChildren();if(onlineAvailable(a))actions.append(button('WEB','primary',()=>{ $('info').close();openOfficialWeb(a)}));if(safeURL(a.projectUrl))actions.append(button('Voir le projet','secondary',()=>native?nativeWeb(a):window.open(safeURL(a.projectUrl),'_blank','noopener,noreferrer')));if(a.manualInstall&&safeURL(a.download))actions.append(button('Lien historique (non vérifié)','secondary',()=>native?nativeWeb(a):window.open(safeURL(a.download),'_blank','noopener,noreferrer')));$('info').showModal()}
function render(){
 closeMenu();const target=$('cards');target.replaceChildren();target.classList.toggle('list-view',view==='list');const q=$('search').value.trim().toLocaleLowerCase('fr');
 const apps=orderedApps(catalog.filter(a=>(filter==='all'||appSection(a)===filter)&&(statusFilter!=='installed'||rec(a)||externalInstall(a))&&(statusFilter!=='available'||available(a))&&(statusFilter!=='updates'||updateAvailable(a))&&[a.name,a.description,a.category,SECTIONS[appSection(a)],...appCategories(a),...(a.aliases||[])].join(' ').toLocaleLowerCase('fr').includes(q)),favorites,sort);
 $('appCount').textContent=apps.length+' application'+(apps.length===1?'':'s');
 for(const a of apps){const card=create('article','app');card.dataset.id=a.id;const top=create('div','app-top'),identity=create('div','card-identity'),name=create('div','name',a.name);name.title=a.name;const version=create('div','version-line',versionLabel(a));version.title=a.versionOrigin||a.knownOrigin||'Version non vérifiée';identity.append(name,version);const controls=create('div','card-controls'),star=button('','star',()=>favorite(a)),more=button('','more',()=>showMenu(a,more));drawIcon(star,'star');drawIcon(more,'more');star.title=(favorites.has(a.id)?'Retirer des favoris : ':'Ajouter aux favoris : ')+a.name;star.setAttribute('aria-label',star.title);star.setAttribute('aria-pressed',String(favorites.has(a.id)));more.title='Options de '+a.name;more.setAttribute('aria-label',more.title);more.setAttribute('aria-haspopup','menu');more.setAttribute('aria-expanded','false');controls.append(star,more);top.append(applicationIcon(a),identity,controls);const desc=create('p','description',a.description);desc.title=a.description;const bottom=create('div','card-bottom forge-card-bottom'),state=create('span','card-state'+(rec(a)&&!rec(a).healthy?' update':''),cardState(a));state.title=state.textContent;bottom.append(state,cardActions(a));card.append(top,desc,bottom);card.addEventListener('contextmenu',e=>{e.preventDefault();showMenu(a,more)});target.append(card)}
 if(!apps.length)target.append(create('p','empty',native&&!baseCatalog.length?'Catalogue local indisponible. Réessaie depuis les paramètres Windows.':statusFilter==='installed'&&!connected?'Gestionnaire Windows non connecté. L’état des PWA ne peut pas être détecté depuis Forge.':statusFilter==='updates'?'Aucune mise à jour Windows vérifiée.':'Aucune application correspondante.'));
}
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
       if(interactive)pairMessage('Gestionnaire indisponible. Lance ou installe DreamHub Desktop V0.89, puis réessaie. Autorise l’accès au réseau local si le navigateur le demande.',true);
       return false
     }
     if(hello.agent!=='DreamHub'||hello.pairing!==true){if(interactive)pairMessage('Mets le gestionnaire Windows à jour vers V0.89.',true);return false}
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
   }catch(e){if(interactive||$('pair').open)pairMessage('Connexion impossible. Vérifie que le gestionnaire V0.89 est ouvert et réessaie.');return false}
 })().finally(()=>{pairingFlight=null});
 return pairingFlight
}
function acceptState(r){connected=true;local=r.installed||{};busy=!!r.busy;agentStatus=r.status||'';agentCatalog=r.catalog||{};agentAuto=!!r.autoUpdate;applyMetadata();render()}
async function sync(){
 if(native){if(!nativeFlight){try{nativeState=await invoke('native_status');nativeMetadata()}catch(e){nativeNotice(String(e))}}return;}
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
for(const b of document.querySelectorAll('[data-filter]'))b.onclick=()=>{filter=b.dataset.filter;document.querySelectorAll('[data-filter]').forEach(x=>{x.classList.toggle('active',x===b);x.setAttribute('aria-pressed',String(x===b))});$('sectionTitle').textContent=filter==='all'?'Toutes les applications':SECTIONS[filter];render()};
$('search').oninput=render;$('statusFilter').onchange=e=>{statusFilter=e.target.value;render()};$('sort').value=sort;$('sort').onchange=e=>{sort=e.target.value;write('dreamhub-sort',sort);render()};
function setView(value){view=value;write('dreamhub-view',view);for(const [id,v] of [['gridBtn','grid'],['listBtn','list']]){$(id).classList.toggle('active',view===v);$(id).setAttribute('aria-pressed',String(view===v))}render()}
drawIcon($('gridBtn'),'grid');drawIcon($('listBtn'),'list');drawIcon($('settingsBtn'),'settings');$('gridBtn').onclick=()=>setView('grid');$('listBtn').onclick=()=>setView('list');setView(view==='list'?'list':'grid');
for(const b of document.querySelectorAll('[data-close]'))b.onclick=()=>$(b.dataset.close).close();
document.addEventListener('pointerdown',e=>{if(menuTrigger&&!$('menu').contains(e.target)&&!menuTrigger.contains(e.target))closeMenu()});document.addEventListener('keydown',e=>{if(menuTrigger&&$('menu').contains(document.activeElement))ForgeCards.navigateMenu(e,$('menu'),()=>{const trigger=menuTrigger;closeMenu();trigger.focus()});else if(e.key==='Escape'&&menuTrigger){const trigger=menuTrigger;closeMenu();trigger.focus()}});window.addEventListener('resize',repositionOpenMenu);window.addEventListener('scroll',repositionOpenMenu,{passive:true});
$('settingsBtn').onclick=()=>{if(native){$('nativeStore').textContent=nativeState.store||'Dossier non défini';$('nativeChannel').value=nativeState.channel||'stable';$('nativeAuto').checked=!!nativeState.auto_update;if($('nativeHubAuto'))$('nativeHubAuto').checked=!!nativeState.hub_auto_update;nativeHubVersions();$('nativeSettings').showModal();return;} $('managerStatus').textContent=connected?'Gestionnaire Windows connecté.':'Gestionnaire Windows non connecté.';$('settings').showModal()};$('connectManager').onclick=async()=>{$('settings').close();await connectAgent(true);if(connected&&$('pair').open)$('pair').close()};$('checkVersions').onclick=()=>{$('settings').close();load()};$('aboutBtn').onclick=()=>{$('settings').close();$('about').showModal()};
let deferredInstall=null;window.addEventListener('beforeinstallprompt',e=>{e.preventDefault();deferredInstall=e;$('installHub').hidden=false});window.addEventListener('appinstalled',()=>{deferredInstall=null;$('installHub').hidden=true});$('installHub').onclick=async()=>{if(deferredInstall){const prompt=deferredInstall;deferredInstall=null;$('installHub').hidden=true;await prompt.prompt()}};
function applyMetadata(){
 const seen=new Set(baseCatalog.map(a=>a.id));
 catalog=[...baseCatalog,...discovered.filter(a=>{if(!a||seen.has(a.id))return false;seen.add(a.id);return true})].map(a=>{
   const d=remote[a.id]||{}, l=agentCatalog[a.id]||{};
   const web=d.web, source=l.source||d.source, pkg=native?l.pack:browserPlatform(a,'windows')?.verified?browserPlatform(a,'windows'):null;
   const best=a.manualInstall?null:a.kind==='desktop'?(source||pkg):(web||(!a.knownOrigin?.startsWith('Version web vérifiée')?source:null));
   return {...a,version:best?.version||a.version,channel:best?.channel??a.channel,versionOrigin:web&&best===web?'Version web déployée':pkg&&best===pkg?'Version Windows signée':best?'Version GitHub (pas forcément déployée)':(a.knownOrigin||'Dernière version connue · non vérifiée'),webVerified:!!web||d.available===true,packageVersion:native?l.pack?.version:(pkg?.available===true?pkg.version:undefined)};
 });
}
let nativeRefreshPromise=null,hubCheckTimer=null;
function scheduleHubCheck(delay=Math.max(0,HUB_CHECK_INTERVAL-(Date.now()-hubLastAttempt))){
 clearTimeout(hubCheckTimer);
 hubCheckTimer=setTimeout(async()=>{
   if(nativeFlight||nativeUpdating){scheduleHubCheck(30000);return;}
   if(hubLastAttempt&&Date.now()-hubLastAttempt<HUB_CHECK_INTERVAL){scheduleHubCheck();return;}
   const ok=await load();
   if(ok&&nativeState.auto_update&&!nativeUpdating)await nativeUpdateAll();
 },delay);
}
function load(force=false){
 if(!native)return loadImpl();
 if(nativeRefreshPromise)return nativeRefreshPromise;
 if(nativeFlight||nativeUpdating||(!force&&hubLastAttempt&&Date.now()-hubLastAttempt<HUB_CHECK_INTERVAL))return Promise.resolve(false);
 hubLastAttempt=Date.now();hubChecking=true;hubUpdateError='';renderHubUpdate();
 nativeRefreshPromise=loadImpl().finally(()=>{nativeRefreshPromise=null;hubChecking=false;renderHubUpdate();scheduleHubCheck();});
 return nativeRefreshPromise;
}
async function loadImpl(){
 if(refreshing)return;refreshing=true;
 try{
   if(native){
     // Independent metadata fetch never blocks package verification or local startup.
     // The backend verifies signature, sequence and link identities; no URL from JS.
     void refreshNativeCatalogue(false);
     // Package metadata is distinct from the static list. The Rust backend verifies
     // signatures, freshness and sequence before allowing any install.
     const ok=await nativeCall('native_refresh');if(!ok)hubUpdateError=nativeState.message||'Vérification Windows indisponible. Réessaie.';return ok;
   }
   const r=await fetch('catalog.json',{cache:'no-store'});if(!r.ok)throw Error();
   const list=await r.json();if(!catalogRowsOK(list))throw Error();baseCatalog=list;
   applyMetadata();render();
   try{const response=await fetch('/api/catalog',{cache:'no-store',signal:AbortSignal.timeout(16000)});if(!response.ok)throw Error();const d=await response.json();remote=Object.fromEntries(d.apps.map(a=>[a.id,a]));discovered=Array.isArray(d.discovered)?d.discovered.filter(a=>a&&typeof a.id==='string'&&typeof a.name==='string'&&typeof a.description==='string'&&typeof a.initials==='string').map(a=>({...a,section:'utilitaires'})):[];$('notice').textContent='';}
   catch{$('notice').textContent='Vérification en ligne indisponible · dernières informations conservées.';}
   applyMetadata();render();
 }catch{if(native)nativeNotice('Actualisation indisponible ; catalogue local conservé.');else $('notice').textContent='Catalogue indisponible. Réessaie.'}finally{refreshing=false;if(native)await sync();else sync()}
}
window.addEventListener('focus',()=>load());document.addEventListener('visibilitychange',()=>{if(!document.hidden)load()});
if(!native)setInterval(()=>{if(!document.hidden)load()},300000);
if(native){document.addEventListener('click',e=>{const a=e.target.closest('a[href]');if(!a)return;const u=safeURL(a.href);if(u){e.preventDefault();const row=catalog.find(x=>[x.url,x.projectUrl,x.download].some(v=>safeURL(v)===u));if(row)nativeWeb(row);}},true);$('nativeChoose').onclick=async()=>{await nativeCall('native_choose_store');$('nativeStore').textContent=nativeState.store||'Dossier non défini'};$('nativeSave').onclick=async()=>{const enabled=$('nativeHubAuto')?.checked;const ok=await nativeCall('native_settings',{channel:$('nativeChannel').value,autoUpdate:$('nativeAuto').checked});if(ok&&typeof enabled==='boolean'&&enabled!==nativeState.hub_auto_update){if(!await nativeCall('native_hub_settings',{enabled}))return;}if(ok)$('nativeSettings').close();};if($('hubUpdateTop'))$('hubUpdateTop').onclick=()=>{const u=nextHubUpdate();if(u&&!nativeFlight&&!nativeUpdating&&!hubChecking&&!nativeState.hub_update_message)nativeHubUpdate(u,true);else load(true);};$('hubCheckNow').onclick=()=>load(true);$('nativeCatalogueRefresh').onclick=()=>refreshNativeCatalogue(true);$('nativeAboutBtn').onclick=()=>{$('nativeSettings').close();$('about').showModal()};$('nativeUpdateAll').onclick=()=>{$('nativeSettings').close();nativeUpdateAll()};$('nativeRefresh').onclick=()=>{$('nativeSettings').close();load(true)};if(nativeBridge&&typeof window.__TAURI__?.event?.listen==='function')window.__TAURI__.event.listen('native-progress',e=>{const x=e.payload;if(x.app==='dreamhub'&&$('hubUpdateProgress')){const p=$('hubUpdateProgress'),status=$('hubUpdateStatus');p.hidden=false;p.max=Math.max(1,x.total);p.value=Math.min(p.max,Math.max(0,x.done));status.hidden=false;status.textContent=x.phase+' · '+Math.round(p.value/p.max*100)+' %';} $('notice').replaceChildren(create('span','',x.app+' · '+x.phase+' · '));const p=create('progress','');p.max=Math.max(1,x.total);p.value=x.done;$('notice').append(p);}).catch(()=>nativeNotice('Progression Windows indisponible.'));renderHubUpdate();nativeStartup();}else{if('serviceWorker'in navigator)navigator.serviceWorker.register('sw.js').catch(()=>{});load();sync();setInterval(sync,2500);}
