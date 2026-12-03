"""Device insertion and parameter read/write helpers for Bitwig Studio.

Reads: bitwig · _settle
"""

from __future__ import annotations

import math
from pathlib import Path

from .. import bitwig
from ._settle import wait_until

_KINDS = ("bitwig", "vst2", "vst3", "clap", "file")
_POSITIONS = ("end", "before", "after", "replace")

_INSERT_DEVICE_JS = """
var ip;
if (args.position === "end") {
   ip = state.cursorTrack.endOfDeviceChainInsertionPoint();
} else if (args.position === "before") {
   ip = state.cursorDevice.beforeDeviceInsertionPoint();
} else if (args.position === "after") {
   ip = state.cursorDevice.afterDeviceInsertionPoint();
} else if (args.position === "replace") {
   ip = state.cursorDevice.replaceDeviceInsertionPoint();
} else {
   throw new Error("Unsupported insertion position: " + args.position);
}
if (args.kind === "bitwig") {
   var UUID = Java.type("java.util.UUID");
   ip.insertBitwigDevice(UUID.fromString(args.device_id));
} else if (args.kind === "vst2") {
   ip.insertVST2Device(Number(args.device_id));
} else if (args.kind === "vst3") {
   ip.insertVST3Device(String(args.device_id));
} else if (args.kind === "clap") {
   ip.insertCLAPDevice(String(args.device_id));
} else if (args.kind === "file") {
   ip.insertFile(String(args.device_id));
} else {
   throw new Error("Unsupported device kind: " + args.kind);
}
return { inserted: true };
"""

_SET_REMOTE_JS = """
if (!state.cursorDevice.exists().get()) {
   throw new Error("No selected cursor device in Bitwig");
}
for (var i = 0; i < args.updates.length; i++) {
   var u = args.updates[i];
   var param = state.remoteControls.getParameter(u.index);
   if (!param.exists().get()) {
      throw new Error("Remote control index " + u.index + " does not exist");
   }
   param.value().setImmediately(u.value);
}
return { updated: args.updates.length };
"""

_SET_DIRECT_JS = """
if (!state.cursorDevice.exists().get()) {
   throw new Error("No selected cursor device in Bitwig");
}
var resolution = 1001;
for (var i = 0; i < args.updates.length; i++) {
   var u = args.updates[i];
   var scaled = Math.round(u.value * (resolution - 1));
   state.cursorDevice.setDirectParameterValueNormalized(u.id, scaled, resolution);
}
return { updated: args.updates.length };
"""


def inspect_device(
    *,
    bridge_path: str | Path,
    connection_id: str | None = None,
    project_id: str | None = None,
) -> dict:
    """Read fresh cursor device metadata, Remote Controls, and direct parameters."""
    return bitwig.read(
        bridge_path=bridge_path,
        scope="device",
        connection_id=connection_id,
        project_id=project_id,
    )


def insert_device(
    kind: str,
    device_id: str | int,
    *,
    bridge_path: str | Path,
    position: str = "end",
    settle_timeout: float = 3.0,
    connection_id: str | None = None,
    project_id: str | None = None,
) -> dict:
    """Insert a Bitwig, VST2, VST3, CLAP device or file and wait for observer readback."""
    if kind not in _KINDS:
        raise ValueError(f"kind must be one of {_KINDS}, got {kind!r}")
    if position not in _POSITIONS:
        raise ValueError(f"position must be one of {_POSITIONS}, got {position!r}")
    if kind == "vst2":
        if not isinstance(device_id, int) or isinstance(device_id, bool):
            raise ValueError("vst2 device_id must be an integer plugin ID")
    elif not isinstance(device_id, str) or not device_id.strip():
        raise ValueError(f"{kind} device_id must be a nonempty string")

    before = inspect_device(
        bridge_path=bridge_path, connection_id=connection_id, project_id=project_id
    )
    bitwig.execute(
        _INSERT_DEVICE_JS,
        bridge_path=bridge_path,
        args={"kind": kind, "device_id": device_id, "position": position},
        connection_id=connection_id,
        project_id=project_id,
    )

    def _probe() -> dict:
        return inspect_device(
            bridge_path=bridge_path, connection_id=connection_id, project_id=project_id
        )

    def _settled(dev: dict) -> bool:
        if not dev.get("exists"):
            return False
        if not before.get("exists"):
            return True
        return (
            dev.get("name") != before.get("name")
            or len(dev.get("direct_parameters", [])) != len(before.get("direct_parameters", []))
            or bool(dev.get("direct_parameters"))
        )

    return wait_until(
        _probe, _settled, timeout=settle_timeout, description=f"{kind} device insertion"
    )


def set_parameters(
    updates: dict[int, float] | dict[str, float],
    *,
    bridge_path: str | Path,
    mode: str = "remote",
    tolerance: float = 0.02,
    settle_timeout: float = 2.0,
    connection_id: str | None = None,
    project_id: str | None = None,
) -> dict:
    """Set normalized (0..1) Remote Control or direct parameters and wait for readback."""
    if mode not in ("remote", "direct"):
        raise ValueError(f"mode must be 'remote' or 'direct', got {mode!r}")
    if not updates:
        raise ValueError("updates must be a nonempty mapping")

    before = inspect_device(
        bridge_path=bridge_path, connection_id=connection_id, project_id=project_id
    )
    if not before.get("exists"):
        raise bitwig.BridgeError("No selected cursor device in Bitwig")

    wire_updates = []
    expected: dict = {}
    for key, val in updates.items():
        if type(val) not in (int, float) or not math.isfinite(val) or not 0.0 <= val <= 1.0:
            raise ValueError(f"parameter {key!r} value {val!r} must be finite in 0..1")
        if mode == "remote":
            if not isinstance(key, int) or isinstance(key, bool) or not 0 <= key < 8:
                raise ValueError(f"remote parameter index {key!r} must be an integer in 0..7")
            wire_updates.append({"index": key, "value": float(val)})
            expected[key] = float(val)
        else:
            if not isinstance(key, str) or not key.strip():
                raise ValueError(f"direct parameter id {key!r} must be a nonempty string")
            wire_updates.append({"id": key, "value": float(val)})
            expected[key] = float(val)

    bitwig.execute(
        _SET_REMOTE_JS if mode == "remote" else _SET_DIRECT_JS,
        bridge_path=bridge_path,
        args={"updates": wire_updates},
        connection_id=connection_id,
        project_id=project_id,
    )

    def _probe() -> dict:
        return inspect_device(
            bridge_path=bridge_path, connection_id=connection_id, project_id=project_id
        )

    def _settled(dev: dict) -> bool:
        if mode == "remote":
            by_idx = {p["index"]: p["value"] for p in dev.get("remote_controls", [])}
            return all(
                idx in by_idx and abs(by_idx[idx] - target) <= tolerance
                for idx, target in expected.items()
            )
        by_id = {p["id"]: p["value"] for p in dev.get("direct_parameters", [])}
        return all(
            pid in by_id and by_id[pid] is not None and abs(by_id[pid] - target) <= tolerance
            for pid, target in expected.items()
        )

    after = wait_until(
        _probe, _settled, timeout=settle_timeout, description=f"Bitwig {mode} parameters"
    )
    return {"before": before, "after": after}
