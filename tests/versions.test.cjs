const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const catalog=JSON.parse(fs.readFileSync('public/catalog.json','utf8'));
const worker=fs.readFileSync('worker.js','utf8').replace(/^import.*\n/,'').split('export default')[0];
const {extract}=new Function(worker+'\nreturn {extract};')();
test('catalogue fermé et identique au gestionnaire',()=>{
 assert.deepEqual(catalog.map(x=>x.id),['dreamrythmo','dreamstopmotion','dreamtoon','medialoot','dreamgame','shotmaker']);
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
