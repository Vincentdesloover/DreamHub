const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const catalog=JSON.parse(fs.readFileSync('public/catalog.json','utf8'));
const worker=fs.readFileSync('worker.js','utf8').replace(/^import.*\n/,'').split('export default')[0];
const {extract,discoveryCard,safeAppURL}=new Function('catalog',worker+'\nreturn {extract,discoveryCard,safeAppURL};')(catalog);
test('catalogue complet et identique au gestionnaire',()=>{
 assert.deepEqual(catalog.map(x=>x.id),['dreamrythmo','dreamstopmotion','dreamtoon','medialoot','dreamgame','shotmaker','dreamaudio','dreamkey','dreamseo','dreamtexte','dreamdrive','dreamphoto','evolution','pvp','dreammovie']);
 assert.deepEqual(catalog,JSON.parse(fs.readFileSync('desktop/catalog.json','utf8')));
 assert.deepEqual(catalog.filter(x=>x.assetName).map(x=>x.id),['dreamstopmotion']);
});
test('formats et versions bêta',()=>{
 assert.deepEqual(extract('{"version":"1.6.17"}','json'),{version:'1.6.17'});
 assert.deepEqual(extract("<title>DreamGame V7.08 Beta</title>",'title'),{version:'7.08',channel:'Beta'});
 assert.deepEqual(extract("version:'7.08',channel:'Beta'",'release'),{version:'7.08',channel:'Beta'});
 assert.deepEqual(extract("<title>DreamToon 0.7.24</title>",'title'),{version:'0.7.24',channel:''});
 assert.equal(extract('<title>Dream Rythmo</title>','title'),null);
 assert.deepEqual(extract('<meta name="version" content="0.185"><title>Evolution</title>','title'),{version:'0.185'});
 assert.deepEqual(extract('<span id="version">V0.010</span>','title'),{version:'0.010'});
 assert.equal(extract('{"version":"bogus"}','json'),null);
});


test('formats spécifiques et découverte avec autorisation explicite',()=>{
 assert.deepEqual(extract('{"version":"0.0.117"}','jsonCompact'),{version:'0.117'});
 assert.deepEqual(extract('# DreamDrive V0.012 — prototype','readme'),{version:'0.012'});
 const repo={name:'DreamFuture',owner:{login:'Vincentdesloover'}};
 const m={publish:true,kind:'web',url:'https://dreamfuture.animyou.workers.dev/',version:'0.123'};
 assert.equal(discoveryCard(repo,m).id,'dreamfuture');
 assert.equal(discoveryCard(repo,{...m,publish:false}),null);
 assert.equal(discoveryCard({...repo,name:'DWCDB'},m),null);
 assert.equal(discoveryCard({...repo,name:'DreamKey'},m),null);
 assert.equal(discoveryCard({...repo,owner:{login:'someoneelse'}},m),null);
 assert.equal(discoveryCard(repo,{...m,url:'https://evil.example/'}),null);
 assert.equal(discoveryCard(repo,{...m,kind:'desktop'}),null);
 assert.equal(safeAppURL('https://dreamfuture.animyou.workers.dev@evil.example/'),'');
});

test('catégories et lanceur compact',()=>{
 const allowed=['Image','Vidéo','Animation','Audio','Jeux vidéo','Documents','Web & SEO','Utilitaires','Autres'];
 assert.ok(catalog.every(a=>a.categories.length&&a.categories.every(c=>allowed.includes(c))));
 assert.deepEqual(catalog.find(a=>a.id==='dreamkey').categories,['Image','Vidéo','Animation']);
 const src=fs.readFileSync('public/app.js','utf8');
 const html=fs.readFileSync('public/index.html','utf8');
 const {appCategories}=new Function(src.slice(src.indexOf('const CATEGORIES='),src.indexOf('let categoryFilter='))+'\nreturn {appCategories};')();
 assert.deepEqual(appCategories({categories:['Audio','invalid']}),['Audio']);
 assert.deepEqual(appCategories({category:'inconnu'}),['Autres']);
 assert.doesNotMatch(html+src,/appUninstall|Désinstaller/);
 assert.ok(src.includes("top.append(launch,star,more)"));
 assert.ok(src.includes("launch.replaceChildren(icon,"));
 assert.ok(src.includes("more.setAttribute('aria-expanded'"));
 const r={name:'DreamFuture',owner:{login:'Vincentdesloover'}};
 const a=discoveryCard(r,{publish:true,kind:'web',url:'https://dreamfuture.animyou.workers.dev/',categories:['Audio','invalid','Audio']});
 assert.deepEqual(a.categories,['Audio']);
});

