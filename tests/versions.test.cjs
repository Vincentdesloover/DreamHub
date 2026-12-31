const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {createHash}=require('node:crypto');
const catalog=JSON.parse(fs.readFileSync('public/catalog.json','utf8'));
const worker=fs.readFileSync('worker.js','utf8').replace(/^import.*\n/,'').split('export default')[0];
const {extract,discoveryCard,safeAppURL}=new Function('catalog',worker+'\nreturn {extract,discoveryCard,safeAppURL};')(catalog);
test('catalogue complet et identique au gestionnaire',()=>{
 assert.deepEqual(catalog.map(x=>x.id),['dreamrythmo','dreamstopmotion','dreamtoon','medialoot','dreamgame','shotmaker','dreamaudio','dreamkey','dreamseo','dreamtexte','dreamdrive','dreamphoto','evolution','pvp','dreammovie','motioneffect','project','photolab','vectorlab','dreammail']);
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
 assert.ok(src.includes("top.append(applicationIcon(a),identity,controls)"));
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

test('V0.89 connexion sans saisie de code',()=>{const html=fs.readFileSync('public/index.html','utf8'),js=fs.readFileSync('public/app.js','utf8');assert.ok(html.includes('V0.89'));assert.ok(!html.includes('id="pairToken"'));assert.ok(html.includes('id="pairRetry"'));assert.ok(js.includes("localRequest('/pair/request'"));assert.ok(js.includes("localRequest('/pair/status'"));assert.ok(js.includes("localRequest('/hello'"));});

test('navigation horizontale et filtres V0.89',()=>{
 const html=fs.readFileSync('public/index.html','utf8'),css=fs.readFileSync('public/style.css','utf8');
 assert.doesNotMatch(html,/<aside\b/);assert.match(html,/<header class="topbar"/);assert.match(html,/class="filterbar"/);
 assert.deepEqual([...html.matchAll(/data-filter="([^"]+)"/g)].map(m=>m[1]),['all','favorites']);
 for(const id of ['search','category','statusFilter','sort','gridBtn','listBtn','settingsBtn','about','pair'])assert.ok(html.includes('id="'+id+'"'));
 assert.match(css,/grid-template-columns:repeat\(4,minmax\(0,1fr\)\)/);assert.ok(html.includes('DreamHub-Desktop.zip?v=089'));
 const tokens=fs.readFileSync('public/animyou-tokens.css','utf8');assert.match(tokens,/--ay-app: #191B1E/);assert.match(tokens,/--ay-panel: #25272B/);assert.match(tokens,/--ay-primary: #315CA8/);
});
test('fonctions de versions et état PWA vérifiable',()=>{
 const src=fs.readFileSync('public/app.js','utf8');const core=src.slice(0,src.indexOf('async function localRequest'));
 const f=new Function('document','localStorage',core+';return {newer,onlineAvailable,available,canInstall,updateAvailable,setLocal:(x)=>{connected=true;local=x}}')({getElementById:()=>null},{getItem:()=>null,setItem(){}});
 const web={id:'w',kind:'web',url:'https://w.animyou.workers.dev/',published:true,pwa:true};assert.equal(f.canInstall(web),true);assert.equal(f.updateAvailable(web),false);
 assert.equal(f.canInstall({...web,pwa:false}),false);assert.equal(f.available({id:'m',kind:'project'}),false);assert.equal(f.available({id:'w',kind:'web',url:web.url}),false);
 f.setLocal({a:{version:'1.0'}});assert.equal(f.updateAvailable({id:'a',kind:'desktop',packageVersion:'1.1'}),true);assert.equal(f.updateAvailable({id:'a',kind:'desktop',packageVersion:'0.9'}),false);assert.equal(f.updateAvailable({id:'a',kind:'desktop',version:'9.0'}),false);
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
 assert.equal(catalog.find(a=>a.id==='dreamtoon').version,'0.199');assert.equal(catalog.find(a=>a.id==='dreamtoon').name,'AniToon');
 for(const id of ['motioneffect','project','photolab','vectorlab','dreammail']){const a=catalog.find(x=>x.id===id);assert.ok(a.published&&a.pwa&&a.version&&a.url.startsWith('https://'));}
 assert.equal(catalog.find(a=>a.id==='dreammail').url,'https://dreammail.animyou-mail.workers.dev/');
 for(const a of catalog)assert.ok(!['dreamengine','dwcdb','animyougestion','dreamweb'].includes(a.id));
});

test('Bitmap et Vector officiels conservent les identifiants historiques',()=>{
 for(const [id,name,alias] of [['photolab','Bitmap','PhotoLab'],['vectorlab','Vector','VectorLab']]){
  const a=catalog.find(x=>x.id===id);assert.equal(a.name,name);assert.deepEqual(a.aliases,[alias]);assert.equal(a.url,'https://'+name.toLowerCase()+'.animyou.workers.dev/');assert.equal(a.githubRepo,'Vincentdesloover/'+name);assert.equal(a.version,'0.002');assert.ok(a.published&&a.pwa);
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
