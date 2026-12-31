import copy, hashlib, json, os, stat, tempfile, time, unittest, warnings, zipfile, subprocess
from pathlib import Path
import materialize_distribution as m

class MaterializerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name); self.public=self.root/'public'; self.public.mkdir()
        (self.public/'index.html').write_bytes(b'unchanged')
        self.private=self.root/'TEST-only.pem'
        subprocess.run(['openssl','genpkey','-algorithm','ED25519','-out',str(self.private)],check=True)
        self.key=subprocess.check_output(['openssl','pkey','-in',str(self.private),'-pubout','-outform','DER'])[-32:].hex()
        self.now=int(time.time()); self.data=b'fictional package'; self.sha=hashlib.sha256(self.data).hexdigest()
        self.name='chunks/'+self.sha+'.bin'; self.archive=self.root/'test.zip'
        row={'app':'dreamhub','version':'0.90.1','display_version':'V0.90.1','channel':'stable','platform':'windows-x86_64','executable':'DreamHubSetup.exe','bytes':len(self.data),'sha256':self.sha,'expanded_bytes':len(self.data),'chunks':[{'bytes':len(self.data),'sha256':self.sha}],'files':{'DreamHubSetup.exe':{'bytes':len(self.data),'sha256':self.sha}}}
        self.index={'schema':1,'sequence':1,'issued_at':self.now-10,'expires_at':self.now+1000,'packages':[row]}
    def build(self, index=None, signature=True, extras=(), data=None, omit=False):
        raw=json.dumps(index or self.index,separators=(',',':')).encode(); idx=self.root/'raw'; idx.write_bytes(raw)
        sig=self.root/'raw.sig'; subprocess.run(['openssl','pkeyutl','-sign','-rawin','-inkey',str(self.private),'-in',str(idx),'-out',str(sig)],check=True)
        with zipfile.ZipFile(self.archive,'w',zipfile.ZIP_DEFLATED) as z:
            z.writestr('index.json',raw); z.writestr('index.sig',sig.read_bytes() if signature else b'0'*64)
            if not omit:z.writestr(self.name,self.data if data is None else data)
            for name,value in extras:
                with warnings.catch_warnings():
                    warnings.simplefilter('ignore'); z.writestr(name,value)
    def run_stage(self, **kw):
        override=dict(expected_sha=m.record(self.archive)[1],expected_size=self.archive.stat().st_size,expected_sequence=1,key_hex=self.key,now=self.now);override.update(kw)
        return m.materialize(self.public,self.archive,**override)
    def reject(self, **kw):
        with self.assertRaises((ValueError,OSError,zipfile.BadZipFile)):self.run_stage(**kw)
        self.assertFalse((self.public/'distribution').exists());self.assertEqual((self.public/'index.html').read_bytes(),b'unchanged')
    def test_valid(self):
        self.build();self.assertEqual(self.run_stage(),self.index)
        self.assertEqual((self.public/'distribution'/self.name).read_bytes(),self.data)
        self.assertEqual((self.public/'index.html').read_bytes(),b'unchanged'); self.run_stage()
    def test_wrong_digest(self):self.build();self.reject(expected_sha='0'*64)
    def test_wrong_size(self):self.build();self.reject(expected_size=self.archive.stat().st_size+1)
    def test_wrong_sequence(self):self.build();self.reject(expected_sequence=2)
    def test_wrong_key(self):self.build();self.reject(key_hex=m.PUBLIC_KEY_HEX)
    def test_bad_signature(self):self.build(signature=False);self.reject()
    def test_chunk_tamper(self):self.build(data=b'x'*len(self.data));self.reject()
    def test_chunk_missing(self):self.build(omit=True);self.reject()
    def test_duplicate(self):self.build(extras=[(self.name,self.data)]);self.reject()
    def test_path_escape(self):self.build(extras=[('../pwn',b'no')]);self.reject();self.assertFalse((self.root/'pwn').exists())
    def test_extra(self):self.build(extras=[('chunks/'+'f'*64+'.bin',b'extra')]);self.reject()
    def test_symlink(self):
        symlink=zipfile.ZipInfo('chunks/'+'f'*64+'.bin');symlink.create_system=3;symlink.external_attr=(stat.S_IFLNK|0o777)<<16
        self.build(extras=[(symlink,b'../pwn')]);self.reject()
    def test_expired(self):
        index=copy.deepcopy(self.index);index['expires_at']=self.now-1;self.build(index);self.reject()
    def test_inventory_path(self):
        index=copy.deepcopy(self.index);row=index['packages'][0];row['app']='vector';row['files']['../Vector.exe']=row['files'].pop(row['executable']);row['executable']='../Vector.exe';self.build(index);self.reject()
    def test_existing(self):
        self.build();dest=self.public/'distribution';dest.mkdir();(dest/'previous').write_bytes(b'keep')
        with self.assertRaises(ValueError):self.run_stage()
        self.assertEqual((dest/'previous').read_bytes(),b'keep')
    def test_atomic_no_replace(self):
        src=self.root/'original';dst=self.root/'existing';src.mkdir();dst.mkdir()
        with self.assertRaises(OSError):m.rename_new(src,dst)
        self.assertTrue(src.exists());self.assertTrue(dst.exists())
    def future_index(self):
        index=copy.deepcopy(self.index)
        index['sequence']=3
        index['packages'][0]['version']='0.90.2'
        return index
    def sidecar(self,index,mutate=None,tamper=False):
        rows=[]
        for r in index['packages']:
            if r['app']=='dreamhub':
                rows.append(dict(version=r['version'],channel=r['channel'],package_sha256=r['sha256'],
                                 setup_sha256=r['files'][r['executable']]['sha256'],installed_exe_sha256='1'*64))
        meta=dict(schema=1,sequence=index['sequence'],entries=rows)
        if mutate: mutate(meta)
        raw=json.dumps(meta,separators=(',',':')).encode(); doc=self.root/'sidecar'; doc.write_bytes(raw)
        sig=self.root/'sidecar.sig';subprocess.run(['openssl','pkeyutl','-sign','-rawin','-inkey',str(self.private),'-in',str(doc),'-out',str(sig)],check=True)
        return [('hub-integrity.json',raw),('hub-integrity.sig',b'0'*64 if tamper else sig.read_bytes())]
    def test_hub_sidecar_valid_and_idempotent(self):
        idx=self.future_index(); extras=self.sidecar(idx);self.build(idx,extras=extras)
        self.assertEqual(self.run_stage(expected_sequence=3),idx)
        self.assertEqual((self.public/'distribution'/'hub-integrity.json').read_bytes(),extras[0][1])
        self.assertEqual(self.run_stage(expected_sequence=3),idx)
    def test_hub_sidecar_required(self):
        self.build(self.future_index()); self.reject(expected_sequence=3)
    def test_hub_sidecar_incomplete(self):
        idx=self.future_index();self.build(idx,extras=self.sidecar(idx)[:1]);self.reject(expected_sequence=3)
    def test_hub_sidecar_tampered(self):
        idx=self.future_index();self.build(idx,extras=self.sidecar(idx,tamper=True));self.reject(expected_sequence=3)
    def test_hub_sidecar_sequence_mismatch(self):
        idx=self.future_index();self.build(idx,extras=self.sidecar(idx,lambda x:x.update(sequence=2)));self.reject(expected_sequence=3)
    def test_hub_sidecar_package_mismatch(self):
        idx=self.future_index();self.build(idx,extras=self.sidecar(idx,lambda x:x['entries'][0].update(package_sha256='0'*64)));self.reject(expected_sequence=3)
    def test_hub_sidecar_setup_mismatch(self):
        idx=self.future_index();self.build(idx,extras=self.sidecar(idx,lambda x:x['entries'][0].update(setup_sha256='0'*64)));self.reject(expected_sequence=3)
    def test_hub_sidecar_unknown_field(self):
        idx=self.future_index();self.build(idx,extras=self.sidecar(idx,lambda x:x['entries'][0].update(unexpected=True)));self.reject(expected_sequence=3)
    def test_hub_sidecar_duplicate_entry(self):
        idx=self.future_index();self.build(idx,extras=self.sidecar(idx,lambda x:x['entries'].append(x['entries'][0].copy())));self.reject(expected_sequence=3)
    def test_hub_sidecar_missing_eligible_entry(self):
        idx=self.future_index();self.build(idx,extras=self.sidecar(idx,lambda x:x.update(entries=[])));self.reject(expected_sequence=3)
    def test_hub_sidecar_bad_pe_hash(self):
        idx=self.future_index();self.build(idx,extras=self.sidecar(idx,lambda x:x['entries'][0].update(installed_exe_sha256='invalid')));self.reject(expected_sequence=3)
    def test_exact_url(self):
        self.assertEqual(m.exact_url('v0.1','dist.zip'),'https://github.com/Vincentdesloover/DreamHub/releases/download/v0.1/dist.zip')
        for tag,asset in [('x/../y','dist.zip'),('x','../dist.zip'),('x','dist.zip?token=1')]:
            with self.assertRaises(ValueError):m.exact_url(tag,asset)
    def test_redirect(self):
        req=m.urllib.request.Request(m.exact_url('v1','asset.zip'));redirect=m.AssetRedirect()
        for url in ['http://release-assets.githubusercontent.com/p','https://release-assets.githubusercontent.com.example/p','https://user@release-assets.githubusercontent.com/p','https://evil.example/p']:
            with self.assertRaises(ValueError):redirect.redirect_request(req,None,302,'',{},url)
        self.assertEqual(redirect.redirect_request(req,None,302,'',{},'https://release-assets.githubusercontent.com/path').full_url,'https://release-assets.githubusercontent.com/path')
if __name__=='__main__':unittest.main(verbosity=2)
