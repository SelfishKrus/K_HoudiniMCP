"""One loopback listener per Houdini process. Only the main thread calls HOM."""
import atexit
from concurrent.futures import Future
import json
import os
import queue
import secrets
import socket
import threading
import traceback

import hou
import k_houdini_wire as wire

_pending = queue.Queue(maxsize=16)
_listener = None
_sid = secrets.token_hex(16)
_key = secrets.token_bytes(32)
_path = wire.ROOT / (_sid + ".json")


def identity():
    return dict(session_id=_sid, pid=os.getpid(), port=_listener.getsockname()[1],
                version=hou.applicationVersionString(), hip=hou.hipFile.path(),
                untitled=hou.hipFile.isNewFile(), job=hou.getenv("JOB"))


def dispatch(msg):
    info = identity()
    if msg["op"] == "inspect":
        return info
    if msg["op"] != "execute" or msg["session_id"] != _sid or msg["hip"] != info["hip"]:
        raise ValueError("Session or scene changed. Inspect again.")
    if hou.hipFile.isLoadingHipFile() or hou.hipFile.isShuttingDown():
        raise RuntimeError("Houdini is loading or exiting")
    scope = {"hou": hou, "result": None}
    exec(compile(msg["code"], "<K_HoudiniMCP>", "exec"), scope)
    return {"session": identity(), "result": scope["result"]}


def pump():
    try:
        msg, future = _pending.get_nowait()
    except queue.Empty:
        return
    if future.set_running_or_notify_cancel():
        try:
            future.set_result(dispatch(msg))
        except BaseException:
            future.set_exception(RuntimeError(traceback.format_exc()))


def handle(sock):
    with sock:
        sock.settimeout(3)
        try:
            challenge = wire.read(sock, 32)
            salt = secrets.token_bytes(32)
            nonce = challenge + salt
            sock.sendall(salt + wire.sign(_key, b"server" + nonce))
            msg = wire.receive(sock, _key, b"request" + nonce)
        except (OSError, EOFError, ValueError):
            return
        future = Future()
        try:
            _pending.put_nowait((msg, future))
            value = future.result(timeout=1.5 if msg["op"] == "inspect" else 300)
            wire.send(sock, _key, b"reply" + nonce, {"value": value})
        except Exception as exc:
            cancelled = future.cancel()
            detail = str(exc) or type(exc).__name__
            if not cancelled and msg.get("op") == "execute":
                detail += " (execution may have occurred, inspect before retrying)"
            try:
                wire.send(sock, _key, b"reply" + nonce, {"error": detail})
            except OSError:
                pass


def serve(listener):
    slots = threading.BoundedSemaphore(16)

    def worker(sock):
        try:
            handle(sock)
        finally:
            slots.release()

    while True:
        try:
            sock, _ = listener.accept()
        except OSError:
            return
        if slots.acquire(False):
            threading.Thread(target=worker, args=(sock,), daemon=True).start()
        else:
            sock.close()


def stop():
    if _listener:
        _listener.close()
    _path.unlink(missing_ok=True)


def start():
    global _listener
    if _listener or os.getenv("K_HOUDINI_DISABLE") == "1":
        return
    wire.ROOT.mkdir(parents=True, exist_ok=True)
    _listener = socket.socket()
    _listener.bind((wire.HOST, 0))
    _listener.listen(16)
    if hou.isUIAvailable():
        hou.ui.addEventLoopCallback(pump)
    threading.Thread(target=serve, args=(_listener,), daemon=True).start()
    atexit.register(stop)
    tmp = _path.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(pid=os.getpid(), port=_listener.getsockname()[1],
                                   key=_key.hex())), encoding="utf8")
    tmp.replace(_path)
