"""Wisp v1 TCP relay with fixed limits and public-address-only egress."""
from __future__ import annotations

import asyncio
import contextlib
import ipaddress
import re
import socket
import struct
from dataclasses import dataclass

from aiohttp import web, WSMsgType

WINDOW = 16
FRAME_LIMIT = 256 * 1024
TOTAL_BUFFER = 8 * 1024 * 1024
READ_SIZE = 32 * 1024
HOST = re.compile(r"[a-zA-Z0-9._:-]{1,253}\Z")
CONNECT, DATA, CONTINUE, CLOSE = 1, 2, 3, 4


def public_ip(value, blocked=()):
    try:
        ip = ipaddress.ip_address(value.split("%")[0])
        # IPv4 mapped IPv6 addresses inherit IPv4 restrictions.
        if getattr(ip, "ipv4_mapped", None):
            ip = ip.ipv4_mapped
        return (ip.is_global and not ip.is_multicast and not ip.is_reserved
                and not ip.is_loopback and not ip.is_link_local
                and not ip.is_unspecified and str(ip) not in blocked)
    except ValueError:
        return False


class DestinationBlocked(ValueError):
    pass


async def public_connector(host, port, cfg):
    if port not in (80, 443) or not HOST.fullmatch(host):
        raise DestinationBlocked("destination")
    if host.rstrip(".").lower() == cfg["host"]:
        raise DestinationBlocked("self")
    loop = asyncio.get_running_loop()
    family = socket.AF_UNSPEC if cfg["outbound_ipv6"] else socket.AF_INET
    addresses = await asyncio.wait_for(
        loop.getaddrinfo(host, port, type=socket.SOCK_STREAM, family=family), timeout=6)
    allowed = []
    blocked = set(cfg.get("blocked_ips", ()))
    try:
        blocked.add(str(ipaddress.ip_address(cfg["host"])))
    except ValueError:
        pass
    for af, _, _, _, addr in addresses:
        ip = addr[0]
        if public_ip(ip, blocked) and (af, ip) not in allowed:
            allowed.append((af, ip))
    # Resolve once; dial verified numerical addresses only (DNS rebinding safe).
    if not allowed:
        raise DestinationBlocked("non-public destination")
    last = None
    for af, ip in allowed[:4]:
        try:
            return await asyncio.wait_for(
                asyncio.open_connection(ip, port, family=af, limit=64*1024), timeout=4)
        except (OSError, asyncio.TimeoutError) as exc:
            last = exc
    raise last or OSError("connection failed")


@dataclass
class Stream:
    queue: asyncio.Queue
    task: asyncio.Task | None = None
    credits: int = WINDOW


