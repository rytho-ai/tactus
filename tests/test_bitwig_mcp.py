"""MCP server tests for Bitwig tools alongside REAPER/Live."""

from __future__ import annotations

import asyncio
import json
import socket
import struct
import threading
import time
from pathlib import Path

from mcp import types

from tactus import connect as setup
from tactus.bridges import bitwig
from tactus.mcp import create_server


def _start_fake_peer(handler, *, instance: str = "bwmcp1"):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", 0))
    sock.listen(4)
    port = sock.getsockname()[1]
    stop = threading.Event()

    def serve():
        sock.settimeout(0.2)
        while not stop.is_set():
            try:
                conn, _ = sock.accept()
            except (TimeoutError, OSError):
                continue
            with conn:
                while True:
                    hdr = conn.recv(4)
                    if len(hdr) < 4:
                        break
                    (n,) = struct.unpack(">I", hdr)
                    raw = b""
                    while len(raw) < n:
                        chunk = conn.recv(n - len(raw))
                        if not chunk:
                            break
                        raw += chunk
                    req = json.loads(raw.decode("utf-8"))
                    if req.get("op") == "ping":
                        resp = {"id": req["id"], "instance": instance, "ok": True, "result": {"ready": True}}
                    else:
                        resp = handler(req, instance)
                    encoded = json.dumps(resp).encode("utf-8")
                    conn.sendall(struct.pack(">I", len(encoded)) + encoded)

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    return sock, port, stop, thread


def _install_fake_bridge(tmp_path: Path, *, port: int, instance: str = "bwmcp1") -> Path:
    bridge_dir = tmp_path / "TactusMCP"
    bridge_dir.mkdir(parents=True, exist_ok=True)
    (bridge_dir / bitwig.SCRIPT_FILENAME).write_bytes(bitwig.script().read_bytes())
    hb = bridge_dir / "tactus-bridge" / "instances" / instance / "heartbeat.json"
    hb.parent.mkdir(parents=True, exist_ok=True)
    hb.write_text(json.dumps({
        "protocol": bitwig.PROTOCOL, "instance": instance,
        "host": "127.0.0.1", "port": port, "time": time.time(),
    }), encoding="utf-8")
    return bridge_dir


def test_bitwig_mcp_lists_tools_and_executes_against_fake_peer(tmp_path):
    def handle(req, instance):
        if req["op"] == "read":
            return {"id": req["id"], "instance": instance, "ok": True,
                    "result": {"project_id": f"{instance}:Song", "project_name": "Song",
                               "tracks": [], "scope": req["scope"]}}
        return {"id": req["id"], "instance": instance, "ok": True,
                "result": {"echo": req["args"]}}

    sock, port, stop, thread = _start_fake_peer(handle, instance="bwmcp1")
    try:
        bridge_dir = _install_fake_bridge(tmp_path, port=port, instance="bwmcp1")
        server = create_server(bitwig_path=bridge_dir)

        async def run():
            list_handler = server.request_handlers[types.ListToolsRequest]
            call_handler = server.request_handlers[types.CallToolRequest]

            listed = await list_handler(types.ListToolsRequest())
            names = [tool.name for tool in listed.root.tools]
            assert names == ["tactus_connections", "bitwig_status", "bitwig_execute"]
            exec_tool = next(t for t in listed.root.tools if t.name == "bitwig_execute")
            assert "undo" not in exec_tool.inputSchema["properties"]

            conns_resp = await call_handler(types.CallToolRequest(
                params=types.CallToolRequestParams(name="tactus_connections", arguments={})
            ))
            conns = conns_resp.root.structuredContent["connections"]
            assert len(conns) == 1
            assert conns[0]["daw"] == "bitwig"
            assert conns[0]["status"] == "ready"
            assert conns[0]["projects"][0]["project_id"] == "bwmcp1:Song"

            status_resp = await call_handler(types.CallToolRequest(
                params=types.CallToolRequestParams(
                    name="bitwig_status",
                    arguments={"scope": "device", "connection_id": "bwmcp1"},
                )
            ))
            assert status_resp.root.structuredContent["status"] == "ready"
            assert status_resp.root.structuredContent["project"]["scope"] == "device"

            exec_resp = await call_handler(types.CallToolRequest(
                params=types.CallToolRequestParams(
                    name="bitwig_execute",
                    arguments={"code": "return {echo: args};", "args": {"n": 7},
                               "connection_id": "bwmcp1", "project_id": "bwmcp1:Song"},
                )
            ))
            assert exec_resp.root.structuredContent == {"result": {"echo": {"n": 7}}}

        asyncio.run(run())
    finally:
        stop.set()
        sock.close()
        thread.join(timeout=1.0)


def test_connect_installs_and_checks_bitwig_controller_script(tmp_path):
    scripts_dir = tmp_path / "Controller Scripts"
    scripts_dir.mkdir()
    checked = setup.connect(bitwig_scripts=scripts_dir, check=True)
    assert checked["bitwig"]["state"] == "not_installed"
    assert not (scripts_dir / "TactusMCP").exists()

    installed = setup.connect(bitwig_scripts=scripts_dir)
    assert installed["bitwig"]["state"] == "installed"
    assert installed["bitwig"]["active"] is False
    target = scripts_dir / "TactusMCP" / bitwig.SCRIPT_FILENAME
    assert target.read_bytes() == bitwig.script().read_bytes()

    hb = scripts_dir / "TactusMCP" / "tactus-bridge" / "instances" / "bw1" / "heartbeat.json"
    hb.parent.mkdir(parents=True)
    hb.write_text(json.dumps({"protocol": 1, "instance": "bw1", "port": 47392, "time": time.time()}))
    active_report = setup.connect(bitwig_scripts=scripts_dir, check=True)
    assert active_report["bitwig"]["active"] is True
    assert "active" in active_report["bitwig"]["next_step"]
