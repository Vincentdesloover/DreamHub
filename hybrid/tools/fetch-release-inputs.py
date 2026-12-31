#!/usr/bin/env python3
"""Read-only retrieval of the exact approved private QA archive/proof assets.
No publishing, cross-repository token, or credentials beyond scoped GitHub read access.
"""
import argparse, hashlib, json, os, pathlib, shutil, subprocess
REPO="Vincentdesloover/DreamHub"
TAG="qa-animyou-release-inputs-v090"
TITLE="INTERNAL QA ONLY — DreamHub V0.90 managed release inputs"
ASSETS={
 "bitmap-0.0.3-beta-windows-x64.zip":(132356303,"7ca509cf01b34e4699cf32d437c6d1acea8364991afa51d36e0fa1f775ab3754"),
 "vector-0.0.3-beta-windows-x64.zip":(144217948,"54da17c9c74fb9daa96fe680b5242c4a419c226ba0bc3848dd1aed9b9ee18fdc"),
 "bitmap-windows-qualified-52868236903.zip":(1402,"bf3fdf65964bb3c8cdda38b456d327c0db6d7d3f24771abe4c515be578a91b8c"),
 "vector-windows-qualified-52868239622.zip":(3299,"f09f3ef1b96b7b90f8e22a80ba3eed3cde0796b85e454d9e34a39e5b2472b13b"),
}
def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=pathlib.Path,required=True);a=p.parse_args()
 token=os.environ.get("GH_TOKEN")
 if not token:raise RuntimeError("Scoped repository read token unavailable")
 if json.loads(subprocess.check_output(["gh","api",f"repos/{REPO}"]))["private"] is not True:raise RuntimeError("QA inputs must remain private")
 row=json.loads(subprocess.check_output(["gh","api",f"repos/{REPO}/releases/tags/{TAG}"]))
 if row.get("name")!=TITLE or row.get("tag_name")!=TAG or row.get("draft") is not False or row.get("prerelease") is not True:raise RuntimeError("Exact internal QA prerelease unavailable")
 a.out.mkdir(parents=True,exist_ok=False)
 for name,(size,digest) in ASSETS.items():
  matches=[x for x in row["assets"] if x.get("name")==name and x.get("state")=="uploaded" and x.get("size")==size and x.get("digest")=="sha256:"+digest]
  if len(matches)!=1:raise RuntimeError("Missing or altered QA asset: "+name)
  aid=matches[0]["id"]
  if type(aid) is not int or aid<=0:raise RuntimeError("Invalid asset ID")
  target=a.out/name
  # Scope token to GitHub API; curl does not forward the Authorization header across origins by default.
  # Never include the command or its credential argument in an exception.
  status=subprocess.run([shutil.which("curl.exe") or shutil.which("curl") or "curl","--fail","--silent","--show-error","--location","--retry","1","--max-time","240","-H","Authorization: Bearer "+token,"-H","Accept: application/octet-stream","-H","X-GitHub-Api-Version: 2022-11-28","--output",str(target),f"https://api.github.com/repos/{REPO}/releases/assets/{aid}"]).returncode
  if status:raise RuntimeError("Private QA asset download failed: "+name)
  with target.open("rb") as f:actual=hashlib.file_digest(f,"sha256").hexdigest()
  if target.stat().st_size!=size or actual!=digest:raise RuntimeError("Downloaded bytes mismatch: "+name)
  print("Verified exact private QA asset:",name,digest,flush=True)
if __name__=="__main__":main()
