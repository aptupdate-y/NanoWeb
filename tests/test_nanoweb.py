import asyncio
import hashlib
import hmac
import json
import socket
import ssl
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path
from aiohttp import ClientSession, CookieJar, TCPConnector, web
from aiohttp.test_utils import TestServer
from nanoweb.config import DEFAULTS, atomic_json, password_record, validate_landing, make_origin
from nanoweb.server import Nano, Edge
from nanoweb.wisp import public_ip, public_connector, DestinationBlocked

ROOT=Path(__file__).resolve().parents[1]
VIEW="viewer-test-only"
ADMIN="admin-test-only"
def pack(t,s,d=b""):return struct.pack("<BI",t,s)+d

class ConfigTests(unittest.TestCase):
    def test_settings_validation(self):
        self.assertEqual(validate_landing({})["brand"],"Nano")
        for value in ("javascript:alert(1)", "https://user:secret@example.com", "file:///etc/passwd"):
            with self.assertRaises(ValueError):validate_landing({"home_url":value})
        for value in ("127.0.0.1","10.23.45.67","169.254.169.254","100.64.0.1","::1","::ffff:192.168.1.1","224.0.0.1"):
            self.assertFalse(public_ip(value),value)
        self.assertTrue(public_ip("1.1.1.1"))
        self.assertFalse(public_ip("1.1.1.1",["1.1.1.1"]))
        self.assertEqual(make_origin("::1",8443),"https://[::1]:8443")

