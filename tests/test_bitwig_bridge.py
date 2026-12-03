"""Unit tests for tactus.bridges.bitwig using a local fake TCP peer."""

from __future__ import annotations

import json
import socket
import struct
import threading
import time
from pathlib import Path

import pytest

from tactus.bridges import bitwig


class FakeBitwigPeer:
    """Minimal length-prefixed JSON TCP server mimicking TactusMCP.control.js."""

    def __init__(self, handler, *, instance: str = "bwinst01"):
        self.handler = handler
        self.instance = instance
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(4)
        self.port = self.sock.getsockname()[1]
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self):
        self.sock.settimeout(0.2)
        while not self._stop.is_set():
            try:
                conn, _ = self.sock.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            with conn:
                conn.settimeout(2.0)
                while True:
                    hdr = self._recv_exact(conn, 4)
                    if not hdr:
                        break
                    (n,) = struct.unpack(">I", hdr)
                    raw = self._recv_exact(conn, n)
                    if not raw:
                        break
                    req = json.loads(raw.decode("utf-8"))
                    if req.get("op") == "ping":
                        resp = {"id": req["id"], "instance": self.instance, "ok": True, "result": {"ready": True}}
                    else:
                        resp = self.handler(req, self.instance)
                    if resp is None:
                        time.sleep(0.5)
                        break
                    encoded = json.dumps(resp).encode("utf-8")
                    conn.sendall(struct.pack(">I", len(encoded)) + encoded)

    @staticmethod
    def _recv_exact(conn: socket.socket, count: int) -> bytes:
        buf = b""
        while len(buf) < count:
            chunk = conn.recv(count - len(buf))
            if not chunk:
                return b""
            buf += chunk
        return buf

    def close(self):
        self._stop.set()
        self.sock.close()
        self._thread.join(timeout=1.0)


def _install_fake_bridge(tmp_path: Path, *, port: int, instance: str = "bwinst01",
                         stale: bool = False) -> Path:
    bridge_dir = tmp_path / "TactusMCP"
    bridge_dir.mkdir(parents=True, exist_ok=True)
    (bridge_dir / bitwig.SCRIPT_FILENAME).write_bytes(bitwig.script().read_bytes())
    hb = bridge_dir / "tactus-bridge" / "instances" / instance / "heartbeat.json"
    hb.parent.mkdir(parents=True, exist_ok=True)
    hb.write_text(json.dumps({
        "protocol": bitwig.PROTOCOL,
        "instance": instance,
        "host": "127.0.0.1",
        "port": port,
        "time": time.time() - (60 if stale else 0),
        "host_version": "6.1.7",
        "api_version": 25,
    }), encoding="utf-8")
    return bridge_dir


def test_bundled_script_exists_and_declares_tactus_mcp():
    src = bitwig.script().read_text(encoding="utf-8")
    assert bitwig.script().name == "TactusMCP.control.js"
    assert "loadAPI(25);" in src
    assert 'host.defineController("Tactus", "TactusMCP"' in src


def test_connections_discovers_fresh_and_ignores_stale(tmp_path):
    bridge_dir = _install_fake_bridge(tmp_path, port=47392, instance="live1")
    _install_fake_bridge(tmp_path, port=47393, instance="stale1", stale=True)
    found = bitwig.connections(bridge_path=bridge_dir)
    assert len(found) == 1
    assert found[0]["connection_id"] == "live1"
    assert found[0]["port"] == 47392
    assert found[0]["isolated"] is True


def test_read_and_execute_roundtrip(tmp_path):
    seen = []

    def handle(req, instance):
        seen.append(req)
        if req["op"] == "read":
            return {"id": req["id"], "instance": instance, "ok": True,
                    "result": {"project_id": f"{instance}:Demo", "project_name": "Demo",
                               "scope": req["scope"]}}
        return {"id": req["id"], "instance": instance, "ok": True,
                "result": {"sum": req["args"]["a"] + req["args"]["b"]}}

    peer = FakeBitwigPeer(handle)
    try:
        bridge_dir = _install_fake_bridge(tmp_path, port=peer.port, instance=peer.instance)
        summary = bitwig.read(bridge_path=bridge_dir, scope="summary")
        assert summary == {"project_id": "bwinst01:Demo", "project_name": "Demo", "scope": "summary"}
        out = bitwig.execute("return {sum: args.a + args.b};",
                             bridge_path=bridge_dir, args={"a": 2, "b": 3},
                             project_id="bwinst01:Demo")
        assert out == {"sum": 5}
        assert seen[1]["project_id"] == "bwinst01:Demo"
    finally:
        peer.close()


def test_native_error_and_timeout_raise_distinct_exceptions(tmp_path):
    def handle(req, instance):
        if req["code"] == "hang":
            return None
        return {"id": req["id"], "instance": instance, "ok": False, "error": "boom"}

    peer = FakeBitwigPeer(handle)
    try:
        bridge_dir = _install_fake_bridge(tmp_path, port=peer.port, instance=peer.instance)
        with pytest.raises(bitwig.BridgeError, match="boom"):
            bitwig.execute("throw new Error('boom');", bridge_path=bridge_dir)
        with pytest.raises(bitwig.BridgeTimeout, match="timed out"):
            bitwig.execute("hang", bridge_path=bridge_dir, timeout=0.1)
    finally:
        peer.close()


def test_validation_rejects_empty_code_bad_scope_and_missing_heartbeat(tmp_path):
    bridge_dir = tmp_path / "TactusMCP"
    bridge_dir.mkdir()
    with pytest.raises(ValueError, match="nonempty"):
        bitwig.execute("   ", bridge_path=bridge_dir)
    with pytest.raises(ValueError, match="Unsupported Bitwig read scope"):
        bitwig.read(bridge_path=bridge_dir, scope="invalid")
    with pytest.raises(bitwig.BridgeError, match="unavailable"):
        bitwig.read(bridge_path=bridge_dir)
