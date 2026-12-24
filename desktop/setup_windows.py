"""Install the local DreamHub manager for the current Windows user, without admin rights."""
from pathlib import Path
import os, shutil, subprocess, sys
import tkinter as tk
from tkinter import messagebox

def main():
    root=tk.Tk();root.withdraw()
    if sys.platform!='win32':
        messagebox.showerror('DreamHub','Ce programme d’installation est réservé à Windows.');return
    source=Path(__file__).resolve().parent
    target=Path(os.environ['LOCALAPPDATA'])/'DreamHub'/'Manager'
    if not messagebox.askyesno('Installer DreamHub Desktop','Installer ou mettre à jour le gestionnaire DreamHub V0.87 pour cet utilisateur ?\nFerme d’abord l’ancien gestionnaire.',parent=root):return
    import socket
    with socket.socket() as sock:
        sock.settimeout(.5)
        if sock.connect_ex(('127.0.0.1',47831))==0:
            messagebox.showerror('DreamHub','Ferme le gestionnaire déjà ouvert, puis relance cette installation.');return
    target.mkdir(parents=True,exist_ok=True)
    for name in ('dreamhub.py','updates.py','pairing.py','catalog.json','README.txt','START-DREAMHUB.bat','icon-192.png','setup_windows.py','INSTALL-DREAMHUB.bat') + tuple(f.name for f in source.glob('dream*.png')) + ('medialoot.png','shotmaker.png','pvp.png','evolution.png'):
        if (source/name).resolve()!=(target/name).resolve():shutil.copy2(source/name,target/name)
    if messagebox.askyesno('Démarrage automatique','Lancer le gestionnaire DreamHub automatiquement à chaque ouverture de session Windows ?',parent=root):
        startup=Path(os.environ['APPDATA'])/'Microsoft'/'Windows'/'Start Menu'/'Programs'/'Startup'
        startup.mkdir(parents=True,exist_ok=True)
        python=Path(sys.executable)
        pythonw=python.with_name('pythonw.exe')
        exe=pythonw if pythonw.exists() else python
        (startup/'DreamHub-Manager.cmd').write_text('@echo off\r\nstart "" "'+str(exe)+'" "'+str(target/'dreamhub.py')+'"\r\n',encoding='utf-8')
    else:
        (Path(os.environ['APPDATA'])/'Microsoft'/'Windows'/'Start Menu'/'Programs'/'Startup'/'DreamHub-Manager.cmd').unlink(missing_ok=True)
    subprocess.Popen([sys.executable,str(target/'dreamhub.py')],cwd=target)
    root.destroy()

if __name__=='__main__':main()
