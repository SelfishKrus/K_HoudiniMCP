"""Authenticated, bounded JSON frames. Both peers prove possession before sending code."""
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import socket

ROOT = Path(os.environ["LOCALAPPDATA"]) / "K_HoudiniMCP" / "sessions"
HOST = "127.0.0.1"
LIMIT = 8 * 1024 * 1024


def canonical(path):
    return os.path.normcase(os.path.realpath(path))


def sign(key, data):
    return hmac.digest(key, data, hashlib.sha256)


def read(sock, size):
    data = bytearray()
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise EOFError("Connection closed")
        data.extend(chunk)
    return bytes(data)


def check(actual, expected):
    if not hmac.compare_digest(actual, expected):
        raise ValueError("Session authentication failed")


def send(sock, key, tag, obj):
    data = json.dumps(obj, allow_nan=False).encode()
    if len(data) > LIMIT:
        raise ValueError("Message exceeds 8 MiB")
    sock.sendall(len(data).to_bytes(4, "big") + sign(key, tag + data) + data)


def receive(sock, key, tag):
    size = int.from_bytes(read(sock, 4), "big")
    if size > LIMIT:
        raise ValueError("Message exceeds 8 MiB")
    mac = read(sock, 32)
    data = read(sock, size)
    check(mac, sign(key, tag + data))
    return json.loads(data)


def request(record, payload, timeout=2):
    key = bytes.fromhex(record["key"])
    with socket.create_connection((HOST, record["port"]), timeout=2) as sock:
        challenge = secrets.token_bytes(32)
        sock.sendall(challenge)
        nonce = challenge + read(sock, 32)
        check(read(sock, 32), sign(key, b"server" + nonce))
        send(sock, key, b"request" + nonce, payload)
        sock.settimeout(timeout)
        reply = receive(sock, key, b"reply" + nonce)
        if "error" in reply:
            raise RuntimeError(reply["error"])
        return reply["value"]
