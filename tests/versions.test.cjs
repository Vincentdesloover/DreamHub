const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const catalog=JSON.parse(fs.readFileSync('public/catalog.json','utf8'));
const worker=fs.readFileSync('worker.js','utf8').replace(/^import.*\n/,'').split('export default')[0];
const {extract,discoveryCard,safeAppURL}=new Function('catalog',worker+'\nreturn {extract,discoveryCard,safeAppURL};')(catalog);
test('catalogue complet et identique au gestionnaire',()=>{
 assert.deepEqual(catalog.map(x=>x.id),['dreamrythmo','dreamstopmotion','dreamtoon','medialoot','dreamgame','shotmaker','dreamaudio','dreamkey','dreamseo','dreamtexte','dreamengine','dreamdrive']);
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
