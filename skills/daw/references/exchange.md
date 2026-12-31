# Exchange projects and adopt edits

## Bidirectional `.dawproject` I/O (Bitwig Studio, Audiorective, Cubase, Studio One)

```python
from tactus.export import read_dawproject, write_dawproject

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

## Full-project `handoff`, live `push`, `adopt`, and auto-overrides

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
