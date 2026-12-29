# Work Layout & Code Navigation

Keep every Tactus work predictable so any author or agent can locate a musical decision, a sound source, or a rendered output in seconds.

## Standard directory layout

Start with named functions for short sketches. Split a file when different
musical changes become hard to locate or a part is ready for reuse. Keep
the same [small interfaces](deep-modules.md) across the split. For example:

```text
my_song/
├── song.py                  # Thin entry (~30 lines): render(*, ...) -> RenderResult + DAW overrides
├── materials.py             # Single inventory of pinned sha256 refs and tool() paths
├── score/                   # "What plays": Clock, sections, time_map, pure note/pattern data
│   ├── form.py              #   (or single file score.py for small works)
│   └── parts.py
├── voices/                  # "How it sounds": one @stage renderer per part -> stereo (frames, 2)
│   ├── drums.py             #   (or single file voices.py for small works)
│   ├── bass.py
│   └── lead.py
├── mix.py                   # "How it balances": stem gains, bus FX, sidechain duck, fit_loudness
│
├── .tactus/daw-overrides/   # Local DAW MIDI/WAV overrides; preserve explicitly before sharing
│
├── materials/               # [untracked] Raw downloaded audio + provenance.json before pinning
├── runs/<name>/             # [untracked] Receipted tactus run candidates (e.g. runs/baseline/)
├── exports/<kind>/          # [untracked] Delivery outputs (dawproject/, stems/, web/, curves/)
├── auditions/<topic>/       # [untracked] A/B browser comparisons (e.g. auditions/lead/)
└── analyses/<topic>.json    # [untracked] Saved listen / CLAP evidence reports
```

## 1-second navigation table

| What you want to inspect or change | Where to go |
|---|---|
| Overall signal flow, CLI parameters, active DAW overrides | `song.py` |
| External sample refs (`sha256:...`), VST paths (`tool()`), licenses | `materials.py` (raw files + `provenance.json` in `materials/`) |
| Tempo, meter, section lengths, chords, melodies, drum patterns | `score/` (or `score.py`) |
| One instrument's timbre, synth patch, or per-track FX | `voices/<part>.py` (stages depending on that source are recomputed) |
| Stem balance, sidechain ducking, bus FX, master loudness | `mix.py` |
| Recent renders, deliverables, A/B pages, measurement reports | `runs/`, `exports/`, `auditions/`, `analyses/` |

Source tracing can conservatively invalidate more stages when dynamic imports or
opaque state prevent precise attribution; see [stage reuse](../../references/runtime.md#reusing-unchanged-stages).

## Keeping `materials.py` clean

Keep all pinned material hashes and external tool declarations in one place rather than scattering `"sha256:..."` literals across voice files:

```python
from tactus.sources import load_audio
from tactus.runtime import tool

KICK_REF = "sha256:..."
BASS_REF = "sha256:..."
SYNTH_VST = tool("/absolute/path/to/Synth.vst3")

def load_kick(sample_rate: int = 48_000):
    return load_audio(KICK_REF, sample_rate=sample_rate, channels=1)
```

## Git tracking rule

- **Commit:** `song.py`, `materials.py`, `score/`, `voices/`, `mix.py`, `pyproject.toml`, `uv.lock`, and `.gitignore`.
- **Keep untracked (`.gitignore`):** `runs/`, `excerpts/`, `exports/`, `auditions/`, `analyses/`, `materials/`, `pool/`.

New works ignore `.tactus/` by default. Adopting an override does not automatically
preserve it in Git or a shared material pool. Explicitly retain the selected override
JSON/WAV files (or adopt the sound as pinned material), verify their availability on
the destination machine, and account for the audio metadata's current absolute path.
