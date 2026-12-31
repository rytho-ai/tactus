"""Execute native JavaScript in Bitwig Studio through the packaged TactusMCP Controller Script.

Transport, instance discovery, errors, fresh reads and runtime JS execution belong here.
Work-authored code owns musical values. Bitwig state is external input.

Reads: _contracts · runtime.tool · _instances · stdlib TCP/JSON
"""

from __future__ import annotations

import json
import math
import socket
import struct
import time
import uuid
from pathlib import Path

from .._contracts import json_copy, strict_json
from .._inputs import ToolError, tool
from ._instances import available, select

PROTOCOL = 1
SCRIPT_NAME = "TactusMCP"
SCRIPT_FILENAME = "TactusMCP.control.js"

__all__ = [
    "PROTOCOL",
    "SCRIPT_FILENAME",
    "SCRIPT_NAME",
    "BridgeError",
    "BridgeTimeout",
    "connections",
    "execute",
    "read",
    "script",
]


class BridgeError(RuntimeError):
    """Bitwig is unavailable, the transport failed, or native JavaScript raised an error."""


class BridgeTimeout(TimeoutError):
    """Completion is unknown; inspect Bitwig state before retrying."""


def script() -> Path:
    """Packaged Controller Script file; copy it to Bitwig Studio/Controller Scripts/TactusMCP."""
    return Path(__file__).with_name("bitwig") / SCRIPT_FILENAME


def connections(*, bridge_path: str | Path) -> list[dict]:
    """List fresh Bitwig Studio processes using this installed Controller Script."""
    base = Path(bridge_path).expanduser().resolve() / "tactus-bridge"
    return [{
        "connection_id": row["connection_id"],
        "bridge_path": str(base.parent),
        "port": row["heartbeat"].get("port"),
        "isolated": row["root"] != base,
    } for row in available(base, protocol=PROTOCOL)]


def _recv_exact(sock: socket.socket, count: int) -> bytes:
    chunks: list[bytes] = []
    got = 0
    while got < count:
        chunk = sock.recv(count - got)
        if not chunk:
            raise EOFError("Bitwig bridge connection closed unexpectedly")
        chunks.append(chunk)
        got += len(chunk)
    return b"".join(chunks)


def _frame(obj: dict) -> bytes:
    encoded = json.dumps(obj, allow_nan=False, separators=(",", ":")).encode("utf-8")
    return struct.pack(">I", len(encoded)) + encoded


def _handshake(sock: socket.socket, *, instance: str, timeout: float) -> None:
    """Confirm setReceiveCallback is active via a read-only ping before sending mutations."""
    deadline = time.monotonic() + min(timeout, 2.0)
    ping_id = f"ping-{uuid.uuid4().hex[:8]}"
    ping_frame = _frame({
        "protocol": PROTOCOL, "id": ping_id, "instance": instance, "op": "ping",
    })
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Bitwig handshake ping timed out")
        sock.settimeout(min(0.2, remaining))
        sock.sendall(ping_frame)
        try:
            hdr = _recv_exact(sock, 4)
            (length,) = struct.unpack(">I", hdr)
            raw = _recv_exact(sock, length).decode("utf-8")
            reply = strict_json(raw)
            if reply.get("id") == ping_id and reply.get("ok") is True:
                return
            raise BridgeError(f"Unexpected Bitwig handshake reply: {reply!r}")
        except TimeoutError:
            # Controller thread may not have attached setReceiveCallback yet; safe to retry ping.
            continue


def _send_request(payload: dict, *, bridge_path: str | Path, timeout: float,
                  connection_id: str | None) -> dict:
    if type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be a finite positive number of seconds")
    resolved = Path(bridge_path).expanduser().resolve()
    base = resolved / "tactus-bridge"
    try:
        endpoint = select(base, connection_id)
        heartbeat = endpoint["heartbeat"]
        instance = heartbeat.get("instance", endpoint["connection_id"])
        host = heartbeat.get("host", "127.0.0.1")
        port = heartbeat.get("port")
    except ValueError as exc:
        raise BridgeError(
            f"Bitwig bridge unavailable at {base}: {exc}. "
            f"Run tactus connect to install {script()} and add Tactus > TactusMCP "
            "in Bitwig Settings > Controllers."
        ) from exc
    if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
        raise BridgeError(f"Bitwig bridge heartbeat at {base} is missing a valid TCP port")
    try:
        tool(str(resolved / SCRIPT_FILENAME))
    except (ToolError, OSError) as exc:
        raise BridgeError(f"Cannot read installed Bitwig Controller Script: {exc}") from exc

    request_id = uuid.uuid4().hex
    wire_request = {
        "protocol": PROTOCOL,
        "id": request_id,
        "instance": instance,
        **payload,
    }
    frame = _frame(wire_request)
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            _handshake(sock, instance=instance, timeout=timeout)
            sock.settimeout(timeout)
            sock.sendall(frame)
            header = _recv_exact(sock, 4)
            (length,) = struct.unpack(">I", header)
            raw = _recv_exact(sock, length).decode("utf-8")
    except TimeoutError:
        raise BridgeTimeout(
            f"Bitwig request {request_id} timed out after {timeout}s; execution may have started. "
            "Inspect Bitwig state before retrying."
        ) from None
    except (OSError, EOFError, UnicodeDecodeError) as exc:
        raise BridgeError(f"Bitwig transport failed for request {request_id}: {exc}") from exc

    try:
        reply = strict_json(raw)
        if (reply["id"] != request_id or reply["instance"] != instance
                or type(reply["ok"]) is not bool):
            raise ValueError("reply identity/status mismatch")
        if reply["ok"] and "result" not in reply:
            raise ValueError("missing result")
    except (ValueError, KeyError, TypeError) as exc:
        raise BridgeError(f"Invalid Bitwig reply for request {request_id}: {exc}") from exc
    if not reply["ok"]:
        raise BridgeError(reply.get("error", "Native Bitwig request failed"))
    return reply["result"]


def read(*, bridge_path: str | Path, scope: str = "summary", timeout: float = 30,
         connection_id: str | None = None, project_id: str | None = None):
    """Read fresh summary/device/notes state from Bitwig's pre-declared observers."""
    if scope not in ("summary", "device", "notes"):
        raise ValueError(f"Unsupported Bitwig read scope: {scope!r}")
    if project_id is not None and (not isinstance(project_id, str) or not project_id):
        raise ValueError("project_id must be a nonempty runtime project ID")
    return _send_request(
        {"op": "read", "scope": scope, "project_id": project_id},
        bridge_path=bridge_path, timeout=timeout, connection_id=connection_id,
    )


def execute(code: str, *, bridge_path: str | Path, args=None, timeout: float = 30,
            connection_id: str | None = None, project_id: str | None = None):
    """Run JavaScript inside Bitwig's Controller API; return finite JSON result.

    Code receives `host`, `state` (pre-declared banks/cursors/recorder), and `args`.
    Use `return <value>;` to return JSON data. Calling `host.create*` outside `init()`
    is rejected by Bitwig. Mutations settle asynchronously (~100-400ms) and have no
    multi-operation Undo grouping. Errors/timeouts never imply rollback or retry.
    """
    if not isinstance(code, str) or not code.strip():
        raise ValueError("code must be nonempty native JavaScript")
    if project_id is not None and (not isinstance(project_id, str) or not project_id):
        raise ValueError("project_id must be a nonempty runtime project ID")
    bindings = json_copy(args)
    return _send_request(
        {"op": "eval", "code": code, "args": bindings, "project_id": project_id},
        bridge_path=bridge_path, timeout=timeout, connection_id=connection_id,
    )
