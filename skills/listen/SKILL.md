---
name: listen
description: Audition filtered audio, measure signals and evaluate sounds semantically in Tactus. Use for objective signal metrics (LUFS, true peak, spectrum, pitch, rhythm, offline loop/seam click checks), writing custom `tactus listen` analyses, and semantic audio-text/similarity models (CLAP, CLAP2, AudioSet, event localization).
---

# Listen: Audition, Measure & Semantically Evaluate Audio

Use `tactus.listen` to gather both **objective signal measurements** (`tactus.listen`) and **semantic audio-model evidence** (`tactus.listen.models`). Models and metrics report observations; listening and the author decide musical quality.

*Boundary:* `listen` owns offline audio-buffer inspection (loudness, pitch, spectral peaks, loop/seam click checks, model scoring). Runtime playback, time maps, and live segment switching belong to [interactive](../interactive/SKILL.md).

When audio is available, listen to the relevant passage first. Use measurements to verify a specific observation. Keep measured values distinct from judgments about the music.

## Audition a passage (`tactus.listen.views`)

Use built-ins for defined signal operations. They preserve layout and length without
normalization. Filters can change phase. Reverse and varispeed remap time.

```python
from tactus.listen import views

lows = views.lowpass(mix, sr, cutoff_hz=150)
band = views.bandpass(mix, sr, frequency_hz=1000, q=2)
cut = views.peak(mix, sr, frequency_hz=3000, gain_db=-3)
residual = views.difference(mix, sr, reference=cut)
sides = views.side(stereo, sr)
slow = views.varispeed(mix, sr, speed=0.5)
```

Use `highpass`, `notch`, `low_shelf` or `high_shelf` for other responses. Monitor stereo
`left`, `right`, `mid` or `side` in both ears. Use `mono` for a channel mean. Align arrays
before subtraction. Half speed plays only the first half, double speed ends in silence.

For percussive, harmonic or attack estimates, copy [estimated_views.py](examples/estimated_views.py)
into the work and call its local registry, e.g. `estimates.render("attacks", mix, None, sr)`
after `from estimated_views import estimates`. Expect leakage. Use `rhythm.onsets` for timestamps.

### Reuse a named view across songs

Use a project-local `views.ViewRegistry()` when a listening recipe needs a name,
discoverable settings or specific stems. Keep one-off processing as ordinary calls.

```python
from tactus import process
from tactus.listen import views

custom = views.ViewRegistry()

@custom.register("rhythm", stems=["drums", "bass"])
def rhythm(audio, stems, sr, *, bass_db=-6):
    return stems["drums"] + process.gain(stems["bass"], bass_db)

requirements = custom.describe("rhythm")
assert requirements["stems"] == ("drums", "bass")
assert requirements["original"] is False
assert requirements["options"] == {"bass_db": -6}
blend = custom.render("rhythm", None, tracks, sr, bass_db=-3)
```

Inspect `custom.names()` and `custom.describe(name)` before loading audio.
Pass aligned arrays in `tracks`, keyed by stem name. Use `original=True` at registration
to require a master. Pass the actual master as the second render argument for such
views. Inputs are read-only and output must preserve the input layout and length.

## 1. Objective signal measurements (`tactus.listen`)

### Python usage (exact return keys)

```python
from tactus.listen import join, level, pitch, rhythm, spectral

lufs = level.loudness(mix, sr)["integrated_lufs"]          # float | None (BS.1770)
dbtp = level.true_peak(mix, sr)["true_peak_dbtp"]          # float (dBTP)
peaks = spectral.peaks(mix, sr, n=5, min_hz=50.0)["peaks"] # [{"freq_hz", "level_db"}, ...]
seams = join.seams(mix, sr, at_s=[4.0], wrap=True)         # discontinuity/step/residual at joins
beats = rhythm.beats(mix, sr)                              # estimated beat times
```

For stereo balance and band energy, use `tactus listen mix --help`.
Keep the category name distinct from your audio array, e.g.
`from tactus.listen import mix as measurements`.
Use `measurements.panning(mix, sr)["side_share"]` for the side power fraction.
Use `measurements.tonal_balance(mix, sr, reference_audio=target)["delta_db"]` for a
recording at the same sample rate. Name the reference and leave missing or
negligible bands as `None`. For explicit positive weights, use `reference=` instead.

