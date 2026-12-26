"""Validated runtime and mutable application settings."""
from __future__ import annotations
import copy
import hashlib
import ipaddress
import json
import os
import re
import secrets
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

ITERATIONS = 350_000
DEFAULTS = {
    "brand": "Nano",
    "title": "想去哪里？",
    "subtitle": "输入网址或搜索词，使用你的私人浏览器。",
    "login_title": "私人浏览器",
    "login_subtitle": "请输入访问密码以继续。",
    "footer": "仅限受邀用户 · 请勿在代理网页输入敏感信息",
    "region": "NAT · 私人节点",
    "accent": "#65dfbb",
    "home_url": "",
    "shortcuts": [
        {"label": "YouTube", "url": "https://www.youtube.com/"},
        {"label": "播放测试", "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw"},
        {"label": "出口 IP", "url": "https://api.ipify.org/?format=json"},
    ],
    "youtube_light": True,
    "transport": "libcurl",
    "session_hours": 24,
}
TEXT_FIELDS = {"brand": 32, "title": 80, "subtitle": 180, "login_title": 80,
               "login_subtitle": 180, "footer": 180, "region": 64}
HOST_RE = re.compile(r"[a-zA-Z0-9](?:[a-zA-Z0-9.-]{0,251}[a-zA-Z0-9])?\Z")
HEX_RE = re.compile(r"#[0-9a-fA-F]{6}\Z")


def url(value, allow_empty=False):
    if value == "" and allow_empty:
        return value
    if not isinstance(value, str) or not 1 <= len(value) <= 2048 or any(ord(c) < 32 for c in value):
        raise ValueError("网址格式错误")
    u = urlsplit(value)
    if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
        raise ValueError("网址必须是 HTTP/HTTPS，且不得包含登录凭据")
    _ = u.port
    return value


def canonical_host(value):
    if not isinstance(value, str) or not value or len(value) > 253 or any(c.isspace() for c in value):
        raise ValueError("无效主机名")
    value = value.strip("[]").lower().rstrip(".")
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        value = value.encode("idna").decode("ascii")
        if not HOST_RE.fullmatch(value) or ".." in value:
            raise ValueError("无效主机名")
        return value


def hostport(host, port):
    # RFC 3986 IPv6 literal.
    return ("[" + host + "]" if ":" in host else host) + (f":{port}" if port != 443 else "")


def make_origin(host, port):
    return "https://" + hostport(canonical_host(host), port)


