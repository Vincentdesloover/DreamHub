import catalog from './public/catalog.json';
const valid = v => typeof v==='string' && /^\d+(?:\.\d+){1,3}$/.test(v);
function extract(s,format){
 if(format==='json'){try{const v=JSON.parse(s).version;return valid(v)?{version:v}:null}catch{return null}}
 const m=format==='release'?s.match(/\bversion\s*:\s*['"](\d+(?:\.\d+){1,3})['"]/i):s.match(/<title[^>]*>[^<]*?\bv?(\d+(?:\.\d+){1,3})(?:\s+(Beta|Alpha|RC))?[^<]*<\/title>/i);
 if(!m)return null;return {version:m[1],channel:m[2]||(format==='release'?s.match(/\bchannel\s*:\s*['"]([^'"]+)['"]/)?.[1]:'')||''};
}
async function get(url,headers={}){
 const r=await fetch(url,{headers,redirect:'error',signal:AbortSignal.timeout(6000),cf:{cacheTtl:0}});
 if(!r.ok)throw Error('HTTP '+r.status); return r.text();
}
async function probe(a,env){
 let web=null,source=null,pack=null;
 if(a.url){
   try{web=extract(await get(new URL('version.json',a.url)), 'json')}catch{}
   if(!web)try{web=extract(await get(a.url),'title')}catch{}
 }
 if(env.GITHUB_READ_TOKEN){
   const h={Authorization:'Bearer '+env.GITHUB_READ_TOKEN,'User-Agent':'DreamHub/0.4',Accept:'application/vnd.github.raw+json'};
   try{source=extract(await get('https://api.github.com/repos/'+a.githubRepo+'/contents/'+a.sourcePath+'?ref=main',h),a.sourceFormat)}catch{}
   if(a.assetName)try{
     const d=JSON.parse(await get('https://api.github.com/repos/'+a.githubRepo+'/releases/latest',{...h,Accept:'application/vnd.github+json'}));
     const asset=d.assets?.find(x=>x.name===a.assetName&&/^sha256:[a-f0-9]{64}$/i.test(x.digest||''));
     const v=String(d.tag_name||'').replace(/^v/i,'');
     if(asset&&valid(v)&&!d.draft&&!d.prerelease)pack={version:v,releasedAt:d.published_at};
   }catch{}
 }
 return {id:a.id,web,source,pack};
}
export default {async fetch(request,env,ctx){
 const u=new URL(request.url);
 if(u.pathname!=='/api/catalog')return env.ASSETS.fetch(request);
 if(request.method!=='GET')return new Response('Method not allowed',{status:405});
 const key=new Request(u.origin+'/api/catalog');
 const cache=caches.default;
 const cached=await cache.match(key); if(cached)return cached;
 const apps=await Promise.all(catalog.map(a=>probe(a,env)));
 const response=Response.json({apps,checkedAt:new Date().toISOString()},{headers:{'Cache-Control':'public, max-age=120','X-Content-Type-Options':'nosniff'}});
 ctx.waitUntil(cache.put(key,response.clone()));return response;
}};