class Relay:
    def __init__(self, config, auth, connector=public_connector):
        self.config = config
        self.auth = auth
        self.connector = connector
        self.active = 0
        self.clients = 0
        self.buffers = 0
        self.up = 0
        self.down = 0

    async def handler(self, r):
        self.auth.require(r, "viewer")
        if self.clients >= self.config["max_clients"]:
            raise web.HTTPTooManyRequests(text="服务器连接已满，请稍后重试")
        token = self.auth.token(r, "viewer")
        self.clients += 1
        ws = web.WebSocketResponse(heartbeat=25, max_msg_size=FRAME_LIMIT+5,
                                   compress=False, autoping=True)
        streams = {}
        lock = asyncio.Lock()

        async def send(typ, sid, payload=b""):
            if not ws.closed:
                async with lock:
                    await asyncio.wait_for(ws.send_bytes(struct.pack("<BI", typ, sid)+payload), 30)

        async def keep_session():
            while not ws.closed:
                await asyncio.sleep(5)
                if not self.auth.active("viewer", token):
                    await ws.close(code=1008, message=b"session expired")
                    break

        async def run_stream(sid, stream, host, port):
            writer = None
            tasks = []
            reason = 2
            try:
                try:
                    reader, writer = await self.connector(host, port, self.config)
                except DestinationBlocked:
                    reason = 0x48
                    return
                except asyncio.TimeoutError:
                    reason = 0x43
                    return
                except socket.gaierror:
                    reason = 0x42
                    return
                except ConnectionRefusedError:
                    reason = 0x44
                    return
                except OSError:
                    reason = 0x42
                    return

                async def outgoing():
                    processed = 0
                    while True:
                        data = await stream.queue.get()
                        self.buffers -= len(data)
                        self.up += len(data)
                        writer.write(data)
                        await asyncio.wait_for(writer.drain(), 35)
                        processed += 1
                        if processed >= WINDOW:
                            # Client has used its complete credit window.
                            stream.credits = WINDOW
                            processed = 0
                            await send(CONTINUE, sid, struct.pack("<I", WINDOW))

                async def incoming():
                    while True:
                        data = await asyncio.wait_for(reader.read(READ_SIZE), 150)
                        if not data:
                            return
                        self.down += len(data)
                        await send(DATA, sid, data)

                tasks = [asyncio.create_task(outgoing()), asyncio.create_task(incoming())]
                done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    task.result()
            except asyncio.CancelledError:
                reason = 2
                raise
            except asyncio.TimeoutError:
                reason = 0x47
            except (ConnectionError, OSError, RuntimeError):
                reason = 3
            finally:
                # Release accounting and socket before a cancellation point in cleanup.
                for t in tasks:
                    t.cancel()
                if writer:
                    writer.close()
                if streams.get(sid) is stream:
                    streams.pop(sid, None)
                    self.active -= 1
                while not stream.queue.empty():
                    self.buffers -= len(stream.queue.get_nowait())
                if tasks:
                    await asyncio.gather(*tasks, return_exceptions=True)
                if writer:
                    with contextlib.suppress(Exception):
                        await asyncio.wait_for(writer.wait_closed(), 1)
                with contextlib.suppress(Exception):
                    await send(CLOSE, sid, bytes([reason]))

        check = None
        try:
            await ws.prepare(r)
            await send(CONTINUE, 0, struct.pack("<I", WINDOW))
            check = asyncio.create_task(keep_session())
            async for msg in ws:
                if msg.type != WSMsgType.BINARY or len(msg.data)<5 or not self.auth.active("viewer", token):
                    break
                typ, sid = struct.unpack_from("<BI", msg.data)
                data = msg.data[5:]
                if sid == 0:
                    continue
                if typ == CONNECT:
                    if sid in streams:
                        # Duplicate ID is a protocol error; do not replace an active socket.
                        await ws.close(code=1002)
                        break
                    if len(data)<4 or data[0]!=1:
                        await send(CLOSE, sid, b"\x41")
                        continue
                    port = struct.unpack_from("<H", data, 1)[0]
                    try:
                        host = data[3:].decode("ascii")
                    except UnicodeError:
                        host = ""
                    if port not in (80,443) or not HOST.fullmatch(host):
                        await send(CLOSE, sid, b"\x41")
                        continue
                    if self.active>=self.config["max_streams"] or len(streams)>=self.config["streams_per_client"]:
                        await send(CLOSE, sid, b"\x49")
                        continue
                    stream = Stream(asyncio.Queue(WINDOW))
                    streams[sid] = stream
                    self.active += 1
                    stream.task = asyncio.create_task(run_stream(sid, stream, host, port))
                elif typ == DATA and sid in streams:
                    stream = streams[sid]
                    if stream.credits<=0 or stream.queue.full() or self.buffers+len(data)>TOTAL_BUFFER:
                        stream.task.cancel()
                        # Task may not yet have run its finally block; yield so it can start.
                        await asyncio.gather(stream.task, return_exceptions=True)
                        if streams.get(sid) is stream:
                            streams.pop(sid)
                            self.active -= 1
                            while not stream.queue.empty():
                                self.buffers -= len(stream.queue.get_nowait())
                            await send(CLOSE, sid, b"\x49")
                        continue
                    stream.credits -= 1
                    self.buffers += len(data)
                    stream.queue.put_nowait(data)
                elif typ == CLOSE and sid in streams:
                    stream = streams[sid]
                    stream.task.cancel()
                    await asyncio.gather(stream.task, return_exceptions=True)
                    if streams.get(sid) is stream:
                        streams.pop(sid)
                        self.active -= 1
                        while not stream.queue.empty():
                            self.buffers -= len(stream.queue.get_nowait())
                elif typ not in (DATA, CLOSE):
                    await ws.close(code=1002)
                    break
        finally:
            if check:
                check.cancel()
                await asyncio.gather(check, return_exceptions=True)
            remain = list(streams.values())
            for stream in remain:
                stream.task.cancel()
            if remain:
                await asyncio.gather(*(s.task for s in remain), return_exceptions=True)
            for sid, stream in list(streams.items()):
                streams.pop(sid)
                self.active -= 1
                while not stream.queue.empty():
                    self.buffers -= len(stream.queue.get_nowait())
            self.clients -= 1
        return ws
