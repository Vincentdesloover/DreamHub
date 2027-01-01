// Forge platform metadata v1. Browser-only read-only verifier, no installers,
// no arbitrary URLs or key from app settings. Existing Windows feed unchanged.
import {parseUniqueJSON} from './strict-json.js';
const KEY='dc4a94b1b87c60a519190247e4bb638eae338aed2b76192f3a6a0a3cdc1902a4';
const DOMAIN=new TextEncoder().encode('Animyou Forge Catalog v1\n');
const CMAX=256*1024,WMAX=2*1024*1024,MAX_AGE=31*86400;
const APPS=new Set(['dreamhub','bitmap','vector','anitoon','motioneffect','dreamstopmotion','project']);
const RESERVED=new Set(['bitmap','vector','anitoon','forge','anvil','dreamhub','constructor','prototype']);
const text=(s,n,empty=false)=>typeof s==='string'&&(empty||s.length>0)&&new TextEncoder().encode(s).length<=n&&!/[\x00-\x1f\x7f-\x9f<>\u202d\u202e\u2066-\u2069]/u.test(s);
const own=(x,k)=>Object.hasOwn(x,k),plain=x=>x!==null&&typeof x==='object'&&!Array.isArray(x)&&Object.getPrototypeOf(x)===Object.prototype;
const exact=(x,keys)=>plain(x)&&Object.keys(x).length===keys.length&&keys.every(k=>own(x,k));
const int=(n,min,max)=>Number.isSafeInteger(n)&&n>=min&&n<=max;
const hex=s=>typeof s==='string'&&/^[a-f0-9]{64}$/.test(s);
const need=(ok,msg)=>{if(!ok)throw Error(msg)};
const id=s=>typeof s==='string'&&/^[a-z][a-z0-9-]{0,63}$/.test(s);
const version=s=>typeof s==='string'&&(s===''||/^[0-9]{1,8}(\.[0-9]{1,8}){1,3}$/.test(s));
const semver=s=>typeof s==='string'&&/^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$/.test(s)&&s.length<=100;
const stableVersion=s=>semver(s)&&!s.includes('-');
const triple=s=>s.split('.').map(Number);
const compare=(a,b)=>{const x=triple(a),y=triple(b);for(let i=0;i<3;i++){if(x[i]!==y[i])return x[i]<y[i]?-1:1}return 0};
const safeVersion=s=>semver(s)&&s.split('-')[0].split('.').every(p=>Number.isSafeInteger(Number(p)))&&(!s.includes('-')||s.split('-').slice(1).join('-').split('.').every(p=>!/^\d+$/.test(p)||p==='0'||!p.startsWith('0')));
const component=(s,n)=>typeof s==='string'&&s.length>0&&s.length<=n&&/^[A-Za-z0-9._-]+$/.test(s)&&s!=='.'&&s!=='..';
const path=s=>typeof s==='string'&&(s===''||s.length<=256&&s.split('/').every(p=>component(p,100)));
const date=s=>typeof s==='string'&&(s===''||/^\d{4}-\d{2}-\d{2}$/.test(s));
const bytes=(v,n)=>v instanceof Uint8Array&&v.byteLength>0&&v.byteLength<=n;
function officialUrl(r,s){return typeof s==='string'&&(s===''||(r.id==='dwcdb'&&s==='https://app.dreamworkshops.lu/')||(r.id==='dreammail'&&s==='https://dreammail.animyou-mail.workers.dev/')||/^https:\/\/[a-z][a-z0-9-]{0,62}[a-z0-9]\.animyou\.workers\.dev\/$/.test(s)||/^https:\/\/[a-z]\.animyou\.workers\.dev\/$/.test(s));}
function validateRows(rows,baseline=[]){
 const required=['id','name','initials','color','category','description','version','kind','section','categories'];
 const optional=['url','download','projectUrl','githubRepo','assetName','releasedAt','knownAt','sourcePath','sourceFormat','versionPath','knownOrigin','manualInstall','published','pwa','development','channel','aliases'];
 need(Array.isArray(rows)&&rows.length>0&&rows.length<=128,'Catalogue vide ou trop grand');
 const ids=new Map(),urls=new Set();
 for(const r of rows){
  need(plain(r)&&required.every(k=>own(r,k))&&Object.keys(r).every(k=>required.includes(k)||optional.includes(k)),'Structure catalogue invalide');
  need(id(r.id)&&!RESERVED.has(r.id)&&!ids.has(r.id),'Identifiant dupliqué ou réservé');ids.set(r.id,r);
  need(text(r.name,100)&&text(r.initials,12)&&text(r.category,80)&&text(r.description,600)&&typeof r.color==='string'&&/^#[a-fA-F0-9]{6}$/.test(r.color),'Texte/couleur catalogue invalide');
  need(version(r.version)&&['web','desktop','android','project'].includes(r.kind)&&['production','web','gestion','utilitaires','prototype'].includes(r.section),'Version/type/section invalide');
  need(Array.isArray(r.categories)&&r.categories.length>0&&r.categories.length<=8&&r.categories.every(s=>text(s,80))&&new Set(r.categories).size===r.categories.length,'Catégories invalides');
  if(own(r,'url')){need(officialUrl(r,r.url)&&(!r.url||!urls.has(r.url)),'Adresse officielle invalide/dupliquée');if(r.url)urls.add(r.url);}
  if(own(r,'projectUrl'))need(r.projectUrl===''||r.id==='dreamdrive'&&r.projectUrl==='https://github.com/Vincentdesloover/DreamDrive/actions','Lien projet non autorisé');
  if(own(r,'download'))need(r.download===''||r.id==='pvp'&&r.download==='https://drive.google.com/drive/u/0/search?q=PVP%20V1.00%20-%20Installation%20Windows','Téléchargement non autorisé');
  for(const k of ['manualInstall','published','pwa','development'])if(own(r,k))need(typeof r[k]==='boolean','Métadonnée booléenne invalide');
  need(!r.manualInstall||r.id==='pvp','Installation indépendante non autorisée');
  need(!r.pwa||r.kind==='web'&&!!r.url,'PWA sans adresse');need(!r.published||!!r.url,'Publication sans adresse');
  if(own(r,'githubRepo'))need(typeof r.githubRepo==='string'&&(r.githubRepo===''||r.githubRepo.startsWith('Vincentdesloover/')&&component(r.githubRepo.slice(17),100)),'Dépôt invalide');
  if(own(r,'assetName'))need(r.assetName===''||component(r.assetName,120),'Nom de ressource invalide');
  for(const k of ['sourcePath','versionPath'])if(own(r,k))need(path(r[k]),'Chemin provenance invalide');
  if(own(r,'sourceFormat'))need(['','json','jsonCompact','title','release','readme'].includes(r.sourceFormat),'Format provenance invalide');
  for(const k of ['knownAt','releasedAt'])if(own(r,k))need(date(r[k]),'Date invalide');
  if(own(r,'knownOrigin'))need(text(r.knownOrigin,240,true),'Provenance invalide');
  if(own(r,'channel'))need(['','Stable','Beta','Preview','Development'].includes(r.channel),'Canal invalide');
  if(own(r,'aliases'))need(Array.isArray(r.aliases)&&r.aliases.length<=8&&r.aliases.every(s=>text(s,100))&&new Set(r.aliases).size===r.aliases.length,'Alias invalides');
 }
 for(const old of baseline){const row=ids.get(old.id);need(row,'Application historique absente');for(const k of ['url','projectUrl','download'])if(old[k])need(old[k]===row[k],'Adresse historique modifiée');}
 return rows;
}
function parser(raw,max){need(bytes(raw,max),'Taille manifeste invalide');return parseUniqueJSON(raw,{maxBytes:max,maxDepth:20,maxNodes:250000});}
function toKey(s){need(hex(s),'Clé publique invalide');return Uint8Array.from(s.match(/../g),p=>parseInt(p,16));}
async function authenticate(raw,sig,key,max,domain=null){
 need(bytes(raw,max)&&sig instanceof Uint8Array&&sig.byteLength===64,'Signature ou manifeste invalide');need(globalThis.crypto?.subtle,'WebCrypto indisponible');
 const k=await crypto.subtle.importKey('raw',toKey(key),{name:'Ed25519'},false,['verify']);
 let message=raw;if(domain){message=new Uint8Array(domain.length+raw.length);message.set(domain);message.set(raw,domain.length);}
 need(await crypto.subtle.verify({name:'Ed25519'},k,sig,message),'Signature Ed25519 refusée');
}
function period(x,now,allowStale){need(int(x.sequence,1,Number.MAX_SAFE_INTEGER)&&int(x.issued_at,1,Number.MAX_SAFE_INTEGER)&&int(x.expires_at,1,Number.MAX_SAFE_INTEGER)&&x.expires_at>x.issued_at&&x.expires_at-x.issued_at<=MAX_AGE,'Période ou séquence invalide');const fresh=x.issued_at<=now+300&&x.expires_at>now;need(allowStale||fresh,'Catalogue expiré ou date invalide');return fresh;}
// Pure verifiers: test harness may supply a synthetic key; production reader below
// never accepts a caller key or URL. Signature checks precede any data use.
export async function verifyCatalogue(raw,sig,{key=KEY,now=Math.floor(Date.now()/1000),baseline=[],minSequence=1,allowStale=false}={}){
 await authenticate(raw,sig,key,CMAX,DOMAIN);const x=parser(raw,CMAX);
 need(exact(x,['format','schema','sequence','issued_at','expires_at','rows'])&&x.format==='animyou.forge-catalogue'&&x.schema===1,'Format catalogue invalide');
 const fresh=period(x,now,allowStale);need(x.sequence>=minSequence,'Catalogue obsolète');validateRows(x.rows,baseline);return {sequence:x.sequence,issuedAt:x.issued_at,expiresAt:x.expires_at,fresh,rows:x.rows};
}
function cleanFile(s){
 if(typeof s!=='string'||s.length>1024)return false;
 const a=s.split('/');return a.length<=24&&a.every(c=>c.length>0&&c.length<=200&&c!=='.'&&c!=='..'&&!/[. ]$/.test(c)&&/^[A-Za-z0-9_. -]+$/.test(c)&&!/^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])$/i.test(c.split('.')[0]));
}
function validatePackage(p){
 need(exact(p,['app','version','display_version','channel','platform','executable','bytes','sha256','expanded_bytes','chunks','files']),'Paquet Windows invalide');
 need(APPS.has(p.app)&&safeVersion(p.version)&&['stable','beta'].includes(p.channel)&&(p.channel!=='stable'||stableVersion(p.version))&&p.platform==='windows-x86_64','Identité paquet invalide');
 need(typeof p.display_version==='string'&&/^[A-Za-z0-9. -]{1,40}$/.test(p.display_version)&&cleanFile(p.executable)&&/\.exe$/i.test(p.executable)&&hex(p.sha256)&&int(p.bytes,1,4*1024**3)&&int(p.expanded_bytes,1,8*1024**3),'Paquet Windows dimensions invalides');
 need(Array.isArray(p.chunks)&&p.chunks.length>0&&p.chunks.length<=512&&p.chunks.every(c=>exact(c,['sha256','bytes'])&&hex(c.sha256)&&int(c.bytes,1,24*1024**2))&&p.chunks.reduce((n,c)=>n+c.bytes,0)===p.bytes,'Segments Windows invalides');
 need(plain(p.files)&&Object.keys(p.files).length>0&&Object.keys(p.files).length<=30000&&own(p.files,p.executable),'Exécutable absent');
 const names=new Set();let total=0;for(const [name,r] of Object.entries(p.files)){need(cleanFile(name)&&!names.has(name.toLowerCase())&&exact(r,['bytes','sha256'])&&hex(r.sha256)&&int(r.bytes,0,8*1024**3),'Inventaire Windows invalide');names.add(name.toLowerCase());total+=r.bytes;}
 need(total===p.expanded_bytes,'Taille extraite invalide');for(const n of names){const parts=n.split('/');for(let i=1;i<parts.length;i++)need(!names.has(parts.slice(0,i).join('/')),'Conflit dossier/fichier');}
 if(p.app==='dreamhub')need(p.executable==='DreamHubSetup.exe'&&names.size===1,'Installateur Forge invalide');
}
export async function verifyWindowsFeed(raw,sig,side,sideSig,{key=KEY,now=Math.floor(Date.now()/1000),minSequence=1,allowStale=false}={}){
 await authenticate(raw,sig,key,WMAX);const x=parser(raw,WMAX);
 need(exact(x,['schema','sequence','issued_at','expires_at','packages'])&&x.schema===1&&Array.isArray(x.packages)&&x.packages.length<=100&&(x.packages.length>0||x.sequence>1),'Index Windows invalide');const fresh=period(x,now,allowStale);need(x.sequence>=minSequence,'Index Windows obsolète');
 const ids=new Set(),hubs=new Map(),chunks=new Map();
 for(const p of x.packages){validatePackage(p);const k=p.app+':'+p.version+':'+p.channel;need(!ids.has(k),'Paquet dupliqué');ids.add(k);for(const c of p.chunks){need(!chunks.has(c.sha256)||chunks.get(c.sha256)===c.bytes,'Segment partagé incohérent');chunks.set(c.sha256,c.bytes);}if(p.app==='dreamhub'&&stableVersion(p.version)&&compare(p.version,'0.90.1')>=0)hubs.set(p.version+':'+p.channel,p);}
 // Require authenticated exact sidecar for all eligible Hub releases.
 if(hubs.size||side||sideSig){
  await authenticate(side,sideSig,key,WMAX);const x2=parser(side,WMAX);need(exact(x2,['schema','sequence','entries'])&&x2.schema===1&&x2.sequence===x.sequence&&Array.isArray(x2.entries)&&x2.entries.length===hubs.size,'Preuve Forge invalide');
  const seen=new Set();for(const e of x2.entries){need(exact(e,['version','channel','package_sha256','setup_sha256','installed_exe_sha256'])&&hex(e.package_sha256)&&hex(e.setup_sha256)&&hex(e.installed_exe_sha256),'Preuve Forge invalide');const k=e.version+':'+e.channel,p=hubs.get(k);need(p&&!seen.has(k)&&e.package_sha256===p.sha256&&e.setup_sha256===p.files[p.executable].sha256,'Preuve Forge différente');seen.add(k);}
 }
 return {sequence:x.sequence,issuedAt:x.issued_at,expiresAt:x.expires_at,fresh,packages:x.packages};
}
const UI_TO_PACKAGE=Object.freeze({photolab:'bitmap',vectorlab:'vector',dreamtoon:'anitoon',motioneffect:'motioneffect',dreamstopmotion:'dreamstopmotion'});
function inactive(reason='Aucune version publiée et vérifiée'){return {available:false,verified:false,version:null,reason};}
export function platformMatrix(rows,catalog,windows,baseline=rows){
 const map=Object.create(null),byApp=new Map(),bundledById=new Map(baseline.map(r=>[r.id,r]));
 for(const p of windows?.packages??[]){if(p.channel!=='stable'||!stableVersion(p.version)||p.app==='dreamhub')continue;const old=byApp.get(p.app);if(!old||compare(p.version,old.version)>0)byApp.set(p.app,p);}
 for(const r of rows){
  const p=byApp.get(UI_TO_PACKAGE[r.id]);const webVerified=!!catalog&&r.published===true&&!!r.url&&officialUrl(r,r.url);
  const bundled=bundledById.get(r.id),known=!!bundled?.published&&!!bundled.url&&officialUrl(bundled,bundled.url)&&bundled.url===r.url;
  const web=webVerified&&catalog.fresh?{available:true,verified:true,source:'signed',version:r.version||null,url:r.url,reason:null}:known?{available:true,verified:false,source:'bundled',version:bundled.version||null,url:bundled.url,reason:'Adresse officielle embarquée ; actualisation non vérifiée'}:inactive(webVerified?'Catalogue signé expiré':'Publication WEB non vérifiée');
  map[r.id]={web,windows:p?{available:windows.fresh,verified:true,version:p.version,displayVersion:p.display_version,packageSha256:p.sha256,reason:windows.fresh?null:'Distribution signée expirée'}:inactive(),macos:inactive(),linux:inactive()};
 }
 return map;
}
const DB='forge-platforms-v1',STORE='signed-feeds';
function openDB(){return new Promise((ok,no)=>{const q=indexedDB.open(DB,1);q.onupgradeneeded=()=>{if(!q.result.objectStoreNames.contains(STORE))q.result.createObjectStore(STORE)};q.onsuccess=()=>ok(q.result);q.onerror=q.onblocked=()=>no(Error('Cache authentifié indisponible'));});}
async function readRecord(kind){const db=await openDB();try{return await new Promise((ok,no)=>{const tx=db.transaction(STORE,'readonly'),q=tx.objectStore(STORE).get(kind);q.onsuccess=()=>ok(q.result??null);q.onerror=tx.onabort=()=>no(Error('Cache authentifié indisponible'));});}finally{db.close();}}
const recordSame=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
async function persistRecord(kind,expected,record){const db=await openDB();try{await new Promise((ok,no)=>{const tx=db.transaction(STORE,'readwrite'),st=tx.objectStore(STORE),q=st.get(kind);q.onsuccess=()=>{if(!recordSame(q.result??null,expected)){tx.abort();return}st.put(record,kind)};tx.oncomplete=ok;tx.onerror=tx.onabort=()=>no(Error('Cache modifié ou indisponible ; dernier catalogue conservé'));});}finally{db.close();}}
function encode(b){let s='';for(let i=0;i<b.length;i+=8192)s+=String.fromCharCode(...b.subarray(i,i+8192));return btoa(s);}
function decode(s,max){need(typeof s==='string'&&s.length<=Math.ceil(max/3)*4,'Cache trop grand');const a=Uint8Array.from(atob(s),c=>c.charCodeAt(0));need(bytes(a,max),'Cache invalide');return a;}
function unpack(kind,r){need(r&&exact(r,kind==='catalog'?['raw','sig']:['raw','sig','side','sideSig']),'Cache invalide');return [decode(r.raw,kind==='catalog'?CMAX:WMAX),decode(r.sig,64),...(kind==='catalog'?[]:[decode(r.side,WMAX),decode(r.sideSig,64)])];}
async function fetchBound(path,max){
 const url=new URL(path,location.origin);need(url.origin===location.origin,'Origine invalide');
 const r=await fetch(url,{cache:'no-store',redirect:'error',credentials:'omit',signal:AbortSignal.timeout(15000)});
 need(r.ok&&r.url===url.href&&r.body,'Service catalogue indisponible');const rd=r.body.getReader(),parts=[];let n=0;try{for(;;){const {done,value}=await rd.read();if(done)break;n+=value.length;need(n<=max,'Réponse trop grande');parts.push(value)}}finally{await rd.cancel().catch(()=>{});}
 const out=new Uint8Array(n);let off=0;for(const p of parts){out.set(p,off);off+=p.length}need(bytes(out,max),'Réponse vide');return out;
}
// Production entrypoint: fixed public key and same-origin paths only. No
// arbitrary key/URL or package install action. Cached raw bytes reverified.
export function createForgePlatformReader(bundledRows){
 const baseline=validateRows(structuredClone(bundledRows));let flight=null,mem={catalog:null,windows:null},memRaw={catalog:null,windows:null},messages={catalog:'Catalogue embarqué',windows:'Distribution non vérifiée'};
 function now(){return Math.floor(Date.now()/1000)}
 async function verify(kind,record,allowStale){const a=unpack(kind,record),opts={key:KEY,now:now(),baseline,allowStale};return kind==='catalog'?verifyCatalogue(...a,opts):verifyWindowsFeed(...a,opts)}
 async function read(kind){const r=await readRecord(kind);if(r){const v=await verify(kind,r,true);if(mem[kind]&&(v.sequence<mem[kind].sequence||v.sequence===mem[kind].sequence&&!recordSame(r,memRaw[kind])))throw Error('Cache obsolète ou réutilisé');mem[kind]=v;memRaw[kind]=r;}else if(mem[kind])throw Error('Cache absent après validation');return r}
 function view(){const c=mem.catalog,w=mem.windows;for(const v of [c,w])if(v)v.fresh=v.issuedAt<=now()+300&&v.expiresAt>now();const rows=c?.rows??baseline;return {rows:structuredClone(rows),catalogStatus:{source:c?(c.fresh?'signed-cache':'signed-cache-stale'):'bundled',sequence:c?.sequence??0,stale:!c?.fresh,message:messages.catalog},windowsStatus:{source:w?(w.fresh?'signed-cache':'signed-cache-stale'):'unverified',sequence:w?.sequence??0,stale:!w?.fresh,message:messages.windows},platforms:platformMatrix(rows,c,w,baseline)};}
 async function snapshot(){for(const k of ['catalog','windows'])try{const r=await read(k);if(r)messages[k]='Signature authentifiée ; cache local';}catch{messages[k]='Cache indisponible/altéré ; dernière preuve conservée'}return view()}
 async function refreshOne(kind){
  let old;try{old=await read(kind)}catch{messages[kind]='Cache altéré ; actualisation refusée';return;}
  try{
   const paths=kind==='catalog'?[['/catalogue/index.json',CMAX],['/catalogue/index.sig',64]]:[['/distribution/index.json',WMAX],['/distribution/index.sig',64],['/distribution/hub-integrity.json',WMAX],['/distribution/hub-integrity.sig',64]];
   const a=await Promise.all(paths.map(([p,n])=>fetchBound(p,n)));const r={raw:encode(a[0]),sig:encode(a[1]),...(kind==='windows'?{side:encode(a[2]),sideSig:encode(a[3])}:{})};const v=await verify(kind,r,false);
   const p=mem[kind];need(!p||v.sequence>=p.sequence,'Séquence obsolète');need(!p||v.sequence!==p.sequence||recordSame(r,old),'Séquence réutilisée avec données différentes');
   if(!recordSame(r,old))await persistRecord(kind,old,r);mem[kind]=v;memRaw[kind]=r;messages[kind]='Signature et séquence vérifiées';
  }catch{messages[kind]='Actualisation refusée/indisponible ; dernière preuve conservée';}
 }
 return Object.freeze({snapshot,refresh(){if(flight)return flight;flight=Promise.all(['catalog','windows'].map(refreshOne)).then(view).finally(()=>{flight=null});return flight}});
}
