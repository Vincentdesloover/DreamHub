from pathlib import Path, PurePosixPath
import json, os, re, shutil, stat, subprocess, sys, tempfile, threading, time, webbrowser, zipfile, functools
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
import secrets, hmac, queue, urllib.request, urllib.parse
from http.server import BaseHTTPRequestHandler
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

BASE = Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'DreamHub'
APPS, ARCHIVE = BASE/'Apps', BASE/'Archives'
STATE = BASE/'installed.json'
for p in (APPS, ARCHIVE): p.mkdir(parents=True, exist_ok=True)
CATALOG = Path(__file__).with_name('catalog.json')
TOKEN_FILE=BASE/'connection-token.txt'
def get_token():
    if TOKEN_FILE.exists():
        token=TOKEN_FILE.read_text(encoding='utf-8').strip()
        if len(token)>=32:return token
    token=secrets.token_urlsafe(32);TOKEN_FILE.write_text(token,encoding='utf-8');return token

def newer(a,b):
    try:
        x=tuple(map(int,a.lstrip('vV').split('.')));y=tuple(map(int,b.lstrip('vV').split('.')));n=max(len(x),len(y));return x+(0,)*(n-len(x))>y+(0,)*(n-len(y))
    except (ValueError,AttributeError):return False

class BridgeHandler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,status,data):
        body=json.dumps(data,ensure_ascii=False).encode('utf-8');self.send_response(status);self.cors();self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    def cors(self):
        origin=self.headers.get('Origin','')
        if origin.startswith('https://') or origin.startswith('http://localhost:') or origin.startswith('http://127.0.0.1:'):
            self.send_header('Access-Control-Allow-Origin',origin);self.send_header('Vary','Origin')
        self.send_header('Access-Control-Allow-Methods','GET, POST, OPTIONS');self.send_header('Access-Control-Allow-Headers','Content-Type, X-DreamHub-Token');self.send_header('Access-Control-Allow-Private-Network','true')
    def do_OPTIONS(self):
        self.send_response(204);self.cors();self.end_headers()
    def authorized(self):
        if self.headers.get('Host')!='127.0.0.1:47831' or not hmac.compare_digest(self.headers.get('X-DreamHub-Token','').encode('utf-8'),self.server.hub.token.encode('utf-8')):
            self.reply(403,{'error':'Connexion refusée'});return False
        return True
    def do_GET(self):
        if not self.authorized():return
        if self.path!='/state':self.reply(404,{});return
        self.reply(200,self.server.hub.snapshot)
    def do_POST(self):
        if not self.authorized():return
        if self.path!='/action':self.reply(404,{});return
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=8192:raise ValueError()
            d=json.loads(self.rfile.read(n));k=d['id'];op=d['op']
            if not isinstance(k,str) or not re.fullmatch(r'[a-z0-9-]{1,120}',k) or op not in ('install','launch','uninstall'):raise ValueError()
            for field in ('download','version'):
                if not isinstance(d.get(field,''),str):raise ValueError()
            self.server.hub.requests.put_nowait(d)
        except (ValueError,KeyError,TypeError,queue.Full):self.reply(400,{'error':'Requête invalide ou opération en cours'});return
        self.reply(202,{'accepted':True})


def extract_safe(source, dest):
    with zipfile.ZipFile(source) as z:
        items=z.infolist()
        if len(items)>100000 or sum(x.file_size for x in items)>20*1024**3: raise ValueError('Archive trop volumineuse.')
        seen=set()
        for item in items:
            name=item.filename.replace('\\','/'); p=PurePosixPath(name)
            if p.is_absolute() or not p.parts or any(x in ('..','.') or ':' in x or x.rstrip(' .')!=x or x.split('.')[0].upper() in {'CON','PRN','AUX','NUL',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))} for x in p.parts) or stat.S_ISLNK(item.external_attr>>16): raise ValueError('Chemin interdit dans le ZIP : '+name)
            key=str(p).casefold()
            if key in seen: raise ValueError('Chemin en double : '+name)
            seen.add(key)
            out=dest.joinpath(*p.parts)
            if not out.resolve().is_relative_to(dest.resolve()): raise ValueError('Chemin hors installation.')
            if item.is_dir() or name.endswith('/'): out.mkdir(parents=True,exist_ok=True)
            else:
                out.parent.mkdir(parents=True,exist_ok=True)
                with z.open(item) as f, out.open('xb') as g: shutil.copyfileobj(f,g)

