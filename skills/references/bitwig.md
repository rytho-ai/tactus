# Bitwig Studio bridge

Use Bitwig Studio's native Controller API (JavaScript, API v25) from ordinary host Python
or through `tactus-mcp` (`bitwig_status` / `bitwig_execute`).

## Install once

```bash
tactus connect
tactus connect --check
```

`tactus connect` copies the bundled `TactusMCP.control.js` into Bitwig's `Controller Scripts/TactusMCP/`
folder (`~/Bitwig Studio/Controller Scripts` on Linux; `~/Documents/Bitwig Studio/Controller Scripts`
on macOS/Windows). In Bitwig Studio, open **Settings → Controllers → + Add Controller**, choose
**Tactus → TactusMCP**, and click **Add**. After updating Tactus, rerun `tactus connect` and
restart Bitwig Studio.

## Architecture and boundaries

- **Pre-declared handles only**: Bitwig rejects `host.create*` outside `init()`. The bundled
  `TactusMCP.control.js` pre-declares `state.application`, `state.project`, `state.transport`,
  `state.arranger`, `state.masterTrack`, `state.masterRecorder`, `state.trackBank` (32 tracks),
  `state.cursorTrack`, `state.cursorDevice`, `state.remoteControls` (8 slots), `state.launcherClip`,
  `state.arrangerClip`, `state.directParams`, and `state.read(scope)`.
- **Asynchronous observer settlement**: Mutations (creating tracks, inserting devices, changing
  parameters, writing MIDI steps) settle asynchronously (~100–400 ms). Poll/read back before
  assuming new state; `tactus.bridges.bitwig_support._settle.wait_until` handles this.
- **Per-step Undo only**: Bitwig has no multi-operation Undo grouping API. Calling
  `state.application.undo()` reverts one individual native action at a time.
- **No offline bounce/render API**: Real-time audio capture uses `state.masterRecorder`
  (`capture_master`). Full arrangement/project handoff belongs to `.dawproject`.

## Shared reads and native execution

```python
from pathlib import Path
from tactus.bridges import bitwig

bridge = Path.home() / "Bitwig Studio" / "Controller Scripts" / "TactusMCP"
conns = bitwig.connections(bridge_path=bridge)
cid = conns[0]["connection_id"]

summary = bitwig.read(bridge_path=bridge, scope="summary", connection_id=cid)
pid = summary["project_id"]

out = bitwig.execute(
    "return {tempo: String(state.transport.tempo().displayedValue().get())};",
    bridge_path=bridge,
    connection_id=cid,
    project_id=pid,
)
```

`bitwig.read` supports `scope="summary"`, `"device"`, and `"notes"`.

## Co-work helpers (`tactus.bridges.bitwig_support`)

- **Devices & parameters (`bitwig_support.devices`)**:
  - `inspect_device(bridge_path=...)` — read cursor device metadata, Remote Controls, and direct parameters.
  - `insert_device(kind, device_id, bridge_path=..., position="end")` — insert `"bitwig"` (UUID), `"vst2"` (int ID), `"vst3"`, `"clap"`, or `"file"`, then wait for readback.
  - `set_parameters(updates, bridge_path=..., mode="remote" | "direct")` — set normalized `0..1` values and wait for settled readback.
- **Clip MIDI (`bitwig_support.selection`)**:
  - `read_notes(bridge_path=..., clip="launcher" | "arranger", key_origin=60, step_origin=0, step_size=0.25)`
  - `write_notes(notes, bridge_path=..., clip="launcher", key_origin=60, clear=False)` — validates coordinates and waits for readback.
- **Real-time audio capture (`bitwig_support.audio`)**:
  - `capture_master(bridge_path=..., duration_s=4.0, launch_slot=0, out_path=...)` — starts `MasterRecorder` and transport, stops both in `finally`, locates the newly written WAV in `master-recordings/`, and returns WAV metadata. Includes transport start/stop latency; align before adopting.
- **Unified cross-DAW workflow (`tactus.daw` & `tactus.dawproject`)**:
  - **Full project handoff**: `tactus export dawproject <run_dir> --out <out_dir>` or `tactus.daw.handoff(to="bitwig", ...)` writes a minimal self-contained `.dawproject` archive readable by Bitwig Studio and Audiorective.
  - **Hot-inject into open Bitwig**: `tactus.daw.push(to="bitwig", path=bridge, audio_tracks=..., midi_tracks=...)` adds tracks, inserts WAV files, and writes Launcher MIDI clips.
  - **Adopt back with auto-override**: `tactus.daw.adopt(from_daw="bitwig", path=bridge, kind="midi" | "audio", track_key=..., work_dir=...)` saves human edits under `.tactus/daw-overrides/`; `tactus.daw.resolve_midi` / `resolve_audio` automatically preserve them on future runs.
