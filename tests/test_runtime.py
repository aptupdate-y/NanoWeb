"""Launch the real application process (no root or system services required)."""
import json, os, socket, ssl, subprocess, sys, tempfile, time, unittest, urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

class RuntimeTest(unittest.TestCase):
    def test_real_process_and_install_config(self):
        with tempfile.TemporaryDirectory() as t:
            tmp=Path(t)
            with socket.socket() as a, socket.socket() as b:
                a.bind(("127.0.0.1",0));b.bind(("127.0.0.1",0))
                p=a.getsockname()[1];q=b.getsockname()[1]
            cert=tmp/"tls.crt";key=tmp/"tls.key";s=tmp/"settings.json";runtime=tmp/"runtime.json"
            subprocess.run(["openssl","req","-x509","-newkey","ec","-pkeyopt","ec_paramgen_curve:prime256v1","-nodes","-days","1","-subj","/CN=127.0.0.1","-addext","subjectAltName=IP:127.0.0.1","-keyout",str(key),"-out",str(cert)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            args=[sys.executable,"scripts/install-config.py","--runtime",str(runtime),"--settings",str(s),"--host","127.0.0.1","--direct-port",str(p),"--public-port",str(p),"--admin-port",str(q),"--admin-public-port",str(q),"--admin-bind","127.0.0.1","--cf-port","0","--discovery-port","0","--streams","16","--clients","4","--cert",str(cert),"--key",str(key)]
            subprocess.run(args+["--probe"],cwd=ROOT,check=True,capture_output=True)
            subprocess.run(args,cwd=ROOT,input=b"test-viewer-only\ntest-admin-only\n",check=True,capture_output=True)
            cfg=json.loads(runtime.read_text())
            cfg.update(app_dir=str(ROOT),run_user="",bind="127.0.0.1")
            runtime.write_text(json.dumps(cfg))
            self.assertNotIn("test-viewer-only",s.read_text())
            self.assertEqual(s.stat().st_mode & 0o777,0o600)
            cmd=[sys.executable,"-m","nanoweb.server","--config",str(runtime)]
            subprocess.run(cmd+["--check"],cwd=ROOT,check=True,capture_output=True)
            proc=subprocess.Popen(cmd,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                ctx=ssl.create_default_context(cafile=str(cert))
                for i in range(60):
                    if proc.poll() is not None:self.fail(proc.communicate()[1].decode())
                    try:
                        with urllib.request.urlopen(f"https://127.0.0.1:{p}/api/landing",context=ctx,timeout=1) as r:
                            self.assertEqual(json.load(r)["brand"],"Nano")
                        break
                    except (OSError,urllib.error.URLError):time.sleep(.1)
                else:self.fail("real process did not start")
                with urllib.request.urlopen(f"https://127.0.0.1:{q}/",context=ctx,timeout=2) as r:
                    self.assertIn('data-page="admin"',r.read().decode())
                rss=Path(f"/proc/{proc.pid}/status").read_text()
                print("runtime",next((x for x in rss.splitlines() if x.startswith("VmRSS:")),"RSS unavailable"))
            finally:
                if proc.poll() is None:proc.terminate()
                try:proc.communicate(timeout=10)
                except subprocess.TimeoutExpired:proc.kill();proc.communicate()
