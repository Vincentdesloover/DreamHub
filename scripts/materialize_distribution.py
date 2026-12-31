#!/usr/bin/env python3
"""Materialize only a qualified, digest-pinned signed distribution into public/.
No credentials, deployment, release creation, or modification of other assets.
"""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile

PUBLIC_KEY_HEX = "dc4a94b1b87c60a519190247e4bb638eae338aed2b76192f3a6a0a3cdc1902a4"
REPO_ROOT = "https://github.com/Vincentdesloover/DreamHub/releases/download/"
ASSET_HOSTS = frozenset({"release-assets.githubusercontent.com", "objects.githubusercontent.com",
                         "github-releases.githubusercontent.com"})
CHUNK_LIMIT = 20 * 1024 * 1024
INDEX_LIMIT = 2 * 1024 * 1024
HUB_INTEGRITY_LIMIT = 128 * 1024
HUB_INTEGRITY_NAMES = frozenset({'hub-integrity.json', 'hub-integrity.sig'})
ZIP_LIMIT = 1024 * 1024 * 1024
MAX_CHUNKS = ZIP_LIMIT // CHUNK_LIMIT + 10_000
SHA = re.compile(r"[a-f0-9]{64}\Z")
CHUNK_NAME = re.compile(r"chunks/([a-f0-9]{64})\.bin\Z")
VERSION = re.compile(r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\Z")
APPS = frozenset({"dreamhub", "bitmap", "vector", "anitoon", "motioneffect",
                  "dreamstopmotion", "project"})

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

def integer(value, lo, hi):
    return type(value) is int and lo <= value <= hi

def digest(value):
    return isinstance(value, str) and SHA.fullmatch(value) is not None

def safe_inventory_path(name):
    reserved = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1,10)), *(f"LPT{i}" for i in range(1,10))}
    parts = name.split("/")
    return len(parts) <= 24 and len(name) <= 1024 and all(
        re.fullmatch(r"[A-Za-z0-9._ -]{1,200}", p) and p not in (".", "..")
        and not p.endswith((".", " ")) and p.split(".")[0].upper() not in reserved
        for p in parts)

def exact_url(tag, asset):
    require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}", tag or "") is not None,
            "Invalid pinned release tag")
    require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}\.zip", asset or "") is not None,
            "Invalid pinned release ZIP filename")
    return REPO_ROOT + tag + "/" + asset