class EdgeTests(unittest.TestCase):
    def test_current_address_and_stale_log(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"edge.log"
            p.write_text("https://example-one.trycloudflare.com\n")
            cfg={"cf_port":18080,"edge_log":str(p)}
            edge=Edge(cfg)
            self.assertEqual(edge.url(),"https://example-one.trycloudflare.com/")
            p.write_text("Requesting new quick Tunnel\n")
            self.assertEqual(edge.url(),"")
            p.write_text("https://example-two.trycloudflare.com\n")
            self.assertEqual(edge.url(),"https://example-two.trycloudflare.com/")
            cfg["cf_port"]=0
            self.assertEqual(edge.url(),"")

class AppTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        folder=Path(self.tmp.name)
        key=folder/"key.pem";cert=folder/"cert.pem"
        subprocess.run(["openssl","req","-x509","-newkey","ec","-pkeyopt","ec_paramgen_curve:prime256v1","-nodes","-days","1","-subj","/CN=localhost","-keyout",str(key),"-out",str(cert)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True)
        tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);tls.load_cert_chain(cert,key)
        self.settings=folder/"settings.json"
        atomic_json(self.settings,{"landing":DEFAULTS,"auth":{"viewer":password_record(VIEW),"admin":password_record(ADMIN)}})
        self.cfg=dict(app_dir=str(ROOT),settings=str(self.settings),cf_port=0,discovery_port=0,admin_bind="127.0.0.1",edge_log=str(folder/"edge.log"),
                      host="127.0.0.1",direct_origin="",admin_origin="",admin_port=1,admin_public_port=1,
                      max_streams=8,max_clients=4,streams_per_client=4,outbound_ipv6=False)
        async def echo(reader,writer):
            try:
                while chunk:=await reader.read(32768):
                    writer.write(chunk);await writer.drain()
            finally:
                writer.close();await writer.wait_closed()
        self.echo=await asyncio.start_server(echo,"127.0.0.1",0)
        async def connector(host,port,cfg):return await asyncio.open_connection("127.0.0.1",self.echo.sockets[0].getsockname()[1])
        self.nano=Nano(self.cfg,connector=connector)
        self.servers=[]
        self.sessions=[]
        for role in ("viewer","admin"):
            s=TestServer(self.nano.app(role),host="127.0.0.1",scheme="https")
            await s.start_server(ssl=tls)
            origin=str(s.make_url("/")).rstrip("/")
            setattr(self,role,origin)
            self.cfg[("direct" if role=="viewer" else "admin")+"_origin"]=origin
            self.servers.append(s)
        self.cfg["admin_port"]=self.servers[-1].port
        self.cfg["admin_public_port"]=self.servers[-1].port
    async def asyncTearDown(self):
        for s in self.sessions:await s.close()
        for s in self.servers:await s.close()
        self.echo.close();await self.echo.wait_closed()
    def client(self):
        c=ClientSession(connector=TCPConnector(ssl=False),cookie_jar=CookieJar(unsafe=True))
        self.sessions.append(c);return c
    async def login(self,c,origin,pw,expected=200):
        async with c.get(origin+"/challenge") as r:
            self.assertEqual(r.status,200);ch=await r.json()
        key=hashlib.pbkdf2_hmac("sha256",pw.encode(),bytes.fromhex(ch["s"]),ch["iterations"])
        payload={"n":ch["n"],"p":hmac.digest(key,ch["n"].encode(),"sha256").hex()}
        async with c.post(origin+"/login",json=payload,headers={"Origin":origin}) as r:
            self.assertEqual(r.status,expected)
            if expected==200:self.assertIn("HttpOnly",r.headers["Set-Cookie"])
        return payload
    async def status(self,c,url,status,**kw):
        async with c.get(url,**kw) as r:
            self.assertEqual(r.status,status,await r.text())
    async def test_unauthorized_and_independent_sessions(self):
        a,b=self.client(),self.client()
        await self.status(a,self.viewer+"/app.js",401)
        await self.status(a,self.admin+"/api/settings",401)
        await self.login(a,self.viewer,"bad-password",401)
        proof=await self.login(a,self.viewer,VIEW)
        await self.status(a,self.viewer+"/app.js",200)
        await self.status(b,self.viewer+"/app.js",401)
        await self.status(a,self.admin+"/api/settings",401)
        async with a.post(self.viewer+"/login",json=proof,headers={"Origin":self.viewer}) as r:self.assertEqual(r.status,401)
        await self.login(b,self.viewer,VIEW)
        async with a.post(self.viewer+"/logout",headers={"Origin":self.viewer}) as r:self.assertEqual(r.status,200)
        await self.status(a,self.viewer+"/app.js",401)
        await self.status(b,self.viewer+"/app.js",200)
    async def test_admin_settings_password_csrf(self):
        a,v=self.client(),self.client()
        await self.login(a,self.admin,VIEW,401)
        await self.login(a,self.admin,ADMIN)
        await self.login(v,self.viewer,VIEW)
        async with a.get(self.admin+"/api/settings") as r:
            self.assertEqual(r.status,200);data=await r.json()
        self.assertNotIn("auth",data)
        data["landing"]["title"]="Demo title"
        async with a.post(self.admin+"/api/settings",json={"landing":data["landing"]},headers={"Origin":self.viewer}) as r:self.assertEqual(r.status,403)
        async with a.post(self.admin+"/api/settings",json={"landing":data["landing"]},headers={"Origin":self.admin}) as r:self.assertEqual(r.status,200,await r.text())
        self.assertEqual(json.loads(self.settings.read_text())["landing"]["title"],"Demo title")
        async with a.post(self.admin+"/api/passwords",json={"viewer":ADMIN},headers={"Origin":self.admin}) as r:self.assertEqual(r.status,400)
        async with a.post(self.admin+"/api/passwords",json={"viewer":"new-viewer-123"},headers={"Origin":self.admin}) as r:self.assertEqual(r.status,200)
        await self.status(v,self.viewer+"/app.js",401)
        await self.status(a,self.admin+"/api/settings",200)
        await self.login(v,self.viewer,VIEW,401)
        await self.login(v,self.viewer,"new-viewer-123")
        async with a.post(self.admin+"/api/passwords",json={"admin":"new-admin-123"},headers={"Origin":self.admin}) as r:self.assertEqual(r.status,200)
        await self.status(a,self.admin+"/api/settings",401)
    async def test_wisp_stream_and_limits(self):
        c=self.client()
        await self.status(c,self.viewer+"/wisp/",403)
        await self.status(c,self.viewer+"/wisp/",401,headers={"Origin":self.viewer})
        await self.login(c,self.viewer,VIEW)
        async with c.ws_connect(self.viewer+"/wisp/",origin=self.viewer) as w:
            frame=await w.receive_bytes(timeout=3)
            self.assertEqual(frame,pack(3,0,struct.pack("<I",16)))
            await w.send_bytes(pack(1,1,b"\x01"+struct.pack("<H",80)+b"example.test"))
            for _ in range(16):await w.send_bytes(pack(2,1,b"abcd"))
            collected=b"";credited=False
            for _ in range(20):
                frame=await w.receive_bytes(timeout=3);typ,sid=struct.unpack_from("<BI",frame)
                self.assertEqual(sid,1)
                if typ==2:collected+=frame[5:]
                if typ==3:credited=True
                if len(collected)==64 and credited:break
            self.assertEqual(collected,b"abcd"*16);self.assertTrue(credited)
            await w.send_bytes(pack(1,2,b"\x01"+struct.pack("<H",22)+b"example.test"))
            self.assertEqual((await w.receive_bytes(timeout=3))[:5],pack(4,2))
        for _ in range(250):
            if self.nano.relay.active==0:break
            await asyncio.sleep(.01)
        self.assertEqual(self.nano.relay.active,0)
        self.assertEqual(self.nano.relay.buffers,0)
    async def test_block_local_connector(self):
        for h in ("127.0.0.1","10.0.0.1","169.254.169.254","100.64.0.1"):
            with self.assertRaises(DestinationBlocked):await public_connector(h,80,self.cfg)
        with self.assertRaises(DestinationBlocked):await public_connector("example.com",22,self.cfg)
    async def test_discovery_never_exposes_admin_or_auth(self):
        self.cfg["discovery_port"]=8081
        s=TestServer(self.nano.discovery(),host="127.0.0.1")
        await s.start_server();self.servers.append(s)
        c=self.client();base=str(s.make_url("/")).rstrip("/")
        async with c.get(base+"/api/links") as r:
            self.assertEqual(r.status,200);self.assertNotIn("admin",await r.json())
        for p in ("/challenge","/wisp/","/app.js","/api/settings"):
            await self.status(c,base+p,404)

if __name__=="__main__":unittest.main()