def load_state():
    if not STATE.exists(): return {}
    return json.loads(STATE.read_text(encoding='utf-8'))

def save_state(data):
    temp=STATE.with_suffix('.tmp'); temp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8'); os.replace(temp,STATE)

def archive_path(appid):
    return ARCHIVE/(appid+'-'+str(time.time_ns()))

def find_entry(root):
    files=[p for p in root.rglob('*') if p.is_file() and not any(x in ('node_modules','.git','__pycache__','venv','.venv') for x in p.relative_to(root).parts)]
    priority=['start-windows.bat','start-windows.cmd','start.bat','start.py','index.html']
    for name in priority:
        found=sorted((p for p in files if p.name.lower()==name),key=lambda x:len(x.parts))
        if found: return found[0]
    exes=[p for p in files if p.suffix.lower()=='.exe']
    return exes[0] if len(exes)==1 else None

class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self,*args): pass

class Hub:
    def __init__(self,root):
        self.root=root;self.catalog=json.loads(CATALOG.read_text(encoding='utf-8'));self.state=load_state();self.servers={};self.processes={};self.busy=False;self.bridge_busy=False;self.token=get_token();self.requests=queue.Queue(maxsize=1);self.completed=queue.Queue();self.snapshot={};self.bridge=None
        root.title('DreamHub Desktop 0.3');root.geometry('1050x690');root.minsize(790,580);root.configure(bg='#15171c');root.protocol('WM_DELETE_WINDOW',self.close)
        self.style=ttk.Style();self.style.theme_use('clam');self.style.configure('TButton',background='#343743',foreground='#f0f1f5',padding=(11,7),borderwidth=0,font=('Segoe UI',10));self.style.map('TButton',background=[('active','#474b5a')]);self.style.configure('Accent.TButton',background='#b0a0ff',foreground='#17132a');self.style.map('Accent.TButton',background=[('active','#c4b9ff')]);self.style.configure('TScrollbar',background='#343743',troughcolor='#15171c',borderwidth=0)
        sidebar=tk.Frame(root,bg='#111318',width=218);sidebar.pack(side='left',fill='y');sidebar.pack_propagate(False)
        self.label(sidebar,'DreamHub',22,'#f5f5fa',True,bg='#111318').pack(anchor='w',padx=20,pady=(28,0));self.label(sidebar,'DESKTOP · V0.3',9,'#a49bc7',bg='#111318').pack(anchor='w',padx=21,pady=(3,32));self.label(sidebar,'GESTION LOCALE',9,'#888d9c',True,bg='#111318').pack(anchor='w',padx=20,pady=8)
        ttk.Button(sidebar,text='Toutes les applications',command=lambda:self.set_filter(False)).pack(fill='x',padx=12,pady=4);ttk.Button(sidebar,text='Applications installées',command=lambda:self.set_filter(True)).pack(fill='x',padx=12,pady=4);ttk.Button(sidebar,text='Ajouter une application',command=self.add_app).pack(fill='x',padx=12,pady=4);ttk.Button(sidebar,text='Copier le code de connexion',command=self.copy_token).pack(fill='x',padx=12,pady=4);ttk.Button(sidebar,text='Dossier des archives',command=lambda:self.open_folder(ARCHIVE)).pack(side='bottom',fill='x',padx=12,pady=17)
        main=tk.Frame(root,bg='#15171c');main.pack(side='left',fill='both',expand=True,padx=28,pady=22)
        self.label(main,'Applications',29,'#f4f5f7',True).pack(anchor='w');self.label(main,'Installe, lance et retire tes applications depuis leurs archives ZIP.',11,'#a4a9b6').pack(anchor='w',pady=(2,19))
        self.status=tk.StringVar(value='Prêt');self.label(main,'',10,'#aaa4cf',textvariable=self.status).pack(side='bottom',anchor='w',pady=8)
        content=tk.Frame(main,bg='#15171c');content.pack(fill='both',expand=True);self.canvas=tk.Canvas(content,bg='#15171c',highlightthickness=0);self.canvas.pack(side='left',fill='both',expand=True);scroll=ttk.Scrollbar(content,orient='vertical',command=self.canvas.yview);scroll.pack(side='right',fill='y');self.canvas.configure(yscrollcommand=scroll.set);self.cards=tk.Frame(self.canvas,bg='#15171c');self.window=self.canvas.create_window((0,0),window=self.cards,anchor='nw');self.cards.bind('<Configure>',lambda e:self.canvas.configure(scrollregion=self.canvas.bbox('all')));self.canvas.bind('<Configure>',lambda e:self.canvas.itemconfigure(self.window,width=e.width));root.bind_all('<MouseWheel>',lambda e:self.canvas.yview_scroll(int(-e.delta/120),'units'));self.only=False;self.render();self.start_bridge();self.tick()
    def copy_token(self):
        self.root.clipboard_clear();self.root.clipboard_append(self.token);self.status.set('Code copié. Colle-le dans DreamHub web (sur ton propre site uniquement).')
    def start_bridge(self):
        try:
            self.bridge=ThreadingHTTPServer(('127.0.0.1',47831),BridgeHandler);self.bridge.hub=self;threading.Thread(target=self.bridge.serve_forever,daemon=True).start()
        except OSError:self.status.set('Connexion web indisponible : port 47831 occupé.')
    def tick(self):
        try:callback=self.completed.get_nowait()
        except queue.Empty:callback=None
        if callback:callback()
        self.snapshot={'installed':{k:v for k,v in self.state.items() if (APPS/k).is_dir()},'busy':self.busy or self.bridge_busy,'status':self.status.get()}
        if not self.busy and not self.bridge_busy:
            try:d=self.requests.get_nowait()
            except queue.Empty:d=None
            if d:
                self.bridge_busy=True;self.snapshot={**self.snapshot,'busy':True}
                try:
                    k=d['id'];a=next((a for a in self.catalog if a['id']==k),None) or self.state.get(k,{}).get('app')
                    if not a:raise ValueError('Application inconnue du gestionnaire.')
                    self.root.lift();self.root.focus_force()
                    if d['op']=='install':
                        a={**a,'download':d.get('download',''),'version':d.get('version','')};self.install(a)
                    elif d['op']=='launch' and k in self.state:
                        if messagebox.askyesno('DreamHub web','Ouvrir '+a['name']+' ?'):self.launch(k)
                    elif d['op']=='uninstall' and k in self.state:self.uninstall(k)
                except Exception as e:self.status.set(str(e));messagebox.showerror('DreamHub',str(e))
                finally:self.bridge_busy=False
        self.root.after(300,self.tick)
    def label(self,parent,text,size,color,bold=False,bg='#15171c',**kw):return tk.Label(parent,text=text,fg=color,bg=bg,font=('Segoe UI',size,'bold' if bold else 'normal'),**kw)
    def set_filter(self,value):self.only=value;self.render()
    def render(self):
        for w in self.cards.winfo_children():w.destroy()
        catalog=self.catalog+[v['app'] for k,v in self.state.items() if k not in {a['id'] for a in self.catalog} and 'app' in v]
        for a in catalog:
            k=a['id'];record=self.state.get(k);installed=bool(record and (APPS/k).is_dir());
            if self.only and not installed:continue
            panel=tk.Frame(self.cards,bg='#20232a',highlightbackground='#353945',highlightthickness=1);panel.pack(fill='x',pady=(0,12));head=tk.Frame(panel,bg='#20232a');head.pack(fill='x',padx=15,pady=(12,0));self.label(head,a['initials'],17,a['color'],True,bg='#17191f',width=3,height=2).pack(side='left',padx=(0,12));names=tk.Frame(head,bg='#20232a');names.pack(side='left');self.label(names,a['name'],16,'#f0f1f5',True,bg='#20232a').pack(anchor='w');self.label(names,('Installée · '+record.get('version','ZIP')) if installed else 'Non installée',10,'#75d2b8' if installed else '#a4a9b6',bg='#20232a').pack(anchor='w');self.label(panel,('Dernière version : V'+a['version']) if a.get('version') else 'Dernière version : non renseignée',10,'#e1ddf4',bg='#20232a').pack(anchor='w',padx=15,pady=(8,0));self.label(panel,a['description'],10,'#a4a9b6',bg='#20232a',wraplength=610,justify='left').pack(anchor='w',padx=15,pady=8);row=tk.Frame(panel,bg='#20232a');row.pack(fill='x',padx=15,pady=(0,13))
            if installed:
                ttk.Button(row,text='Ouvrir',style='Accent.TButton',command=lambda k=k:self.launch(k)).pack(side='left',padx=(0,6));ttk.Button(row,text='Mettre à jour (ZIP)',command=lambda a=a:self.install(a)).pack(side='left',padx=3);ttk.Button(row,text='Désinstaller',command=lambda k=k:self.uninstall(k)).pack(side='left',padx=3);ttk.Button(row,text='Dossier',command=lambda k=k:self.open_folder(APPS/k)).pack(side='right')
            else:ttk.Button(row,text='Installer',style='Accent.TButton',command=lambda a=a:self.install(a)).pack(side='left')
            if a.get('url'):ttk.Button(row,text='Version web',command=lambda a=a:webbrowser.open(a['url'])).pack(side='right',padx=5)
    def add_app(self):
        if self.busy:return
        name=simpledialog.askstring('Nouvelle application','Nom de l’application :',parent=self.root)
        if not name or not name.strip():return
        name=name.strip();k='custom-'+re.sub(r'[^a-z0-9]+','-',name.lower()).strip('-')+'-'+str(time.time_ns())
        a={'id':k,'name':name,'initials':name[:2].upper(),'color':'#a998ff','description':'Application personnalisée','url':''};self.install(a)
    def install(self,a):
        if self.busy:return
        url=a.get('download','');parsed=urllib.parse.urlparse(url);remote=parsed.scheme=='https' and bool(parsed.netloc)
        use_remote=False
        if remote:
            answer=messagebox.askyesnocancel('Installation '+a['name'],'Télécharger et installer cette archive ?\n'+url+'\n\nOui : télécharger · Non : choisir un ZIP local')
            if answer is None:return
            use_remote=answer
        filename='' if use_remote else filedialog.askopenfilename(title='Sélectionner une archive fiable de '+a['name'],filetypes=[('Archive ZIP','*.zip')])
        if not use_remote and not filename:return
        if not use_remote and not messagebox.askyesno('Installation','Installer ce ZIP ? Utilise uniquement une archive provenant d’une source fiable. Les anciennes versions seront archivées.'):return
        k=a['id'];target=APPS/k;stage=Path(tempfile.mkdtemp(prefix='stage-',dir=BASE));self.busy=True;self.status.set('Installation de '+a['name']+'…')
        def worker():
            tmp=None
            try:
                source=filename
                if use_remote:
                    fd,tmp=tempfile.mkstemp(suffix='.zip',dir=BASE);os.close(fd)
                    req=urllib.request.Request(url,headers={'User-Agent':'DreamHub/0.3'})
                    with urllib.request.urlopen(req,timeout=30) as r,open(tmp,'wb') as f:
                        if urllib.parse.urlparse(r.geturl()).scheme!='https':raise ValueError('Redirection non HTTPS refusée.')
                        total=0
                        while True:
                            chunk=r.read(1024*1024)
                            if not chunk:break
                            total+=len(chunk)
                            if total>4*1024**3:raise ValueError('Téléchargement trop volumineux.')
                            f.write(chunk)
                    source=tmp
                extract_safe(source,stage)
            except Exception as exc:self.completed.put(lambda msg=str(exc):self.fail_install(stage,msg));return
            finally:
                if tmp:Path(tmp).unlink(missing_ok=True)
            display_name=urllib.parse.unquote(Path(parsed.path).name) if use_remote else filename
            self.completed.put(lambda:self.finish_install(a,display_name,stage,target,a.get('version','') if use_remote else ''))
        threading.Thread(target=worker,daemon=True).start()
    def fail_install(self,stage,msg):
        shutil.rmtree(stage,ignore_errors=True);self.busy=False;self.status.set('Installation annulée');messagebox.showerror('Erreur',msg)
    def finish_install(self,a,filename,stage,target,remote_version=''):
        k=a['id'];backup=None;new_moved=False;old=self.state.copy()
        try:
            entry=find_entry(stage)
            if not entry:
                selected=filedialog.askopenfilename(title='Choisir le fichier de lancement dans le dossier extrait',initialdir=stage,filetypes=[('Programmes et pages','*.exe *.bat *.cmd *.py *.html'),('Tous les fichiers','*.*')]);entry=Path(selected) if selected else None
            if not entry or not entry.resolve().is_relative_to(stage.resolve()) or entry.suffix.lower() not in ('.exe','.bat','.cmd','.py','.html','.htm'):raise ValueError('Aucun fichier de lancement valide sélectionné.')
            rel=str(entry.relative_to(stage));self.stop_app(k)
            if target.exists():backup=archive_path(k);target.rename(backup)
            stage.rename(target);new_moved=True;version=Path(filename).stem;match=re.search(r'(?i)v(\d+(?:\.\d+)+)',version);version=remote_version or (match.group(1) if match else version)
            self.state[k]={'app':a,'entry':rel,'version':version};save_state(self.state);self.status.set(a['name']+' installée.');self.busy=False;self.render()
        except Exception as e:
            self.state=old
            if new_moved and target.exists():shutil.rmtree(target,ignore_errors=True)
            if backup and backup.exists() and not target.exists():backup.rename(target)
            self.fail_install(stage,str(e))
    def stop_app(self,k):
        if k in self.servers:self.servers.pop(k).shutdown()
        p=self.processes.get(k)
        if p and p.poll() is None:raise ValueError('Ferme d’abord l’application avant de modifier son installation.')
    def launch(self,k):
        try:
            directory=APPS/k;entry=(directory/self.state[k]['entry']).resolve()
            if not entry.is_relative_to(directory.resolve()) or not entry.is_file():raise ValueError('Fichier de lancement introuvable.')
            suffix=entry.suffix.lower()
            if suffix in ('.html','.htm'):
                if k not in self.servers:
                    server=ThreadingHTTPServer(('127.0.0.1',0),functools.partial(QuietHandler,directory=str(entry.parent)));self.servers[k]=server;threading.Thread(target=server.serve_forever,daemon=True).start()
                from urllib.parse import quote
                webbrowser.open(f'http://127.0.0.1:{self.servers[k].server_port}/'+quote(entry.name))
            else:
                p=self.processes.get(k)
                if p and p.poll() is None:raise ValueError('Application déjà lancée.')
                if suffix=='.py':cmd=[sys.executable,str(entry)]
                elif suffix in ('.bat','.cmd'):cmd=[os.environ.get('COMSPEC','cmd.exe'),'/d','/c',str(entry)]
                elif suffix=='.exe':cmd=[str(entry)]
                else:raise ValueError('Format de lancement non pris en charge.')
                self.processes[k]=subprocess.Popen(cmd,cwd=entry.parent)
            self.status.set('Application lancée.')
        except Exception as e:messagebox.showerror('Lancement',str(e))
    def uninstall(self,k):
        if self.busy:return
        if not messagebox.askyesno('Désinstaller','Retirer cette application ? Son dossier complet sera déplacé dans Archives pour préserver les fichiers et projets éventuels.'):return
        target=APPS/k;backup=archive_path(k);old=self.state.copy()
        try:
            self.stop_app(k);target.rename(backup);del self.state[k];save_state(self.state);self.status.set('Application désinstallée et dossier archivé.');self.render()
        except Exception as e:
            self.state=old
            if backup.exists() and not target.exists():backup.rename(target)
            messagebox.showerror('Désinstallation',str(e))
    def open_folder(self,p):
        if sys.platform=='win32':os.startfile(str(p))
        else:webbrowser.open(p.as_uri())
    def close(self):
        if self.busy:messagebox.showinfo('Installation','Attends la fin de l’extraction avant de fermer.');return
        if self.bridge:self.bridge.shutdown();self.bridge.server_close()
        for server in self.servers.values():server.shutdown()
        self.root.destroy()

if __name__=='__main__':
    root=tk.Tk();Hub(root);root.mainloop()