class AssetRedirect(urllib.request.HTTPRedirectHandler):
    max_redirections = 2
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = urllib.parse.urlsplit(newurl)
        require(url.scheme == "https" and url.netloc in ASSET_HOSTS and
                not url.fragment and url.path.startswith("/"),
                "Refused non-GitHub HTTPS asset redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def fetch_exact(url, destination, expected_size, expected_sha, *, timeout=300):
    require(integer(expected_size, 1, ZIP_LIMIT) and digest(expected_sha), "Invalid pinned ZIP dimensions/digest")
    opener = urllib.request.build_opener(AssetRedirect())
    h = hashlib.sha256()
    count = 0
    start = time.monotonic()
    try:
        # Explicit opener, no CookieJar/authorization or credentials.
        with opener.open(urllib.request.Request(url, headers={
            "User-Agent": "DreamHub-distribution-materializer/1",
            "Accept-Encoding": "identity"}), timeout=30) as inp, destination.open("xb") as out:
            require(inp.status == 200 and inp.headers.get("Content-Encoding", "identity") == "identity",
                    "Unexpected release response")
            advertised = inp.headers.get("Content-Length")
            require(advertised is None or advertised == str(expected_size), "Unexpected release response size")
            while True:
                data = inp.read(1 << 20)
                if not data:
                    break
                count += len(data)
                require(count <= expected_size and time.monotonic()-start <= timeout,
                        "Release download exceeds bound")
                h.update(data)
                out.write(data)
    except Exception as exc:
        # Signed redirect URLs may contain temporary asset tokens. Do not print them.
        raise ValueError("Pinned release fetch failed") from None
    require(count == expected_size and h.hexdigest() == expected_sha, "ZIP bytes/digest mismatch")

def record(path):
    with path.open("rb") as f:
        return path.stat().st_size, hashlib.file_digest(f, "sha256").hexdigest()

def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate JSON property")
        result[key] = value
    return result

def verify_signature(index, signature, key_hex, work):
    require(digest(key_hex), "Invalid Ed25519 public key")
    require(signature.stat().st_size == 64, "Invalid Ed25519 signature size")
    # DER SPKI prefix for raw Ed25519 public key.
    key = work / "trusted-public.der"
    key.write_bytes(bytes.fromhex("302a300506032b6570032100" + key_hex))
    try:
        subprocess.run(["openssl", "pkeyutl", "-verify", "-rawin", "-pubin",
                        "-keyform", "DER", "-inkey", str(key), "-in", str(index),
                        "-sigfile", str(signature)], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
    except (OSError, subprocess.SubprocessError):
        raise ValueError("Ed25519 signature verification failed") from None

def safe_member(info):
    name = info.filename
    require(name == info.orig_filename and not info.flag_bits & 1, "Unsafe ZIP member")
    mode = (info.external_attr >> 16) & 0xFFFF
    if info.is_dir():
        require(name == "chunks/" and info.file_size == 0 and
                stat.S_IFMT(mode) in (0, stat.S_IFDIR), "Unexpected ZIP directory")
        return 0
    require(stat.S_IFMT(mode) in (0, stat.S_IFREG), "ZIP special file forbidden")
    require(info.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
            "Unsupported ZIP compression")
    if name == "index.json":
        return INDEX_LIMIT
    if name == "hub-integrity.json":
        return HUB_INTEGRITY_LIMIT
    if name in {"index.sig", "hub-integrity.sig"}:
        require(info.file_size == 64, "Signature size mismatch")
        return 64
    require(CHUNK_NAME.fullmatch(name) is not None, "Unexpected ZIP member")
    return CHUNK_LIMIT

def hub_integrity_rows(index):
    """The broken 0.90.0 is not an eligible rollback target."""
    return {(r["version"], r["channel"]):r for r in index["packages"]
            if r["app"] == "dreamhub" and tuple(map(int,r["version"].split("."))) >= (0,90,1)}

def requires_hub_integrity(index):
    return any(tuple(map(int,v.split("."))) >= (0,90,2) for v,_ in hub_integrity_rows(index))

def validate_hub_integrity(index, metadata):
    require(type(metadata) is dict and set(metadata)=={"schema","sequence","entries"}
            and type(metadata["schema"]) is int and metadata["schema"]==1
            and type(metadata["sequence"]) is int and metadata["sequence"]==index["sequence"],
            "Hub integrity schema or sequence mismatch")
    rows = hub_integrity_rows(index)
    entries = metadata["entries"]
    require(type(entries) is list and len(entries)==len(rows), "Incomplete Hub integrity inventory")
    seen=set()
    for entry in entries:
        require(type(entry) is dict and set(entry)=={"version","channel","package_sha256","setup_sha256","installed_exe_sha256"},
                "Invalid Hub integrity entry")
        require(isinstance(entry["version"],str) and isinstance(entry["channel"],str)
                and all(digest(entry[field]) for field in ("package_sha256","setup_sha256","installed_exe_sha256")),
                "Invalid Hub integrity binding")
        identity=(entry["version"],entry["channel"])
        require(identity not in seen and identity in rows,"Duplicate or unexpected Hub integrity identity")
        row=rows[identity]
        require(entry["package_sha256"]==row["sha256"]
                and entry["setup_sha256"]==row["files"][row["executable"]]["sha256"],
                "Hub integrity package or setup mismatch")
        seen.add(identity)
    require(seen==set(rows),"Missing Hub integrity row")
    return metadata

def unpack_verified(zip_path, stage, expected_sha, expected_size, expected_sequence, key_hex, work,
                    *, now=None):
    require(integer(expected_size, 1, ZIP_LIMIT) and digest(expected_sha), "Invalid pinned ZIP dimensions/digest")
    require(integer(expected_sequence, 1, 2**53-1), "Invalid pinned sequence")
    require(record(zip_path) == (expected_size, expected_sha), "ZIP bytes/digest mismatch")
    with zipfile.ZipFile(zip_path) as z:
        info_by_name = {}
        total = 0
        for info in z.infolist():
            require(info.filename not in info_by_name, "Duplicate ZIP member")
            require(len(info_by_name) < MAX_CHUNKS+5, "Too many ZIP members")
            limit = safe_member(info)
            require(info.file_size <= limit, "ZIP member exceeds bound")
            total += info.file_size
            require(total <= ZIP_LIMIT+INDEX_LIMIT+64+HUB_INTEGRITY_LIMIT+64, "ZIP expansion exceeds bound")
            info_by_name[info.filename] = info
        require("index.json" in info_by_name and "index.sig" in info_by_name,
                "Missing signed index")
        stage.mkdir()
        (stage/"chunks").mkdir()
        for name in ("index.json", "index.sig"):
            # Metadata has separately enforced small bounds; ZIP reader checks CRC.
            (stage/name).write_bytes(z.read(info_by_name[name]))
        verify_signature(stage/"index.json", stage/"index.sig", key_hex, work)
        index = json.loads((stage/"index.json").read_text(encoding="utf-8"),
                           object_pairs_hook=unique_object, parse_constant=lambda _: require(False, "Invalid JSON constant"))
        require(type(index) is dict and set(index) == {"schema", "sequence", "issued_at", "expires_at", "packages"},
                "Invalid index structure")
        require(type(index["schema"]) is int and index["schema"] == 1 and
                type(index["sequence"]) is int and index["sequence"] == expected_sequence, "Unexpected schema/sequence")
        t = int(time.time()) if now is None else now
        issued, expires = index["issued_at"], index["expires_at"]
        require(integer(issued, 1, t+300) and integer(expires, t+1, 2**53-1) and
                0 < expires-issued <= 31*86400, "Expired or unreasonable signed index")
        packages = index["packages"]
        require(type(packages) is list and len(packages) <= 1024, "Invalid package list")
        # A signed empty index can be a deliberate full revocation.
        require(bool(packages) or expected_sequence > 1, "First index must not be empty")
        identities = set()
        expected = {}
        for row in packages:
            require(type(row) is dict and set(row) == {
                "app","version","display_version","channel","platform","executable","bytes","sha256",
                "expanded_bytes","chunks","files"}, "Invalid package structure")
            app, version, channel = row["app"], row["version"], row["channel"]
            require(isinstance(app,str) and app in APPS and isinstance(version,str) and
                    VERSION.fullmatch(version) and channel == "stable" and row["platform"] == "windows-x86_64",
                    "Unexpected release identity")
            identity = (app, version, channel)
            require(identity not in identities, "Duplicate package identity")
            identities.add(identity)
            require(integer(row["bytes"],1,ZIP_LIMIT) and digest(row["sha256"]) and
                    integer(row["expanded_bytes"],1,8*ZIP_LIMIT) and isinstance(row["display_version"],str),
                    "Invalid package sizes/sha")
            inventory = row["files"]
            require(type(inventory) is dict and isinstance(row["executable"], str) and
                    row["executable"] in inventory, "Executable absent from signed inventory")
            require(all(isinstance(f,str) and safe_inventory_path(f) and type(r) is dict and set(r)=={"bytes","sha256"} and
                        integer(r["bytes"],0,8*ZIP_LIMIT) and digest(r["sha256"])
                        for f,r in inventory.items()) and
                    len({f.lower() for f in inventory}) == len(inventory) and
                    sum(r["bytes"] for r in inventory.values()) == row["expanded_bytes"], "Invalid file inventory")
            if app == "dreamhub":
                require(row["executable"] == "DreamHubSetup.exe" and set(inventory) == {"DreamHubSetup.exe"},
                        "Unexpected DreamHub payload")
            chunks = row["chunks"]
            require(type(chunks) is list and 0 < len(chunks) <= MAX_CHUNKS, "Invalid package chunks")
            require(all(type(c) is dict and set(c)=={"bytes","sha256"} and digest(c["sha256"]) and
                        integer(c["bytes"],1,CHUNK_LIMIT) for c in chunks), "Invalid chunk metadata")
            require(sum(c["bytes"] for c in chunks)==row["bytes"], "Package bytes do not equal chunks")
            for c in chunks:
                name = "chunks/"+c["sha256"]+".bin"
                require(name not in expected or expected[name]==c["bytes"], "Conflicting shared chunk")
                expected[name] = c["bytes"]
        sidecar_names = set(info_by_name) & HUB_INTEGRITY_NAMES
        require(not sidecar_names or sidecar_names == HUB_INTEGRITY_NAMES,"Incomplete Hub integrity sidecar")
        require(not requires_hub_integrity(index) or sidecar_names == HUB_INTEGRITY_NAMES,
                "Missing required Hub integrity sidecar")
        if sidecar_names:
            for name in sorted(sidecar_names):
                (stage/name).write_bytes(z.read(info_by_name[name]))
            verify_signature(stage/"hub-integrity.json",stage/"hub-integrity.sig",key_hex,work)
            metadata=json.loads((stage/"hub-integrity.json").read_text(encoding="utf-8"),
                                object_pairs_hook=unique_object,parse_constant=lambda _: require(False,"Invalid JSON constant"))
            validate_hub_integrity(index,metadata)
        actual = set(info_by_name)-{"index.json","index.sig","chunks/"}-sidecar_names
        require(actual == set(expected), "Archive does not exactly match signed chunk inventory")
        for name, size in expected.items():
            nfo = info_by_name[name]
            require(nfo.file_size == size, "Chunk length mismatch")
            h = hashlib.sha256()
            count = 0
            with z.open(nfo) as inp, (stage/name).open("xb") as out:
                while data := inp.read(1 << 20):
                    count += len(data)
                    require(count <= size, "Chunk exceeds signed length")
                    h.update(data)
                    out.write(data)
            require(count == size and h.hexdigest() == CHUNK_NAME.fullmatch(name).group(1),
                    "Chunk SHA256 mismatch")
        # Verify complete package concatenation, including signed order, not
        # merely the independent chunk hashes.
        for row in packages:
            h = hashlib.sha256()
            for chunk in row["chunks"]:
                with (stage/("chunks/"+chunk["sha256"]+".bin")).open("rb") as f:
                    while data := f.read(1 << 20):
                        h.update(data)
            require(h.hexdigest() == row["sha256"], "Package concatenation SHA256 mismatch")
    return index

def rename_new(stage, dest):
    # Cloudflare build runs Linux. renameat2(RENAME_NOREPLACE) closes the
    # check/rename race (os.rename may replace an empty target directory).
    # Fail closed on platforms lacking this primitive.
    libc = ctypes.CDLL(None, use_errno=True)
    rename = getattr(libc, "renameat2", None)
    require(rename is not None, "Atomic no-replace rename unavailable")
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(-100, os.fsencode(stage), -100, os.fsencode(dest), 1) != 0:
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err))

