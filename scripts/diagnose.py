#!/usr/bin/env python3
"""Local diagnostics and offline password recovery. Never print secrets."""
import sys, hashlib, hmac, ssl, socket, http.client, os, shutil, getpass, pwd, json, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from nanoweb.config import load_runtime, Settings, ITERATIONS
from nanoweb.server import Edge, ssl_context, Nano
cfg=load_runtime("/etc/nanoweb/runtime.json")
cmd=sys.argv[1]
def urls():
    print("直连: "+cfg["direct_origin"]+"/")
    if cfg["admin_bind"]=="127.0.0.1":
        print(f'管理: https://127.0.0.1:{cfg["admin_port"]}/ (SSH 本地端口转发)')
    else: print("管理: "+cfg["admin_origin"]+"/")
    if cfg["cf_port"]:
        print("CF: "+(Edge(cfg).url() or "正在获取/暂不可用"))
        print("当前 CF 地址: "+cfg["direct_origin"]+"/cf.txt")
    if cfg["discovery_port"]: print(f'地址发现 HTTP 内部端口: {cfg["discovery_port"]}（请按公网映射访问）')
def local_https(port,host,origin):
    # Exact peer certificate test; this is an internal health check, not a browser trust bypass.
    expected=ssl.PEM_cert_to_DER_cert(Path(cfg["cert"]).read_text().split("-----END CERTIFICATE-----")[0]+"-----END CERTIFICATE-----")
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    # Verify the exact installed leaf before sending HTTP, independent of external CA bundles.
    context.check_hostname=False;context.verify_mode=ssl.CERT_NONE
    with socket.create_connection((host,port),timeout=3) as s:
        with context.wrap_socket(s,server_hostname=cfg["host"]) as sock:
            if not hmac.compare_digest(sock.getpeercert(binary_form=True),expected):
                raise RuntimeError("本地服务 TLS 证书与配置不一致")
            sock.sendall(("GET /api/landing HTTP/1.1\r\nHost: "+origin.removeprefix("https://")+"\r\nConnection: close\r\n\r\n").encode())
            r=http.client.HTTPResponse(sock);r.begin()
            if r.status!=200:raise RuntimeError(f"HTTP {r.status}")
            payload=json.loads(r.read(16384))
            if not isinstance(payload.get("title"),str):raise RuntimeError("返回数据错误")
if cmd=="urls":urls()
elif cmd=="doctor":
    quiet="--quiet" in sys.argv
    try:
        ssl_context(cfg); Nano(cfg)
        local_https(cfg["direct_port"],"127.0.0.1",cfg["direct_origin"])
        local_https(cfg["admin_port"],"127.0.0.1",cfg["admin_origin"])
    except Exception as e:
        if not quiet: print("本机健康检查失败:",e,file=sys.stderr)
        sys.exit(1)
    if not quiet:
        print("直连 / 管理监听、TLS 证书指纹、配置、HTTP 接口检查通过")
        import aiohttp, platform
        print("Python",platform.python_version(),"aiohttp",aiohttp.__version__,"Linux",platform.machine())
        for f in ("/sys/fs/cgroup/memory.max","/sys/fs/cgroup/memory.current","/sys/fs/cgroup/memory/memory.limit_in_bytes"):
            try: print(f,Path(f).read_text().strip())
            except OSError:pass
        print("磁盘剩余 MiB",shutil.disk_usage("/opt/nanoweb").free//1048576)
        urls()
        print("公网 NAT 连通及视频播放需要客户端验收。")
elif cmd=="reset":
    role=sys.argv[2]
    if role not in ("viewer","admin"):sys.exit(2)
    s=Settings(cfg["settings"])
    pw=getpass.getpass("新密码: ")
    if pw!=getpass.getpass("确认: "):sys.exit("不一致")
    other=s.auth["viewer" if role=="admin" else "admin"]
    p=hashlib.pbkdf2_hmac("sha256",pw.encode(),bytes.fromhex(other["salt"]),ITERATIONS)
    if hmac.compare_digest(p.hex(),other["verifier"]):sys.exit("两个密码不得相同")
    s.update(password_updates={role:pw})
    user=pwd.getpwnam(cfg["run_user"]);os.chown(cfg["settings"],user.pw_uid,user.pw_gid)
    print("密码已修改；重启后所有会话失效")
else:sys.exit(2)
