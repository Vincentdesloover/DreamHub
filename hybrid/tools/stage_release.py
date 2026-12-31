#!/usr/bin/env python3
"""Offline, immutable Cloudflare distribution staging. Never deploys.
Inputs must be separately authenticated/qualified Windows CI artifacts.
The first release is explicit; subsequent releases verify the preceding signed
index and retain every previous package byte-for-byte unless explicitly revoked.
The private signing key is never copied into output.
"""
import argparse, json, os, shutil, subprocess, tempfile
from pathlib import Path
from package import record, sign_index

def identity(row):
    return (row["app"], row["channel"], row["version"])

def verify_signature(index, signature, public_key):
    subprocess.run(["openssl", "pkeyutl", "-verify", "-rawin", "-pubin", "-inkey", str(public_key),
                    "-in", str(index), "-sigfile", str(signature)], check=True,
                   stdout=subprocess.DEVNULL)

def check_public_key(private_key, public_key):
    actual = subprocess.check_output(["openssl","pkey","-in",str(private_key),"-pubout","-outform","DER"])
    expected = subprocess.check_output(["openssl","pkey","-pubin","-in",str(public_key),"-pubout","-outform","DER"])
    if actual != expected:
        raise ValueError("Signing key does not correspond to the trusted public key")

def stage(output, inputs, key, public_key, sequence, previous, first, revocations, valid_days=30):
    output=output.resolve(); key=key.resolve();public_key=public_key.resolve()
    if output.exists(): raise FileExistsError("Release output already exists; use immutable staging")
    if output in key.parents or output==key: raise ValueError("Private key cannot be inside deployable output")
    check_public_key(key,public_key)
    if first==bool(previous): raise ValueError("Specify exactly one of --first-release or --previous")
    if first and (sequence!=1 or revocations): raise ValueError("First release must be sequence 1")
    rows={}
    for path in inputs:
        p=path.resolve();row=json.loads(p.read_text(encoding="utf-8"));id=identity(row)
        if id in rows: raise ValueError("Duplicate release identity")
        rows[id]=(row,p)
    if previous:
        previous=previous.resolve()
        verify_signature(previous/"index.json", previous/"index.sig", public_key)
        old=json.loads((previous/"index.json").read_text(encoding="utf-8"))
        if old.get("schema")!=1 or sequence<=old["sequence"]:
            raise ValueError("Sequence must strictly advance")
        old_rows={identity(row):row for row in old["packages"]}
        revoke=set(tuple(x.split(":")) for x in revocations)
        if not revoke.issubset(old_rows): raise ValueError("Revocation not found in prior index")
        for id, row in old_rows.items():
            if id in revoke:
                if id in rows: raise ValueError("Revoked release still listed")
            elif id not in rows or rows[id][0]!=row:
                raise ValueError("Prior package missing or changed; retain exact bytes or revoke explicitly")
    if not rows and not (previous and old_rows and revoke==set(old_rows)): raise ValueError("Empty index requires explicit revocation of all prior packages")
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".release-stage-",dir=output.parent) as temp:
        temp=Path(temp); dist=temp/"distribution"
        # package.sign_index validates every underlying ZIP and chunk byte and
        # exact inventory before generating the index. It does not publish.
        ordered=[rows[id][1] for id in sorted(rows)]
        sign_index(dist,ordered,sequence,key,valid_days)
        verify_signature(dist/"index.json",dist/"index.sig",public_key)
        chunks=dist/"chunks";chunks.mkdir()
        for row,metadata in rows.values():
            for chunk in row["chunks"]:
                name=chunk["sha256"]+".bin"; src=metadata.parent/"chunks"/name; dst=chunks/name
                expected={"bytes":chunk["bytes"],"sha256":chunk["sha256"]}
                if not dst.exists(): shutil.copyfile(src,dst)
                if record(dst)!=expected: raise ValueError("Staged chunk differs")
        # No executable signing key, ZIP, report or ancillary source in public assets.
        if set(p.name for p in dist.iterdir())!={"index.json","index.sig","chunks"}:
            raise ValueError("Unexpected deployment asset")
        os.rename(dist,output)
    print(f"Verified immutable distribution staging: sequence {sequence}, {len(rows)} packages")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--package",action="append",type=Path,default=[])
    p.add_argument("--key",required=True,type=Path)
    p.add_argument("--public-key",required=True,type=Path)
    p.add_argument("--sequence",required=True,type=int)
    p.add_argument("--previous",type=Path)
    p.add_argument("--first-release",action="store_true")
    p.add_argument("--revoke",action="append",default=[],help="Explicit app:channel:version, security revocation only")
    p.add_argument("--valid-days",type=int,default=30)
    a=p.parse_args()
    stage(a.out,a.package,a.key,a.public_key,a.sequence,a.previous,a.first_release,a.revoke,a.valid_days)
