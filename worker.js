import catalog from './public/catalog.json';
const valid = v => typeof v==='string' && /^\d+(?:\.\d+){1,3}$/.test(v);
function extract(s,format){
 if(format==='json'||format==='jsonCompact'){try{let v=JSON.parse(s).version;if(format==='jsonCompact'&&/^0\.0\.\d{1,3}$/.test(v))v='0.'+v.split('.').at(-1).padStart(3,'0');return valid(v)?{version:v}:null}catch{return null}}
 if(format==='readme'){const m=s.split('\n')[0].match(/\bV?(\d+(?:\.\d+){1,3})\b/i);return m?{version:m[1]}:null}
 if(format==='title'){
  const meta=s.match(/<meta\s+name=['"](?:version|app-version)['"]\s+content=['"](\d+(?:\.\d+){1,3})['"]/i);
  if(meta)return {version:meta[1]};
  const badge=s.match(/id=['"]version['"][^>]*>\s*V?(\d+(?:\.\d+){1,3})\s*</i);
  if(badge)return {version:badge[1]};
 }
 const m=format==='release'?s.match(/\bversion\s*:\s*['"](\d+(?:\.\d+){1,3})['"]/i):s.match(/<title[^>]*>[^<]*?\bv?(\d+(?:\.\d+){1,3})(?:\s+(Beta|Alpha|RC))?[^<]*<\/title>/i);
 if(!m)return null;return {version:m[1],channel:m[2]||(format==='release'?s.match(/\bchannel\s*:\s*['"]([^'"]+)['"]/)?.[1]:'')||''};
}
async function get(url,headers={},budget={left:45}){
 const timeout=Math.min(6000,(budget.deadline||Date.now()+6000)-Date.now());
 if(budget.left<=0||timeout<100)throw Error("Budget de vérification atteint");budget.left--;
 const r=await fetch(url,{headers,redirect:'error',signal:AbortSignal.timeout(timeout),cf:{cacheTtl:0}});
 if(!r.ok)throw Error('HTTP '+r.status); return r.text();
}
async function probe(a,env,budget){
 let web=null,source=null,pack=null,available=false;
 // The signed catalogue seq2 authorizes DreamStopMotion's official WEB route.
 // Keep the historical bundled identity/Windows metadata and all other probes unchanged.
 const webTarget=a.id==='dreamstopmotion'?{url:'https://dreamstopmotion.animyou.workers.dev/',versionPath:'release.json'}:a;
 if(webTarget.url){
   try{web=extract(await get(new URL(webTarget.versionPath||'version.json',webTarget.url),{},budget), 'json');if(web)available=true}catch{}
   if(!web)try{const html=await get(webTarget.url,{},budget);available=true;web=extract(html,'title')}catch{}
 }
 if(env.GITHUB_READ_TOKEN&&a.githubRepo){
   const h={Authorization:'Bearer '+env.GITHUB_READ_TOKEN,'User-Agent':'DreamHub/0.7',Accept:'application/vnd.github.raw+json'};
   if(a.sourcePath&&a.sourceFormat)try{source=extract(await get('https://api.github.com/repos/'+a.githubRepo+'/contents/'+a.sourcePath+'?ref=main',h,budget),a.sourceFormat)}catch{}
   if(a.assetName)try{
     const d=JSON.parse(await get('https://api.github.com/repos/'+a.githubRepo+'/releases/latest',{...h,Accept:'application/vnd.github+json'},budget));
     const asset=d.assets?.find(x=>x.name===a.assetName&&/^sha256:[a-f0-9]{64}$/i.test(x.digest||''));
     const v=String(d.tag_name||'').replace(/^v/i,'');
     if(asset&&valid(v)&&!d.draft&&!d.prerelease)pack={version:v,releasedAt:d.published_at};
   }catch{}
 }
 return {id:a.id,web,source,pack,available};
}

const OWNER='Vincentdesloover';
const CATEGORIES=["Image","Vidéo","Animation","Audio","Jeux vidéo","Documents","Web & SEO","Utilitaires","Autres"];
const reserved=new Set([...catalog.map(a=>a.id),...catalog.filter(a=>a.githubRepo).map(a=>a.githubRepo.split('/').at(-1).toLowerCase().replace(/[^a-z0-9]/g,'')),'dreamhub','dreamengine','dwcdb','animyougestion','dreamrythmov10','dreamrythmo','shotmaker']);
const safeAppURL=value=>typeof value==='string'&&/^https:\/\/[a-z0-9-]+\.animyou\.workers\.dev\/?$/.test(value)?value.replace(/\/?$/,'/'):'';
function discoveryCard(repo,manifest){
 const name=String(repo?.name||''),id=name.toLowerCase().replace(/[^a-z0-9]/g,'');
 if(repo?.owner?.login?.toLowerCase()!==OWNER.toLowerCase()||repo.archived||repo.fork||!/^Dream[A-Za-z0-9-]{1,60}$/i.test(name)||reserved.has(id))return null;
 if(!manifest||manifest.publish!==true||manifest.kind!=='web')return null;
 const url=safeAppURL(manifest.url);if(!url)return null;
 const label=typeof manifest.name==='string'?manifest.name.trim():name;
 if(!/^Dream[A-Za-z0-9 _-]{1,60}$/i.test(label))return null;
 return {id,name:label,initials:label.slice(0,2).toUpperCase(),color:'#91b7ee',category:typeof manifest.category==='string'?manifest.category.slice(0,60):'Dream Suite',categories:(()=>{const v=Array.isArray(manifest.categories)?[...new Set(manifest.categories.filter(c=>CATEGORIES.includes(c)))]:[];return v.length?v:CATEGORIES.includes(manifest.category)?[manifest.category]:['Autres']})(),description:typeof manifest.description==='string'?manifest.description.slice(0,240):'Application Dream Suite',kind:'web',url,version:valid(manifest.version)?manifest.version:'',development:manifest.development===true,discovered:true,section:'utilitaires'};
}
async function discover(env,budget){
 const h={'User-Agent':'DreamHub/0.7',Accept:'application/vnd.github+json',...(env.GITHUB_READ_TOKEN?{Authorization:'Bearer '+env.GITHUB_READ_TOKEN}:{})};
 try{
  const query=encodeURIComponent('user:'+OWNER+' topic:dreamhub archived:false fork:false');
  const list=JSON.parse(await get('https://api.github.com/search/repositories?q='+query+'&per_page=6',h,budget));
  const result=await Promise.all((list.items||[]).slice(0,6).map(async repo=>{
   const name=String(repo.name||'');if(repo.owner?.login?.toLowerCase()!==OWNER.toLowerCase()||repo.archived||repo.fork||!/^Dream[A-Za-z0-9-]{1,60}$/i.test(name)||reserved.has(name.toLowerCase().replace(/[^a-z0-9]/g,'')))return null;
   try{const m=JSON.parse(await get('https://api.github.com/repos/'+OWNER+'/'+name+'/contents/dreamhub.json?ref='+encodeURIComponent(repo.default_branch||'main'),{...h,Accept:'application/vnd.github.raw+json'},budget));return discoveryCard(repo,m)}catch{return null}
  }));
  return result.filter(Boolean);
 }catch{return []}
}
async function probeDiscovered(a,budget){
 let web=null,available=false;try{web=extract(await get(new URL('version.json',a.url),{},budget),'json');if(web)available=true}catch{}
 if(!web)try{const html=await get(a.url,{},budget);available=true;web=extract(html,'title')}catch{}
 return {id:a.id,web,source:null,pack:null,available};
}

export default {async fetch(request,env,ctx){
 const u=new URL(request.url);
 if(u.pathname!=='/api/catalog')return env.ASSETS.fetch(request);
 if(request.method!=='GET')return new Response('Method not allowed',{status:405});
 const key=new Request(u.origin+'/api/catalog?v=091-dsm-release');
 const cache=caches.default;
 const cached=await cache.match(key); if(cached)return cached;
 const budget={left:45,deadline:Date.now()+14000};
 const known=await Promise.all(catalog.map(a=>probe(a,env,budget)));
 const discovered=await discover(env,budget);
 const checks=await Promise.all(discovered.map(a=>probeDiscovered(a,budget)));
 const verified=checks.filter(x=>x.available);const published=discovered.filter(a=>verified.some(x=>x.id===a.id));
 const apps=known.concat(verified);
 const response=Response.json({apps,discovered:published,checkedAt:new Date().toISOString()},{headers:{'Cache-Control':'public, max-age=120','X-Content-Type-Options':'nosniff'}});
 ctx.waitUntil(cache.put(key,response.clone()));return response;
}};