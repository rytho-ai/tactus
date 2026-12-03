# Continue a work in a DAW

`from tactus import daw` provides three boundaries around the native bridges:

- `handoff(...)` writes an audio/MIDI `.dawproject` for Bitwig/peers, or asks an
  available REAPER bridge to write `.rpp`. It does not manufacture `.als` files.
- `push(...)` inserts explicitly supplied tracks into an open REAPER, Live or Bitwig.
- `adopt(...)` saves selected DAW MIDI or audio in the work's `.tactus/daw-overrides/`.
  It also accepts a `.dawproject` archive and an explicit source track.

Select the current connection/project before native writes. Errors and timeouts do
not imply rollback; inspect the actual host before retrying. These functions do not
convert arbitrary Python, plugin state or creative intent into a DAW session.
Bitwig adoption forwards connection/project guards. REAPER/Live adoption uses their
existing path-based selection helpers; resolve connection discovery through those
native helpers rather than assuming those optional IDs select an adoption target.

## Preserve an accepted edit

```python
from tactus import daw

generated = [{"time_beats": 0, "duration_beats": 0.5, "key": 60, "velocity": 0.8}]
daw.push(to="bitwig", path=bridge, midi_tracks=[{
    "name": "Lead", "duration_beats": 4, "notes": generated,
}], connection_id=connection_id, project_id=project_id)
# Edit the selected Launcher clip in Bitwig, then explicitly adopt it:
daw.adopt(from_daw="bitwig", path=bridge, kind="midi", track_key="lead",
          work_dir=work, generated_sha256=daw.notes_digest(generated),
          connection_id=connection_id, project_id=project_id)
chosen = daw.resolve_midi(work, "lead", generated)
notes = chosen["notes"]
```

`resolve_midi`/`resolve_audio` select an existing override before newly generated
content. `generated_changed` reports drift only when the adoption supplied the
original generated-content digest; it does not discard the edit. Adopted audio
must match the requested sample rate. `list_overrides(work)` inspects records;
`clear_override(work, "lead", kind="midi")` explicitly returns that track to generated
content. Choose stable, distinct track keys and preserve the override JSON and WAV
files with the work. Audio metadata currently records an absolute WAV path; moving
a work requires updating that path. A live DAW project is not automatically saved
by adoption. Archive audio adoption chooses the first extractable clip of the
selected track, without rendering its effects or arrangement mix.

Audio adoption from Bitwig captures its current master output in real time. It
includes playback/recording latency, may include other audible tracks and does not
promise exact sample alignment. Select routing, playback and duration explicitly;
align and audition the accepted result before using it in a work. Passing `wav_path`
imports an already chosen file instead of recording again.

## Bitwig push limits

The bridge addresses 32 tracks and 8 Launcher slots per track. Push rejects an
operation exceeding these bounds before creating tracks. Missing scenes are added
before inserting clips, including in arrangement-only DAWproject imports. Audio
files go to Launcher clip insertion points rather than a device chain.

MIDI starts are rounded to a 0.25-beat grid within a 32-step window; note duration
is retained. Live push uses the host's current tempo and Launcher placement; it
does not reproduce arrangement offsets or a tempo map. For precise file exchange,
use [DAWproject](dawproject.md). Native bridges remain available for work-authored
operations outside this convenience subset.
