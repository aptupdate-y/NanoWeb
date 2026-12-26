#!/usr/bin/env python3
"""Fetch the pinned official Quick Tunnel binary and check its SHA-256."""
import hashlib
import os
import platform
import tempfile
import urllib.request
from pathlib import Path
version="2026.12.2"
hashes={
"amd64":"758796d8fdea3c095a6899865e50a7a80b99d12d63a6e0e881ac14dcb1da51c2",
"arm64":"4dcab96c353485a9b7f3919c2762f2875560553469460c821a696b6f16e2d947",
"arm":"e175a36a85d351d0eb2078bd1f7b7b1ce65330644ab85ce30849244f4eb60010",
"386":"ebd67ce26bd6853563b4c1d54ab08f9a48dae125a5de07fd3274c9e1dccc85a2"}
arch={"x86_64":"amd64","amd64":"amd64","aarch64":"arm64","arm64":"arm64",
      "armv7l":"arm","armv6l":"arm","i386":"386","i686":"386"}.get(platform.machine())
if not arch:raise SystemExit("该架构没有内置 Cloudflared 二进制，请关闭 CF")
dest=Path(__file__).resolve().parents[1]/"cloudflared"
fd, temp=tempfile.mkstemp(dir=dest.parent,prefix=".cloudflared-")
try:
    url=f"https://github.com/cloudflare/cloudflared/releases/download/{version}/cloudflared-linux-{arch}"
    req=urllib.request.Request(url,headers={"User-Agent":"NanoWeb-installer"})
    h=hashlib.sha256()
    with os.fdopen(fd,"wb") as f, urllib.request.urlopen(req,timeout=45) as response:
        while True:
            data=response.read(65536)
            if not data:break
            h.update(data);f.write(data)
    if h.hexdigest()!=hashes[arch]:raise SystemExit("Cloudflared SHA-256 不匹配")
    os.chmod(temp,0o755);os.replace(temp,dest)
    print(f"Cloudflared {version} {arch} SHA-256 OK")
finally:
    if os.path.exists(temp):os.unlink(temp)
