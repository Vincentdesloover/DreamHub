#!/usr/bin/env python3
"""Disposable Windows CI only. Local loopback fixture release, ephemeral non-production Ed25519 key.
The real product contains no origin/test override. Build a separate source copy via patch command.
"""
import argparse,hashlib,importlib.util,json,os,re,shutil,subprocess,time,zipfile
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
PORT=47892
PROD='https://dreamhub.animyou.workers.dev/distribution/'
PROD_KEY='dc4a94b1b87c60a519190247e4bb638eae338aed2b76192f3a6a0a3cdc1902a4'
BITMAP_PACKAGE='7ca509cf01b34e4699cf32d437c6d1acea8364991afa51d36e0fa1f775ab3754'
BITMAP_PE='3712eaf7b5c96b5e6e1e133a9ab28443d2c9409acd9273a6b891ead653bf2ae9'
SEQ2_SHA='180186199ec5c2173151aa5403a69278efef6878a514689ff7a0bbe719d7f236'
SEQ2_BYTES=282373433
OLD_PACKAGE='2ada3aadf8d8e6b8dc7c9aff4f537bb352081e6ebd2619ced5501904fd0f08bd'
OLD_SETUP='cae34ac10456812e0749b83a06fd186e219c9dca78c5048545c8668a783d6bc8'
def need(ok,msg):
 if not ok:raise SystemExit('REFUSED: '+msg)
