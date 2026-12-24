from pathlib import Path, PurePosixPath
import json, os, re, shutil, stat, subprocess, sys, tempfile, threading, time, webbrowser, zipfile, functools
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
import secrets, hmac, queue, urllib.request, urllib.parse
import updates
from pairing import Pairing, trusted_request, ORIGIN, HOST
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

BASE = Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'DreamHub'
APPS, ARCHIVE = BASE/'Apps', BASE/'Archives'
STATE = BASE/'installed.json'
for p in (APPS, ARCHIVE): p.mkdir(parents=True, exist_ok=True)
CATALOG = Path(__file__).with_name('catalog.json')
TOKEN_FILE=BASE/'connection-token.txt'
PREFS=BASE/'settings.json'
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
        if self.trusted():
            self.send_header('Access-Control-Allow-Origin',ORIGIN);self.send_header('Vary','Origin')
            self.send_header('Access-Control-Allow-Methods','GET, POST, OPTIONS')
            self.send_header('Access-Control-Allow-Headers','Content-Type, X-DreamHub-Token, X-DreamHub-Pair')
            self.send_header('Access-Control-Allow-Private-Network','true')
    def trusted(self):
        return trusted_request(self.headers.get('Host'),self.headers.get('Origin'))
    def do_OPTIONS(self):
        if not self.trusted():self.reply(403,{'error':'Origine refusée'});return
        self.send_response(204);self.cors();self.end_headers()
    def authorized(self):
        if not self.trusted() or not hmac.compare_digest(self.headers.get('X-DreamHub-Token','').encode('utf-8'),self.server.hub.token.encode('utf-8')):
            self.reply(403,{'error':'Connexion refusée'});return False
        return True
    def read_json(self):
        n=int(self.headers.get('Content-Length','0'))
        if not 0<n<=8192 or self.headers.get('Content-Type','').split(';')[0].strip()!='application/json':raise ValueError()
        d=json.loads(self.rfile.read(n))
        if not isinstance(d,dict):raise ValueError()
        return d
    def do_GET(self):
        if self.path=='/hello':
            if not self.trusted() or self.headers.get('X-DreamHub-Pair')!='1':self.reply(403,{'error':'Origine refusée'});return
            self.reply(200,{'agent':'DreamHub','version':'0.87','pairing':True});return
        if not self.authorized():return
        if self.path!='/state':self.reply(404,{});return
        self.reply(200,self.server.hub.snapshot)
    def do_POST(self):
        hub=self.server.hub
        if self.path in ('/pair/request','/pair/status'):
            if not self.trusted() or self.headers.get('X-DreamHub-Pair')!='1':self.reply(403,{'error':'Origine refusée'});return
            try:d=self.read_json()
            except (ValueError,TypeError):self.reply(400,{'error':'Requête invalide'});return
            if self.path=='/pair/request':
                challenge=hub.pairing.request()
                if not challenge:self.reply(429,{'error':'Une autorisation est déjà en cours'});return
                self.reply(200,{'challenge':challenge});return
            challenge=d.get('challenge')
            if not isinstance(challenge,str) or not re.fullmatch(r'[A-Za-z0-9_-]{43}',challenge):self.reply(400,{'error':'Demande invalide'});return
            self.reply(200,hub.pairing.status(challenge,hub.token));return
        if not self.authorized():return
        if self.path!='/action':self.reply(404,{});return
        try:
            d=self.read_json();k=d['id'];op=d['op']
            if not isinstance(k,str) or not re.fullmatch(r'[a-z0-9-]{1,120}',k) or op not in ('install','launch','uninstall','update_all'):raise ValueError()
            if op=='update_all':
                if k!='all':raise ValueError()
            elif not any(a['id']==k and a.get('kind')=='desktop' for a in hub.catalog):raise ValueError()
            if hub.busy or hub.bridge_busy or hub.pending_install:raise ValueError()
            hub.requests.put_nowait({'id':k,'op':op})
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
        self.root=root;self.catalog=json.loads(CATALOG.read_text(encoding='utf-8'));self.state=load_state();self.servers={};self.processes={};self.busy=False;self.bridge_busy=False;self.token=get_token();self.pairing=Pairing();self.pair_prompt=False;self.pending_install=None;self.requests=queue.Queue(maxsize=1);self.completed=queue.Queue();self.snapshot={};self.bridge=None;self.metadata={};self.github_token='';self.checking_versions=False;self.last_check=0
        try:self.auto=bool(json.loads(PREFS.read_text(encoding='utf-8')).get('auto',True))
        except (OSError,ValueError,TypeError):self.auto=True
        self.expanded=set()
        self.icons={}
        self.favorite_file=BASE/'favorites.json'
        try:self.favorites=set(json.loads(self.favorite_file.read_text(encoding='utf-8')))
        except (OSError,ValueError,TypeError):self.favorites=set()
        root.title('DreamHub Desktop 0.86');root.geometry('1050x690');root.minsize(790,580);root.configure(bg='#15171c');root.protocol('WM_DELETE_WINDOW',self.close)
        self.style=ttk.Style();self.style.theme_use('clam');self.style.configure('TButton',background='#343743',foreground='#f0f1f5',padding=(11,7),borderwidth=0,font=('Segoe UI',10));self.style.map('TButton',background=[('active','#474b5a')]);self.style.configure('Accent.TButton',background='#b0a0ff',foreground='#17132a');self.style.map('Accent.TButton',background=[('active','#c4b9ff')]);self.style.configure('TScrollbar',background='#343743',troughcolor='#15171c',borderwidth=0)
        sidebar=tk.Frame(root,bg='#111318',width=218);sidebar.pack(side='left',fill='y');sidebar.pack_propagate(False)
        self.label(sidebar,'DreamHub',22,'#f5f5fa',True,bg='#111318').pack(anchor='w',padx=20,pady=(28,0));self.label(sidebar,'DESKTOP · V0.87',9,'#a49bc7',bg='#111318').pack(anchor='w',padx=21,pady=(3,32));self.label(sidebar,'GESTION LOCALE',9,'#888d9c',True,bg='#111318').pack(anchor='w',padx=20,pady=8)
        ttk.Button(sidebar,text='Toutes les applications',command=lambda:self.set_filter(False)).pack(fill='x',padx=12,pady=4);ttk.Button(sidebar,text='★  Favoris',command=lambda:self.set_filter('favorites')).pack(fill='x',padx=12,pady=4);ttk.Button(sidebar,text='Applications installées',command=lambda:self.set_filter(True)).pack(fill='x',padx=12,pady=4);ttk.Button(sidebar,text='Afficher / masquer les prototypes',command=self.toggle_dev).pack(fill='x',padx=12,pady=4);ttk.Button(sidebar,text='Vérifier les versions',command=self.check_versions).pack(fill='x',padx=12,pady=4);ttk.Button(sidebar,text='Tout mettre à jour',command=self.update_all).pack(fill='x',padx=12,pady=4);ttk.Button(sidebar,text='Paramètres',command=self.settings).pack(fill='x',padx=12,pady=4);ttk.Button(sidebar,text='Ouvrir DreamHub web',command=lambda:webbrowser.open(ORIGIN)).pack(fill='x',padx=12,pady=4);ttk.Button(sidebar,text='Révoquer les connexions',command=self.revoke_connections).pack(fill='x',padx=12,pady=4);ttk.Button(sidebar,text='Dossier des archives',command=lambda:self.open_folder(ARCHIVE)).pack(side='bottom',fill='x',padx=12,pady=17)
        main=tk.Frame(root,bg='#15171c');main.pack(side='left',fill='both',expand=True,padx=28,pady=22)
        self.label(main,'Applications',29,'#f4f5f7',True).pack(anchor='w');
        categorybar=tk.Frame(main,bg='#15171c');categorybar.pack(fill='x',pady=(8,0));self.label(categorybar,'Catégorie',11,'#a4a9b6').pack(side='left',padx=(0,8));self.category_var=tk.StringVar(value='Toutes');selector=ttk.Combobox(categorybar,textvariable=self.category_var,values=('Toutes','Image','Vidéo','Animation','Audio','Jeux vidéo','Documents','Web & SEO','Utilitaires','Autres'),state='readonly',width=20);selector.pack(side='left');selector.bind('<<ComboboxSelected>>',lambda e:self.select_category())
        self.label(main,'Ouvre tes outils web et gère les packages Windows de confiance.',11,'#a4a9b6').pack(anchor='w',pady=(2,19))
        self.status=tk.StringVar(value='Prêt');self.label(main,'',10,'#aaa4cf',textvariable=self.status).pack(side='bottom',anchor='w',pady=8)
        content=tk.Frame(main,bg='#15171c');content.pack(fill='both',expand=True);self.canvas=tk.Canvas(content,bg='#15171c',highlightthickness=0);self.canvas.pack(side='left',fill='both',expand=True);scroll=ttk.Scrollbar(content,orient='vertical',command=self.canvas.yview);scroll.pack(side='right',fill='y');self.canvas.configure(yscrollcommand=scroll.set);self.cards=tk.Frame(self.canvas,bg='#15171c');self.window=self.canvas.create_window((0,0),window=self.cards,anchor='nw');self.cards.bind('<Configure>',lambda e:self.canvas.configure(scrollregion=self.canvas.bbox('all')));self.canvas.bind('<Configure>',lambda e:self.canvas.itemconfigure(self.window,width=e.width));root.bind_all('<MouseWheel>',lambda e:self.canvas.yview_scroll(int(-e.delta/120),'units'));self.only=False;self.hide_dev=False;self.category_filter='';self.render();self.start_bridge();self.tick();self.root.after(500,self.check_versions)
    def revoke_connections(self):
        if not messagebox.askyesno('Sécurité','Révoquer les autorisations de connexion au navigateur ?'):
            return
        token=secrets.token_urlsafe(32)
        TOKEN_FILE.write_text(token,encoding='utf-8');self.token=token;self.pairing.clear()
        self.status.set('Connexions révoquées. Une nouvelle autorisation sera nécessaire.')
    def start_bridge(self):
        try:
            self.bridge=ThreadingHTTPServer(('127.0.0.1',47831),BridgeHandler);self.bridge.hub=self;threading.Thread(target=self.bridge.serve_forever,daemon=True).start()
        except OSError:self.status.set('Connexion web indisponible : port 47831 occupé.')
    def tick(self):
        challenge=self.pairing.next_prompt() if not self.pair_prompt else None
        if challenge:
            self.pair_prompt=True
            try:
                self.root.lift();self.root.focus_force()
                approved=messagebox.askyesno('Autoriser DreamHub','Autoriser https://dreamhub.animyou.workers.dev à gérer les applications Windows de ce PC ?\n\nLa connexion sera mémorisée dans ce navigateur. Tu peux la révoquer dans le gestionnaire.',parent=self.root,default='no')
                self.pairing.decide(challenge,approved)
            finally:self.pair_prompt=False
        try:callback=self.completed.get_nowait()
        except queue.Empty:callback=None
        if callback:callback()
        self.snapshot={'installed':{k:v for k,v in self.state.items() if k in {a['id'] for a in self.catalog} and (APPS/k).is_dir()},'busy':self.busy or self.bridge_busy or bool(self.pending_install),'status':self.status.get(),'catalog':updates.public_metadata(self.metadata),'autoUpdate':self.auto,'agentVersion':'0.87'}
        if not self.busy and not self.bridge_busy:
            try:d=self.requests.get_nowait()
            except queue.Empty:d=None
            if d:
                self.bridge_busy=True;self.snapshot={**self.snapshot,'busy':True}
                try:
                    k=d['id']
                    if d['op']=='update_all':
                        self.update_all();a=None
                    else:a=next((a for a in self.catalog if a['id']==k),None)
                    if d['op']!='update_all' and not a:raise ValueError('Application inconnue du gestionnaire.')
                    if d['op']!='update_all':self.root.lift();self.root.focus_force()
                    if d['op']=='install':
                        if a.get('kind')!='desktop' or a.get('manualInstall'):raise ValueError('Cette application ne dispose pas d’une installation Windows gérée par DreamHub.')
                        self.install_from_web(a)
                    elif d['op']=='launch' and k in self.state:
                        self.launch(k)
                    elif d['op']=='uninstall' and k in self.state:self.uninstall(k)
                except Exception as e:self.status.set(str(e));messagebox.showerror('DreamHub',str(e))
                finally:self.bridge_busy=False
        if time.monotonic()-self.last_check>300 and not self.checking_versions:self.check_versions()
        self.root.after(300,self.tick)
    def label(self,parent,text,size,color,bold=False,bg='#15171c',**kw):return tk.Label(parent,text=text,fg=color,bg=bg,font=('Segoe UI',size,'bold' if bold else 'normal'),**kw)
    def set_filter(self,value):self.only=value;self.render()
    def toggle_dev(self):
        self.hide_dev=not self.hide_dev;self.render()
    def select_category(self):
        value=self.category_var.get();self.category_filter='' if value=='Toutes' else value;self.render()
    def toggle_favorite(self,k):
        self.favorites.symmetric_difference_update({k})
        self.favorite_file.write_text(json.dumps(sorted(self.favorites)),encoding='utf-8')
        self.render()

    def toggle_details(self,k):
        self.expanded.symmetric_difference_update({k})
        self.render()

    def open_program(self,a,installed):
        k=a['id']
        if installed:self.launch(k)
        elif a.get('url') or a.get('projectUrl'):webbrowser.open(a.get('url') or a['projectUrl'])
        elif a.get('manualInstall') and a.get('download'):webbrowser.open(a['download'])
        else:
            self.expanded.add(k)
            self.render()

    def render(self):
        for w in self.cards.winfo_children():w.destroy()
        catalog=self.catalog
        for a in catalog:
            k=a['id'];record=self.state.get(k);installed=bool(record and (APPS/k).is_dir());pack=self.metadata.get(k,{}).get('pack');source=self.metadata.get(k,{}).get('source');a={**a,'version':(a if a.get('knownOrigin','').startswith('Version web vérifiée') or a.get('manualInstall') else source or pack or a).get('version','')};
            if self.only is True and not installed:continue
            if self.only=='favorites' and k not in self.favorites:continue
            if self.hide_dev and a.get('development') and not installed:continue
            if self.category_filter and self.category_filter not in a.get('categories',['Autres']):continue
            bg='#20232a'
            panel=tk.Frame(self.cards,bg=bg)
            panel.pack(fill='x',pady=(0,5))
            head=tk.Frame(panel,bg=bg)
            head.pack(fill='x',padx=6,pady=3)
            if k not in self.icons:
                try:self.icons[k]=tk.PhotoImage(file=str(CATALOG.with_name(k+'.png')))
                except tk.TclError:self.icons[k]=None
            style=dict(bg=bg,activebackground='#39364e',activeforeground='white',
                       relief='flat',bd=0,cursor='hand2',highlightthickness=0)
            tk.Button(head,text='−' if k in self.expanded else '+',width=3,fg='#ccd1dc',
                      font=('Segoe UI',14),command=lambda k=k:self.toggle_details(k),**style).pack(side='right')
            tk.Button(head,text='★' if k in self.favorites else '☆',width=3,
                      fg='#ffcf70' if k in self.favorites else '#ccd1dc',font=('Segoe UI Symbol',14),
                      command=lambda k=k:self.toggle_favorite(k),**style).pack(side='right')
            tk.Button(head,text='   '+a['name'],image=self.icons[k],compound='left',anchor='w',
                      fg='#f4f5f7',font=('Segoe UI',11,'bold'),
                      command=lambda a=a,i=installed:self.open_program(a,i),**style).pack(fill='x')
            if k not in self.expanded:continue
            platform={'web':'Web','android':'Android','project':'Prototype local','desktop':'Windows'}.get(a['kind'],'')
            info=platform+' · '+('V'+a['version'] if a['version'] else 'Version inconnue')
            if installed:info+=' · Installée '+record.get('version','ZIP')
            self.label(panel,info,10,'#c4b8ff',bg=bg).pack(anchor='w',padx=14)
            description=self.label(panel,a['description'],10,'#bfc4cf',bg=bg,justify='left')
            description.pack(anchor='w',padx=14,pady=(3,10))
            panel.bind('<Configure>',lambda e,d=description:d.configure(wraplength=max(180,e.width-32)))
            row=tk.Frame(panel,bg=bg)
            row.pack(fill='x',padx=12)
            if installed:
                if a['kind']=='desktop':
                    ttk.Button(row,text='Mettre à jour',command=lambda a=a,p=pack:self.install(a,pack=p)).pack(side='left',pady=8)
                ttk.Button(row,text='Restaurer',command=lambda k=k:self.restore(k)).pack(side='left',padx=4)
                ttk.Button(row,text='Dossier',command=lambda k=k:self.open_folder(APPS/k)).pack(side='right')
            elif a.get('manualInstall') and a.get('download'):
                ttk.Button(row,text='Retrouver l’installation dans mon Drive',command=lambda a=a:webbrowser.open(a['download'])).pack(side='left',pady=8)
            elif a['kind']=='desktop':
                ttk.Button(row,text='Installer Windows',style='Accent.TButton',command=lambda a=a,p=pack:self.install(a,pack=p)).pack(side='left',pady=8)

    def check_versions(self):
        if self.checking_versions:return
        self.checking_versions=True;self.last_check=time.monotonic()
        def worker():
            token=updates.credential()
            with ThreadPoolExecutor(max_workers=6) as pool:
                rows=list(pool.map(lambda a:updates.lookup(a,token),self.catalog))
            self.completed.put(lambda:self.finish_check(token,rows))
        threading.Thread(target=worker,daemon=True).start()
    def finish_check(self,token,rows):
        self.github_token=token;self.metadata={a['id']:v for a,v in zip(self.catalog,rows)};self.checking_versions=False
        self.status.set('Versions GitHub vérifiées' if token and any(rows) else 'GitHub privé : connecte GitHub CLI ou utilise un ZIP local')
        self.render()
        if self.pending_install:
            a=self.pending_install;self.pending_install=None;self.install_from_web(a)
        elif self.auto and not self.busy:self.update_all(automatic=True)
    def settings(self):
        self.auto=messagebox.askyesno('Mises à jour automatiques','Installer automatiquement les packages Windows vérifiés lorsque le logiciel est fermé ?\nLes versions précédentes sont archivées.',default='yes' if self.auto else 'no')
        PREFS.write_text(json.dumps({'auto':self.auto}),encoding='utf-8');self.status.set('Mises à jour automatiques '+('activées' if self.auto else 'désactivées'))
    def update_all(self,automatic=False):
        if self.busy:return
        for a in self.catalog:
            k=a['id'];rec=self.state.get(k);pack=self.metadata.get(k,{}).get('pack')
            if rec and pack and a.get('kind')=='desktop' and (APPS/k).is_dir() and newer(pack['version'],rec.get('version','')) and not self.running(k):
                self.install(a,pack=pack,automatic=automatic);return
        if not automatic:self.status.set('Aucune mise à jour Windows vérifiée disponible (ou application ouverte).')
    def running(self,k):
        p=self.processes.get(k)
        return k in self.servers or bool(p and p.poll() is None) or (k=='dreamstopmotion' and updates.port_busy(8765))
    def restore(self,k):
        if self.busy or self.running(k):return
        choices=sorted(ARCHIVE.glob(k+'-*.json'),reverse=True)
        if not choices:messagebox.showinfo('Restaurer','Aucune archive V0.4 disponible.');return
        chosen=filedialog.askopenfilename(title='Choisir la sauvegarde à restaurer',initialdir=ARCHIVE,filetypes=[('Métadonnées de sauvegarde','*.json')]);
        if not chosen:return
        meta=Path(chosen).resolve();target=APPS/k
        if meta not in [p.resolve() for p in choices]:return
        backup=meta.with_suffix('');old=self.state.copy();current=archive_path(k);moved=False
        try:
            record=json.loads(meta.read_text(encoding='utf-8'))
            if record.get('app',{}).get('id')!=k or not (backup/record['entry']).resolve().is_relative_to(backup.resolve()) or not (backup/record['entry']).is_file():raise ValueError('Sauvegarde invalide')
            if not messagebox.askyesno('Restaurer','Restaurer V'+record.get('version','')+' ? La version actuelle sera archivée.'):return
            if target.exists():target.rename(current);moved=True
            backup.rename(target);self.state[k]=record;save_state(self.state)
            if moved:current.with_suffix('.json').write_text(json.dumps(old[k]),encoding='utf-8')
            meta.unlink(missing_ok=True);self.render();self.status.set('Version restaurée. Désactive les mises à jour automatiques pour la conserver.');self.auto=False;PREFS.write_text(json.dumps({'auto':False}),encoding='utf-8')
        except Exception as e:
            self.state=old
            if target.exists() and not backup.exists():target.rename(backup)
            if moved and current.exists():current.rename(target)
            messagebox.showerror('Restaurer',str(e))
    def add_app(self):
        if self.busy:return
        name=simpledialog.askstring('Nouvelle application','Nom de l’application :',parent=self.root)
        if not name or not name.strip():return
        name=name.strip();k='custom-'+re.sub(r'[^a-z0-9]+','-',name.lower()).strip('-')+'-'+str(time.time_ns())
        a={'id':k,'name':name,'initials':name[:2].upper(),'color':'#a998ff','description':'Application personnalisée','url':''};self.install(a)
    def install_from_web(self,a):
        pack=self.metadata.get(a['id'],{}).get('pack')
        if pack and self.github_token:
            if self.running(a['id']):messagebox.showinfo('Installation','Ferme d’abord le logiciel.');return
            self.install(a,pack=pack,automatic=True);return
        self.status.set('Package GitHub non disponible · sélection ZIP locale')
        if self.checking_versions or not self.last_check:
            self.pending_install=a;self.status.set('Vérification du package GitHub…');self.check_versions();return
        if not messagebox.askyesno('Installation','Aucun package GitHub vérifié accessible. Connecte GitHub CLI (gh auth login), puis vérifie les versions, ou choisis un ZIP local de confiance. Choisir un ZIP maintenant ?'):return
        self.install(a)
    def install(self,a,pack=None,automatic=False):
        if self.busy or a.get('kind')!='desktop' or a.get('manualInstall'):return
        if self.running(a['id']):
            if not automatic:messagebox.showinfo('Installation','Ferme d’abord le logiciel et son serveur local.')
            return
        use_remote=bool(pack and self.github_token)
        if use_remote and not automatic:
            answer=messagebox.askyesnocancel('Installation '+a['name'],'Installer le package GitHub vérifié V'+pack['version']+' ?\nOui : télécharger · Non : choisir un ZIP local')
            if answer is None:return
            use_remote=answer
        if automatic and not use_remote:return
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
                    updates.download(a,pack,tmp,self.github_token)
                    source=tmp
                extract_safe(source,stage)
            except Exception as exc:self.completed.put(lambda msg=str(exc):self.fail_install(stage,msg));return
            finally:
                if tmp:Path(tmp).unlink(missing_ok=True)
            display_name=a.get('assetName','') if use_remote else filename
            self.completed.put(lambda:self.finish_install(a,display_name,stage,target,pack['version'] if use_remote else ''))
        threading.Thread(target=worker,daemon=True).start()
    def fail_install(self,stage,msg):
        shutil.rmtree(stage,ignore_errors=True);self.busy=False;self.status.set('Installation annulée');messagebox.showerror('Erreur',msg)
    def finish_install(self,a,filename,stage,target,remote_version=''):
        k=a['id'];backup=None;new_moved=False;old=self.state.copy()
        try:
            entry=stage/'start.py' if a['id']=='dreamstopmotion' and (stage/'start.py').is_file() else find_entry(stage)
            if not entry:
                selected=filedialog.askopenfilename(title='Choisir le fichier de lancement dans le dossier extrait',initialdir=stage,filetypes=[('Programmes et pages','*.exe *.bat *.cmd *.py *.html'),('Tous les fichiers','*.*')]);entry=Path(selected) if selected else None
            if not entry or not entry.resolve().is_relative_to(stage.resolve()) or entry.suffix.lower() not in ('.exe','.bat','.cmd','.py','.html','.htm'):raise ValueError('Aucun fichier de lancement valide sélectionné.')
            rel=str(entry.relative_to(stage));
            if self.running(k):raise ValueError('Application ouverte pendant le téléchargement.')
            self.stop_app(k)
            if target.exists():
                backup=archive_path(k);target.rename(backup)
                if k in old:backup.with_suffix('.json').write_text(json.dumps(old[k]),encoding='utf-8')
            stage.rename(target);new_moved=True;version=Path(filename).stem;match=re.search(r'(?i)v(\d+(?:\.\d+)+)',version);version=remote_version or (match.group(1) if match else version)
            self.state[k]={'app':a,'entry':rel,'version':version};save_state(self.state);self.status.set(a['name']+' installée.');self.busy=False;self.render()
        except Exception as e:
            self.state=old
            if new_moved and target.exists():shutil.rmtree(target,ignore_errors=True)
            if backup and backup.exists() and not target.exists():backup.rename(target);backup.with_suffix('.json').unlink(missing_ok=True)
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
        if self.running(k):messagebox.showinfo('Désinstallation','Ferme d’abord l’application.');return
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
    root=tk.Tk()
    try:
        icon=tk.PhotoImage(file=str(Path(__file__).with_name('icon-192.png')))
        root.iconphoto(True,icon)
    except tk.TclError:
        pass
    Hub(root);root.mainloop()
