"""One-use challenge proofs, bounded per-role sessions, and login throttling."""
from __future__ import annotations

import hmac
import secrets
import time
from collections import OrderedDict

from aiohttp import web

CAP = 512
CHALLENGE_TTL = 90
RATE_WINDOW = 180
RATE_LIMIT = 6
COOKIE_NAMES = {"viewer": "__Host-nano-view", "admin": "__Host-nano-admin"}


def now():
    return time.monotonic()


def add(cache, key, value, cap=CAP):
    cache[key] = value
    cache.move_to_end(key)
    while len(cache) > cap:
        cache.popitem(last=False)


class Auth:
    def __init__(self, settings):
        self.settings = settings
        self.sessions = {"viewer": OrderedDict(), "admin": OrderedDict()}
        self.pending = OrderedDict()
        self.fails = OrderedDict()

    def token(self, request, role):
        return request.cookies.get(COOKIE_NAMES[role], "")

    def active(self, role, token):
        return self.sessions[role].get(token, 0) > now()

    def valid(self, request, role):
        return self.active(role, self.token(request, role))

    def require(self, request, role):
        if not self.valid(request, role):
            raise web.HTTPUnauthorized(text="请先登录")

    def clear(self, role):
        self.sessions[role].clear()
        for key in list(self.pending):
            if self.pending[key][0] == role:
                self.pending.pop(key, None)

    def challenge(self, role, ip):
        # Limit anonymous outstanding challenges without storing unbounded history.
        n = secrets.token_hex(32)
        add(self.pending, n, (role, ip, now() + CHALLENGE_TTL))
        return {"n": n, "s": self.settings.auth[role]["salt"], "iterations": 350000}

    def login(self, role, ip, payload):
        if not isinstance(payload, dict):
            raise web.HTTPBadRequest()
        key = (role, ip)
        failures = [t for t in self.fails.get(key, []) if now() - t < RATE_WINDOW]
        if len(failures) >= RATE_LIMIT:
            raise web.HTTPTooManyRequests(headers={"Retry-After": str(RATE_WINDOW)})
        n, proof = payload.get("n"), payload.get("p")
        record = self.pending.pop(n, None) if isinstance(n, str) and len(n) == 64 else None
        correct = False
        if (record and record[0] == role and record[1] == ip and record[2] >= now()
                and isinstance(proof, str) and len(proof) == 64):
            expected = hmac.digest(bytes.fromhex(self.settings.auth[role]["verifier"]), n.encode(), "sha256").hex()
            correct = hmac.compare_digest(expected, proof)
        if not correct:
            add(self.fails, key, failures + [now()])
            raise web.HTTPUnauthorized(text="密码错误")
        self.fails.pop(key, None)
        token = secrets.token_urlsafe(32)
        ttl = (self.settings.landing["session_hours"] if role == "viewer" else 2) * 3600
        add(self.sessions[role], token, now() + ttl, 128 if role == "viewer" else 32)
        response = web.json_response({"ok": True})
        response.set_cookie(COOKIE_NAMES[role], token, secure=True, httponly=True,
                            samesite="Strict", path="/", max_age=ttl)
        return response

    def logout(self, request, role):
        self.sessions[role].pop(self.token(request, role), None)
        response = web.json_response({"ok": True})
        response.set_cookie(COOKIE_NAMES[role], "", secure=True, httponly=True,
                            samesite="Strict", path="/", max_age=0)
        return response

    def count(self, role):
        return sum(t > now() for t in self.sessions[role].values())