def sh(b):return hashlib.sha256(b).hexdigest()
def hf(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def openssl():
 p=shutil.which('openssl');q=Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'Git/usr/bin/openssl.exe';return p or (str(q) if q.is_file() else 'openssl')
def pub(key):
 raw=subprocess.check_output([openssl(),'pkey','-in',str(key),'-pubout','-outform','DER']);need(raw[:12].hex()=='302a300506032b6570032100' and len(raw)==44,'Not Ed25519 key');return raw[-32:].hex()
def sign(raw,key,out):
 subprocess.run([openssl(),'pkeyutl','-sign','-rawin','-inkey',str(key),'-in',str(raw),'-out',str(out)],check=True);need(out.stat().st_size==64,'Wrong signature size')
def verify(raw,sig,pubhex,scratch):
 (scratch/'raw').write_bytes(raw);(scratch/'sig').write_bytes(sig);(scratch/'pub.der').write_bytes(bytes.fromhex('302a300506032b6570032100'+pubhex));subprocess.run([openssl(),'pkeyutl','-verify','-pubin','-inkey',str(scratch/'pub.der'),'-keyform','DER','-rawin','-in',str(scratch/'raw'),'-sigfile',str(scratch/'sig')],check=True)
def write_json(path,d):path.write_text(json.dumps(d,ensure_ascii=True,separators=(',',':')),encoding='utf-8')
def guard():need(os.name=='nt' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted' and os.environ.get('ANIMYOU_WINDOWS_QUALIFICATION')=='1','Real disposable Windows hosted runner only')
def patch(root,version):
 guard();need(version in ('0.90.2','0.90.3'),'Only QA fixture versions');root=root.resolve();need(Path(os.environ['RUNNER_TEMP']).resolve() in root.parents,'QA source copy must be inside RUNNER_TEMP');native=root/'hybrid/native';p=native/'src/main.rs';s=p.read_text(encoding='utf-8');need('Mise à jour de DreamHub indisponible : preuve signée' in s and 'Mise Ã' not in s and 'signÃ' not in s,'Source UTF-8 incorrectly decoded');old='const ORIGIN: &str = "https://dreamhub.animyou.workers.dev";';new=f'const ORIGIN: &str = "http://127.0.0.1:{PORT}";';need(s.count(old)+s.count(new)==1,'Unknown origin source');s=s.replace(old,new)
 marker='    #[cfg(windows)] {self_update::mark_ready()?;}';fixture='    // QA-only in the disposable source copy: force one genuine worker health timeout.\n    if std::env::var_os("RUNNER_TEMP").map(std::path::PathBuf::from).is_some_and(|p|p.join("AY-DH-QA-SUPPRESS-ACK").exists()){return Ok(false);}\n'
 if version=='0.90.3':need(s.count(marker)==1 and fixture not in s,'Unexpected health ACK fixture input');s=s.replace(marker,fixture+marker)
 p.write_text(s,encoding='utf-8');need('Mise à jour de DreamHub indisponible : preuve signée' in p.read_text(encoding='utf-8'),'QA main.rs UTF-8 roundtrip failed');p=native/'Cargo.toml';s=p.read_text(encoding='utf-8');s,n=re.subn(r'^version = "0\.90\.[23]"$',f'version = "{version}"',s,count=1,flags=re.M);need(n==1,'Unexpected manifest version');p.write_text(s,encoding='utf-8');p=native/'Cargo.lock';s=p.read_text(encoding='utf-8');s,n=re.subn(r'(name = "dreamhub-windows"\nversion = ")0\.90\.[23](")',r'\g<1>'+version+r'\2',s);need(n==1,'Unexpected lock root version');p.write_text(s,encoding='utf-8');p=native/'tauri.conf.json';d=json.loads(p.read_text(encoding='utf-8'));d['version']=version;d['app']['windows'][0]['title']='DreamHub V'+version;p.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8');print('QA copy patched',version,'loopback origin only; future ACK failure sentinel is QA-only')
def prepare(a):
 guard();root=a.root.resolve();need(Path(os.environ['RUNNER_TEMP']).resolve() in root.parents,'QA fixture root must be inside RUNNER_TEMP');need(not root.exists(),'Fixture root exists');root.mkdir();key=a.key.resolve();keyhex=pub(key);need(keyhex!=PROD_KEY and root not in key.parents,'Production key or private export refused');pkgroot=root/'packaged';pkgroot.mkdir()
 path=Path(__file__).resolve().parents[1]/'tools/package.py';spec=importlib.util.spec_from_file_location('hubpack',path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
 hubs=[];exes={}
 for version,setup,exe in [('0.90.2',a.current_setup,a.current_exe),('0.90.3',a.future_setup,a.future_exe)]:
  payload=root/('payload-'+version);payload.mkdir();shutil.copyfile(setup,payload/'DreamHubSetup.exe');module.pe_x64(exe);exes[version]=hf(exe);hubs.append(module.package('dreamhub',version,version,'stable',payload,'DreamHubSetup.exe',pkgroot))
 # Reuse actual public Bitmap release bytes; independently verify production signature.
 scratch=root/'verify-public';scratch.mkdir()
 need(a.official_archive.is_file() and a.official_archive.stat().st_size==SEQ2_BYTES and hf(a.official_archive)==SEQ2_SHA,'Wrong pinned official sequence2 distribution ZIP')
 official_zip=zipfile.ZipFile(a.official_archive);names=official_zip.namelist();need(len(names)==len(set(names)),'Duplicate signed distribution ZIP names')
 def local_read(name,cap):
  info=official_zip.getinfo(name);need(info.file_size<=cap,'Oversize signed distribution member');return official_zip.read(info)
 raw=local_read('index.json',2*1024*1024);sig=local_read('index.sig',64);verify(raw,sig,PROD_KEY,scratch);official=json.loads(raw);need(official['schema']==1 and official['sequence']==2 and official['expires_at']>time.time() and len(official['packages'])==4,'Official sequence2 index identity or freshness mismatch')
 expect={('dreamhub','0.90.0'):'6b4ad39872e7d82069e7a86fbed6acfb3b19b5bb2f15e224daa60386e4a35f8b',('dreamhub','0.90.1'):OLD_PACKAGE,('bitmap','0.0.3'):BITMAP_PACKAGE,('vector','0.0.3'):'54da17c9c74fb9daa96fe680b5242c4a419c226ba0bc3848dd1aed9b9ee18fdc'}
 need({(p['app'],p['version']):p['sha256'] for p in official['packages']}==expect and all(p['channel']=='stable' for p in official['packages']),'Official sequence2 packages differ')
 expected_names={'index.json','index.sig'}|{'chunks/'+c['sha256']+'.bin' for p in official['packages'] for c in p['chunks']}
 need(set(names)-{'chunks/'}==expected_names,'Signed distribution contains unexpected files')
 # Reconstruct the genuine old official Hub setup from the same authentic archived bytes.
 old=next(p for p in official['packages'] if p['app']=='dreamhub' and p['version']=='0.90.1');oldzip=root/'old-hub-verified.zip'
 with oldzip.open('xb') as f:
  for c in old['chunks']:
   data=local_read('chunks/'+c['sha256']+'.bin',c['bytes']);need(len(data)==c['bytes'] and sh(data)==c['sha256'],'Official previous Hub chunk mismatch');f.write(data)
 need(hf(oldzip)==OLD_PACKAGE and oldzip.stat().st_size==old['bytes'] and old['files']['DreamHubSetup.exe']['sha256']==OLD_SETUP,'Official previous Hub package mismatch')
 with zipfile.ZipFile(oldzip) as z:
  need(z.namelist()==['DreamHubSetup.exe'] and z.testzip() is None,'Wrong previous Hub ZIP inventory');setup=root/'DreamHub-V0.90.1-Setup.exe';setup.write_bytes(z.read('DreamHubSetup.exe'));need(hf(setup)==OLD_SETUP,'Official previous setup hash mismatch')
 oldzip.unlink()
 rows=[p for p in official['packages'] if p['app']=='bitmap' and p['version']=='0.0.3' and p['channel']=='stable'];need(len(rows)==1,'No exact official Bitmap package');bitmap=rows[0];need(bitmap['sha256']==BITMAP_PACKAGE and bitmap['files'][bitmap['executable']]['sha256']==BITMAP_PE,'Official Bitmap payload mismatch')
 arc=root/'bitmap-verified.zip';
 with arc.open('xb') as f:
  for c in bitmap['chunks']:
   data=local_read('chunks/'+c['sha256']+'.bin',c['bytes']);need(len(data)==c['bytes'] and sh(data)==c['sha256'],'Official Bitmap chunk mismatch');(pkgroot/'chunks'/(c['sha256']+'.bin')).write_bytes(data);f.write(data)
 need(hf(arc)==BITMAP_PACKAGE and arc.stat().st_size==bitmap['bytes'],'Official Bitmap archive mismatch')
 with zipfile.ZipFile(arc) as z:
  need(z.testzip() is None and set(z.namelist())==set(bitmap['files']),'Official Bitmap ZIP inventory mismatch')
  for n,m in bitmap['files'].items():
   with z.open(n) as f:need(hashlib.file_digest(f,'sha256').hexdigest()==m['sha256'] and z.getinfo(n).file_size==m['bytes'],'Official Bitmap signed file mismatch')
 official_zip.close()
 # Indexes and proof signed ONLY by ephemeral fixture key, never production signer.
 for mode,seq in [('bad-signature',100),('rollback',101),('success',102)]:
  d=root/mode;d.mkdir();now=int(time.time());write_json(d/'index.json',{'schema':1,'sequence':seq,'issued_at':now,'expires_at':now+86400,'packages':hubs+[bitmap]});sign(d/'index.json',key,d/'index.sig');entries=[{'version':p['version'],'channel':p['channel'],'package_sha256':p['sha256'],'setup_sha256':p['files']['DreamHubSetup.exe']['sha256'],'installed_exe_sha256':exes[p['version']]} for p in hubs];write_json(d/'hub-integrity.json',{'schema':1,'sequence':seq,'entries':entries});sign(d/'hub-integrity.json',key,d/'hub-integrity.sig')
  if mode=='bad-signature':b=bytearray((d/'hub-integrity.sig').read_bytes());b[0]^=1;(d/'hub-integrity.sig').write_bytes(b)
 (root/'active.txt').write_text('bad-signature',encoding='ascii');write_json(root/'fixture-proof.json',{'scope':'real signed QA packages; ephemeral key, local origin only','qa_public_key':keyhex,'official_distribution_sequence':2,'official_distribution_zip_sha256':SEQ2_SHA,'official_distribution_zip_bytes':SEQ2_BYTES,'official_old_hub_setup_sha256':OLD_SETUP,'official_bitmap_index_sha256':sh(raw),'official_bitmap_signature_sha256':sh(sig),'bitmap_package_sha256':BITMAP_PACKAGE,'bitmap_exe_sha256':BITMAP_PE,'qa_setup_and_pe':{p['version']:{'setup_sha256':p['files']['DreamHubSetup.exe']['sha256'],'exe_sha256':exes[p['version']],'package_sha256':p['sha256']} for p in hubs}});print('PASS real fixture setups, authentic official Bitmap bytes, signed local index/proof prepared')
def seed(a):
 guard();root=a.root.resolve();store=a.store.resolve();local=Path(os.environ['LOCALAPPDATA']).resolve()/'com.animyou.dreamhub';need(local in store.parents and (store/'.animyou-store').read_bytes()==b'Animyou Distribution Store v1\n','Not QA dedicated native store');need(all(not list((store/n).iterdir()) for n in ('versions','receipts','downloads')),'Store not empty')
 for x in (store,*store.parents):need(not x.is_symlink() and not(getattr(x.lstat(),'st_file_attributes',0)&0x400),'Reparse store path')
 d=root/'rollback';raw=(d/'index.json').read_bytes();sig=(d/'index.sig').read_bytes();proof=json.loads((root/'fixture-proof.json').read_text(encoding='utf-8'));verify(raw,sig,proof['qa_public_key'],root/'verify-public');idx=json.loads(raw);bitmap=next(p for p in idx['packages'] if p['app']=='bitmap');need(bitmap['sha256']==BITMAP_PACKAGE,'Wrong exact witness package');arc=root/'bitmap-verified.zip';need(hf(arc)==BITMAP_PACKAGE,'Wrong fixture archive');dest=store/'versions/bitmap'/('0.0.3-'+BITMAP_PACKAGE[:16]);dest.mkdir(parents=True,exist_ok=False)
 with zipfile.ZipFile(arc) as z:
  need(set(z.namelist())==set(bitmap['files']),'Unexpected signed package members')
  for n,record in bitmap['files'].items():
   need(re.fullmatch(r'[A-Za-z0-9_.-]+',n) and n not in ('.','..'),'Unsafe signed filename')
   with z.open(n) as src,(dest/n).open('xb') as out:shutil.copyfileobj(src,out)
   need(hf(dest/n)==record['sha256'] and (dest/n).stat().st_size==record['bytes'],'Fixture PE/file mismatch')
 active={k:bitmap[k] for k in ('app','version','display_version','channel','executable','files')};active['package_sha256']=BITMAP_PACKAGE
 write_json(store/'receipts'/(BITMAP_PACKAGE+'.json'),{'raw':list(raw),'signature':list(sig)});write_json(store/'state.json',{'sequence':100,'active':{'bitmap':active},'history':{}});print('PASS exact signed QA Bitmap receipt and package witness restored; native app independently verifies healthy')
def freeze(a):
 guard();root=a.root.resolve();builds=a.builds.resolve();out=a.out.resolve()
 need(Path(os.environ['RUNNER_TEMP']).resolve() in out.parents and not out.exists(),'Freeze only inside new runner temp')
 proof=json.loads((root/'fixture-proof.json').read_text(encoding='utf-8'));need(proof['qa_public_key']!=PROD_KEY and proof['official_distribution_zip_sha256']==SEQ2_SHA,'Wrong fixture proof')
 out.mkdir();(out/'builds').mkdir();(out/'chunks').mkdir();shutil.copyfile(root/'fixture-proof.json',out/'fixture-proof.json')
 for version in ('0.90.2','0.90.3'):
  identity=proof['qa_setup_and_pe'][version]
  for file,key in [(f'DreamHub-{version}-Setup.exe','setup_sha256'),(f'DreamHub-{version}-expected.exe','exe_sha256')]:
   source=builds/file;need(hf(source)==identity[key],'QA exact frozen setup/PE differs');shutil.copyfile(source,out/'builds'/file)
 scratch=root/'verify-public'
 for mode in ('bad-signature','rollback','success'):
  src=root/mode;dst=out/mode;dst.mkdir();raw=(src/'index.json').read_bytes();sig=(src/'index.sig').read_bytes();verify(raw,sig,proof['qa_public_key'],scratch);idx=json.loads(raw)
  for n in ('index.json','index.sig','hub-integrity.json','hub-integrity.sig'):shutil.copyfile(src/n,dst/n)
  if mode!='bad-signature':verify((src/'hub-integrity.json').read_bytes(),(src/'hub-integrity.sig').read_bytes(),proof['qa_public_key'],scratch)
  else:
   try:verify((src/'hub-integrity.json').read_bytes(),(src/'hub-integrity.sig').read_bytes(),proof['qa_public_key'],scratch)
   except subprocess.CalledProcessError:pass
   else:raise ValueError('Bad-signature test fixture unexpectedly valid')
  for pkg in idx['packages']:
   if pkg['app']!='dreamhub':continue
   for c in pkg['chunks']:
    n=c['sha256']+'.bin';p=root/'packaged/chunks'/n;need(hf(p)==c['sha256'] and p.stat().st_size==c['bytes'],'QA signed frozen Hub chunk mismatch');target=out/'chunks'/n
    if not target.exists():shutil.copyfile(p,target)
 inventory={p.relative_to(out).as_posix():{'sha256':hf(p),'bytes':p.stat().st_size} for p in out.rglob('*') if p.is_file()}
 write_json(out/'freeze-proof.json',{'status':'verified_qa_fixture_only','scope':'two exact QA fixture installers/PEs, immutable signed modes and Hub chunks; no private key or official Bitmap chunks','inventory':inventory,'qa_fixture_public_key':proof['qa_public_key'],'official_distribution_zip_sha256':SEQ2_SHA})
 print('PASS frozen reusable ephemeral QA signed fixtures without private key or Bitmap package bytes')
def serve(root):
 guard();root=root.resolve();need((root/'fixture-proof.json').is_file(),'Fixture missing')
 class Handler(BaseHTTPRequestHandler):
  def do_GET(self):
   mode=(root/'active.txt').read_text(encoding='ascii').strip();need(mode in ('bad-signature','rollback','success'),'Unexpected mode');name=self.path.removeprefix('/distribution/')
   if self.path.startswith('/distribution/') and name in ('index.json','index.sig','hub-integrity.json','hub-integrity.sig'):p=root/mode/name
   elif self.path.startswith('/distribution/') and re.fullmatch(r'chunks/[0-9a-f]{64}\.bin',name):p=root/'packaged'/name
   else:self.send_error(404);return
   if not p.is_file():self.send_error(404);return
   self.send_response(200);self.send_header('Content-Length',str(p.stat().st_size));self.send_header('Cache-Control','no-store');self.end_headers()
   with p.open('rb') as f:shutil.copyfileobj(f,self.wfile)
  def log_message(self,*args):pass
 ThreadingHTTPServer(('127.0.0.1',PORT),Handler).serve_forever()
p=argparse.ArgumentParser();sub=p.add_subparsers(dest='cmd',required=True);k=sub.add_parser('key');k.add_argument('--key',type=Path,required=True);z=sub.add_parser('patch');z.add_argument('--source',type=Path,required=True);z.add_argument('--version',required=True);r=sub.add_parser('prepare');r.add_argument('--root',type=Path,required=True);r.add_argument('--key',type=Path,required=True);r.add_argument('--official-archive',type=Path,required=True)
for n in ('current-setup','current-exe','future-setup','future-exe'):r.add_argument('--'+n,type=Path,required=True)
f=sub.add_parser('freeze');f.add_argument('--root',type=Path,required=True);f.add_argument('--builds',type=Path,required=True);f.add_argument('--out',type=Path,required=True)
for cmd in ('seed','serve'):
 w=sub.add_parser(cmd);w.add_argument('--root',type=Path,required=True)
 if cmd=='seed':w.add_argument('--store',type=Path,required=True)
a=p.parse_args()
if a.cmd=='key':
 guard();need(not a.key.exists() and Path(os.environ['RUNNER_TEMP']).resolve() in a.key.resolve().parents,'Key must be unique in disposable runner temp');subprocess.run([openssl(),'genpkey','-algorithm','ED25519','-out',str(a.key)],check=True);print(pub(a.key))
elif a.cmd=='patch':patch(a.source,a.version)
elif a.cmd=='prepare':prepare(a)
elif a.cmd=='seed':seed(a)
elif a.cmd=='freeze':freeze(a)
else:serve(a.root)
