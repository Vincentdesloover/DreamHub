const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const catalog=JSON.parse(fs.readFileSync('public/catalog.json','utf8'));
const worker=fs.readFileSync('worker.js','utf8').replace(/^import.*\n/,'').split('export default')[0];
const {extract,discoveryCard,safeAppURL}=new Function('catalog',worker+'\nreturn {extract,discoveryCard,safeAppURL};')(catalog);
test('catalogue complet et identique au gestionnaire',()=>{
 assert.deepEqual(catalog.map(x=>x.id),['dreamrythmo','dreamstopmotion','dreamtoon','medialoot','dreamgame','shotmaker','dreamaudio','dreamkey','dreamseo','dreamtexte','dreamdrive']);
 assert.deepEqual(catalog,JSON.parse(fs.readFileSync('desktop/catalog.json','utf8')));
 assert.deepEqual(catalog.filter(x=>x.assetName).map(x=>x.id),['dreamstopmotion']);
});
test('formats et versions bêta',()=>{
 assert.deepEqual(extract('{"version":"1.6.17"}','json'),{version:'1.6.17'});
 assert.deepEqual(extract("<title>DreamGame V7.08 Beta</title>",'title'),{version:'7.08',channel:'Beta'});
 assert.deepEqual(extract("version:'7.08',channel:'Beta'",'release'),{version:'7.08',channel:'Beta'});
 assert.deepEqual(extract("<title>DreamToon 0.7.24</title>",'title'),{version:'0.7.24',channel:''});
 assert.equal(extract('<title>Dream Rythmo</title>','title'),null);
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

test('catégories créatives et désinstallation adaptée à la plateforme',()=>{
 const allowed=['Image','Vidéo','Animation','Audio','Jeux vidéo','Documents','Web & SEO','Utilitaires','Autres'];
 assert.ok(catalog.every(a=>a.categories.length&&a.categories.every(c=>allowed.includes(c))));
 assert.deepEqual(catalog.find(a=>a.id==='dreamkey').categories,['Image','Vidéo','Animation']);
 const src=fs.readFileSync('public/app.js','utf8');
 const html=fs.readFileSync('public/index.html','utf8');
 const {appCategories,uninstallInstructions}=new Function(src.slice(src.indexOf('const CATEGORIES='),src.indexOf('let categoryFilter='))+'\nreturn {appCategories,uninstallInstructions};')();
 assert.deepEqual(appCategories({categories:['Audio','invalid']}),['Audio']);
 assert.deepEqual(appCategories({category:'inconnu'}),['Autres']);
 assert.match(uninstallInstructions('android'),/Android/);
 assert.match(uninstallInstructions('ios'),/iPhone/);
 assert.match(uninstallInstructions('desktop'),/chrome:\/\/apps/);
 assert.ok(html.includes('id="appUninstallHelp"'));
 assert.ok(src.includes("button('Désinstaller','secondary danger',()=>showAppUninstall(a))"));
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

test('V0.85 connexion sans saisie de code',()=>{const html=fs.readFileSync('public/index.html','utf8'),js=fs.readFileSync('public/app.js','utf8');assert.ok(html.includes('V0.85'));assert.ok(!html.includes('id="pairToken"'));assert.ok(html.includes('id="pairRetry"'));assert.ok(js.includes("localRequest('/pair/request'"));assert.ok(js.includes("localRequest('/pair/status'"));assert.ok(js.includes("localRequest('/hello'"));});

test('menu latéral épuré V0.85',()=>{const html=fs.readFileSync('public/index.html','utf8');const side=html.match(/<aside>([\s\S]*?)<\/aside>/)[1];assert.deepEqual([...side.matchAll(/data-filter="([^"]+)"/g)].map(m=>m[1]),['all','favorites']);assert.ok(!/GESTION LOCALE|Gestionnaire Windows|Version 0\.85/.test(side));assert.equal([...side.matchAll(/data-category=/g)].length,9);assert.ok(html.includes('id="pair"'));assert.ok(html.includes('href="DreamHub-Desktop.zip?v=085"'));});
