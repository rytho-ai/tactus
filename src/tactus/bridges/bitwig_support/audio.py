"""Real-time audio capture from Bitwig Studio via MasterRecorder (API v20+).

Bitwig has no offline render/export Controller API. This helper starts MasterRecorder,
plays the requested real-time window, stops both transport and recorder, and locates
the newly written WAV file in Bitwig's `master-recordings/` directory.

Reads: bitwig · _settle · soundfile
"""

from __future__ import annotations

import math
import platform
import shutil
import time
from pathlib import Path

import soundfile as sf

from .. import bitwig
from ._settle import wait_until

_START_CAPTURE_JS = """
if (args.start_beats !== null) {
   state.transport.setPosition(args.start_beats);
}
if (args.launch_slot !== null) {
   state.cursorTrack.clipLauncherSlotBank().launch(args.launch_slot);
}
state.masterRecorder.start();
state.transport.play();
return { started: true };
"""

_STOP_CAPTURE_JS = """
var wasActive = Boolean(state.masterRecorder.isActive().get());
var durMs = String(state.masterRecorder.duration().get());
var posBeats = Number(state.transport.playPosition().get());
state.masterRecorder.stop();
state.transport.stop();
return { was_active: wasActive, recorder_duration_ms: durMs, stop_position_beats: posBeats };
"""


def default_recording_roots() -> list[Path]:
    """Return standard directories where Bitwig writes `master-recordings/*.wav`."""
    home = Path.home()
    roots = [home / ".BitwigStudio" / "temp-projects"]
    if platform.system() == "Linux":
        roots.append(home / "Bitwig Studio" / "Projects")
    else:
        roots.append(home / "Documents" / "Bitwig Studio" / "Projects")
    return roots


def _scan_master_wavs(roots: list[Path]) -> dict[Path, tuple[float, int]]:
    found: dict[Path, tuple[float, int]] = {}
    for root in roots:
        if not root.is_dir():
            continue
        for wav in root.rglob("master-recordings/*.wav"):
            try:
                st = wav.stat()
            except OSError:
                continue
            found[wav] = (st.st_mtime, st.st_size)
    return found


def capture_master(
    *,
    bridge_path: str | Path,
    duration_s: float,
    start_beats: float | None = None,
    launch_slot: int | None = None,
    search_roots: list[Path] | None = None,
    out_path: str | Path | None = None,
    settle_timeout: float = 3.0,
    connection_id: str | None = None,
    project_id: str | None = None,
) -> dict:
    """Capture real-time Bitwig master output to a WAV file using MasterRecorder.

    Always stops MasterRecorder and transport in a `finally` block. Real-time capture
    includes transport start/stop latency and is not sample-accurate offline bounce.
    """
    if type(duration_s) not in (int, float) or not math.isfinite(duration_s) or duration_s <= 0:
        raise ValueError("duration_s must be a finite positive number of seconds")
    if start_beats is not None and (
        type(start_beats) not in (int, float) or not math.isfinite(start_beats) or start_beats < 0
    ):
        raise ValueError("start_beats must be a finite non-negative beat position")
    if launch_slot is not None and (
        not isinstance(launch_slot, int) or isinstance(launch_slot, bool) or launch_slot < 0
    ):
        raise ValueError("launch_slot must be a non-negative integer")

    roots = [Path(p).expanduser() for p in (search_roots if search_roots is not None else default_recording_roots())]
    before = _scan_master_wavs(roots)
    t_start = time.time()

    bitwig.execute(
        _START_CAPTURE_JS,
        bridge_path=bridge_path,
        args={"start_beats": start_beats, "launch_slot": launch_slot},
        connection_id=connection_id,
        project_id=project_id,
    )
    try:
        time.sleep(float(duration_s))
    finally:
        stop_info = bitwig.execute(
            _STOP_CAPTURE_JS,
            bridge_path=bridge_path,
            connection_id=connection_id,
            project_id=project_id,
        )

    def _find_new_wav() -> Path | None:
        current = _scan_master_wavs(roots)
        candidates = [
            (mtime, path)
            for path, (mtime, size) in current.items()
            if size > 44 and (path not in before or mtime > before[path][0]) and mtime >= t_start - 2.0
        ]
        if not candidates:
            return None
        candidates.sort(reverse=True)
        return candidates[0][1]

    source_wav = wait_until(
        _find_new_wav,
        lambda p: p is not None,
        timeout=settle_timeout,
        interval=0.1,
        description="Bitwig MasterRecorder WAV file",
    )
    assert source_wav is not None

    # Wait briefly until file size stops growing after MasterRecorder flushes header.
    prev_size = -1
    for _ in range(10):
        cur_size = source_wav.stat().st_size
        if cur_size == prev_size and cur_size > 44:
            break
        prev_size = cur_size
        time.sleep(0.05)

    final_path = source_wav
    if out_path is not None:
        final_path = Path(out_path).expanduser().resolve()
        final_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_wav, final_path)

    info = sf.info(str(final_path))
    return {
        "path": str(final_path),
        "source_path": str(source_wav),
        "sample_rate": int(info.samplerate),
        "channels": int(info.channels),
        "frames": int(info.frames),
        "duration_s": float(info.frames / info.samplerate) if info.samplerate else 0.0,
        "requested_duration_s": float(duration_s),
        "stop_info": stop_info,
        "timing_note": (
            "Real-time MasterRecorder capture includes transport start/stop latency; "
            "align or trim against musical references before adopting."
        ),
    }
