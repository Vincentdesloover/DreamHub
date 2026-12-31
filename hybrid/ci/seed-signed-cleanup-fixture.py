#!/usr/bin/env python3
"""Restore only the exact signed public seq1 packages into a disposable empty QA store.
Independent Ed25519 verification + every chunk/archive/file hash; actual app independently
checks restored receipts and files. No simulated install success or registrations.
"""
import argparse,hashlib,json,os,re,shutil,stat,subprocess,tempfile,time,urllib.request,zipfile
from pathlib import Path
ORIGIN='https://dreamhub.animyou.workers.dev/distribution/'
INDEX_SHA='0d30a05306c9188904ddba9c9c53b42b399e64236d4053ed11a2cda4eb3c6492'
SIG_SHA='0b3ffb44b1827e7f24e92190effec1e9cb39187d0c9740ae1f8657453d6ed24a'
ARCHIVE_SHA='647dbf85af4d0a56f71c5b30c37b5b7e76feed84990a2ca21ba5564f4517bd47'
PACKAGES={'bitmap':('7ca509cf01b34e4699cf32d437c6d1acea8364991afa51d36e0fa1f775ab3754','Bitmap.exe','3712eaf7b5c96b5e6e1e133a9ab28443d2c9409acd9273a6b891ead653bf2ae9'), 'vector':('54da17c9c74fb9daa96fe680b5242c4a419c226ba0bc3848dd1aed9b9ee18fdc','Vector.exe','79f3096c291213953d37c0de38c3cf5a4ddea56873b6be23c96079d396a92530')}
def need(ok,msg):
 if not ok: raise SystemExit('REFUSED: '+msg)
def hf(path):
 with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def h(b):return hashlib.sha256(b).hexdigest()
