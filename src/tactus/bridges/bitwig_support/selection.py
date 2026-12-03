"""Selected Launcher/Arranger clip MIDI read/write helpers for Bitwig Studio.

Reads: bitwig · _settle
"""

from __future__ import annotations

import math
from pathlib import Path

from .. import bitwig
from ._settle import wait_until

_CLIP_TYPES = ("launcher", "arranger")

_READ_CLIP_JS = """
var clip = args.clip === "arranger" ? state.arrangerClip : state.launcherClip;
if (!clip.exists().get()) {
   return { exists: false, clip: args.clip, notes: [] };
}
var notes = [];
for (var x = 0; x < 32; x++) {
   for (var y = 0; y < args.key_span; y++) {
      var ns = clip.getStep(0, x, y);
      if (String(ns.state()) === "NoteOn") {
         notes.push({
            step: args.step_origin + x,
            key: args.key_origin + y,
            velocity: Number(ns.velocity()),
            duration: Number(ns.duration()),
            chance: Number(ns.chance())
         });
      }
   }
}
return {
   exists: true,
   clip: args.clip,
   loop_start: Number(clip.getLoopStart().get()),
   loop_length: Number(clip.getLoopLength().get()),
   key_origin: args.key_origin,
   step_origin: args.step_origin,
   step_size: args.step_size,
   notes: notes
};
"""

_WRITE_CLIP_JS = """
var clip = args.clip === "arranger" ? state.arrangerClip : state.launcherClip;
if (!clip.exists().get()) {
   throw new Error("No selected " + args.clip + " clip is active in Bitwig");
}
clip.setStepSize(args.step_size);
clip.scrollToKey(args.key_origin);
clip.scrollToStep(args.step_origin);
if (args.clear) {
   clip.clearSteps();
}
for (var i = 0; i < args.notes.length; i++) {
   var n = args.notes[i];
   clip.setStep(n.x, n.y, n.velocity, n.duration);
}
return { written: args.notes.length };
"""


def _validate_clip_args(clip: str, key_origin: int, step_origin: int, step_size: float) -> None:
    if clip not in _CLIP_TYPES:
        raise ValueError(f"clip must be one of {_CLIP_TYPES}, got {clip!r}")
    if not isinstance(key_origin, int) or isinstance(key_origin, bool) or not 0 <= key_origin <= 127:
        raise ValueError("key_origin must be an integer MIDI key in 0..127")
    if not isinstance(step_origin, int) or isinstance(step_origin, bool) or step_origin < 0:
        raise ValueError("step_origin must be a non-negative integer")
    if type(step_size) not in (int, float) or not math.isfinite(step_size) or step_size <= 0:
        raise ValueError("step_size must be a finite positive beat duration")


def read_notes(
    *,
    bridge_path: str | Path,
    clip: str = "launcher",
    key_origin: int = 0,
    step_origin: int = 0,
    step_size: float = 0.25,
    connection_id: str | None = None,
    project_id: str | None = None,
) -> dict:
    """Read MIDI notes from Bitwig's currently selected Launcher or Arranger cursor clip."""
    _validate_clip_args(clip, key_origin, step_origin, step_size)
    key_span = min(128, 128 - key_origin)
    return bitwig.execute(
        _READ_CLIP_JS,
        bridge_path=bridge_path,
        args={
            "clip": clip,
            "key_origin": key_origin,
            "key_span": key_span,
            "step_origin": step_origin,
            "step_size": step_size,
        },
        connection_id=connection_id,
        project_id=project_id,
    )


def write_notes(
    notes: list[dict],
    *,
    bridge_path: str | Path,
    clip: str = "launcher",
    key_origin: int = 0,
    step_origin: int = 0,
    step_size: float = 0.25,
    clear: bool = False,
    settle_timeout: float = 2.0,
    connection_id: str | None = None,
    project_id: str | None = None,
) -> dict:
    """Write MIDI notes into the selected Bitwig clip and wait for observer readback.

    Each note dict requires: `step` (int >= step_origin, within 32-step window),
    `key` (int MIDI pitch >= key_origin, within 0..127), `velocity` (int 1..127),
    and `duration` (positive beat length). Each `setStep` is its own Undo step in Bitwig.
    """
    _validate_clip_args(clip, key_origin, step_origin, step_size)
    prepared = []
    expected_coords = set()
    for row in notes:
        step = row["step"]
        key = row["key"]
        vel = row["velocity"]
        dur = row["duration"]
        if not isinstance(step, int) or isinstance(step, bool) or not step_origin <= step < step_origin + 32:
            raise ValueError(f"step {step!r} out of 32-step grid starting at {step_origin}")
        if not isinstance(key, int) or isinstance(key, bool) or not key_origin <= key <= 127:
            raise ValueError(f"key {key!r} out of MIDI range {key_origin}..127")
        if not isinstance(vel, int) or isinstance(vel, bool) or not 1 <= vel <= 127:
            raise ValueError(f"velocity {vel!r} must be an integer in 1..127")
        if type(dur) not in (int, float) or not math.isfinite(dur) or dur <= 0:
            raise ValueError(f"duration {dur!r} must be a finite positive beat duration")
        prepared.append({"x": step - step_origin, "y": key - key_origin, "velocity": vel, "duration": float(dur)})
        expected_coords.add((step, key))

    bitwig.execute(
        _WRITE_CLIP_JS,
        bridge_path=bridge_path,
        args={
            "clip": clip,
            "key_origin": key_origin,
            "step_origin": step_origin,
            "step_size": float(step_size),
            "clear": bool(clear),
            "notes": prepared,
        },
        connection_id=connection_id,
        project_id=project_id,
    )

    def _probe():
        return read_notes(
            bridge_path=bridge_path,
            clip=clip,
            key_origin=key_origin,
            step_origin=step_origin,
            step_size=step_size,
            connection_id=connection_id,
            project_id=project_id,
        )

    def _settled(readback: dict) -> bool:
        if not readback.get("exists"):
            return False
        found = {(n["step"], n["key"]) for n in readback.get("notes", [])}
        if clear and not expected_coords:
            return len(found) == 0
        return expected_coords.issubset(found)

    return wait_until(
        _probe, _settled, timeout=settle_timeout, description=f"{clip} clip MIDI notes"
    )
