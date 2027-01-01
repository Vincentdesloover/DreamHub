const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {createHash}=require('node:crypto');
const catalog=JSON.parse(fs.readFileSync('public/catalog.json','utf8'));
const worker=fs.readFileSync('worker.js','utf8').replace(/^import.*\n/,'').split('export default')[0];
const {extract,discoveryCard,safeAppURL}=new Function('catalog',worker+'\nreturn {extract,discoveryCard,safeAppURL};')(catalog);
test('catalogue complet et identique au gestionnaire',()=>{
 assert.deepEqual(catalog.map(x=>x.id),['dreamrythmo','dreamstopmotion','dreamtoon','medialoot','dreamgame','shotmaker','dreamaudio','dreamkey','dreamseo','dreamtexte','dreamdrive','dreamphoto','evolution','pvp','dreammovie','motioneffect','project','photolab','vectorlab','dreammail','dreamweb','dwcdb','animyougestion']);
 // The previous Python companion is frozen; identity, URLs and package trust fields remain compatible.
 const legacy=JSON.parse(fs.readFileSync('desktop/catalog.json','utf8'));assert.equal(legacy.length,20);
 for(const a of legacy){const b=catalog.find(x=>x.id===a.id);assert.ok(b);for(const field of ['url','download','githubRepo','assetName','kind'])assert.equal(b[field],a[field]);}
 const by=Object.fromEntries(['production','web','gestion','utilitaires','prototype'].map(k=>[k,catalog.filter(a=>a.section===k).map(a=>a.id).sort()]));
 assert.deepEqual(by,{production:['dreamstopmotion','dreamtoon','motioneffect','photolab','project','vectorlab'],web:['dreamseo','dreamweb'],gestion:['animyougestion','dwcdb'],utilitaires:['dreamaudio','dreamgame','dreamkey','dreamphoto','dreamrythmo','dreamtexte','medialoot','pvp','shotmaker'],prototype:['dreamdrive','dreammail','dreammovie','evolution']});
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
 const {appCategories,appSection,orderedApps,SECTIONS}=new Function(src.slice(src.indexOf('const CATEGORIES='),src.indexOf('let statusFilter='))+'\nreturn {appCategories,appSection,orderedApps,SECTIONS};')();
 assert.deepEqual(appCategories({categories:['Audio','invalid']}),['Audio']);
 assert.deepEqual(appCategories({category:'inconnu'}),['Autres']);
 assert.deepEqual(Object.keys(SECTIONS),['production','web','gestion','utilitaires','prototype','all']);
 assert.equal(appSection({section:'unknown'}),'utilitaires');assert.equal(appSection({section:'all'}),'utilitaires');
 const fav=new Set(['b']);const sample=[{id:'a',name:'A'},{id:'b',name:'B'},{id:'c',name:'C'}];
 assert.deepEqual(orderedApps(sample,fav,'az').map(a=>a.id),['b','a','c']);assert.deepEqual(orderedApps(sample,fav,'za').map(a=>a.id),['b','c','a']);assert.deepEqual(orderedApps(sample,new Set(),'az').map(a=>a.id),['a','b','c']);
 assert.match(src,/if\(native&&rec\(a\)\)\{.*nativeUninstall\(a\)/);assert.doesNotMatch(html,/appUninstall/);
 assert.ok(src.includes("top.append(applicationIcon(a),identity,controls)"));
 assert.ok(src.includes("more.setAttribute('aria-expanded'"));
 const r={name:'DreamFuture',owner:{login:'Vincentdesloover'}};
 const a=discoveryCard(r,{publish:true,kind:'web',url:'https://dreamfuture.animyou.workers.dev/',categories:['Audio','invalid','Audio']});
 assert.deepEqual(a.categories,['Audio']);assert.equal(a.section,'utilitaires');
});

test('icônes PWA versionnées et identité stable',()=>{
 const html=fs.readFileSync('public/index.html','utf8');const manifest=JSON.parse(fs.readFileSync('public/manifest-blue-20261210.webmanifest','utf8'));
 assert.equal(manifest.id,'./');assert.equal(manifest.start_url,'./');assert.equal(manifest.scope,'./');
 assert.equal(manifest.name,'Forge — Creative Suite by Animyou');assert.equal(manifest.short_name,'Forge');
 assert.ok(html.includes('href="manifest-blue-20261210.webmanifest"'));
 for(const icon of manifest.icons){assert.ok(icon.src.startsWith('dreamhub-blue-'));const png=fs.readFileSync('public/'+icon.src);const n=Number(icon.sizes.split('x')[0]);assert.equal(png.readUInt32BE(16),n);assert.equal(png.readUInt32BE(20),n);}
 assert.deepEqual(manifest,JSON.parse(fs.readFileSync('public/manifest.webmanifest','utf8')));
});

test('trois nouvelles icônes et retrait de DreamEngine',()=>{for(const n of ['DreamDrive','DreamMedia','DreamToon']) assert.ok(fs.existsSync('public/icons/'+n+'.svg'));assert.equal(discoveryCard({name:'DreamEngine',owner:{login:'Vincentdesloover'}},{publish:true,kind:'web',url:'https://dreamengine.animyou.workers.dev/'}),null);});

test('Forge V0.93 : connexion historique sans saisie de code',()=>{const html=fs.readFileSync('public/index.html','utf8'),js=fs.readFileSync('public/app.js','utf8');assert.ok(html.includes('<title>Forge V0.93</title>'));assert.ok(html.includes('name="version" content="0.93"'));assert.ok(html.includes('PWA V0.93'));assert.ok(html.includes('Windows : ancien DreamHub V0.90.2 (version signée stable)'));assert.ok(!html.includes('id="pairToken"'));assert.ok(html.includes('id="pairRetry"'));assert.ok(js.includes("localRequest('/pair/request'"));assert.ok(js.includes("localRequest('/pair/status'"));assert.ok(js.includes("localRequest('/hello'"));});

test('navigation horizontale et filtres V0.89',()=>{
 const html=fs.readFileSync('public/index.html','utf8'),css=fs.readFileSync('public/style.css','utf8');
 assert.doesNotMatch(html,/<aside\b/);assert.match(html,/<header class="topbar"/);assert.match(html,/class="filterbar"/);
 assert.deepEqual([...html.matchAll(/data-filter="([^"]+)"/g)].map(m=>m[1]),['production','web','gestion','utilitaires','prototype','all']);
 for(const id of ['search','statusFilter','sort','gridBtn','listBtn','settingsBtn','about','pair'])assert.ok(html.includes('id="'+id+'"'));
 assert.match(css,/grid-template-columns:repeat\(4,minmax\(0,1fr\)\)/);assert.ok(html.includes('DreamHub-Desktop.zip?v=090'));assert.doesNotMatch(html,/id="category"|data-filter="favorites"/);
 const tokens=fs.readFileSync('public/animyou-tokens.css','utf8');assert.match(tokens,/--ay-app: #191B1E/);assert.match(tokens,/--ay-panel: #25272B/);assert.match(tokens,/--ay-primary: #315CA8/);
});
test('fonctions de versions et état PWA vérifiable',()=>{
 const src=fs.readFileSync('public/app.js','utf8');const core=src.slice(0,src.indexOf('async function localRequest'));
 const f=new Function('document','localStorage','window',core+';return {newer,onlineAvailable,available,platformChoices,updateAvailable,setLocal:(x)=>{connected=true;local=x},setPlatforms:(x)=>{browserPlatformView={platforms:x}}}')({getElementById:()=>null},{getItem:()=>null,setItem(){}},{});
 const web={id:'w',kind:'web',url:'https://w.animyou.workers.dev/',published:true,pwa:true};assert.equal(f.onlineAvailable(web),true);assert.equal(f.updateAvailable(web),false);
 assert.equal(f.onlineAvailable({...web,pwa:false}),true);assert.equal(f.available({id:'m',kind:'project'}),false);assert.equal(f.available({id:'w',kind:'web',url:web.url}),false);
 const desktop={id:'a',kind:'desktop',packageVersion:'1.1'};
 assert.deepEqual(f.platformChoices(desktop).map(x=>[x.platform,x.enabled]),[['Windows',false],['macOS',false],['Linux',false]]);
 f.setLocal({a:{version:'1.0'}});assert.equal(f.updateAvailable(desktop),false);assert.equal(f.platformChoices(desktop)[0].enabled,false);
 f.setPlatforms({a:{windows:{available:true,verified:false,version:'1.1'}}});assert.equal(f.platformChoices(desktop)[0].enabled,false);
 f.setPlatforms({a:{windows:{available:true,verified:true,version:'1.1',displayVersion:'V1.1'}}});assert.equal(f.platformChoices(desktop)[0].enabled,true);assert.equal(f.platformChoices(desktop)[0].kind,'guide');assert.equal(f.platformChoices(desktop)[0].version,'V1.1');
 assert.equal(f.newer('1.1','1.0'),true);assert.equal(f.newer('0.9','1.0'),false);assert.equal(f.updateAvailable({id:'a',kind:'desktop',version:'9.0'}),false);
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
 assert.equal(catalog.find(a=>a.id==='dreamtoon').version,'0.199.5');assert.equal(catalog.find(a=>a.id==='dreamtoon').name,'AniToon');
 for(const id of ['motioneffect','project','photolab','vectorlab','dreammail']){const a=catalog.find(x=>x.id===id);assert.ok(a.published&&a.pwa&&a.version&&a.url.startsWith('https://'));}
 assert.equal(catalog.find(a=>a.id==='dreammail').url,'https://dreammail.animyou-mail.workers.dev/');
 for(const a of catalog)assert.notEqual(a.id,'dreamengine');
 assert.equal(catalog.find(a=>a.id==='dreamweb').url,'https://dreamweb.animyou.workers.dev/');assert.equal(catalog.find(a=>a.id==='dwcdb').url,'https://app.dreamworkshops.lu/');assert.equal(catalog.find(a=>a.id==='animyougestion').url,'https://animyou-gestion.animyou.workers.dev/');
 for(const [id,name,alias] of [['dreamrythmo','Rythmo','DreamRythmo'],['shotmaker','ShotDirector','DreamDirector']]){const a=catalog.find(x=>x.id===id);assert.equal(a.name,name);assert.ok(a.aliases.includes(alias));}
});

test('Bitmap et Vector officiels conservent les identifiants historiques',()=>{
 for(const [id,name,alias,version] of [['photolab','Bitmap','PhotoLab','0.004'],['vectorlab','Vector','VectorLab','0.002']]){
  const a=catalog.find(x=>x.id===id);assert.equal(a.name,name);assert.deepEqual(a.aliases,[alias]);assert.equal(a.url,'https://'+name.toLowerCase()+'.animyou.workers.dev/');assert.equal(a.githubRepo,'Vincentdesloover/'+name);assert.equal(a.version,version);assert.ok(a.published&&a.pwa);
 }
});

test('icônes Bitmap et Vector : variantes officielles PWA 192 px et bureau 38 px',()=>{
 // Les deux tailles sont volontairement différentes depuis c2145d2.
 // Les empreintes identifient les variantes approuvées, pas seulement leur présence.
 // Les PNG PWA sont les fichiers branding/icon-192.png des versions Bitmap/Vector V0.002 ;
 // leurs miniatures de bureau ont été comparées après réduction bicubique (même dessin).
 // Une future modification du logo doit actualiser les empreintes des deux variantes.
 const pins=[
  ['public/icons/Bitmap.png',192,'43d59f20c1841eda936987c1ebea9930dbf8a775fd357a38e07a2627da7588e9'],
  ['desktop/photolab.png',38,'5024b16ab55233cb9d6eea36d543cfc54190a363228c9129e722bd321e20761a'],
  ['public/icons/Vector.png',192,'c958b69ea625d140a5604d7994d8cbf496ce70077732ecfc8e7489da0c8ce096'],
  ['desktop/vectorlab.png',38,'19cedb8e2e67de79624dd934147085f842bec300bf7cd3e7bc34f85379365dca'],
 ];
 for(const [path,size,digest] of pins){
  const bytes=fs.readFileSync(path);
  assert.deepEqual(bytes.subarray(0,8),Buffer.from('89504e470d0a1a0a','hex'),path+' : PNG invalide');
  assert.equal(bytes.readUInt32BE(8),13,path+' : IHDR invalide');
  assert.equal(bytes.toString('ascii',12,16),'IHDR',path+' : entête PNG invalide');
  assert.equal(bytes.readUInt32BE(16),size,path+' : largeur');
  assert.equal(bytes.readUInt32BE(20),size,path+' : hauteur');
  assert.equal(createHash('sha256').update(bytes).digest('hex'),digest,path+' : variante officielle modifiée');
 }
});


test('Forge V0.92 : six versions Web publiées, identité Anvil et compatibilité historique',()=>{
 const published=[['dreamrythmo','Rythmo','1.6.26','https://dreamrythmo.animyou.workers.dev/'],['shotmaker','ShotDirector','1.81','https://dreamdirector.animyou.workers.dev/'],['dreamtoon','AniToon','0.199.5','https://dreamtoon.animyou.workers.dev/'],['motioneffect','MotionEffect','0.010.4','https://motioneffect.animyou.workers.dev/'],['project','Anvil','0.011.12','https://project.animyou.workers.dev/'],['photolab','Bitmap','0.004','https://bitmap.animyou.workers.dev/']];
 for(const [id,name,version,url] of published){const a=catalog.find(x=>x.id===id);assert.ok(a&&a.published&&a.pwa,id);assert.deepEqual([a.name,a.version,a.url],[name,version,url],id);}
 const anvil=catalog.find(a=>a.id==='project');assert.ok(anvil.aliases.includes('Project'));assert.equal(anvil.versionPath,'release.json');
 assert.equal(catalog.find(a=>a.id==='motioneffect').versionPath,'release.json');
 const config=JSON.parse(fs.readFileSync('wrangler.jsonc','utf8'));assert.equal(config.name,'dreamhub');assert.deepEqual(config.assets.run_worker_first,['/api/*']);
 const src=fs.readFileSync('public/app.js','utf8');for(const key of ['dreamhub-favorites','dreamhub-sort','dreamhub-view','dreamhub-agent-token','X-DreamHub-Pair','X-DreamHub-Token'])assert.ok(src.includes(key),key);
 const distribution=JSON.parse(fs.readFileSync('distribution-release.json','utf8'));
 assert.deepEqual(distribution,{tag:'animyou-distribution-seq4',asset:'Animyou-signed-distribution-sequence-4.zip',sha256:'8f0635df37df044c1c1c78ac9372cf0b8e8d745d76470da436a9cff1d3187bb6',bytes:288314204,sequence:4});
});
