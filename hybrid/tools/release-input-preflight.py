#!/usr/bin/env python3
"""Verify frozen, Windows-qualified Bitmap/Vector inputs and prepare byte-identical stable rows.
This tool has no signing or deployment capability. It never changes original archives.
"""
import argparse, hashlib, json, os, pathlib, shutil, tempfile, zipfile
CHUNK=20*1024*1024
INPUTS={
 "bitmap": {"archive":"7ca509cf01b34e4699cf32d437c6d1acea8364991afa51d36e0fa1f775ab3754","bytes":132356303,"exe":"Bitmap.exe","exe_sha":"3712eaf7b5c96b5e6e1e133a9ab28443d2c9409acd9273a6b891ead653bf2ae9","setup":"6669cca64ccc7a9652687fc3c8d8e000aef94f73a06d1dba118947a4299af890","proof":"bf3fdf65964bb3c8cdda38b456d327c0db6d7d3f24771abe4c515be578a91b8c","run":"52868236903"},
 "vector": {"archive":"54da17c9c74fb9daa96fe680b5242c4a419c226ba0bc3848dd1aed9b9ee18fdc","bytes":144217948,"exe":"Vector.exe","exe_sha":"79f3096c291213953d37c0de38c3cf5a4ddea56873b6be23c96079d396a92530","setup":"95be59ddc56083f1cf8bd7dfcd66144bccbdc3050543ada53ad068f7649c2bd3","proof":"f09f3ef1b96b7b90f8e22a80ba3eed3cde0796b85e454d9e34a39e5b2472b13b","run":"52868239622"},
}
LICENSES={"ATTRIBUTION.md","LICENSE-APACHE","LICENSE-MIT","NOTICE","dependency-licenses.tsv","i18n-LICENSE-APACHE","i18n-LICENSE-MIT","third-party-licenses.txt"}
def require(ok,why):
 if not ok: raise ValueError(why)
def digest(path):
 with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def verify(app,archive,proof):
 d=INPUTS[app]
 require(digest(proof)==d["proof"],app+": original proof archive mismatch")
 with zipfile.ZipFile(proof) as z:
  q=json.loads(z.read("windows-qualification.json"))
  rt=json.loads(z.read("windows-qualification-runtime.json"))
 require(q["status"]==rt["status"]=="passed" and q["actual_windows"] is True and q["production_published"] is False,app+": incomplete evidence")
 require(q["setup_sha256"]==d["setup"] and q["exe_sha256"]==d["exe_sha"] and q["workflow_run_id"]==d["run"],app+": tested identity mismatch")
 require(archive.stat().st_size==d["bytes"] and digest(archive)==d["archive"],app+": managed archive mismatch")
 files={}
 with zipfile.ZipFile(archive) as z:
  names=z.namelist()
  require(len(names)==len(set(names))==9 and set(names)==LICENSES|{d["exe"]},app+": inventory mismatch")
  for i in z.infolist():
   require(not i.is_dir() and not i.filename.startswith("/") and "/" not in i.filename,app+": unsafe archive entry")
   with z.open(i) as stream:
    h=hashlib.file_digest(stream,"sha256").hexdigest()
   files[i.filename]={"sha256":h,"bytes":i.file_size}
  require(z.testzip() is None,app+": corrupt ZIP")
 require(files[d["exe"]]["sha256"]==d["exe_sha"],app+": exact qualified EXE mismatch")
 chunks=[]
 with archive.open("rb") as f:
  for b in iter(lambda:f.read(CHUNK),b""):chunks.append({"bytes":len(b),"sha256":hashlib.sha256(b).hexdigest()})
 require(sum(x["bytes"] for x in chunks)==d["bytes"],app+": incomplete chunks")
 return {"app":app,"version":"0.0.3","display_version":"V0.003","channel":"stable","platform":"windows-x86_64","executable":d["exe"],"bytes":d["bytes"],"sha256":d["archive"],"expanded_bytes":sum(x["bytes"] for x in files.values()),"chunks":chunks,"files":files}
def prepare(rows,out):
 require(not out.exists(),"Immutable output already exists")
 out.parent.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory(prefix=".release-inputs-",dir=out.parent) as temp:
  stage=pathlib.Path(temp)/"stage";stage.mkdir()
  chunks=stage/"chunks";chunks.mkdir()
  for row,archive in rows:
   app=row["app"];target=stage/f"{app}-0.0.3-stable-windows-x64.zip"
   # Preserve original ZIP exactly, never convert or rebuild the tested executable.
   shutil.copyfile(archive,target)
   require(digest(target)==row["sha256"],app+": archive changed while staging")
   with target.open("rb") as f:
    for c in row["chunks"]:
     b=f.read(c["bytes"]);require(hashlib.sha256(b).hexdigest()==c["sha256"],"chunk changed")
     p=chunks/(c["sha256"]+".bin")
     if not p.exists():p.write_bytes(b)
     require(digest(p)==c["sha256"],"chunk conflict")
   (stage/f"{app}-0.0.3-stable.json").write_text(json.dumps(row,indent=2)+"\n",encoding="utf-8")
  os.rename(stage,out)
def main():
 p=argparse.ArgumentParser()
 for app in INPUTS:
  p.add_argument("--"+app+"-zip",type=pathlib.Path,required=True)
  p.add_argument("--"+app+"-proof",type=pathlib.Path,required=True)
 p.add_argument("--out",type=pathlib.Path,help="Omit to verify only; writes immutable staging with exact stable package rows and chunks")
 a=p.parse_args()
 rows=[]
 for app in INPUTS:
  archive=getattr(a,app+"_zip").resolve();proof=getattr(a,app+"_proof").resolve()
  row=verify(app,archive,proof);rows.append((row,archive));print(app,"verified exact qualified payload, archive and full license inventory",row["sha256"],flush=True)
 if a.out:prepare(rows,a.out.resolve())
if __name__=="__main__":main()
