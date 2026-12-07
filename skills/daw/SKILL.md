---
name: daw
description: Connect Tactus with REAPER, Ableton Live, and Bitwig Studio. Use for bidirectional .dawproject I/O, full-project handoff, live API push into open DAWs, adopting human MIDI/audio edits back as auto-overrides, and scoped native DAW control.
---

# Work with a DAW

Use `tactus.daw` and `tactus.dawproject` for the unified cross-DAW workflow (**handoff**, **push**, **adopt**, and **auto-overrides**), and use each host's native bridge for deeper host-specific edits (devices, routing, VSTs, Max for Live).

## 1. Setup & connection

```bash
tactus connect                # install bridges for available hosts
tactus connect --host codex   # choose codex, claude or agy to register Tactus MCP
tactus export dawproject runs/a --out exports/song
```

For live target discovery, project IDs, and diagnosis, read [Find the live edit target](references/first-read.md).

## 2. Unified cross-DAW workflow (`tactus.daw` & `tactus.dawproject`)

### Bidirectional `.dawproject` I/O (Bitwig Studio, Audiorective, Cubase, Studio One)

```python
from tactus.dawproject import read_dawproject, write_dawproject

# Write multi-track audio + MIDI (flat `notes` shorthand or multi-clip `clips`)
write_dawproject(
    out_dir / "song.dawproject",
    audio_tracks=[{"name": "Bass", "samples": bass, "sample_rate": 48_000}],
    midi_tracks=[{
        "name": "Lead",
        "notes": [{"time_beats": 0.0, "duration_beats": 0.5, "key": 60, "velocity": 0.8}],
    }],
    tempo=124.0,
    markers=[{"name": "Drop", "time_beats": 8.0}],
)

# Read back tracks, flattened `notes`, tempo, markers, and optional extracted WAVs
proj = read_dawproject(out_dir / "song.dawproject", extract_audio_to=out_dir / "extracted")
print(proj["tempo"], [n["key"] for n in proj["midi_tracks"][0]["notes"]])
```

### Full-project `handoff`, live `push`, `adopt`, and auto-overrides

```python
from pathlib import Path
from tactus.daw import adopt, clear_override, handoff, push, resolve_audio, resolve_midi

# Bridge paths installed by `tactus connect`:
#   bitwig: Path("~/Bitwig Studio/Controller Scripts/TactusMCP").expanduser()
#   reaper: Path("~/.config/REAPER").expanduser()  # or ~/Library/Application Support/REAPER
#   live:   Path("~/Music/Ableton/User Library/Remote Scripts/TactusMCP").expanduser()

# 1) Full-project handoff (.dawproject for bitwig/dawproject, .rpp for reaper; refuses .als)
handoff(to="bitwig", out=out_dir / "song.dawproject", audio_tracks=[...], midi_tracks=[...], tempo=124.0)

# 2) Live hot-inject into an already-open DAW (reaper timeline, live Session, bitwig Launcher)
push(to="bitwig", path=bitwig_bridge_path, midi_tracks=[{"name": "Lead", "notes": generated_notes}],
     connection_id=connection_id, project_id=project_id)

# 3) Adopt human edits back (from live reaper/live/bitwig OR offline .dawproject)
adopt(from_daw="bitwig", path=bitwig_bridge_path, kind="midi", track_key="lead", work_dir=work_dir, clip="launcher",
      connection_id=connection_id, project_id=project_id)
adopt(from_daw="dawproject", path=out_dir / "edited.dawproject", kind="audio", track_key="pad", source_track="Pad", work_dir=work_dir)

# 4) Auto-preserve human edits in song.py on every future `tactus run`
resolved = resolve_midi(work_dir, "lead", generated_notes)
# resolved -> {"source": "daw_override" | "generated", "notes": [...], "generated_changed": bool}
```

- Adopted overrides live under the normally ignored `.tactus/daw-overrides/` inside `work_dir`; preserve selected JSON/WAV data explicitly before sharing or cleanup. Reset with `clear_override(work_dir, "lead")`.
- Never hand-craft proprietary project files (`.als`, `.logicx`, `.flp`, `.ptx`).

## 3. Host-specific native operations

When you need native device/parameter/routing edits beyond `handoff`/`push`/`adopt`, read the host reference:

- **REAPER** ([reaper.md](../references/reaper.md)): Host Python sends Lua to `reaper.*`; `resource_path` is REAPER's resource directory. FX helper values are normalized `0..1`.
- **Ableton Live** ([ableton.md](../references/ableton.md)): Host Python sends Python to Live's embedded interpreter (`bridge_path` = `TactusMCP`). Device values use native parameter scales; supports Max for Live and VSTs.
- **Bitwig Studio** ([bitwig.md](../references/bitwig.md)): Host Python sends JavaScript (Controller API v25) over localhost TCP to `TactusMCP.control.js`. All `host.create*` handles are pre-declared in `init()`; mutations settle asynchronously (~100–400 ms) with per-step Undo only; real-time audio capture uses `bitwig_support.audio.capture_master`.
- **Unfamiliar host APIs:** Read [Read native DAW API documentation](../references/daw-api.md) and verify installed availability through the bridge's `execute` entry.

## 4. Safety & delivery boundaries

- Compute music/data in host Python and pass explicit arguments into short native calls; keep the person's open project and unsaved work intact.
- Deliver final audio only from a `tactus run` directory with its receipt ([compose](../compose/SKILL.md)). Native replies and saved DAW projects are not render receipts. Report native readback separately from what you actually listened to.
