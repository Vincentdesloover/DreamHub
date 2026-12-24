"""Private release lookup. Credentials are local and never sent to the browser."""
import hashlib, json, os, re, subprocess, urllib.request, urllib.parse, socket
API='https://api.github.com/repos/'
VERSION=re.compile(r'^\d+(?:\.\d+){1,3}$')
DIGEST=re.compile(r'^sha256:[0-9a-f]{64}$',re.I)
def credential():
    token=os.environ.get('DREAMHUB_GITHUB_TOKEN','').strip()
    if token:return token
    try:
        p=subprocess.run(['gh','auth','token','--hostname','github.com'],capture_output=True,text=True,timeout=5,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        return p.stdout.strip() if p.returncode==0 else ''
    except (OSError,subprocess.SubprocessError):return ''
def request(url,token,accept):
    if not url.startswith(API):raise ValueError('Source GitHub interdite')
    r=urllib.request.Request(url,headers={'Accept':accept,'User-Agent':'DreamHub/0.85','X-GitHub-Api-Version':'2022-11-28'})
    if token:r.add_unredirected_header('Authorization','Bearer '+token)
    return r
def read(url,token,accept='application/vnd.github+json'):
    with urllib.request.urlopen(request(url,token,accept),timeout=10) as r:
        return r.read(2*1024*1024).decode('utf-8')
def version(text,fmt):
    if fmt in ('json','jsonCompact'):
        v=json.loads(text).get('version','')
        if fmt=='jsonCompact' and isinstance(v,str) and re.fullmatch(r'0\.0\.\d{1,3}',v):v='0.'+v.split('.')[-1].zfill(3)
        return {'version':v} if isinstance(v,str) and VERSION.fullmatch(v) else None
    if fmt=='readme':
        m=re.search(r'\bV?(\d+(?:\.\d+){1,3})\b',text.splitlines()[0] if text else '',re.I)
        return {'version':m[1]} if m else None
    if fmt=='release':
        m=re.search(r"\bversion\s*:\s*['\"](\d+(?:\.\d+){1,3})['\"]",text)
        c=re.search(r"\bchannel\s*:\s*['\"]([^'\"]+)['\"]",text)
        return {'version':m[1],'channel':c[1] if c else ''} if m else None
    m=re.search(r'<title[^>]*>[^<]*?\bv?(\d+(?:\.\d+){1,3})(?:\s+(Beta|Alpha|RC))?[^<]*</title>',text,re.I)
    return {'version':m[1],'channel':m[2] or ''} if m else None
def lookup(a,token):
    out={}
    if not token or not a.get('githubRepo'):return out
    base=API+a['githubRepo']
    try:
        source=version(read(base+'/contents/'+a['sourcePath']+'?ref=main',token,'application/vnd.github.raw+json'),a['sourceFormat']) if a.get('sourcePath') and a.get('sourceFormat') else None
        if source:out['source']=source
    except Exception:pass
    if a.get('assetName'):
        try:
            d=json.loads(read(base+'/releases/latest',token))
            v=str(d.get('tag_name','')).lstrip('vV')
            if not VERSION.fullmatch(v) or d.get('draft') or d.get('prerelease'):return out
            asset=next(x for x in d.get('assets',[]) if x.get('name')==a['assetName'] and DIGEST.fullmatch(x.get('digest') or ''))
            if not isinstance(asset.get('id'),int):return out
            out['pack']={'version':v,'releasedAt':d.get('published_at',''),'assetId':asset['id'],'digest':asset['digest']}
        except Exception:pass
    return out
def public_metadata(metadata):
    return {k:{**({'source':v['source']} if 'source' in v else {}),**({'pack':{'version':v['pack']['version'],'releasedAt':v['pack']['releasedAt']}} if 'pack' in v else {})} for k,v in metadata.items()}
def download(a,pack,path,token):
    if not token or not DIGEST.fullmatch(pack.get('digest','')) or not isinstance(pack.get('assetId'),int):raise ValueError('Package vérifié indisponible')
    url=API+a['githubRepo']+'/releases/assets/'+str(pack['assetId'])
    sha=hashlib.sha256();total=0
    with urllib.request.urlopen(request(url,token,'application/octet-stream'),timeout=60) as r,open(path,'wb') as f:
        dest=urllib.parse.urlparse(r.geturl())
        if dest.scheme!='https' or not (dest.hostname=='api.github.com' or (dest.hostname or '').endswith('.githubusercontent.com')):raise ValueError('Redirection interdite')
        while True:
            chunk=r.read(1024*1024)
            if not chunk:break
            total+=len(chunk)
            if total>4*1024**3:raise ValueError('Archive trop volumineuse')
            sha.update(chunk);f.write(chunk)
    if 'sha256:'+sha.hexdigest()!=pack['digest'].lower():raise ValueError('Empreinte SHA-256 incorrecte')
def port_busy(port):
    try:
        with socket.create_connection(('127.0.0.1',port),timeout=.3):return True
    except OSError:return False
