# DAWproject exchange

`tactus.dawproject` reads and writes a minimal DAWproject 1.0 ZIP containing
`project.xml`, `metadata.xml` and bundled PCM24 audio. It exchanges ordinary audio
and MIDI tracks, a constant tempo/meter and markers. It does not serialize arbitrary
Python, devices, plugin state, automation or complete native DAW projects.

## Export a saved run

```bash
tactus export dawproject runs/chosen --out exports/bitwig
```

Open `exports/bitwig/project.dawproject` in Bitwig Studio. The exporter selects all
non-`mix` outputs by default, or `mix` when it is the only output. Select explicitly
with `--names bass,keys` or a JSON list. Audio starts at beat zero without inferred
routing, MIDI transcription or gain normalization.

Tempo and meter come from explicit `--tempo` / `--meter 3/4`, then saved map values
or its clock grid, then 120 BPM and 4/4. The result reports `tempo_source` and warns
when falling back or flattening changes. A single-tempo exchange cannot preserve a
varying tempo map.

## Write audio and MIDI explicitly

```python
from tactus.dawproject import write_dawproject, read_dawproject

write_dawproject(
    "exchange.dawproject",
    audio_tracks=[{"name": "Audio", "samples": audio, "sample_rate": 48000}],
    midi_tracks=[{
        "name": "Notes",
        "clips": [{
            "name": "Phrase", "start_beats": 0, "duration_beats": 4,
            "notes": [{"time_beats": 0, "duration_beats": 0.5,
                       "key": 60, "velocity": 0.8}],
        }],
    }],
    tempo=96, meter=(4, 4),
    markers=[{"time_beats": 0, "name": "Start"}],
)
restored = read_dawproject("exchange.dawproject", extract_audio_to="restored")
```

Positions and MIDI durations use zero-based beats; MIDI channels are 0–15. The
reader returns track metadata, clips, flattened MIDI notes and optional extracted
audio paths. It recognizes the supported arrangement subset; unknown devices,
automation and other archive content are not reconstructed. Preserve the original
archive when importing a richer native project.

The archive is an interchange artifact. Save accepted source and run receipts with
the normal Tactus workflow; exporting alone does not preserve the source or establish
a reproducible rebuild. Host acceptance is recorded separately from XML round-trip
tests, and import support can differ between DAWs.