def clean(p):return bool(re.fullmatch(r'[A-Za-z0-9_.-]{1,200}',p)) and p not in ('.','..') and not p.endswith('.') and p.split('.')[0].upper() not in {'CON','PRN','AUX','NUL',*[f'COM{i}' for i in range(1,10)],*[f'LPT{i}' for i in range(1,10)]}
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kw):raise ValueError('Unexpected public distribution redirect')
def safe_root(store):
 need(store.is_absolute() and store.is_dir(),'isolated existing store required')
 for x in (store,*store.parents):need(not x.is_symlink() and not (getattr(x.lstat(),'st_file_attributes',0)&0x400),'reparse/symlink store ancestor')
 need((store/'.animyou-store').read_bytes()==b'Animyou Distribution Store v1\n','actual app store marker missing')
 need({x.name for x in store.iterdir()}<={'.animyou-store','.lock','state.json','versions','receipts','downloads'},'unexpected store content')
 for n in ('versions','receipts','downloads'):
  x=store/n;need(x.is_dir() and not x.is_symlink() and not(getattr(x.lstat(),'st_file_attributes',0)&0x400) and not list(x.iterdir()),'store is not empty: '+n)
 if (store/'state.json').exists():
  x=json.loads((store/'state.json').read_text());need(not x.get('active') and not x.get('history') and x.get('sequence',0) in (0,1),'store already contains installed content')
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--store',type=Path,required=True);p.add_argument('--public-key',required=True);p.add_argument('--report',type=Path,required=True);p.add_argument('--archive',type=Path);p.add_argument('--openssl',default='openssl');p.add_argument('--verify-only',action='store_true',help='No files written; verify all packages into disposable temp only');a=p.parse_args()
 need(re.fullmatch('[a-fA-F0-9]{64}',a.public_key),'32-byte public Ed25519 raw key only')
 need(not a.report.exists(),'report already exists')
 # Production store never touched. Normal fixture seeding is permitted only on isolated hosted Windows runner.
 if not a.verify_only:
  need(os.name=='nt' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted' and os.environ.get('ANIMYOU_WINDOWS_QUALIFICATION')=='1','disposable Windows qualification required')
  local=Path(os.environ['LOCALAPPDATA'])/'com.animyou.dreamhub';need(local in a.store.parents,'store outside actual QA app profile');safe_root(a.store)
 z=None
 if a.archive:
  need(hf(a.archive)==ARCHIVE_SHA,'wrong complete seq1 archive');z=zipfile.ZipFile(a.archive);need(len(z.namelist())==len(set(z.namelist())),'duplicate archive names')
 op=urllib.request.build_opener(NoRedirect())
 def read(name,cap):
  if z:
   info=z.getinfo(name);need(info.file_size<=cap,'oversize archive entry');return z.read(info)
  with op.open(ORIGIN+name,timeout=90) as r:
   need(r.status==200,'public distribution read failed');d=r.read(cap+1);need(len(d)<=cap,'oversize network response');return d
 raw=read('index.json',2*1024*1024);sig=read('index.sig',64);need(h(raw)==INDEX_SHA and len(sig)==64 and h(sig)==SIG_SHA,'exact publicly signed sequence1 index/signature mismatch')
 index=json.loads(raw);now=int(time.time());need(index['schema']==1 and index['sequence']==1 and index['issued_at']<=now+300<index['expires_at']+300 and index['expires_at']-index['issued_at']<=31*86400,'expired or wrong signed sequence')
 with tempfile.TemporaryDirectory(prefix='ay-signed-cleanup-fixture-') as tmp:
  scratch=Path(tmp);(scratch/'raw').write_bytes(raw);(scratch/'sig').write_bytes(sig);(scratch/'public.der').write_bytes(bytes.fromhex('302a300506032b6570032100'+a.public_key))
  openssl=shutil.which(a.openssl)
  if not openssl and os.name=='nt':
   git_openssl=Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'Git/usr/bin/openssl.exe';openssl=str(git_openssl) if git_openssl.is_file() else None
  need(openssl,'OpenSSL unavailable for independent Ed25519 verification')
  subprocess.run([openssl,'pkeyutl','-verify','-pubin','-inkey',str(scratch/'public.der'),'-keyform','DER','-rawin','-in',str(scratch/'raw'),'-sigfile',str(scratch/'sig')],check=True)
  root=scratch/'verified-versions' if a.verify_only else a.store/'versions';root.mkdir(exist_ok=True)
  state={'sequence':1,'active':{},'history':{}};evidence={}
  for app,(pkg_hash,exe,exe_sha) in PACKAGES.items():
   candidates=[p for p in index['packages'] if p['app']==app and p['version']=='0.0.3' and p['channel']=='stable'];need(len(candidates)==1,'wrong signed package identity')
   pkg=candidates[0];need(pkg['sha256']==pkg_hash and pkg['executable']==exe and pkg['files'][exe]['sha256']==exe_sha,'wrong signed payload')
   need(pkg['platform']=='windows-x86_64' and len(pkg['chunks'])==7 and len(pkg['files'])==9,'unexpected signed package structure');need(all(clean(n) for n in pkg['files']) and len({n.lower() for n in pkg['files']})==len(pkg['files']),'unsafe signed file names')
   arc=scratch/(app+'.zip')
   with arc.open('xb') as f:
    for c in pkg['chunks']:
     need(0<c['bytes']<=24*1024*1024 and re.fullmatch('[0-9a-f]{64}',c['sha256']),'bad signed chunk');d=read('chunks/'+c['sha256']+'.bin',c['bytes']);need(len(d)==c['bytes'] and h(d)==c['sha256'],'signed chunk mismatch');f.write(d)
   need(arc.stat().st_size==pkg['bytes'] and hf(arc)==pkg_hash,'signed package mismatch')
   dest=root/app/(pkg['version']+'-'+pkg_hash[:16]);dest.mkdir(parents=True,exist_ok=False)
   with zipfile.ZipFile(arc) as payload:
    names=payload.namelist();need(set(names)==set(pkg['files']) and len(names)==len(set(names)),'archive entries do not match exact signed files')
    for entry in payload.infolist():
     n=entry.filename;record=pkg['files'][n];need(not entry.is_dir() and not stat.S_ISLNK(entry.external_attr>>16) and entry.file_size==record['bytes'],'nonregular or wrong signed file')
     target=dest/n
     with payload.open(entry) as inp,target.open('xb') as out:
      total=0;digest=hashlib.sha256()
      while b:=inp.read(1024*1024):total+=len(b);need(total<=record['bytes'],'file expanded beyond signed length');digest.update(b);out.write(b)
     need(total==record['bytes'] and digest.hexdigest()==record['sha256'] and hf(target)==record['sha256'],'installed signed fixture hash mismatch')
   need(sum(r['bytes'] for r in pkg['files'].values())==pkg['expanded_bytes'],'signed expanded file bytes mismatch')
   state['active'][app]={k:pkg[k] for k in ('app','version','display_version','channel','executable','files')};state['active'][app]['package_sha256']=pkg_hash
   if not a.verify_only:
    # Exact original raw bytes and signature, in the actual native Receipt schema.
    (a.store/'receipts'/(pkg_hash+'.json')).write_text(json.dumps({'raw':list(raw),'signature':list(sig)},separators=(',',':')),encoding='utf-8')
   evidence[app]={'package_sha256':pkg_hash,'exe_sha256':exe_sha,'files_verified':len(pkg['files']),'chunks_verified':len(pkg['chunks']),'signed_files':pkg['files']};arc.unlink()
  if not a.verify_only:
   tmpstate=a.store/'state.qa-new';tmpstate.write_text(json.dumps(state,separators=(',',':')),encoding='utf-8');os.replace(tmpstate,a.store/'state.json')
  a.report.write_text(json.dumps({'status':'passed','mode':'verify_only' if a.verify_only else 'restored_exact_signed_fixture_not_ui_install','sequence':1,'index_sha256':INDEX_SHA,'signature_sha256':SIG_SHA,'ed25519_verified':True,'public_key_sha256':h(bytes.fromhex(a.public_key)),'packages':evidence},indent=2),encoding='utf-8')
 if z:z.close()
 print('PASS exact signed cleanup fixtures; 14 chunks, 2 archives, 18 files, Ed25519 verified')
if __name__=='__main__':main()
