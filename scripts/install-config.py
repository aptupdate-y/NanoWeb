#!/usr/bin/env python3
"""Initialize password records and root-owned runtime settings (no plaintext)."""
import argparse
import json
import os
import socket
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from nanoweb.config import DEFAULTS, atomic_json, canonical_host, password_record, load_runtime

p=argparse.ArgumentParser()
p.add_argument("--runtime",required=True)
p.add_argument("--settings",required=True)
p.add_argument("--host",required=True)
p.add_argument("--direct-port",type=int,required=True)
p.add_argument("--public-port",type=int,required=True)
p.add_argument("--admin-port",type=int,required=True)
p.add_argument("--admin-public-port",type=int,required=True)
p.add_argument("--admin-bind",required=True)
p.add_argument("--cf-port",type=int,required=True)
p.add_argument("--discovery-port",type=int,required=True)
p.add_argument("--streams",type=int,required=True)
p.add_argument("--clients",type=int,required=True)
p.add_argument("--cert",required=True)
p.add_argument("--key",required=True)
p.add_argument("--probe",action="store_true")
a=p.parse_args()
if a.probe:
    sockets=[]
    try:
        for addr,port in [("0.0.0.0",a.direct_port),(a.admin_bind,a.admin_port),("127.0.0.1",a.cf_port),("0.0.0.0",a.discovery_port)]:
            if not port:continue
            s=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
            sockets.append(s)
            try:s.bind((addr,port))
            except OSError as exc:sys.exit(f"端口 {addr}:{port} 不可用: {exc}")
    finally:
        for s in sockets:s.close()
    print("监听端口自检通过")
    sys.exit()
pw=sys.stdin.readline().rstrip("\n")
admin=sys.stdin.readline().rstrip("\n")
if pw==admin:sys.exit("浏览密码和管理密码不能相同")
host=canonical_host(a.host)
try:
    blocked = sorted({a[4][0] for a in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)})
except OSError:
    blocked = []
    print("警告：域名尚不能解析，无法自动阻止其公网地址")
cfg={"app_dir":"/opt/nanoweb","settings":a.settings,"host":host,
     "bind":"0.0.0.0","direct_port":a.direct_port,"public_port":a.public_port,
     "admin_port":a.admin_port,"admin_public_port":a.admin_public_port,"admin_bind":a.admin_bind,
     "cf_port":a.cf_port,"discovery_port":a.discovery_port,
     "max_streams":a.streams,"max_clients":a.clients,"streams_per_client":min(a.streams,32),
     "cert":a.cert,"key":a.key,"edge_log":"/var/log/nanoweb/edge.log",
     "edge_pid":"/run/nanoweb-edge.pid","run_user":"nanoweb","edge_user":"nanoweb-edge",
     "outbound_ipv6":False,"blocked_ips":blocked}
atomic_json(a.runtime,cfg)
load_runtime(a.runtime)
atomic_json(a.settings,{"landing":DEFAULTS,"auth":{"viewer":password_record(pw),"admin":password_record(admin)}})
print("密码摘要及配置已生成")