test('icônes PWA versionnées et identité stable',()=>{
 const html=fs.readFileSync('public/index.html','utf8');const manifest=JSON.parse(fs.readFileSync('public/manifest-blue-20261210.webmanifest','utf8'));
 assert.equal(manifest.id,'./');assert.equal(manifest.start_url,'./');assert.equal(manifest.scope,'./');
 assert.ok(html.includes('href="manifest-blue-20261210.webmanifest"'));
 for(const icon of manifest.icons){assert.ok(icon.src.startsWith('dreamhub-blue-'));const png=fs.readFileSync('public/'+icon.src);const n=Number(icon.sizes.split('x')[0]);assert.equal(png.readUInt32BE(16),n);assert.equal(png.readUInt32BE(20),n);}
 assert.deepEqual(manifest,JSON.parse(fs.readFileSync('public/manifest.webmanifest','utf8')));
});

test('trois nouvelles icônes et retrait de DreamEngine',()=>{for(const n of ['DreamDrive','DreamMedia','DreamToon']) assert.ok(fs.existsSync('public/icons/'+n+'.svg'));assert.equal(discoveryCard({name:'DreamEngine',owner:{login:'Vincentdesloover'}},{publish:true,kind:'web',url:'https://dreamengine.animyou.workers.dev/'}),null);});

test('V0.87 connexion sans saisie de code',()=>{const html=fs.readFileSync('public/index.html','utf8'),js=fs.readFileSync('public/app.js','utf8');assert.ok(html.includes('V0.87'));assert.ok(!html.includes('id="pairToken"'));assert.ok(html.includes('id="pairRetry"'));assert.ok(js.includes("localRequest('/pair/request'"));assert.ok(js.includes("localRequest('/pair/status'"));assert.ok(js.includes("localRequest('/hello'"));});

test('menu latéral épuré V0.87',()=>{const html=fs.readFileSync('public/index.html','utf8');const side=html.match(/<aside>([\s\S]*?)<\/aside>/)[1];assert.deepEqual([...side.matchAll(/data-filter="([^"]+)"/g)].map(m=>m[1]),['all','favorites']);assert.ok(!/GESTION LOCALE|Gestionnaire Windows|Version 0\.85/.test(side));assert.equal([...side.matchAll(/data-category=/g)].length,9);assert.ok(html.includes('id="pair"'));assert.ok(html.includes('href="DreamHub-Desktop.zip?v=087"'));});

test('lancement, favoris et détails indépendants sur chaque ligne',()=>{
 const src=fs.readFileSync('public/app.js','utf8');
 function element(){
   return {children:[],value:'',classList:{add(){}},style:{setProperty(){}},
     setAttribute(k,v){this[k]=v},append(...nodes){this.children.push(...nodes)},
     replaceChildren(...nodes){this.children=nodes}};
 }
 const nodes={cards:element(),search:element(),appCount:element()};
 const events=[];
 const run=new Function('document','localStorage','apps','action',src.slice(0,src.indexOf('async function localRequest'))+
   'catalog=apps;render();return ()=>{connected=true;local={dreamstopmotion:{version:"1"}};render()}');
 const connect=run({createElement:element,getElementById:id=>nodes[id]},
   {getItem:()=>null,setItem(){}},catalog,(a,op)=>events.push([a.id,op]));
 const rows=()=>nodes.cards.children;
 assert.equal(rows().length,catalog.length);
 for(const [i,row] of rows().entries()){
   const [top,details]=row.children;
   const [launch,star,more]=top.children;
   assert.equal(launch.children[1].textContent,catalog[i].name);
   assert.equal(launch.children[0].children.length,1);
   if(catalog[i].url)assert.equal(launch.href,catalog[i].url);
   assert.equal(details.hidden,true);
   more.onclick();assert.equal(details.hidden,false);
   more.onclick();assert.equal(details.hidden,true);
 }
 const i=catalog.findIndex(a=>a.kind==='desktop');
 rows()[i].children[0].children[0].onclick();
 assert.equal(rows()[i].children[1].hidden,false);
 rows()[i].children[0].children[1].onclick();
 assert.equal(rows()[i].children[0].children[1]['aria-pressed'],'true');
 assert.deepEqual(events,[]);
 connect();
 rows()[i].children[0].children[0].onclick();
 assert.deepEqual(events,[['dreamstopmotion','launch']]);
 nodes.search.value='DreamKey';connect();assert.equal(rows().length,1);
});

test('nouveaux outils et séparation des versions privées',()=>{
 const evo=catalog.find(a=>a.id==='evolution'),pvp=catalog.find(a=>a.id==='pvp'),movie=catalog.find(a=>a.id==='dreammovie');
 assert.equal(evo.version,'0.185');
 assert.equal(evo.url,'https://evolution.animyou.workers.dev/');
 assert.equal(pvp.version,'1.00');
 assert.ok(pvp.manualInstall && !pvp.assetName && !pvp.githubRepo);
 assert.ok(pvp.download.startsWith('https://drive.google.com/drive/u/0/search?'));
 assert.equal(movie.url,''); assert.equal(movie.kind,'project');
 assert.equal(catalog.find(a=>a.id==='dreamtoon').versionPath,'release.json');
 assert.equal(catalog.find(a=>a.id==='dreamtoon').version,'0.192');
 for(const a of catalog)assert.ok(!['dreamengine','dwcdb','animyougestion','dreamweb'].includes(a.id));
});