For time-varying power use `measurements.band_power_curve(mix, sr, window_s=0.1)`.
Each row starts at `starts_s` and columns follow `edges_hz`. In Python, import
`power_ratio_db` and `event_reduce` from `tactus.listen` to compare
linear powers and summarize intervals around events. For spectral bounds pass
`mean_spectrum(stft, scale="power")` to `frequency_quantiles(freqs_hz, mass, q)`.
State the chosen splits, thresholds and time offsets.

### CLI usage & custom analyses

```bash
tactus listen --help
tactus listen level loudness runs/a --brief
tactus listen spectral peaks runs/a --min-hz 50 --brief
uv run --locked python /path/to/listen/scripts/inspect_segment.py runs/a SEGMENT
```

- **Joins & loop wraps:** Compare declared `at_s` / `wrap=True` seams against ordinary bar lines (`reference_s`). See [Join and loop checks](references/joins.md).
- **Pitch & chords:** Prefer known-answer `pitch.note_check` / `pitch.pitch_class_fit` over blind `pitch.pyin` (which can silently jump octaves). See [Pitch checks](references/pitch.md).
- **Custom `tactus listen` command:** Write `def my_metric(audio, sample_rate, *, ...) -> dict:` (attach declared coordinates via `tactus.listen.schema.attach`) and register in the work's `pyproject.toml`:
  ```toml
  [tool.tactus.analysis]
  "spectral.tilt" = "my_analysis:spectral_tilt"
  ```
  See [Project commands](../references/project-commands.md#listen) and [Measuring audio](../references/runtime.md#measuring-audio).

## 2. Semantic audio models (`tactus.listen.models`)

### Choose a model for the question

| Question | Start with | Also consider |
|---|---|---|
| Match music clips to text descriptions | `Clap(model_id=CLAP_MUSIC_MODEL)` | `Clap2()` (second space), `Clap()` (SFX), `MuQMuLan()` (`tactus[muq]`), `Figma()` |
| Non-English prompt or spoken narration | `GLAP()` (`embed_text(..., language="zho_Hant")`) | English descriptions align best |
| Find similar samples / cluster a folder | `Clap(model_id=CLAP_MUSIC_MODEL)` | `MERT()` / `MuQ()` (audio-only) |
| Coarse AudioSet sound tags | `EfficientAT("mn04")` (small CPU option) | `AST()`, `PANNs()`, `BEATs()` |
| Match a chosen property of a reference | `TPClap(profile="mtt")` (`embed_conditioned`) | Compare against plain `embed_audio` in same profile |
| Steer query toward/away from a concept | `SparseSteering` + `MuQMuLan()` (`tactus[muq]`) | Keep original & reconstruction baselines |
| Locate when a described event occurs | `FineLAP()` (0.16 s bins) | `WSTAG()` (0.04 s bins) |

### Runnable intended-vs-failure comparison

```python
from tactus.listen.models import CLAP_MUSIC_MODEL, Clap, require_same_space

model = Clap(model_id=CLAP_MUSIC_MODEL).load()  # reuse one loaded instance across calls
a_res = model.embed_audio([clip_a, clip_b], sample_rate=sr)
t_res = model.embed_text(["warm analog bass", "harsh plastic synth"])
require_same_space(a_res, t_res)

scores = a_res["embeddings"] @ t_res["embeddings"].T  # (n_clips, n_texts) cosine similarity
```

### Rules that keep model results honest

- **Never compare vectors across different checkpoints:** Call `require_same_space(a, b)` — equal dimensions do not mean comparable spaces.
- **Level-match candidates first** and score the same musical span; retain the literal intended and avoided descriptions, model identity and gains. Similarity gaps are model/input dependent; they cannot approve or reject musical quality.
- **Do not trust AudioSet tags on short one-shots:** Classifiers zero-pad to 10 s; join classifier columns by `label_ids`, not positional index.
- **Reuse instances & save provenance:** Keep `model` alive across clips and retain the returned `model` / `method` metadata. Full checkpoint list and licenses: [Model interfaces](references/models.md).
