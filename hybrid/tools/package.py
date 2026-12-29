#!/usr/bin/env python3
"""Package an already-built Windows x64 executable and resources; no fake installers.
The signed metadata binds every byte; the signer refuses keys within the output tree.
"""
import argparse, hashlib, json, os, re, struct, subprocess, time, zipfile
from pathlib import Path
CHUNK=20*1024*1024
APPS={'dreamhub','bitmap','vector','anitoon','motioneffect','dreamstopmotion','project'}
RESERVED={'CON','PRN','AUX','NUL',*[f'COM{i}' for i in range(1,10)],*[f'LPT{i}' for i in range(1,10)]}

def check_path(name):
 parts=name.split('/')
 if len(parts)>24 or len(name)>1024 or any(not re.fullmatch(r'[A-Za-z0-9._ -]{1,200}',p) or p in ('.','..') or p.endswith(('.', ' ')) or p.split('.')[0].upper() in RESERVED for p in parts):raise ValueError(f'Unsafe Windows path: {name}')
 return name

def pe_x64(path):
 with path.open('rb') as f:
  if f.read(2)!=b'MZ':raise ValueError('Not a PE executable')
  f.seek(0x3c);off=struct.unpack('<I',f.read(4))[0]
  if off>path.stat().st_size-24:raise ValueError('Invalid PE offset')
  f.seek(off)
  if f.read(4)!=b'PE\0\0' or struct.unpack('<H',f.read(2))[0]!=0x8664:raise ValueError('Not a Windows x64 PE executable')

def pe_nsis(path):
 # Standard NSIS Unicode bootstrapper may be PE32 even for an x64 payload.
 # Qualification separately checks the actual x64 installed executable.
 with path.open('rb') as f:
  if f.read(2)!=b'MZ':raise ValueError('Not a PE installer')
  f.seek(0x3c);off=struct.unpack('<I',f.read(4))[0]
  if off>path.stat().st_size-24:raise ValueError('Invalid PE offset')
  f.seek(off)
  if f.read(4)!=b'PE\0\0' or struct.unpack('<H',f.read(2))[0] not in (0x14c,0x8664):raise ValueError('Invalid NSIS PE machine')
  f.seek(0)
  if b'NullsoftInst' not in f.read(min(path.stat().st_size,16*1024*1024)):raise ValueError('No NSIS signature')

def record(path):
 h=hashlib.sha256();size=0
 with path.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):size+=len(b);h.update(b)
 return {'bytes':size,'sha256':h.hexdigest()}

