"""NanoWeb application and three isolated listeners."""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import html
import ipaddress
import json
import mimetypes
import os
import re
import signal
import ssl
import time
from pathlib import Path
from urllib.parse import urlsplit

from aiohttp import web

from . import __version__
from .auth import Auth
from .config import Settings, load_runtime, make_origin, public_settings, validate_landing
from .wisp import Relay, public_connector

CF_RE = re.compile(rb"Requesting new quick [Tt]unnel|https://([a-z0-9-]+(?:\.[a-z0-9-]+)*\.trycloudflare\.com)\b")
CSP = ("default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
MIME = {".mjs": "text/javascript", ".js": "text/javascript", ".wasm": "application/wasm"}
PUBLIC_ASSETS = {"style.css", "login.js", "landing.js", "sw.js", "controller/controller.sw.js"}
PRIVATE_ASSETS = {"app.js", "links.js", "scramjet/scramjet.js", "scramjet/scramjet.wasm",
                  "controller/controller.inject.js", "controller/controller.api.js",
                  "libcurl/index.mjs", "epoxy/index.mjs"}
SOURCE_FILES = {"source.tar.gz", "THIRD_PARTY.md", "LICENSE", "vendor-lock.json"}


class Edge:
    def __init__(self, cfg):
        self.cfg = cfg
        self.cache = None

    def hostname(self):
        if not self.cfg["cf_port"]:
            return ""
        try:
            if self.cfg.get("edge_pid"):
                pid=int(Path(self.cfg["edge_pid"]).read_text())
                if pid <= 1 or Path(f"/proc/{pid}/comm").read_text().strip() != "cloudflared":
                    return ""
            with open(self.cfg["edge_log"], "rb") as f:
                st = os.fstat(f.fileno())
                key = (st.st_ino, st.st_size, st.st_mtime_ns)
                if self.cache and self.cache[0] == key:
                    return self.cache[1]
                pos, rest = st.st_size, b""
                host = ""
                # A rotated log should include the announcement; keep scan bounded.
                while pos > 0:
                    n = min(32768, pos)
                    pos -= n
                    f.seek(pos)
                    chunk = f.read(n) + rest
                    matches = list(CF_RE.finditer(chunk))
                    if matches:
                        host = (matches[-1].group(1) or b"").decode("ascii")
                        break
                    rest = chunk[:384]
                self.cache = (key, host)
                return host
        except (OSError, ValueError):
            return ""

    def url(self):
        h = self.hostname()
        return "https://" + h + "/" if h else ""


def add_headers(res, *, strict=False):
    res.headers.setdefault("Cache-Control", "private, no-store, max-age=0")
    res.headers.setdefault("Referrer-Policy", "no-referrer")
    res.headers.setdefault("X-Content-Type-Options", "nosniff")
    res.headers.setdefault("X-Robots-Tag", "noindex,nofollow")
    res.headers.setdefault("X-Frame-Options", "DENY" if strict else "SAMEORIGIN")
    if strict:
        res.headers.setdefault("Content-Security-Policy", CSP)
        res.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
    return res


class Nano:
    def __init__(self, cfg, connector=public_connector):
        self.cfg = cfg
        self.app_dir = Path(cfg["app_dir"])
        self.webroot = self.app_dir / "nanoweb" / "web"
        self.vendor = self.app_dir / "vendor"
        self.settings = Settings(cfg["settings"])
        self.auth = Auth(self.settings)
        self.edge = Edge(cfg)
        self.relay = Relay(cfg, self.auth, connector)
        self.started = time.monotonic()
        self.settings_lock = asyncio.Lock()

    def addresses(self):
        return {"direct": self.cfg["direct_origin"]+"/",
                "admin": self.cfg["admin_origin"]+"/",
                "cf": self.edge.url(),
                "cf_enabled": bool(self.cfg["cf_port"]),
                "discovery": bool(self.cfg["discovery_port"])}

    def loopback(self, value):
        try:
            return ipaddress.ip_address(value or "").is_loopback
        except ValueError:
            return False

    def request_origin(self, r):
        return "https://" + r.host.lower()

    def allowed(self, r, role):
        origin = self.request_origin(r)
        if role == "viewer":
            if r.secure:
                return origin == self.cfg["direct_origin"]
            # Quick Tunnel terminates HTTPS at Cloudflare; origin HTTP must be local.
            return self.loopback(r.remote) and bool(self.edge.hostname()) and origin == self.edge.url().rstrip("/")
        if not r.secure:
            return False
        if origin == self.cfg["admin_origin"]:
            return True
        if self.cfg["admin_bind"] in ("127.0.0.1", "::1") and self.loopback(r.remote):
            try:
                u = urlsplit(origin)
                return u.hostname in ("localhost", "127.0.0.1", "::1") and u.port in (
                    self.cfg["admin_port"], self.cfg["admin_public_port"])
            except ValueError:
                return False
        return False

    def ip(self, r):
        if not r.secure and self.loopback(r.remote) and r.host.lower()==self.edge.hostname():
            value = r.headers.get("CF-Connecting-IP","")
            try:
                return str(ipaddress.ip_address(value))
            except ValueError:
                pass
        return r.remote or "unknown"

    async def file(self, name, strict=False):
        if name in SOURCE_FILES:
            p = self.app_dir / name
        elif name.split("/",1)[0] in ("scramjet","controller","libcurl","epoxy"):
            p = self.vendor / name
        else:
            p = self.webroot / name
        if not p.is_file():
            raise web.HTTPNotFound()
        res = web.FileResponse(p)
        if p.suffix in MIME:
            res.content_type = MIME[p.suffix]
        if p.name == "sw.js":
            res.headers["Service-Worker-Allowed"] = "/"
        return add_headers(res, strict=strict)

    async def landing(self, r):
        settings = public_settings(self.settings.landing)
        # Safe public cosmetic content only, no settings/auth records.
        return web.json_response(settings)

    async def links(self, r):
        return web.json_response({k:v for k,v in self.addresses().items() if k!="admin"})

    async def cf(self, r):
        target = self.edge.url()
        if target:
            if r.path == "/cf.txt":
                return web.Response(text=target+"\n")
            return web.HTTPFound(target)
        if r.path == "/cf.txt":
            return web.Response(text="", status=503)
        return await self.file("links.html", strict=True)

    def app(self, role):
        strict = role == "admin"

        @web.middleware
        async def gate(r, handler):
            if not self.allowed(r, role):
                raise web.HTTPMisdirectedRequest(text="请使用安装时配置的 HTTPS 域名和公网端口")
            if r.method not in ("GET","HEAD") or r.path == "/wisp/":
                if r.headers.get("Origin","").lower() != self.request_origin(r):
                    raise web.HTTPForbidden(text="Origin mismatch")
            try:
                res = await handler(r)
            except web.HTTPException as exc:
                add_headers(exc, strict=strict or r.path in ("/challenge","/login","/logout"))
                raise
            if not res.prepared:
                add_headers(res, strict=strict or r.path in ("/challenge","/login","/logout"))
            return res

        app = web.Application(middlewares=[gate], client_max_size=16*1024)

        async def home(r):
            if not self.auth.valid(r, role):
                return await self.file("login.html" if role=="viewer" else "admin-login.html", strict=True)
            return await self.file("desk.html" if role=="viewer" else "admin.html", strict=strict)

        async def challenge(r):
            return web.json_response(self.auth.challenge(role, self.ip(r)))

        async def login(r):
            try:
                payload = await r.json()
            except (ValueError, json.JSONDecodeError):
                raise web.HTTPBadRequest()
            return self.auth.login(role, self.ip(r), payload)

        async def logout(r):
            # Only this session is revoked. Browser-side website storage is independent.
            return self.auth.logout(r, role)

        async def resource(r):
            name = r.match_info["name"]
            if role == "admin":
                if name in ("style.css","login.js","landing.js"):
                    return await self.file(name, strict=True)
                if name=="admin.js":
                    self.auth.require(r, role)
                    return await self.file(name, strict=True)
                raise web.HTTPNotFound()
            if name in PUBLIC_ASSETS:
                return await self.file(name)
            if name == "links.js":
                return await self.file(name, strict=True)
            if name in SOURCE_FILES:
                return await self.file(name, strict=True)
            if name in PRIVATE_ASSETS:
                self.auth.require(r, role)
                return await self.file(name)
            raise web.HTTPNotFound()

        app.add_routes([web.get("/", home), web.get("/challenge", challenge),
                        web.post("/login", login), web.post("/logout", logout),
                        web.get("/api/landing", self.landing)])

        if role=="viewer":
            async def links_page(r):
                return await self.file("links.html", strict=True)
            app.add_routes([web.get("/direct",home), web.get("/api/links",self.links),
                            web.get("/links",links_page), web.get("/cf",self.cf),
                            web.get("/cf.txt",self.cf), web.get("/wisp/",self.relay.handler)])
        else:
            async def read_settings(r):
                self.auth.require(r, role)
                return web.json_response({"landing": public_settings(self.settings.landing),
                                          "addresses": self.addresses(), "version": __version__,
                                          "limits": {k:self.cfg[k] for k in ("max_streams","max_clients","streams_per_client")}})

            async def update_settings(r):
                self.auth.require(r, role)
                try:
                    data = await r.json()
                    if not isinstance(data,dict) or set(data)!={"landing"}:
                        raise ValueError("请求字段无效")
                    validated = validate_landing(data["landing"])
                    async with self.settings_lock:
                        self.settings.update(landing=validated)
                except (ValueError, TypeError, KeyError) as exc:
                    return web.json_response({"error":str(exc)}, status=400)
                return web.json_response({"ok":True})

            async def passwords(r):
                self.auth.require(r, role)
                try:
                    data = await r.json()
                    if not isinstance(data,dict) or not 1<=len(data)<=2 or set(data)-{"viewer","admin"}:
                        raise ValueError("请求字段无效")
                    for v in data.values():
                        if not isinstance(v,str) or not 8<=len(v)<=128:
                            raise ValueError("密码须为 8–128 字符")
                    # Ensure admin and viewer secrets differ, even when changed separately.
                    async with self.settings_lock:
                        import hashlib, hmac
                        if len(data)==2:
                            if hmac.compare_digest(data["viewer"].encode(),data["admin"].encode()):
                                raise ValueError("管理密码不能与浏览密码相同")
                        else:
                            k, v = next(iter(data.items()))
                            other = self.settings.auth["viewer" if k=="admin" else "admin"]
                            p = await asyncio.to_thread(hashlib.pbkdf2_hmac,"sha256",v.encode(),bytes.fromhex(other["salt"]),350000)
                            if hmac.compare_digest(p.hex(),other["verifier"]):
                                raise ValueError("管理密码不能与浏览密码相同")
                        await asyncio.to_thread(self.settings.update, None, data)
                        for k in data:
                            self.auth.clear(k)
                except (ValueError, TypeError, KeyError) as exc:
                    return web.json_response({"error":str(exc)}, status=400)
                return web.json_response({"ok":True,"reauth":"admin" in data})

            async def stats(r):
                self.auth.require(r, role)
                mem = None
                try:
                    for ln in Path("/proc/self/status").read_text().splitlines():
                        if ln.startswith("VmRSS:"):
                            mem = int(ln.split()[1])//1024
                            break
                except OSError:
                    pass
                return web.json_response({"uptime":int(time.monotonic()-self.started),
                  "rss_mib":mem,"clients":self.relay.clients,"streams":self.relay.active,
                  "upload_bytes":self.relay.up,"download_bytes":self.relay.down,
                  "sessions":self.auth.count("viewer"),"cf":self.edge.url()})
            app.add_routes([web.get("/api/settings",read_settings),web.post("/api/settings",update_settings),
                            web.post("/api/passwords",passwords),web.get("/api/stats",stats)])
        app.router.add_get("/{name:.*}", resource)
        return app

    def discovery(self):
        # Deliberately disjoint HTTP-only address lookup. No cookie/auth/relay handler.
        app = web.Application(client_max_size=1024)
        async def page(r):
            cf = self.edge.url()
            if r.path=="/cf.txt":
                return add_headers(web.Response(text=cf+"\n",status=200 if cf else 503),strict=True)
            if r.path=="/api/links":
                res = web.json_response({k:v for k,v in self.addresses().items() if k!="admin"})
                return add_headers(res,strict=True)
            if r.path=="/cf" and cf:
                return add_headers(web.HTTPFound(cf),strict=True)
            return await self.file("discovery.html",strict=True)
        async def assets(r):
            if r.match_info["name"] in ("links.js","style.css"):
                return await self.file(r.match_info["name"],strict=True)
            raise web.HTTPNotFound()
        app.add_routes([web.get(x,page) for x in ("/","/links","/cf","/cf.txt","/api/links")])
        app.router.add_get("/{name:.*}",assets)
        return app


def ssl_context(cfg):
    c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    c.minimum_version = ssl.TLSVersion.TLSv1_2
    c.load_cert_chain(cfg["cert"],cfg["key"])
    return c


async def serve(cfg):
    nano = Nano(cfg)
    tls = ssl_context(cfg)
    runners = []

    async def listen(app, host, port, context=None):
        runner = web.AppRunner(app, access_log=None, keepalive_timeout=30)
        runners.append(runner)
        await runner.setup()
        await web.TCPSite(runner, host, port, ssl_context=context).start()

    try:
        viewer = nano.app("viewer")
        runner = web.AppRunner(viewer,access_log=None,keepalive_timeout=25)
        runners.append(runner)
        await runner.setup()
        await web.TCPSite(runner,cfg.get("bind","0.0.0.0"),cfg["direct_port"],ssl_context=tls).start()
        if cfg["cf_port"]:
            await web.TCPSite(runner,"127.0.0.1",cfg["cf_port"]).start()
        await listen(nano.app("admin"),cfg["admin_bind"],cfg["admin_port"],tls)
        if cfg["discovery_port"]:
            await listen(nano.discovery(),cfg.get("bind","0.0.0.0"),cfg["discovery_port"])
        # Only binding low ports and reading the certificate require the initial root context.
        # Drop privilege before the event loop can accept external requests.
        if os.getuid()==0 and cfg.get("run_user"):
            import pwd
            u=pwd.getpwnam(cfg["run_user"])
            os.setgroups([])
            os.setgid(u.pw_gid)
            os.setuid(u.pw_uid)
        print(f"NanoWeb {__version__} ready | {cfg['direct_origin']}",flush=True)
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM,signal.SIGINT):
            with contextlib.suppress(NotImplementedError):
                loop.add_signal_handler(sig,stop.set)
        await stop.wait()
    finally:
        for runner in reversed(runners):
            await runner.cleanup()


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--config",default="/etc/nanoweb/runtime.json")
    p.add_argument("--check",action="store_true")
    args=p.parse_args()
    cfg=load_runtime(args.config)
    if args.check:
        Nano(cfg)
        ssl_context(cfg)
        print("配置、密码记录和 TLS 证书加载成功")
        return
    asyncio.run(serve(cfg))


if __name__=="__main__":
    main()
