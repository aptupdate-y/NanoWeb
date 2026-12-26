#!/usr/bin/env python3
"""Download only the pinned npm artifacts needed by the browser; no npm scripts."""
import argparse
import base64
import hashlib
import json
import shutil
import tarfile
import tempfile
import urllib.request
from pathlib import Path

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[1])
    p.add_argument("--cache",type=Path,help="Optional directory of unmodified npm .tgz files")
    args=p.parse_args()
    vendor=args.root/"vendor"
    vendor.mkdir(exist_ok=True)
    lock=json.loads((args.root/"vendor-lock.json").read_text())
    with tempfile.TemporaryDirectory(prefix="nano-vendor-") as tmp:
        for spec in lock:
            arc=Path(tmp)/spec["archive"]
            if args.cache and (args.cache/spec["archive"]).is_file():
                shutil.copyfile(args.cache/spec["archive"],arc)
            else:
                req=urllib.request.Request(spec["url"],headers={"User-Agent":"NanoWeb-installer"})
                with urllib.request.urlopen(req,timeout=30) as r,arc.open("wb") as f:
                    shutil.copyfileobj(r,f)
            expected=spec["integrity"]
            digest=hashlib.sha512(arc.read_bytes()).digest()
            if "sha512-"+base64.b64encode(digest).decode()!=expected:
                raise SystemExit("integrity mismatch: "+spec["name"])
            with tarfile.open(arc,"r:gz") as tf:
                for src,dst in spec["files"].items():
                    member=tf.getmember("package/"+src)
                    if not member.isfile() or member.size>12*1024*1024:
                        raise SystemExit("invalid member: "+src)
                    target=vendor/dst
                    target.parent.mkdir(parents=True,exist_ok=True)
                    with tf.extractfile(member) as r,target.open("wb") as f:
                        shutil.copyfileobj(r,f)
                for name in ("LICENSE","README.md","package.json"):
                    try:
                        m=tf.getmember("package/"+name)
                    except KeyError:
                        continue
                    if m.isfile() and m.size<1024*1024:
                        notice=vendor/"notices"/spec["archive"].removesuffix(".tgz")/name
                        notice.parent.mkdir(parents=True,exist_ok=True)
                        with tf.extractfile(m) as r,notice.open("wb") as f:
                            shutil.copyfileobj(r,f)
            print(spec["name"],spec["version"],"SHA-512 OK")

if __name__=="__main__":main()