def package(app,version,display,channel,root,exe,output):
 if app not in APPS or channel not in ('stable','beta') or not re.fullmatch(r'(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)(?:-[a-zA-Z0-9.-]+)?',version):raise ValueError('Invalid app/version/channel')
 if channel=='stable' and '-' in version:raise ValueError('Stable prerelease refused')
 root=root.resolve();output=output.resolve()
 if root==output or root in output.parents:raise ValueError('Output must be outside payload')
 exe=check_path(exe)
 if app=='dreamhub':
  if exe!='DreamHubSetup.exe':raise ValueError('DreamHub distribution must contain the official NSIS installer only')
  pe_nsis(root/exe)
 else:pe_x64(root/exe)
 output.mkdir(parents=True,exist_ok=True);chunksdir=output/'chunks';chunksdir.mkdir(exist_ok=True)
 inventory={};seen=set();paths=[]
 for p in sorted(root.rglob('*')):
  if p.is_symlink():raise ValueError('Symlink forbidden')
  if p.is_dir():continue
  if not p.is_file():raise ValueError('Special file forbidden')
  name=check_path(p.relative_to(root).as_posix());key=name.lower()
  if key in seen:raise ValueError('Windows case collision')
  seen.add(key);inventory[name]=record(p);paths.append((p,name))
 if exe not in inventory:raise ValueError('Missing executable')
 if app=='dreamhub' and set(inventory)!={'DreamHubSetup.exe'}:raise ValueError('Unexpected DreamHub installer sidecar')
 archive=output/f'{app}-{version}-{channel}-windows-x64.zip'
 if archive.exists():raise FileExistsError('Refusing to overwrite an immutable release')
 with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
  for p,name in paths:
   info=zipfile.ZipInfo(name,date_time=(2020,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o100644<<16
   with p.open('rb') as source,z.open(info,'w',force_zip64=True) as target:
    for c in iter(lambda:source.read(1024*1024),b''):target.write(c)
 with zipfile.ZipFile(archive) as z:
  if z.testzip() is not None:raise ValueError('Corrupt archive')
  for name,expected in inventory.items():
   h=hashlib.sha256();size=0
   with z.open(name) as f:
    for b in iter(lambda:f.read(1024*1024),b''):h.update(b);size+=len(b)
   if (size,h.hexdigest())!=(expected['bytes'],expected['sha256']):raise ValueError('Payload changed while packaging')
 chunks=[]
 with archive.open('rb') as f:
  for b in iter(lambda:f.read(CHUNK),b''):
   h=hashlib.sha256(b).hexdigest();p=chunksdir/(h+'.bin')
   if not p.exists():p.write_bytes(b)
   elif record(p)!={'bytes':len(b),'sha256':h}:raise ValueError('Existing chunk corrupted')
   chunks.append({'bytes':len(b),'sha256':h})
 data={'app':app,'version':version,'display_version':display,'channel':channel,'platform':'windows-x86_64','executable':exe,**record(archive),'expanded_bytes':sum(x['bytes'] for x in inventory.values()),'chunks':chunks,'files':inventory}
 (output/f'{app}-{version}-{channel}.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n');print(f'Package {archive.name}: {data["bytes"]} bytes, {len(chunks)} verified chunks')
 return data

def sign_index(out,items,seq,key,valid_days):
 out=out.resolve();key=key.resolve();
 if out==key or out in key.parents:raise ValueError('Signing key may not be in distributable assets')
 if not 1<=valid_days<=31 or seq<=0:raise ValueError('Invalid sequence/expiration')
 rows=[]
 for metadata in items:
  row=json.loads(metadata.read_text());app,version,channel=row['app'],row['version'],row['channel']
  if app not in APPS or channel not in ('stable','beta') or not re.fullmatch(r'(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)(?:-[a-zA-Z0-9.-]+)?',version):raise ValueError('Invalid signed package identification')
  if app=='dreamhub' and (row.get('executable')!='DreamHubSetup.exe' or set(row.get('files',{}))!={'DreamHubSetup.exe'}):raise ValueError('DreamHub updater must be a single installer')
  archive=metadata.parent/f'{app}-{version}-{channel}-windows-x64.zip'
  if record(archive)!={'bytes':row['bytes'],'sha256':row['sha256']}:raise ValueError('Archive differs from build metadata')
  with archive.open('rb') as binary:
   for chunk in row['chunks']:
    h=chunk['sha256'];n=chunk['bytes'];p=metadata.parent/'chunks'/(h+'.bin')
    if n<=0 or n>CHUNK or not re.fullmatch(r'[0-9a-f]{64}',h) or record(p)!={'bytes':n,'sha256':h} or hashlib.sha256(binary.read(n)).hexdigest()!=h:raise ValueError('Segment differs from the actual archive')
   if binary.read(1):raise ValueError('Segments do not cover archive')
  with zipfile.ZipFile(archive) as z:
   if z.testzip() is not None or sorted(z.namelist())!=sorted(row['files']):raise ValueError('Inventory differs from archive')
   for name,f in row['files'].items():
    check_path(name);h=hashlib.sha256();size=0
    with z.open(name) as source:
     for b in iter(lambda:source.read(1024*1024),b''):size+=len(b);h.update(b)
    if (size,h.hexdigest())!=(f['bytes'],f['sha256']):raise ValueError('File differs from signed inventory')
  rows.append(row)
 now=int(time.time()); raw=json.dumps({'schema':1,'sequence':seq,'issued_at':now,'expires_at':now+valid_days*86400,'packages':rows},ensure_ascii=False,separators=(',',':')).encode()
 if len(raw)>2*1024*1024:raise ValueError('Manifest too large')
 out.mkdir(exist_ok=True,parents=True);manifest=out/'index.json';sig=out/'index.sig'
 if manifest.exists() or sig.exists():raise FileExistsError('Use a new publication staging folder; do not overwrite immutable signed files')
 manifest.write_bytes(raw)
 # OpenSSL signs raw Ed25519 bytes, never export or display private key.
 subprocess.run(['openssl','pkeyutl','-sign','-rawin','-inkey',str(key),'-in',str(manifest),'-out',str(sig)],check=True)
 if sig.stat().st_size!=64:raise ValueError('Expected Ed25519 signature')
 print(f'Signed manifest sequence {seq}, {len(rows)} package(s)')

if __name__=='__main__':
 p=argparse.ArgumentParser();sub=p.add_subparsers(dest='command',required=True)
 a=sub.add_parser('package');a.add_argument('--app',required=True);a.add_argument('--version',required=True);a.add_argument('--display',required=True);a.add_argument('--channel',default='stable');a.add_argument('--root',type=Path,required=True);a.add_argument('--exe',required=True);a.add_argument('--out',type=Path,required=True)
 s=sub.add_parser('sign');s.add_argument('--out',type=Path,required=True);s.add_argument('--package',type=Path,action='append',required=True);s.add_argument('--sequence',type=int,required=True);s.add_argument('--key',type=Path,required=True);s.add_argument('--valid-days',type=int,default=30)
 x=p.parse_args()
 if x.command=='package':package(x.app,x.version,x.display,x.channel,x.root,x.exe,x.out)
 else:sign_index(x.out,x.package,x.sequence,x.key,x.valid_days)
