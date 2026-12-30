"""Stateless MCP routing. No shared active-session pointer."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sys

from mcp.server.fastmcp import FastMCP

sys.path.insert(0, str(Path(__file__).parent / "plugin" / "python3.11libs"))
import k_houdini_wire as wire

mcp = FastMCP("K_HoudiniMCP", instructions=(
    "List sessions first. Match the user's exact absolute hip path or unique project "
    "directory. Never guess between duplicates. Supply the verified hip and session_id "
    "for execution. Never automatically retry failed writes."))


def process_exited(pid):
    # Only prune proven dead owners. Access denied or a busy UI is not a crash.
    import _winapi
    try:
        handle = _winapi.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    except OSError as exc:
        return exc.winerror == 87  # ERROR_INVALID_PARAMETER for an absent PID
    try:
        return _winapi.WaitForSingleObject(handle, 0) == 0
    finally:
        _winapi.CloseHandle(handle)


def probe(path):
    try:
        record = json.loads(path.read_text(encoding="utf8"))
        if os.name == "nt" and process_exited(record["pid"]):
            path.unlink(missing_ok=True)
            return None
        info = wire.request(record, {"op": "inspect"})
        if (info["session_id"], info["pid"], info["port"]) != (
                path.stem, record["pid"], record["port"]):
            raise ValueError("Identity mismatch")
        return info, record, None
    except Exception as exc:
        return None, None, {"session_id": path.stem, "reason": str(exc)}


def discover():
    with ThreadPoolExecutor(max_workers=8) as pool:
        return [row for row in pool.map(probe, wire.ROOT.glob("*.json")) if row]


@mcp.tool()
def list_sessions() -> dict:
    """Read live HIP paths, IDs, PIDs and ports. Unreachable records are excluded."""
    rows = discover()
    return {"sessions": [i for i, _, _ in rows if i],
            "unavailable": [e for _, _, e in rows if e]}


def resolve(hip=None, project=None, session_id=None, pid=None):
    if not any((hip, project, session_id, pid)):
        raise ValueError("Specify a target")
    for path in (hip, project):
        if path is not None and not os.path.isabs(path):
            raise ValueError("Use absolute paths")
    candidates = []
    for info, record, error in discover():
        if error:
            if not session_id or error["session_id"] == session_id:
                raise ValueError("Unreachable session. Inspect list_sessions and specify a live session_id.")
            continue
        if session_id and session_id != info["session_id"]:
            continue
        if pid is not None and pid != info["pid"]:
            continue
        actual = Path(wire.canonical(info["hip"]))
        if hip and actual != Path(wire.canonical(hip)):
            continue
        if project and (info["untitled"] or not actual.is_relative_to(wire.canonical(project))):
            continue
        if info["untitled"] and not (session_id or pid):
            continue
        candidates.append((info, record))
    if len(candidates) != 1:
        raise ValueError(f"{len(candidates)} matching sessions. Inspect list_sessions and specify a unique target.")
    return candidates[0]


@mcp.tool()
def find_session(hip: str | None = None, project: str | None = None,
                 session_id: str | None = None, pid: int | None = None) -> dict:
    """Resolve a unique live session by exact HIP, containing project directory, ID or PID."""
    return resolve(hip, project, session_id, pid)[0]


@mcp.tool()
def execute_python(code: str, hip: str, session_id: str | None = None) -> dict:
    """Execute trusted Python in Houdini with hou injected. Set result to JSON data.
    Requires an absolute expected HIP path. Include session_id for duplicate or new scenes.
    This can modify the scene and files. Save explicitly when intended. Never retry blindly.
    """
    if not hip:
        raise ValueError("Expected HIP path required")
    info, record = resolve(hip=hip, session_id=session_id)
    return wire.request(record, dict(op="execute", session_id=info["session_id"],
                                     hip=info["hip"], code=code), timeout=305)


if __name__ == "__main__":
    mcp.run(transport="stdio")
