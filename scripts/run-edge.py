#!/usr/bin/env python3
import json,os,pwd
from pathlib import Path
cfg=json.loads(Path("/etc/nanoweb/runtime.json").read_text())
if not cfg["cf_port"]:raise SystemExit("CF disabled")
log=os.open(cfg["edge_log"],os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o644)
os.dup2(log,1);os.dup2(log,2);os.close(log)
Path(cfg["edge_pid"]).write_text(str(os.getpid()))
user=pwd.getpwnam(cfg["edge_user"])
os.setgroups([]);os.setgid(user.pw_gid);os.setuid(user.pw_uid)
os.environ.update(HOME="/var/lib/nanoweb-edge",GOMAXPROCS="1",GOMEMLIMIT="26MiB",GOGC="50")
path="/opt/nanoweb/cloudflared"
os.execv(path,[path,"tunnel","--no-autoupdate","--edge-ip-version","4","--protocol","http2","--url",f"http://127.0.0.1:{cfg['cf_port']}"])
