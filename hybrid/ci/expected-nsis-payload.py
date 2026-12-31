#!/usr/bin/env python3
"""Compute the exact expected unsigned NSIS payload for pinned Tauri CLI 2.13.1."""
import argparse, hashlib, pathlib, struct
UNK=b"__TAURI_BUNDLE_TYPE_VAR_UNK"
NSS=b"__TAURI_BUNDLE_TYPE_VAR_NSS"
def expected_payload(raw):
    assert raw[:2]==b"MZ","Missing DOS executable header"
    pe=struct.unpack_from("<I",raw,0x3c)[0]
    assert raw[pe:pe+4]==b"PE\0\0","Missing PE header"
    opt=pe+24
    assert struct.unpack_from("<H",raw,opt)[0]==0x20b,"Expected PE32+ Windows x64"
    # Check unsigned image: avoid accepting an unexpected Authenticode rewrite.
    assert struct.unpack_from("<II",raw,opt+112+4*8)==(0,0),"Unexpected Authenticode table"
    assert raw.count(UNK)==1,"Unexpected bundle marker count"
    result=raw.replace(UNK,NSS,1)
    assert len(result)==len(raw) and UNK not in result
    offset=raw.index(UNK)
    assert result[:offset]==raw[:offset] and result[offset:offset+len(NSS)]==NSS and result[offset+len(NSS):]==raw[offset+len(UNK):]
    return result
def main():
    p=argparse.ArgumentParser()
    p.add_argument("raw",type=pathlib.Path)
    p.add_argument("expected",type=pathlib.Path)
    a=p.parse_args()
    raw=a.raw.read_bytes()
    result=expected_payload(raw)
    assert not a.expected.exists(),"Expected path must not exist"
    a.expected.write_bytes(result)
    print("Unpatched source SHA256:",hashlib.sha256(raw).hexdigest())
    print("Expected installed NSIS SHA256:",hashlib.sha256(result).hexdigest())
if __name__=="__main__":main()