def password_record(password):
    if not isinstance(password, str) or not (8 <= len(password) <= 128):
        raise ValueError("密码须为 8–128 个字符")
    salt = secrets.token_bytes(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return {"salt": salt.hex(), "verifier": key.hex()}


def public_settings(data):
    return {k: copy.deepcopy(data[k]) for k in DEFAULTS}


def validate_landing(values):
    if not isinstance(values, dict):
        raise ValueError("无效设置")
    out = copy.deepcopy(DEFAULTS)
    if any(k not in DEFAULTS for k in values):
        raise ValueError("未知设置字段")
    out.update(values)
    for key, limit in TEXT_FIELDS.items():
        val = out[key]
        if not isinstance(val, str) or len(val) > limit or (key in ("brand", "title", "login_title") and not val.strip()):
            raise ValueError(f"{key} 字数超出范围")
        if any(ord(c) < 32 for c in val):
            raise ValueError(f"{key} 不允许控制字符")
    if not isinstance(out["accent"], str) or not HEX_RE.fullmatch(out["accent"]):
        raise ValueError("主题色须使用 #RRGGBB")
    url(out["home_url"], allow_empty=True)
    if not isinstance(out["shortcuts"], list) or len(out["shortcuts"]) > 12:
        raise ValueError("最多 12 个快捷入口")
    for s in out["shortcuts"]:
        if (not isinstance(s, dict) or set(s) != {"label", "url"} or
                not isinstance(s["label"], str) or not s["label"].strip() or len(s["label"]) > 40
                or any(ord(c) < 32 for c in s["label"])):
            raise ValueError("快捷入口标签无效")
        url(s["url"])
    if type(out["youtube_light"]) is not bool or out["transport"] not in ("libcurl", "epoxy"):
        raise ValueError("无效的传输设置")
    if type(out["session_hours"]) is not int or not 1 <= out["session_hours"] <= 168:
        raise ValueError("会话时长应为 1–168 小时")
    return out


def atomic_json(path, value):
    path = Path(path)
    fd, name = tempfile.mkstemp(prefix=".nano-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(value, f, ensure_ascii=False, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.chmod(name, 0o600)
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


class Settings:
    def __init__(self, path):
        self.path = Path(path)
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        self.landing = validate_landing(raw.get("landing", {}))
        self.auth = {}
        for role in ("viewer", "admin"):
            rec = raw["auth"][role]
            if len(bytes.fromhex(rec["salt"])) != 16 or len(bytes.fromhex(rec["verifier"])) != 32:
                raise ValueError("无效密码记录")
            self.auth[role] = rec

    def update(self, landing=None, password_updates=None):
        checked = self.landing if landing is None else validate_landing(landing)
        auth = self.auth.copy()
        if password_updates:
            for role, pw in password_updates.items():
                if role not in auth:
                    raise ValueError("未知身份")
                auth[role] = password_record(pw)
        atomic_json(self.path, {"landing": checked, "auth": auth})
        self.landing, self.auth = checked, auth


def load_runtime(path):
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    for name in ("app_dir", "settings", "cert", "key", "edge_log"):
        if not isinstance(d.get(name), str) or not Path(d[name]).is_absolute():
            raise ValueError(f"需要绝对路径: {name}")
    d["host"] = canonical_host(d["host"])
    for name in ("direct_port","public_port","admin_port","admin_public_port","cf_port","discovery_port"):
        if type(d.get(name)) is not int or not 0 <= d[name] <= 65535:
            raise ValueError(f"端口错误: {name}")
    if not d["direct_port"] or not d["public_port"] or not d["admin_port"] or not d["admin_public_port"]:
        raise ValueError("直连与管理端口不可为 0")
    if d["direct_port"] == d["admin_port"]:
        raise ValueError("直连与管理端口须不同")
    listeners = [d["direct_port"],d["admin_port"]]+[d[k] for k in ("cf_port","discovery_port") if d[k]]
    if len(listeners)!=len(set(listeners)):
        raise ValueError("监听端口冲突")
    if d["public_port"]==d["admin_public_port"]:
        raise ValueError("公网入口端口须不同")
    if d["admin_bind"] not in ("127.0.0.1","0.0.0.0","::1","::"):
        raise ValueError("不支持的管理监听地址")
    if d.get("bind","0.0.0.0") not in ("0.0.0.0","127.0.0.1","::","::1"):
        raise ValueError("不支持的监听地址")
    if type(d.get("max_streams")) is not int or not 8<=d["max_streams"]<=256:
        raise ValueError("max_streams 须为 8–256")
    if type(d.get("max_clients")) is not int or not 1<=d["max_clients"]<=32:
        raise ValueError("max_clients 须为 1–32")
    if type(d.get("streams_per_client")) is not int or not 4<=d["streams_per_client"]<=min(128,d["max_streams"]):
        raise ValueError("streams_per_client 超出范围")
    d["blocked_ips"]=[str(ipaddress.ip_address(x)) for x in d.get("blocked_ips",[])]
    d["outbound_ipv6"]=bool(d.get("outbound_ipv6",False))
    d["direct_origin"]=make_origin(d["host"],d["public_port"])
    # An SSH local forward can set Host localhost or 127.0.0.1;
    # those origins are accepted on admin only if loopback bound.
    d["admin_origin"]=make_origin(d["host"],d["admin_public_port"])
    return d