def same_tree(stage, destination):
    require(not destination.is_symlink() and destination.is_dir(), "Existing distribution not a regular directory")
    def files(base):
        actual = set()
        for path in base.rglob("*"):
            require(not path.is_symlink() and (path.is_file() or path.is_dir()), "Existing distribution special file")
            rel = path.relative_to(base).as_posix()
            require((path.is_dir() and rel=="chunks") or (path.is_file() and
                    (rel in {"index.json","index.sig"}|HUB_INTEGRITY_NAMES or CHUNK_NAME.fullmatch(rel))),
                    "Unexpected existing distribution path")
            if path.is_file():
                actual.add(rel)
        return actual
    ours, theirs = files(stage), files(destination)
    return ours == theirs and all(record(stage/p)==record(destination/p) for p in ours)

def materialize(public, source, expected_sha, expected_size, expected_sequence,
                *, key_hex=PUBLIC_KEY_HEX, tag=None, asset=None, now=None):
    public = Path(public)
    require(public.is_dir() and not public.is_symlink(), "Expected an existing public/ directory")
    public = public.resolve()
    # Temp directory next to public/ (same filesystem) but never a public asset.
    with tempfile.TemporaryDirectory(prefix=".dreamhub-release-",dir=public.parent) as tmp:
        work = Path(tmp)
        stage = work/"distribution"
        if source is None:
            url = exact_url(tag, asset)
            source = work/"distribution.zip"
            fetch_exact(url, source, expected_size, expected_sha)
        else:
            source = Path(source)
            require(source.is_file() and not source.is_symlink(), "Local archive must be regular file")
        index = unpack_verified(source, stage, expected_sha, expected_size, expected_sequence,
                                key_hex, work, now=now)
        dest = public/"distribution"
        # No overwrite, even if an older distribution is already present.
        # Build should use a fresh checkout. A retry of the exact stage is safe.
        if os.path.lexists(dest):
            require(same_tree(stage,dest), "Refusing to overwrite an existing distribution")
        else:
            rename_new(stage,dest)
        return index

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public-dir", type=Path, default=Path("public"))
    parser.add_argument("--tag", required=True, help="Exact officially published DreamHub release tag")
    parser.add_argument("--asset", required=True, help="Exact release ZIP filename")
    parser.add_argument("--sha256", required=True, help="Qualified archive SHA256")
    parser.add_argument("--bytes", required=True, type=int, help="Qualified archive exact byte size")
    parser.add_argument("--sequence", required=True, type=int, help="Expected signed index sequence")
    a = parser.parse_args()
    idx = materialize(a.public_dir,None,a.sha256,a.bytes,a.sequence,tag=a.tag,asset=a.asset)
    print(f"Verified Cloudflare distribution: sequence {idx['sequence']}, {len(idx['packages'])} packages")
if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Deliberately omit exception details from build logs. Redirects can
        # include temporary asset tokens; unexpected exceptions fail closed.
        raise SystemExit(f"Distribution materialization refused ({type(exc).__name__})") from None

