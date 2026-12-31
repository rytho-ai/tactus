# Listening and audio analysis

`tactus.listen` owns DSP measurements; `tactus listen` is the CLI entry.
The CLI accepts `tactus analyze` as an alias for `tactus listen`. Project registrations still use
`[tool.tactus.analysis]`; numerical/schema formats remain unchanged.
New callable provenance names the canonical module, while old imports still resolve.

Tactus analyses report observations for a chosen signal. Use the CLI for saved audio and
Python functions for arrays; the author decides how the results affect the work.
Discover categories with `tactus listen --help`, then use category/command `--help` for
available analyses, parameters and exact definitions in the installed version.

- [Listening to a passage](#listening-to-a-passage)
- [Playable listening views](#playable-listening-views)
- [Custom listening views](#custom-listening-views)
- [One-shot note candidates](#one-shot-note-candidates)
- [Mix measurements](#mix-measurements)
- [Data schema](#data-schema)
- [Beat analysis](#beat-analysis)
- [Level curves and loudness range](#level-curves-and-loudness-range)
- [Onsets and feature arrays](#onsets-and-feature-arrays)
- [Spectrograms, Q transforms, tempogram and images](#stft-mel-spectrogram-cqt-vqt-tempogram-and-images)
- [Dynamics and spectral distribution](#dynamics-and-spectral-distribution)
- [Joins and loops](#joins-and-loops)
- [Pitch](#pitch)

Add `--brief` to print only `path`, `output`, `analysis` and `result` when you need the
number and not the parameters, provenance or `result.schema`. Full output and saved
`--out` records retain the schema.

By default each file or run output produces one JSON line. Add `--json` to emit one
JSON array that can be read with a single `json.loads`, even for a multi-output run:

```bash
uv run tactus listen level sample_peak runs/a --json --brief
```

A successful `--json` response is always an array, including for a single file.
Errors remain one error object with a nonzero exit code.

To write an analysis or register a work-local command, read the
[listen skill](../skills/listen/SKILL.md) and
[project command contract](../skills/references/project-commands.md#listen).

## Model features and editable recipes

Optional pretrained encoders/classifiers live under `tactus.listen.models`:

New works use plain Tactus by default. Create a model-enabled work with
`tactus init my-work --models` (or `init("my-work", models=True)` in Python).
`--no-models` explicitly selects the default. Initialization writes the selected
extra into the work's dependencies; it does not download model checkpoints.

```python
from tactus.listen.models import MERT

model = MERT()
vectors = model.embed_audio(clips, sample_rate)["embeddings"]
```

Install with `uv add "tactus[models]"`; MuQ, MuQ-MuLan and Sparse steering need `uv add "tactus[muq]"`,
which adds the `muq` stack and the pinned author `steerable-retrieval` package.
`SparseSteering().steer(reference_result, concept, amount)` edits compatible MuQ-MuLan
queries; candidates remain ordinary MuQ-MuLan vectors. Positive amounts amplify and
negative amounts suppress. Zero reconstructs through the SAE rather than restoring
the original query. Results retain both baselines and method identity. This operation
is separate from audio encoders and localizers; see the
[steering example](../examples/audio-models/README.md#sparse-steerable-retrieval).

Model loading/preprocessing stays inside the model module; it is not eagerly imported by ordinary analysis commands. Models are
not automatically added to builtin categories. The [audio-model example](../examples/audio-models/README.md#run-through-tactus-listen)
registers editable vectors/compare/rank/describe functions through the existing
project-command mechanism. The functions own model choices, comparisons, vocabulary
and result metadata; `listen` owns primary input decoding, execution, attribution
and JSON/NPZ publication. References must be declared materials for their identity
to appear in attribution. Model-result caches remain disposable acceleration, not
saved analysis records. A vector index/database is outside these model primitives.

`FineLAP()` and `WSTAG()` implement `AudioLocalizer` for path or array inputs.
Both use pinned OpenMIRLab packages in `tactus[models]` and SoundFile decoding.
WSTAG preserves the package's nominal 40 ms score bins, `windows` and `analyzed_until`;
those expose actual scored coverage instead of filling an unscored tail. The example
`models.localize` defaults to FineLAP; select `--localizer wstag` for the small WSTAG
checkpoint. Scores are uncalibrated and event thresholds are caller choices, not
acoustic boundary guarantees. See the [WSTAG example](../examples/audio-models/README.md#wstag-localization).

The checkout binds Torch, TorchAudio and its explicit TorchVision dependency to CPU
wheels on Linux/Windows. Individual works own their uv source/index configuration.
New works remain plain Tactus unless models are explicitly requested.

## Listening to a passage

Use `listen.audition` to prepare a self-contained WAV for a player or an audio
input. Your host handles playback or delivery. The function returns bytes in
memory and writes no files.

```python
from tactus import listen

clip = listen.audition("mix.wav", range=[13, 15])
drums = listen.audition("runs/a", output="drums", range=[13, 15])
sides = listen.audition(listen.views.side(stereo, sr), sr, range=[13, 15])
```

If the host accepts bytes, send `clip` as `audio/wav`. For a file-based audio
reader such as Gemini Neon's `read_file` in Antigravity CLI (`agy`), write
the bytes unchanged to a fresh WAV in the workspace:

```python
from tempfile import NamedTemporaryFile

with NamedTemporaryFile(dir=".", suffix=".wav", delete=False) as preview:
    preview.write(clip)
print(preview.name)
```

Ask the reader to open the printed path as audio. The entire file is the
selected passage, so applying the original time range again would skip audio.
Remove the temporary file after listening.

- For a sound file, Tactus reads the selected frames at the file's sample rate.
- For a run or saved excerpt, specify one published `output`. Each call verifies
  all published outputs before slicing. Use `export.excerpt` to save a passage
  with its source record.
- For a NumPy array, pass the sample rate in Hz. Use frames first, mono or
  stereo, with full scale at ±1. Apply [views](#playable-listening-views) before
  encoding. For an A/B comparison, prepare each version with the same range.

The default is the whole source. Times in `range=[start, end]` are seconds
rounded to the nearest frame, with half ties going to the later frame. The end
is exclusive and stops at the source length. Use `[start, None]` to hear the
rest. Empty selections raise `ValueError`.

The output preserves rate and channel count, with no normalization. PCM24
encoding clips peaks outside full scale. Measure the original signal for
headroom. For a byte-identical copy of an entire WAV, use `path.read_bytes()`.

## Playable listening views

Built-ins return new float64 arrays at the original sample rate and channel layout
without normalization. Trimming and speed changes affect the frame count. Pass finite real
`(frames,)` or `(frames, channels)` arrays and a positive integer rate in Hz.
No trained models or content detection are involved.

```python
from tactus.listen import views

lows = views.lowpass(audio, sr, cutoff_hz=150)
highs = views.highpass(audio, sr, cutoff_hz=6000)
band = views.bandpass(audio, sr, frequency_hz=1000, q=2)
filtered = views.notch(audio, sr, frequency_hz=60, q=12)
presence = views.peak(audio, sr, frequency_hz=3000, gain_db=3, q=1)
warmth = views.low_shelf(audio, sr, frequency_hz=150, gain_db=3)
darker = views.high_shelf(audio, sr, frequency_hz=6000, gain_db=-4)
residual = views.difference(audio, sr, reference=filtered)
```

| Operation | What you hear |
| --- | --- |
| `lowpass`, `highpass` | Two-pole Butterworth response, about −3 dB at the cutoff. |
| `bandpass`, `notch` | Unity gain or rejection at the center. Higher Q narrows the band. |
| `peak`, `low_shelf`, `high_shelf` | Gain in dB at the bell center or shelf plateau. Shelf gain at the midpoint is half the requested dB. |
| `left`, `right`, `mid`, `side` | Stereo input required. Monitor L, R, (L+R)/2 or (L−R)/2 in both ears. |
| `mono` | Mean across all channels, repeated in each channel. On stereo this equals mid. |
| `difference` | Input minus reference. Match sample rate, start, gain and shape yourself. No automatic alignment or broadcasting. |
| `reverse` | Reverse frame order, preserving channel order. |
| `stretch` | Change playback speed while keeping the original pitch. |
| `varispeed` | Play the full passage at a positive speed ratio. Pitch follows speed. |

All filters start from silence and can change phase. Frequencies must lie strictly
between zero and Nyquist. Q must be positive and defaults to 1 for bandpass, notch
and peak, and approximately 0.707 for shelves. A subtraction includes phase changes.
Stereo side is a channel difference, not a guarantee that any instrument disappears.

```python
center = views.mid(stereo, sr)
sides = views.side(stereo, sr)
backwards = views.reverse(stereo, sr)
slow = views.stretch(stereo, sr, speed=0.5)
slow_and_low = views.varispeed(stereo, sr, speed=0.5)
```

Both operations use a positive playback speed and return `ceil(len(audio) / speed)`
frames. Speed 1 returns an exact copy. A three-second passage lasts six seconds
at half speed and 1.5 seconds at double speed.

- Use `stretch` to follow notes at their original pitch. It uses Signalsmith via
  `pytimestretch`. Stretching can change transients and peaks. Measure timing
  and levels on the original recording.
- Use `varispeed` for tape-style playback. Half speed lowers pitch by one octave.
  Linear interpolation holds the last sample through any fractional remainder.
  Speeds above 1 can alias.

### Compose a listening passage

Use `views.apply(audio, sr, *effects)` to run steps in order. Pass the steps
separately or as one list or tuple. Each step receives the previous result,
so trimming before a speed change selects source time. Trimming afterwards
selects playback time.

```python
from tactus import listen
from tactus.listen import views

# Two seconds of source audio become four seconds at the original pitch.
detail = views.apply(audio, sr, views.trim(8, end=10), views.highpass(1500), views.tempo(0.5))
preview = listen.audition(detail, sr)

# Save the steps and reuse them on another recording.
steps = [views.trim(8, duration=2), views.lowpass(2400), views.speed(0.5), views.reverse()]
backwards = views.apply(audio, sr, steps)
```

Use seconds and give exactly one of `end=` or `duration=`. Both cuts above
select the same frames. The start is inclusive and the end exclusive.
Both boundaries round to the nearest frame (half ties later), as in
`listen.audition`. The end stops at the available audio. An empty selection
raises `ValueError`. A second positional number such as `trim(8, 10)` is
rejected because it could mean either an end or a length.

`tempo(factor)` calls `stretch` to keep pitch. `speed(factor)` calls
`varispeed` to change pitch with speed. Filter cutoffs are in Hz.
Other steps can be ordinary functions accepting `(audio, sample_rate)`,
such as `views.side`. They receive read-only samples and must preserve the
channel layout. An empty sequence returns an independent copy.

Earlier versions of `views.varispeed` kept the input frame count. For fixed-length effects, use
`process.varispeed(audio, sr, np.full(len(audio), speed))`. A `ViewRegistry`
recipe still needs to return aligned audio, so change playback speed after
rendering the recipe.

### Moving estimates into a work

For earlier preview callers of `views.percussive`, `views.harmonic` or `views.attacks`,
copy [estimated_views.py](../skills/listen/examples/estimated_views.py) from the
checkout or listen skill into your work. These editable examples have their own
registry and are separate from the installed Python package.

```python
from estimated_views import estimates

hits = estimates.render("percussive", audio, None, sr)
pitched = estimates.render("harmonic", audio, None, sr)
edges = estimates.render("attacks", audio, None, sr, duration_ms=20)
```

The first two recipes use complementary time/frequency masks. Plucks and consonants
can leak into the percussive output. The last keeps short windows around estimated
onsets and can miss or merge hits. For instrument isolation, supply actual tracks
or use your chosen separation model in a custom view.

## Custom listening views

For a one-off blend, use ordinary Python with aligned arrays:

```python
from tactus import process

blend = drums + process.gain(bass, -3)
```

Use a project-local registry when callers need to choose a recipe by name or
inspect its inputs and defaults before loading audio. Each registry keeps
its own names. Put the definitions in a Python module and import it in each process.
Importing your module executes Python, so use trusted code.

```python
from tactus import process
from tactus.listen import views

custom = views.ViewRegistry()

@custom.register("rhythm", stems=["drums", "bass"])
def rhythm(audio, stems, sr, *, bass_db=-6):
    return stems["drums"] + process.gain(stems["bass"], bass_db)

@custom.register("kick", stems=["drums"])
def kick(audio, stems, sr):
    return views.lowpass(stems["drums"], sr, cutoff_hz=150)

@custom.register("air", original=True)
def air(audio, stems, sr):
    return views.highpass(audio, sr, cutoff_hz=6000)

assert custom.names() == ("rhythm", "kick", "air")
assert custom.describe("rhythm") == {
    "stems": ("drums", "bass"), "original": False, "options": {"bass_db": -6}
}
```

With aligned arrays `drums`, `bass` and `master` at sample rate `sr`:

```python
tracks = {"drums": drums, "bass": bass}
blend = custom.render("rhythm", None, tracks, sr, bass_db=-3)
low_blend = views.lowpass(blend, sr, cutoff_hz=150)
low_drums = custom.render("kick", None, tracks, sr)
highs = custom.render("air", master, None, sr)
```

- Declare both `original=True` and `stems=[...]` to require the master alongside tracks.
  A master can differ from a stem sum. No automatic substitution, resampling or alignment
  takes place. Supply at least one source and use the same sample rate, frame count and
  layout throughout. The caller owns timing and rate agreement.
- A registered synchronous function receives the mix, the full stem mapping and the
  integer sample rate positionally. An absent optional source is passed as `None`.
  Declare adjustable options as keyword-only with copyable defaults. Discovery
  inspects the signature without running the recipe. Each render copies the defaults.
- Registration returns the original function. Call `render` to apply registry checks.
  It supplies read-only float64 arrays and returns independent finite float64 audio
  of the same shape without clipping or normalization. Make a copy for in-place DSP.
  Direct calls bypass these checks.
- Duplicate registrations, unknown names or options, missing required sources and
  mismatched layouts raise errors. Built-in functions remain separate from the custom
  name list. No global registration or automatic plugin loading is required.

## Mix measurements

Use `tactus.listen.mix` to measure one signal at a time. The input is a
nonempty finite real array of frames or frames by channels at a positive integer
sample rate. All measurements preserve the input. There is no mix quality
score or automatic adjustment.

```python
from tactus.listen import mix

position = mix.panning(audio, sr)
side = mix.band_side_share_curve(audio, sr, splits_hz=[150, 2000], window_s=0.1, hop_s=0.05)
bands = mix.band_energy_ratio(audio, sr)
# Both arrays use sr. Durations and channel counts may differ.
comparison = mix.tonal_balance(audio, sr, reference_audio=reference_audio)
bank = mix.gammatone_filterbank(audio, sr, bands=16)
```

```bash
tactus listen mix panning mix.wav --brief
tactus listen mix band_energy_ratio mix.wav --splits-hz '[100,500,4000]'
tactus listen mix band_power_curve mix.wav --window-s 0.1 --hop-s 0.05 --out curve
tactus listen mix band_side_share_curve mix.wav --window-s 0.1 --hop-s 0.05 --out stereo
tactus listen mix tonal_balance mix.wav --reference-audio target.wav
tactus listen mix tonal_balance mix.wav --reference '[4,4,2]'
tactus listen mix gammatone_filterbank mix.wav --bands 16 --out measurements
```

- **Panning.** Whole-clip `pan` is the right minus left RMS divided by their sum.
  Hard left gives −1, equal levels 0 and hard right +1. It cannot locate an
  individual instrument. `correlation` uses the normalized dot product with no
  mean subtraction. `side_share` is the power fraction of (L−R)/2 in mid plus
  side. Identical channels give 0 and inverted copies give 1. Mono counts as
  dual mono. More than two channels raises. Silence yields nulls, and with just
  one active channel correlation is undefined.
- **Side power by band.** `mix.band_side_share_curve` uses the same channels and
  fraction as `panning`, measured separately in each band of each complete
  rectangular window. `side_share` has shape (windows, bands), even for a whole
  clip (one row by default). A single active channel gives 0.5 and opposite
  channels give 1. This ratio alone cannot tell you how wide the mix sounds.
  The result is NaN when mid plus side power is at or below `floor` (default
  1e-12 FS²). For the same window and split settings, `starts_s`, `edges_hz`,
  `window_samples` and `hop_samples` match `band_power_curve`. Use
  `schema.ends(side, "side_share")` for actual window ends in seconds.
- **Energy.** `shares` partitions the full spectrum at `splits_hz` (default 250 and
  2000 Hz where below Nyquist). Supply strictly increasing interior frequencies.
  Each band includes its lower edge. The last includes Nyquist. Silent inputs
  yield null shares. Unlike `spectral.band_levels`, this sums powers across
  channels independently, so antiphase energy survives. Each non-overlapping
  rectangular block spans one second or the whole input if shorter. The last
  partial block is zero-padded. Interior positive-frequency bins count twice
  to include the negative half. Short clips have coarse frequency resolution,
  and off-bin tones can spread across bands. Constant channels contribute only DC.
- **Tonal balance.** `delta_db` is 10 log10 of each share divided by its
  normalized reference share. A positive value means more of the total energy
  falls in that band than in the reference. Each recording uses its own
  total energy and the same frequency edges. Choose either `reference_audio`
  at the input sample rate (the CLI checks this and records `reference_audio_sha256`)
  or `reference` with one finite positive weight per band. If either share is
  undefined or at most `min_share` (default 1e-24, −240 dB relative to total
  power), only that band's difference is null. This suppresses floating-point
  residue while preserving the measured shares. Set `min_share=0` to compare
  all positive shares. Silence gives null shares for that recording.
  With no reference,
  the weights are proportional to bandwidth (equal power per Hz). This baseline
  makes no assumption about musical style or preferred sound.
- **Gammatone.** The `rms` matrix has one row per overlapping auditory filter
  and one column per time window. These overlapping powers do not partition
  total energy. The 2–256 center frequencies are equally spaced on the ERB-rate
  scale, with default endpoints 80 Hz and the smaller of 8000 Hz or 45% of
  sample rate. Choose positive ordered endpoints below Nyquist. Fourth-order
  80 ms FIR filters have unit gain at their centers and start at rest. Filter
  delay remains, and the tail beyond the recording is discarded. RMS pools
  channels over consecutive windows (default 50 ms), including the actual
  final partial window. Very short clips may contain only filter startup.
  The CLI saves the matrix in an NPZ attachment with `--out`.

### Composing measurements in Python

```python
import numpy as np
from tactus import listen as a

curve = a.band_power_curve(audio, sr, splits_hz=[150], window_s=0.1, hop_s=0.05)
low, high = curve["power"].T
contrast = a.power_ratio_db(low, high, floor=1e-12)
peaks = a.event_reduce(curve["starts_s"], contrast, [0.5, 1.0],
                       start_s=-0.1, end_s=0.2, reduce=np.max)

stft = a.spectral.stft(audio, sr)
mass = a.mean_spectrum(stft, scale="power", min_rms_ratio=0.01)
bounds = a.frequency_quantiles(stft["freqs_hz"], mass, [0.05, 0.95])
```

- `band_power_curve` (also `mix.band_power_curve`) uses the energy splits above.
  Each row sums to the window's mean square across samples and channels.
  The default is one FFT over the whole clip. Choose a shorter window to limit
  memory. The hop defaults to the window and cannot exceed it. Only complete
  rectangular windows are included, so a short input can yield zero rows.
- `power_ratio_db` broadcasts linear powers and returns 10 log10 of their ratio.
  Nonfinite inputs and either power at or below the absolute floor (default zero)
  yield NaN. Select a floor in the input units to exclude numerical residue.
- `event_reduce` selects finite values by sorted timestamp in the half-open
  interval [event + start_s, event + end_s), rounded to nanoseconds. Empty
  intervals give NaN. Events retain their original order. Here we select by
  window start, even if the window extends beyond the interval.
- `mean_spectrum` averages STFT levels converted to linear `power` or `magnitude`.
  It preserves the STFT reference. Optionally keep frames whose RMS across
  magnitude bins exceeds a fraction of the peak frame RMS. No frames gives zeros.
- `frequency_quantiles` finds the first bin reaching each requested cumulative
  fraction in (0, 1] of nonnegative mass. Zero mass gives NaN. No interpolation
  is applied.

### Compare two measurements

Use `listen.compare` with two Python results and one numeric field. For example,
measure two aligned edits with the same settings, or reuse loaded results.

```python
from tactus import listen

settings = dict(splits_hz=[150, 2000], window_s=0.1, hop_s=0.05)
current = listen.band_power_curve(audio, sr, **settings)
target = listen.band_power_curve(reference, sr, **settings)
delta_db = listen.compare(current, target, field="power", mode="power_db", floor=1e-12)
```

- The default `mode="difference"` subtracts reference from current in the field's
  units. For example, multiply side share differences by 100 for percentage points.
  A summary returns a float. A numeric series or grid returns a same-shaped array.
  A pair containing `None`, NaN or infinity yields NaN.
- Choose `mode="power_db"` only for linear powers. This uses `power_ratio_db`
  with an absolute floor (default zero). Either power at or below it yields NaN.
  For readings already in dB, use the default subtraction.
- The selected schema descriptors (including quantity, unit and dimension order),
  data shapes, actual coordinates, window widths and interval ends must match
  exactly. Mismatches raise `ValueError`. Load any required NPZ arrays first.
  Other fields and total input length can differ. Equal coordinates relative to
  the input start cannot establish musical alignment. Align the recordings first
  for time-based comparisons.

For bare arrays or deliberate broadcasting, use NumPy or `listen.power_ratio_db`.

### Compare several references

Use `listen.column_stats` on a two-dimensional matrix. Here each row is one
recording and each column represents the same frequency interval across all
recordings. Decode the references at the same sample rate first.

```python
from tactus import listen

rows = [listen.mix.band_energy_ratio(x, sr)["shares"] for x in references]
profile = listen.column_stats(rows, percentiles=(10, 50, 90))
low, median, high = profile["values"]
valid_tracks_per_band = profile["counts"]
```

Each column ignores `None`, NaN and infinities independently and retains zeros.
Empty columns have count zero and NaN statistics. Percentiles use linear
interpolation in the requested order (default 10, 50, 90). The median shares
need not sum to one. For one custom statistic use
`listen.column_stats(rows, reduce=np.mean)` instead of specifying percentiles.
The callable receives a finite vector for each populated column and returns
one scalar. The result keeps shape (1, columns). For weights tied to individual
rows, use NumPy and filter the matching weights with each value mask.
Array operations such as `column_stats` are Python-only.

[Copyable mix recipes](../skills/listen/examples/mix_measurements.py) show
`compare_mix` for whole-song RMS, side and band share differences,
`reference_profile` for a set of recordings, `transient_prominence` for supplied
event times, and `spectral_difference` and `envelope_difference` for aligned
A/B comparisons. Copy the file to customize the windows, thresholds and statistics.
These examples do not register commands or assign quality scores.

## One-shot note candidates

Use `spectral note_candidates` to inspect a steady region of a single-note recording
without writing a frequency-to-note conversion script:

```bash
uv run tactus listen spectral note_candidates bass.wav --start-s 0.08 --end-s 0.5 --n 8 --json --brief
```

The command labels the same interpolated spectral peaks as `spectral peaks`. Each
candidate contains `freq_hz`, `level_db`, nearest `note` including octave (for example
`G3`), fractional `midi`, and `offset_cents` relative to that note. A4 is 440 Hz and
C4 is MIDI 60. A confirmed G3 at +22 cents corresponds to sampler `root=55.22`.
The result also records the actual selected `start_s` and exclusive `end_s`, rounded
to input sample boundaries. Omit the region arguments to measure the entire input.

**Candidates are ordered by spectral level, not by root likelihood.** A G3 recording
can have a stronger G4 second harmonic. Compare candidate spacing and repeated
steady regions before choosing a root; missing fundamentals, noise, layered notes
and changing pitch can all make this unsuitable for automatic decisions. No root
is selected and no confidence score is claimed. Choose a region after the attack
with enough periods of the lowest note; selecting the entire decay can change the
measured cents. Channels are summed, so antiphase content can cancel.

Python uses the same function:

```python
from tactus.listen import spectral

result = spectral.note_candidates(audio, sample_rate, start_s=0.08, end_s=0.5)
# After confirming which spectral candidate is the recording's root:
root = result["candidates"][confirmed_index]["midi"]
```

Silence returns an empty candidate list. Invalid/nonfinite input, invalid ranges or
regions shorter than eight samples raise an error. Eight samples are only a minimum
input length, not a guarantee of useful pitch resolution. `resolution_hz` controls
the requested Welch bin spacing, bounded by the available region length.
`spectral tuning` remains a different tool: it reports the whole-signal tuning offset
and does not identify a note or octave.

## Data schema

Every builtin returns an additional `schema` object. In Python it is `result["schema"]`;
in full CLI JSON it is `report["result"]["schema"]`. `--brief` omits it from stdout,
while saved records retain it. It describes
the data rather than how to draw it. Existing fields, parameter defaults, arrays and
numeric analysis revisions stay unchanged. `image(result)` and `--image` remain available.
Project-defined analyses can use the same public helpers below. They are not annotated
automatically: absent declarations are unknown.

For example:

```python
from tactus.listen import level

result = level.rms_curve(audio, sample_rate, window_s=0.02)
field = result["schema"]["fields"]["rms_dbfs"]
times = result[field["x"]["key"]]
values = result["rms_dbfs"]
# Each value measures [times[i] - field["x"]["width"], times[i]).
# width is window_samples / sample_rate, after sample rounding.
```

At 48 kHz the field description is:

```json
{
  "shape": "series",
  "x": {
    "key": "times_s", "quantity": "time", "unit": "s", "spacing": "linear",
    "origin": "input_start", "at": "end", "width": 0.02,
    "hop": 0.01, "padding": "none", "end_exclusive": true
  },
  "y": {
    "quantity": "rms", "unit": "dBFS",
    "special_values": [{"python": "null", "json": "null", "meaning": "zero_energy"}]
  }
}
```

### Declare and consume custom data

`from tactus.listen import schema` provides the same constructors used by builtins.
Field names and quantities belong to the analysis, with no builtin-name registry or
dependency on a downstream tool. For example, a work-local waveform analysis:

```python
import numpy as np
from tactus.listen import schema

def waveform(audio, sample_rate):
    # Explicit channel policy: average channels for this particular observation.
    samples = audio if audio.ndim == 1 else audio.mean(axis=1)
    return schema.attach(
        {"clock": np.arange(len(samples)) / sample_rate, "samples": samples},
        sample_rate=sample_rate,
        frames=len(samples),
        coordinate_keys=["clock"],
        fields={
            "samples": schema.series(
                schema.axis("clock", quantity="time", unit="s", spacing="linear",
                            origin="input_start", at="point"),
                schema.value("sample_amplitude", "FS"),
            )
        },
    )

result = waveform(audio, sample_rate)
times = schema.coordinates(result, "samples")
schema.validate(result)
```

Register this normal Python function as a work-local analysis to use it through the
CLI; its NumPy arrays require `--out`. This declares waveform data; it does not add a
waveform renderer to `image()`.

| Helper | Behavior |
| --- | --- |
| `axis(key=None, quantity=None, unit=None, spacing=None, **extra)` | Select a root/record key, inline `values` or row `column`; omitted semantics remain undeclared |
| `value(quantity, unit, **extra)` | Describe values; `sentinel`, `meaning` and `array=True` can declare Python/JSON/NPZ encodings |
| `series(x, y, **extra)` | A coordinate vector with value semantics; structured layouts also select the y values |
| `grid(x, y, value, dimensions=("y", "x"))` | A matrix with declared axis order; `("x", "y")` is also supported |
| `events(x, **extra)` | Points or spans, optionally with record/row attributes |
| `summary(quantity, unit, **extra)` | A scalar without an axis |
| `attach(result, *, sample_rate, frames, fields, coordinate_keys=(), parameter_keys=(), auxiliary_keys=())` | Classify existing keys, attach fresh finite-JSON metadata and validate; return a shallow result copy |
| `validate(result)` | Check declarations against in-memory data; return None or raise ValueError naming the failing field |
| `coordinates(result, field, axis="x")` | Resolve declared selectors and factors into an independent NumPy vector; grid axes may be x or y |
| `ends(result, field, axis="x")` | Resolve interval ends from `end`, `end_key` or `width` with `at`; points and per-row widths have none |

Constructors return ordinary dictionaries. Handwritten declarations use the same contract;
unknown properties can be omitted. `attach` shares existing arrays and values without
modifying them, copies metadata, and replaces an existing schema only in the returned
result. When deriving new values or coordinates, redeclare their semantics explicitly.

Validation checks finite-JSON metadata, version, disjoint/exhaustive field roles,
selectors, matrix order, coordinate lengths, numeric coordinates and declared window
support. It does not prove the algorithm, physical units, timestamp alignment,
normalization or sentinel meanings are correct. Independent numeric tests still matter.
It does not impose a musical verdict or make schemas mandatory for legacy custom analyses.

These helpers operate on Python results. For CLI JSON containing NPZ references, load
the required arrays first and replace their references with the arrays before validating
or resolving coordinates. The helpers never open paths, infer undeclared coordinates,
map project positions, resample data or reconcile units between analyses. Other tools
can consume the plain JSON declaration without adopting the Python helpers.

### Structure and selectors

`schema.version` is `1`, or `2` when a declaration uses a `slice` or an `end` selector
(`rhythm.beats`, `mix.band_energy_ratio`, `mix.band_power_curve`, `mix.band_side_share_curve` and `mix.tonal_balance`); it is independent of the analysis's numeric `revision`.
Version 1 declarations cannot use those features, so a reader that knows only version 1
refuses a version 2 result instead of misreading it. Consumers should check the schema
version and treat omitted properties as undeclared. No guessing
from array length, field names or another analysis's conventions is necessary.

| Schema member | Meaning |
| --- | --- |
| `input` | Original input `sample_rate`, `frames` and `time_origin: "input_start"`; duration is frames/rate, excluding analysis padding |
| `fields` | Map from existing result key to a data description; enumerate this map to discover measurements |
| `coordinate_keys` | Existing top-level coordinate arrays used by the measurements, including alternative lag coordinates |
| `parameter_keys` | Existing top-level resolved calculation settings, such as `window_samples`, `hop_samples` and `gamma_hz` |
| `auxiliary_keys` | Existing structural metadata, currently STFT's `shape` |

These roles partition the old top-level result fields. Legacy settings remain in their
original locations for compatibility; they are not additional series. CLI `params`
continues to record requested arguments, separately from these resolved settings.

Descriptions have one of four shapes:

- `series`: `x` coordinates and `y` value semantics. With no `layout`, values are in the
  field's result array/list, and coordinate `key` selects another top-level result key.
- `grid`: `x`, `y` and `value`, with explicit `dimensions: ["y", "x"]` for current
  matrices. The field's numeric matrix keeps its full original resolution.
- `events`: `x` gives event points or starts and durations. An empty list is no detected
  events, not an invented time coordinate.
- `summary`: `value` describes a scalar over the analyzed input, without a plotting axis.

An axis supplies `quantity`, `unit` and either `key` or inline `values`. A declaration
points to data and never copies it: a selector may add `"slice": [start, stop]` (Python
slice bounds, `null` open), and an axis may give interval ends as a selector `"end"`.
Beat intervals are `{"key": "beats_s", "slice": [0, -1], "end": {"key": "beats_s",
"slice": [1, null]}}`; Q-transform widths are `{"key": "window_samples", "factor": 1/rate}`.
Inline values are left for labels that are not data, such as MFCC coefficient indices.
A test runs every builtin on a short and a long input and fails if a declaration grows
with the input. `spacing`
describes the **coordinate sequence**, not a requested display scale: `linear` is
arithmetic spacing, `logarithmic` is geometric spacing, `nonuniform` makes no equal-spacing
claim, and `categorical` preserves label order. Read actual coordinates even for a
regular sequence. A renderer may choose its own linear/log/index presentation.

Structured legacy fields keep their layouts:

- `layout: "records"`: `key` selectors refer to members of each record. `spectral.peaks`
  uses `freq_hz` and `level_db`, ordered by descending level rather than frequency.
  `band_levels` uses `low_hz` and `end_key: "high_hz"`; `attributes.share_db` describes
  the additional measurement. Its `interval` declares right-open bands except the last.
- `layout: "rows"`: `column` is a zero-based tuple/list column. Clipping events retain
  `[channel, start_frame, length]`; `x.factor` converts the start column to seconds,
  and `x.width` independently selects/scales the length column. Attributes identify the
  zero-based channel. The list retains its existing maximum of ten reported positions.

### Time support, units and special values

Time axes use seconds relative to **this input's start**, with `at` equal to `centre`,
`start`, `end` or `point`. A scalar `width` is seconds; a list supplies one width per
time value, except `width_axis: "y"` denotes one width per grid row (CQT/VQT). Clipping's
row selector form is described above. `hop` is the analysis grid step in seconds, not
the distance between detected events. Window-end boundaries are exclusive. Padding,
where declared, describes the windowing stage, not all prior filtering support.
One builtin axis declares a different `origin`: `join.fades`'s `curve` uses
`origin: "position"`, window ends relative to each declared boundary; that boundary's
input-clock time is in the matching `positions` record. Read `origin` before plotting.

Centered timestamps denote the algorithm's frame center. Discrete windows can have
odd lengths, and Q filters have different lengths by frequency. Do not reinterpret
them as arbitrary exact crop boundaries. STFT may include a padded last frame past
the input duration; centered feature frames can also require audio outside the input,
filled by zeros. Use actual input frames when slicing audio.
Legacy centroid allows SciPy to shorten the window on short inputs while keeping its
requested overlap; its declared width and hop reflect that effective grid.

Onset strength declares **points on the compensated envelope grid**, not centers of a
single analysis window. Its `alignment` records the centered Hann frontend window,
the delay in frames and the difference lag. A plotted point is not sample-accurate
evidence of an onset. Tempogram widths describe windows over that envelope.

Value descriptors use `quantity` and `unit`; optional `range`, `normalization` and
`silence` clarify bounded features and defined silent values. `unit: "1"` means
dimensionless. Feature units are not calibrated dBFS. Chroma's 0–1 normalization is
per-frame maximum; tempogram uses zero-lag energy.

`special_values` records sentinel **encodings and meanings**. Encoding names are strings:
`"null"` means Python None or JSON null, `"NaN"` means NaN, and `"-inf"` means negative
infinity. A zero-energy level of -inf is different from an undefined pitch/frequency or
an unavailable estimate, even when both serialize as JSON null. `python` describes the
direct result; `json` describes inline CLI values. `npz`, when supplied, describes array
attachments, which preserve nonfinite floats. Do not apply the inline JSON rule to NPZ.
An empty `special_values` list declares no special sentinel; zero can be a valid value.

The schema contains finite JSON and no input paths, hashes, run offsets or inferred
musical position. CLI `path`, `input_sha256`, `analysis`, `params` and provenance retain
input identity. For excerpt input, time zero is the excerpt's start: follow the
existing manifest chain and actual start frames to map back to a render. A bare Python
array does not establish file identity. No original-song or bar mapping is inferred.

### Builtin declaration audit

The declarations are checked against the computation and serialization in
[schema tests](../tests/test_analysis_schema.py), alongside existing numeric tests.

| Analysis | Shape and coordinates | Value/silence contract |
| --- | --- | --- |
| `level.loudness` | Summary | LUFS; null for silence or insufficient gated audio |
| `level.rms`, `sample_peak`, `true_peak` | Summary | dBFS/dBTP; -inf for zero energy, JSON null |
| `level.crest_factor` | Summary | dB ratio; null for zero energy |
| `level.momentary_loudness`, `short_term_loudness` | Series, window ends; resolved window_samples/rate | LUFS; null for zero energy; only complete windows |
| `level.rms_curve`, `peak_curve`, `crest_factor_curve` | Series, window ends; resolved window_samples/rate | dBFS or dB; null for zero energy; only complete windows |
| `level.loudness_range` | Summaries, no curve axis | LU/LUFS plus block count, original duration and provisional flag; unavailable levels null |
| `level.clipping` | Event spans with sample-to-second selectors, plus count/length summaries | Per-channel flat-top runs; no waveform or audible-clipping verdict |
| `spectral.spectrum` | Series, linear FFT frequency coordinates; entire input | dB re full-scale sine; -inf becomes inline JSON null |
| `mix.panning` | Pan, correlation and side power summaries | Unitless, null when undefined |
| `mix.band_energy_ratio` | Frequency intervals on `edges_hz` | Energy fractions, null on silence |
| `mix.band_power_curve` | Time × band grid, `starts_s` and intervals on `edges_hz` | Channel-averaged mean square (FS²), zero on silence |
| `mix.band_side_share_curve` | Time × band grid, same axes as `mix.band_power_curve` | Side power fraction, NaN at or below the total power floor |
| `mix.tonal_balance` | Same intervals, input and reference shares, deviations | Fractions and dB, null for undefined shares or deviations at or below the share threshold |
| `mix.gammatone_filterbank` | Frequency × time grid, `centers_hz` and `times_s` to `ends_s` | Linear RMS |
| `spectral.band_levels` | Record series over frequency intervals | dB re full-scale sine and dB share; zero energy/empty bands -inf |
| `spectral.peaks` | Record series of frequency/level pairs, descending level | dB re full-scale sine; empty list when no peaks |
| `spectral.centroid` | Series, centered legacy STFT; separate threshold-crossing summary | Hz; zero power NaN becomes JSON null; crossing absent null |
| `spectral.stft` | Grid [frequency, time], centers, n_fft/rate; last frame may pass input end | dB re full-scale sine; -inf preserved in NPZ |
| `spectral.mel` | Grid [frequency, time], centered n_fft/rate; nonuniform Hz centers | Squared FFT magnitude per Hz; silence zero |
| `spectral.chroma` | Grid [pitch class, time], centered n_fft/rate; categorical C-first rows | Per-frame max-normalized 0–1; silence zero |
| `spectral.mfcc` | Grid [coefficient index, time], centered n_fft/rate | Orthonormal DCT of log-Mel power; silence finite, not missing |
| `spectral.cqt`, `vqt` | Grid [frequency, time], centers; window_samples/rate per row; geometric Hz grid | Amplitude features; silence zero |
| `spectral.tuning` | Summaries | Cents/semitones relative to A440; no qualifying peaks gives null offsets; concentration/count retained |
| `spectral.bandwidth`, `rolloff`, `flatness` | Series, centered n_fft/rate | Hz or dimensionless ratio; zero power null |
| `rhythm.beats` | Beat-point events, interval-start tempo series with per-interval widths, median summary | BPM; fewer than two beats gives null median, empty tempo curve |
| `rhythm.onsets` | Estimated time-point events on envelope grid | Empty list if no estimates; no window-center claim |
| `rhythm.onset_strength` | Series of compensated grid points; frontend/delay/lag declared | Mean positive Mel dB difference or log10(1+magnitude) difference; silence zero |
| `rhythm.tempogram` | Grid [tempo, time], centered window_frames*hop_samples/rate; nonuniform BPM from integer lags | Relative periodicity 0–1; zero-lag normalization; silence zero |
| `join.seams` | Point-event records at declared positions (`time_s`, input start; a wrap sits at its end frame with `to_s`), reference records, whole-input/reference summaries | FS steps; dB prediction error and HF burst; dBFS levels; null for zero energy, silent fit regions or no references |
| `join.fades` | Point-event records per position, plus a records series of window ends relative to each position (`origin: "position"`, window_samples/rate) | dBFS contour, dB dip/bump; null for zero energy |
| `join.onset_phase` | Onset point events on the onset hop grid with range/grid attributes; range spans with `end_key` | ms and subdivision offsets from the declared grid; empty when no estimates; null medians for empty ranges |

## Beat analysis

```bash
tactus listen rhythm beats loop.wav > beats.json
tactus material add beats.json
```

Each stdout line is one JSON object; its `result` contains `beats_s` (seconds), `bpm` (median tempo), and `tempo_curve`
(BPM between consecutive beats). Python: `from tactus.listen import rhythm`, then
`rhythm.beats(audio, sample_rate)` with `(frames,)` or `(frames, channels)` audio.
Channels are averaged to mono. Freeze accepted results as source constants or a pinned
material before using them for slicing or alignment inside `render`.

Beat tracking uses [pyqmdsp](https://github.com/openmirlab/pyqmdsp), pinned in the dependency
lock, with no Vamp installation or separate Tactus native build. Source installation needs
a C/C++ toolchain. Short material (roughly 7.45 seconds or less of active audio) or silence
returns empty arrays and `bpm: null`. Beat tracking does not identify meter or downbeats.
The integration was checked against 72 corpus files, with exact CLI/package output parity;
this does not guarantee accuracy on arbitrary music. API regressions live in the
[analysis tests](../tests/test_analysis.py).

## Level curves and loudness range

These optional analyses are implemented in Tactus with NumPy/SciPy. There is no pymixtool
dependency. The existing whole-file `loudness`, `rms`, `sample_peak`, `true_peak` and
`clipping` measurements remain available.

| Command after `tactus listen level` | Measurement |
| --- | --- |
| `momentary_loudness` | Ungated 400 ms LUFS curve; default 10 ms hop |
| `short_term_loudness` | Ungated 3 s LUFS curve; default 100 ms hop |
| `loudness_range` | Gated short-term loudness spread (LRA), in LU |
| `rms_curve` | Windowed RMS in dBFS; default 50 ms window / 10 ms hop |
| `peak_curve` | Windowed sample peak in dBFS; same default window / hop |

```bash
uv run tactus listen level momentary_loudness mix.wav --out measurements
uv run tactus listen level short_term_loudness mix.wav --out measurements
uv run tactus listen level loudness_range mix.wav
uv run tactus listen level rms_curve mix.wav --window-s 0.1 --hop-s 0.02
uv run tactus listen level peak_curve mix.wav
```

Python: `from tactus.listen import level`, then `level.short_term_loudness(audio, sample_rate)`.
Curves return JSON-ready `times_s` plus `loudness_lufs`, `rms_dbfs` or `sample_peak_dbfs`.
Timestamps mark **window ends**. Only complete windows are measured; short inputs yield
empty curves, zero-energy windows yield null. LUFS sums weighted channel powers, RMS averages
powers and peaks take the maximum; none downmixes stereo before measuring. LUFS supports
1–5 ordered channels (L, R, C, Ls, Rs; no LFE) at integer sample rates of at least 8 kHz.

LRA alone appends 1.5 s silence for file-based measurement. It returns `lra_lu`, its two
percentile levels, gate and block count; inputs under 3 s or without gated blocks return null.
Durations under 60 s are marked `provisional`. Short clips and isolated events can give
misleadingly large LRA; it is not a transient or mix-quality score. New LUFS calculations use
De Man K-weighting; owned integrated LUFS retains the legacy RBJ filter, with small
response differences. See [curve regression tests](../tests/test_level_curves.py) and
[independent reference fixtures](../tests/fixtures/README.md).

## Onsets and feature arrays

Built-ins are an optional toolbox. Use the provided functions, call other libraries directly,
or register your own [analysis commands](project-commands.md). Owned NumPy/SciPy analyses include:

| Command after `tactus listen` | Result |
| --- | --- |
| `rhythm onset_strength` | `times_s`, `strength`: Mel or log-frequency SuperFlux onset-strength curve |
| `rhythm onsets` | `onsets_s`: candidate onset times; configurable threshold/spacing/backtracking |
| `spectral mel` | `power`: Mel power matrix, with `times_s` and filter-center `freqs_hz` |
| `spectral chroma` | `chroma`: 12 pitch-class rows, C through B, plus `times_s` and `pitch_classes` |
| `spectral tuning` | `offset_cents`, `offset_semitones`, `concentration`, `peaks`: how far the material sits from A440 |
| `spectral mfcc` | `coefficients`: MFCC rows starting at coefficient 0, plus `times_s` |

```bash
uv run tactus listen rhythm onsets loop.wav --delta 0.07 --out measurements
uv run tactus listen rhythm onset_strength loop.wav > strength.json
uv run tactus listen spectral chroma loop.wav --out features
uv run tactus listen spectral mfcc loop.wav --n-mfcc 13 --out features
uv run tactus listen spectral mel loop.wav --n-mels 64 --out features
```

Spectral feature matrices require CLI `--out`: each NumPy field becomes a descriptor with
`file`, `key`, `shape`, and `dtype`, pointing into the analysis directory's `arrays.npz`.
Load it with `np.load(descriptor["file"])[descriptor["key"]]`. The adjacent `result.json`
records parameters, provenance and artifact hashes. Python receives arrays directly:

```python
from tactus.listen import rhythm, spectral

features = spectral.chroma(audio, sample_rate)
matrix = features["chroma"]  # (12, time_frames), usable directly in your code
times = features["times_s"]
candidate_times = rhythm.onsets(audio, sample_rate)["onsets_s"]
```

Spectral features sum channels, following the existing spectral category; rhythm averages
them. Opposite-phase channels can cancel. Matrices use centered zero-padded Hann frames with
features on rows and time on columns. Mel power and MFCC have their own feature units,
not the older spectral measurements' full-scale-sine dB reference. Chroma does not infer
chords or key. Read each command's `--help` for exact definitions, tuning and silence behavior.

Onsets offer **Mel and log-frequency SuperFlux variants**, without NN weights or madmom-infer.
Mel remains the default, preserving existing onset behavior. Select the frontend explicitly:

```bash
uv run tactus listen rhythm onsets loop.wav --filterbank mel
uv run tactus listen rhythm onsets loop.wav --filterbank log --bands-per-octave 24
uv run tactus listen rhythm onset_strength loop.wav --filterbank log
```

```python
mel_events = rhythm.onsets(audio, sample_rate, filterbank="mel")["onsets_s"]
log_events = rhythm.onsets(audio, sample_rate, filterbank="log")["onsets_s"]
```

`n_mels` controls Mel density; `bands_per_octave` controls log density. The other density
parameter is inactive (both must be positive integers). Mel uses Slaney-normalized power
and dB; log uses A440-aligned unit-height triangles, FFT magnitude and `log10(1+x)`.
Log requires `fmin > 0`; FFT-bin rounding can merge requested bands. Only rounded centers
inside the requested frequency bounds survive, and Nyquist is excluded. This is not CQT.
Both use Tactus's centered periodic Hann, integer-hop timing and peak picker, so the log
option is not a claim of complete numerical equivalence to the original SuperFlux program.
Strength units differ between variants; neither is a probability or guaranteed more accurate.
Sparse projection and bounded FFT chunks reduce work and memory; see
[front-end reference checks](../tests/test_superflux_frontends.py).

Onsets are candidates, not sample-accurate cut points. `--backtrack` moves them to preceding
strength minima; it changes their meaning and does not guarantee better accuracy.
Difficult-loop experiments did not establish sample-accurate transient boundaries.
Freeze accepted markers before using them in a production.

## STFT, Mel spectrogram, CQT, VQT, tempogram and images

These built-ins use owned implementations and require no librosa:

| Analysis | Numeric result | Definition |
| --- | --- | --- |
| `spectral stft` | `level_db`, `times_s`, `freqs_hz` | Hann-window STFT on linear frequency bins; dB relative to a full-scale sine |
| `spectral mel` | `power`, `times_s`, `freqs_hz` | Slaney Mel power spectrogram; area-normalized filters, feature units |
| `spectral cqt` | `magnitude`, `times_s`, `freqs_hz`, `window_samples` | Geometric frequency grid with longer Hann windows at lower frequencies |
| `spectral vqt` | Same arrays, plus resolved `gamma_hz` | Positive gamma shortens low-frequency windows; `--gamma 0` equals CQT |
| `rhythm tempogram` | `tempogram`, `times_s`, `bpms`, `lags` | Local autocorrelation of Mel SuperFlux strength, normalized by zero-lag energy |

```bash
uv run tactus listen spectral stft loop.wav --out analysis --image
uv run tactus listen spectral mel loop.wav --n-mels 128 --out analysis --image
uv run tactus listen spectral cqt loop.wav --out analysis --image
uv run tactus listen spectral vqt loop.wav --gamma 13 --out analysis --image
uv run tactus listen rhythm tempogram loop.wav --window-s 4 --out analysis --image
# Fix the color range when comparing Q-transform images:
uv run tactus listen spectral cqt loop.wav --out comparisons --image --image-min -80 --image-max 0
```

CQT/VQT automatically use cached Numba kernels for large workloads (at least one
billion estimated filter taps, with packed filters capped at 64 MiB), using up to
eight threads without fastmath. Short calls retain SciPy FIRs and do not load Numba.
The first accelerated call compiles; later processes can load the disk cache.
STFT bounds FFT temporaries in chunks; STFT and Mel retain native SciPy FFTs,
using four workers for at least 2**20 frame
samples; an enclosing nondefault `scipy.fft.set_workers(...)` setting takes precedence.
Mel keeps sparse native projection. Thread settings are restored after calls; results,
frame conventions and units are preserved. See
[native/accelerated equality checks](../tests/test_analysis_acceleration.py).

`--out` saves the full numeric arrays as NPZ and the analysis/provenance record as JSON.
`--image` additionally saves a standalone labeled `image.svg` (with an embedded PNG
heatmap), covered by the same artifact hashes. The flag also supports existing
chroma and MFCC analyses. It needs no plotting package. Python can use either view:

```python
from pathlib import Path
from tactus.listen import image, spectral

result = spectral.cqt(audio, sample_rate)
matrix = result["magnitude"]  # (frequency_bins, time_frames)
Path("cqt.svg").write_text(image(result, title="CQT", vmin=-80, vmax=0), encoding="utf-8")

stft = spectral.stft(audio, sample_rate)
levels = stft["level_db"]  # (frequency_bins, time_frames), silence remains -inf
Path("stft.svg").write_text(image(stft, title="STFT"), encoding="utf-8")
mel = spectral.mel(audio, sample_rate, n_mels=128)
power = mel["power"]  # (mel_bands, time_frames)
Path("mel.svg").write_text(image(mel, title="Mel spectrogram"), encoding="utf-8")
```

STFT revision 2 returns arrays directly, replacing its old summary/file-only result and
Python `out=` parameter. The CLI now requires `--out` like the other matrix analyses;
use the JSON array references to locate the NPZ arrays. Existing STFT scaling is retained,
with a fixed FFT grid for short inputs. `shape` is `(frequency_bins, time_frames)`;
`duration_s` describes the original signal, and the last padded frame may extend past it.

Q transforms sum channels, use centered zero padding and default to C1, 84 bins,
12 bins/octave and a 512-sample hop. Their L1-normalized complex filters have gain 2;
a resolved bin-centered real sine reads approximately its peak amplitude. These are
feature magnitudes, not librosa's length-scaled coefficients. VQT defaults to the
ERB-derived gamma and reports it. Filter bands crossing Nyquist are rejected: e.g.
8 kHz audio needs fewer than the default seven octaves (`--n-bins 72`). Window and
bin limits are listed in `--help`. There is no inverse or phase API.

`spectral tuning` reports one offset for the whole signal: the magnitude-weighted circular
mean of how far spectral peaks (150 Hz to 4 kHz, parabolic-interpolated, 8192-point frames)
sit from the nearest A440 equal-tempered semitone. Pass `offset_semitones` to `chroma`'s
`tuning`, or use it to decide a repitch. It is not a pitch, key or chord estimate. On
synthetic chords with known offsets it is within 4 cents, biased a few cents flat because
upper partials sit below the semitone grid; on four 1930s–40s record transfers it was within
7 cents of librosa's `estimate_tuning`. It deliberately does not copy that definition: when the same
records were repitched by known amounts, the circular mean followed the change within a cent,
while a histogram-mode estimate jumped by up to 12 cents. `concentration` runs from about 0.01 for noise to
0.15–0.25 for full-band recordings and above 0.8 for clean harmonic tones: read a low value
as "the offset means little", and compare sections when a transfer may drift.

Tempogram averages channels, uses a 10 ms onset hop and a 4 s autocorrelation window,
then retains positive integer lags corresponding to 30–300 BPM. Rows are ascending
but **not uniformly spaced in BPM**; no prior or single tempo/beat estimate is returned.
Short clips are zero-padded and may not provide useful periodicity evidence.

Images preserve row-index spacing and label exact Hz/BPM centers; only STFT rows are
linear in Hz. STFT displays its existing dB values with a default -80..0 range; silence
uses the lowest color without changing numeric `-inf`. Time reduction averages linear
power before returning to dB. Q images use `20*log10(magnitude)` relative to 1, default -80..0;
Mel uses power dB with an automatic 80 dB range, chroma/tempogram use 0..1, MFCC uses
symmetric coefficient bounds. Display settings live separately from analysis params.
Mel power dB and STFT full-scale-sine dB use different references, so matching their
color bounds does not make their levels interchangeable.
For readability, at most 1200 time columns are averaged before display conversion;
NPZ retains every frame. Image metadata records units, color bounds and display shape.
See [Q-transform checks](../tests/test_q_transforms.py) and
[image output checks](../tests/test_analysis_images.py).

## Dynamics and spectral distribution

Five additional owned NumPy/SciPy analyses describe peak contrast and spectral shape:

| Command after `tactus listen` | Observation |
| --- | --- |
| `level crest_factor` | Whole-input sample peak / RMS ratio, in dB |
| `level crest_factor_curve` | The same ratio over complete windows (default 50 ms / 10 ms hop) |
| `spectral bandwidth` | Power-weighted standard deviation of frequency, in Hz |
| `spectral rolloff` | First frequency bin reaching a power fraction (default 85%) |
| `spectral flatness` | Geometric/arithmetic mean of spectral power, on a 0–1 scale |

```bash
uv run tactus listen level crest_factor mix.wav
uv run tactus listen level crest_factor_curve drums.wav --window-s 0.05 --out measurements
uv run tactus listen spectral bandwidth mix.wav
uv run tactus listen spectral rolloff mix.wav --roll-percent 0.95
uv run tactus listen spectral flatness mix.wav --n-fft 4096 --hop 512
```

Use the same names through `tactus.listen.level` or `tactus.listen.spectral` in Python.
These one-dimensional curves return JSON lists; they do not require an NPZ attachment.

Crest factor uses the maximum **sample peak across channels** and RMS averaged across all
samples/channels, without downmixing. It is not true peak minus LUFS (PLR), LRA or a punch
score. Its curve uses window-end timestamps, discards partial windows and depends on the
chosen window size. Silence is null; short inputs yield empty curves.

Spectral descriptors sum channels and use the Mel/MFCC frontend's centered, zero-padded
Hann grid: default `n_fft=2048`, `hop=512`, final center at or before input duration. This is
independent of the legacy centroid's terminal-frame policy. Bandwidth and rolloff use
**power**, not librosa's default magnitude weighting. Flatness includes DC/Nyquist and floors
power at `floor_ratio=1e-12` of each frame's largest bin before both means, so an ordinary
change in gain does not change the descriptor. Uniform spectra approach 1; concentrated
spectra approach 0. Zero-power frames return null for all three. Opposite-phase channels
can cancel. These values describe distributions; they do not identify instruments or grade
mix quality. See [descriptor regression tests](../tests/test_analysis_descriptors.py).

## Joins and loops

`tactus listen join` measures what happens where a work says audio is joined: a loop's
wrap, a bar line where lanes change, a crossfade. The work declares the positions; nothing
is estimated, and no map is read. Results are numbers only: whether a join is acceptable is
the work's threshold.

| Command after `tactus listen join` | Observation |
| --- | --- |
| `seams` | Step, slope change, boundary prediction error, high-frequency burst, levels and peak at each position, beside references |
| `fades` | RMS contour through each position, with its dip and bump |
| `onset_phase` | Onset candidates in given ranges as offsets from a given beat grid |

Positions are seconds on the input's own clock, resolved with `timing.frame_of`; a join at
frame `j` is the boundary between samples `j-1` and `j`. `at_s` lists joins inside the input,
`wrap` measures a loop file's last frame running into frame 0, and `wrap_range_s=[start, end]`
a loop inside a longer file (end may equal the file length). A wrap is measured on the tail
and head concatenated, which is what a looping player plays; its context is clipped to half
the loop. `reference_s` lists ordinary positions of the same music, usually bar lines, which
are measured the same way. With no positions the result is empty.

```bash
tactus listen join seams runs/a --wrap --brief         # every output of a loop run
tactus listen join seams tape.wav --at-s '[21.82, 27.27]' --reference-s '[10.91, 16.36]'
tactus listen join fades tape.wav --at-s '[21.82]' --span-s 0.2
tactus listen join onset_phase tape.wav --ranges-s '[[21.82, 24.55]]' --bpm 88 --origin-s 0
```

`seams` takes the maximum over channels for steps and prediction errors, so a click in one
channel is reported; levels average channel powers like `level.rms`.

- `step` is `|x[j] - x[j-1]|` and `slope_step` the change of the first difference across the
  boundary. A step alone misses breaks in smooth material: in One Tape's atlanta `*_b0` loops
  the wrap step equals an ordinary bar line's (0.002–0.003 FS), while `residual_db` and
  `hf_burst_db` read about 30 and 20 dB above every bar line of the same loop.
- `residual_db` fits a linear predictor (autocorrelation method, `lpc_order` 16, Hann
  window over the preceding `lpc_fit_s` 10 ms) and predicts the first sample after the
  boundary; the error relative to the predictor's own RMS error, in dB, backwards as well,
  larger kept. Only the boundary sample is predicted, because errors further on measure how
  new the next material is: a kick starting over a quiet bed would read higher than a click.
  One sample's error varies by 10–20 dB between ordinary positions of real music, so read it
  against references. The residual RMS has a −120 dBFS floor: sound entering from silence,
  digital or near, reads very high but finite (from exact zeros the error is the entering
  sample itself; silence after silence reads 0 dB). Revision 2 of `seams`; revision 1
  reported null from digital silence.
- `hf_burst_db` is power above `hf_hz` (8 kHz, zero-phase 4th-order Butterworth) within
  ±`click_window_s` (1 ms) of the boundary, relative to the median at the references, or at
  windows every 50 ms of the input when no references are given (`hf_baseline`).
- `level_before_dbfs`/`level_after_dbfs` use `window_s` (0.5 s) each side, shortened equally
  near the input's or loop's edges. A downbeat is louder than the beat before it; pass one
  bar when short windows are unfair. Zero energy gives null.
- `typical_step_p999` and `typical_step_max` describe the whole input. The maximum is usually
  one drum attack, which is why checks that compared a wrap with "the largest step inside"
  passed One Tape's cruise and basement wraps: their steps are 0.15–0.25 FS against bar-line
  steps (median) of 0.001–0.009 FS and a maximum inside of 0.20–0.33 FS.
- `reference_*` summarize the reference records (median and maximum step and prediction
  error, largest HF burst and largest absolute level change).

These defaults were chosen on synthetic clicks, a phase flip and a kick with an equal "max
step in ±5 ms" ratio, and on the One Tape and Door loops: every predictor order (8–32) and
fit window (10–40 ms) tried separated One Tape's broken wraps from all of their bar lines by
at least 16 dB. Order 16 over 10 ms stays within 2 dB of the best combination on both the
click/kick pair (20 dB apart) and the broken wraps (21 dB minimum margin). Predicting four
samples instead of one narrowed both margins. Nobody has yet listened to which measured
breaks are audible: a number here says where to listen, not what is heard.

`fades` windows end at the boundary plus multiples of the hop, all within ±`span_s`, with
rectangular windows like `level.rms_curve`. `curve` is a long table of `position` index,
`offset_s` (window end relative to the boundary) and `rms_dbfs`. `before_dbfs`/`after_dbfs` are
the outer quarter of windows on each side; `dip_db` is the minimum minus the quieter side and
`bump_db` the maximum minus the louder side, so a plain level step reads near zero. An
equal-gain crossfade of uncorrelated material dips about 3 dB and equal-power stays near 0;
the analysis does not know the material's correlation and does not judge a crossfade law.

`onset_phase` takes a grid as `beat_s` (frozen beats, at least two) or `bpm` with `origin_s`,
and `subdivision` (2 for eighths): each onset is compared with the nearest point of that grid,
so eighth-note material reads near zero with `subdivision=2` instead of half a beat. Onsets
come from `rhythm.onsets` over the whole input. They are candidates on its envelope grid, so
a click at a known time reads up to one hop early or late; `resolution_ms` reports that hop.
A range without onsets gives `count: 0` and null medians.

**Positions from a run's map.** A work that returns a map (see
[the time map](../skills/references/runtime.md#the-time-map-optional)) already has every position. Its join `at` stays
relative to the segment start after `timemap.to_seconds`, and `"bars"` means the bar lines
of that output's grid inside the segment:

```sh
uv run --locked python /path/to/skills/listen/scripts/inspect_segment.py runs/a SEGMENT
```

The [segment inspector](../skills/listen/scripts/inspect_segment.py) resolves the
segment's positions and calls `join.seams` on its published output. See
[Join and loop checks](../skills/listen/references/joins.md) for the report and
the scope of this check.

A segment covering a whole loop output gives `wrap_range_s=[0, length]`, the same as
`wrap=True`. An exit into another segment (a fill into the next loop, a door into the next
room) is a join between two clips, and often the one that clicks: measure it on the two clips
joined as the player joins them. This helper joins them as a hard switch, with the tail of a
body-end exit laid over what follows; change the joining to your player's rule:

```python
def switches(time_map, outputs, segment):
    """Every exit from `segment` into another segment, joined as a hard switch: yields
    (target, audio, frame). Change the joining to your player's rule (crossfades, overlaps)."""
    segments = time_map["segments"]
    seg = segments[segment]
    grid = time_map.get("outputs", {}).get(seg["output"], {}).get("grid", {})
    x = outputs[seg["output"]]
    for exit_point in seg["joins"]:
        if exit_point["at"] == "bars":
            points = [*grid.get("bars", []), grid.get("end", seg["end"])]
        else:
            points = [seg["start"] + f for f in exit_point["at"]]
        to = exit_point["to"]
        if isinstance(to, dict):
            to = [n for n, s in segments.items() if set(to["tags"]) & set(s["tags"])]
        for target in to or []:  # null: the player decides; list those targets yourself
            t = segments[target]
            for p in sorted({p for p in points if seg["start"] < p <= seg["end"]}):
                enter = t["start"] + (p - seg["start"] if exit_point["keep_phase"] else 0)
                after = outputs[t["output"]][enter : t["tail_end"]].copy()
                if p == seg["end"]:  # leaving at the body's end: its tail rings over the next
                    tail = x[seg["end"] : seg["tail_end"]][: len(after)]
                    after[: len(tail)] += tail
                yield target, np.concatenate([x[seg["start"] : p], after]), p - seg["start"]
```

```python
outputs = {n: sf.read(run / e["file"])[0] for n, e in manifest["outputs"].items()}
for name in time_map["segments"]:
    for target, audio, frame in switches(time_map, outputs, name):
        (seam,) = join.seams(audio, rate, at_s=[frame / rate])["joins"]
```

A clip that ends holding a value (a turntable stop) into one that starts at another is a
step there, however clean each clip's own wrap is. The recipe is exercised by
[the join tests](../tests/test_join_analysis.py).

**Measure on whole outputs.** An excerpt starts its own clock at zero and its whole-input
summaries describe only the excerpt; give positions on that clock if you must measure one.

**Delivered files.** A codec can break a loop that was exact in the run. An AAC file from
`tactus export web` declares the source length, which is what a browser plays (Tactus trims
only its own decode check to it; the file is unchanged), so a delivered loop can be checked by decoding it to WAV outside Tactus (with the decoder whose
trimming matters, such as the browser's) and measuring that WAV with `--wrap`. `analyze`
reads through libsndfile and does not decode AAC or M4A itself.

## Pitch

`tactus listen pitch` has one blind estimate and two measurements that take the work's own
answer. Nothing here is a verdict: a number says where to listen, and whether it passes is the
work's threshold. Channels are summed. Positions are seconds on the input's clock, rounded to
samples with `timing.frame_of`, end exclusive; the result records the window actually used.

| Command after `tactus listen pitch` | Observation |
| --- | --- |
| `pyin` | Per-frame f0, MIDI note, voicing and voiced probability of one melodic line (blind) |
| `note_check` | For notes you give: octave evidence, intonation in cents and drift |
| `pitch_class_fit` | For spans and pitch-class sets you give: which pitches sound and how much lies in the set |

```bash
tactus listen pitch pyin bass.wav --brief --json
tactus listen pitch note_check piano.wav --brief \
  --notes '[{"start_s": 0.05, "end_s": 0.5, "midi": 69}]'
tactus listen pitch pitch_class_fit pad.wav --brief \
  --spans '[{"start_s": 0.1, "end_s": 1.9, "pitch_classes": [7, 10, 2, 5, 9]}]'
```

`notes` and `spans` are JSON lists on the command line and plain lists of dicts in Python;
omitting them returns no records. A work turns its own note list, score or time-map lane into
them with a few lines; see [pitch checks](../skills/listen/references/pitch.md).

**`pyin`** is probabilistic YIN, implemented in Tactus after librosa's `pyin` (ISC; librosa is
used only in a reference test, where the two agree to 15 cents on voiced frames; on
synthetic tones the results are identical). Per frame: YIN's cumulative mean normalised
difference over lags from `sample_rate/fmax` to `sample_rate/fmin`, a beta prior (2, 18) over
100 thresholds and a Boltzmann prior over troughs, candidate probabilities on a grid of
`resolution` semitones (parabolic refinement of each lag), and a Viterbi path over voiced and
unvoiced states whose pitch moves at most `max_transition_rate` semitones per second and whose
voicing switches with probability `switch_prob` per frame. Frames are centred and zero-padded:
frame `j` is centred at `j * hop / sample_rate` and covers `frame_length` samples, so
`frame_length` must hold the lowest period (`sample_rate / fmin < frame_length - 1`) and two
periods for stability. Results: `times_s`, `f0_hz` and `midi` (NaN, in JSON null, when
unvoiced), `voiced`, `voiced_prob` (the candidate probability, before decoding),
`voiced_share`, `median_midi` (null if none voiced) and the parameters used. The default
hop (256) and frame (4096) cost about 8 s for a 142 s stereo 44.1 kHz file.

*Measured reliability.* On ordinary monophonic material (synthetic clean, missing-fundamental,
vibrato and glide tones in four registers; electric bass, piano, Rhodes, a trumpet phrase; a
33-note bass stem against its score) there were no octave errors and the median error was 1 to
11 cents (10.6 cents on the bass stem, whose score is approximate). It is confidently wrong,
by an octave, in two cases: a double-bass one-shot with weak odd partials read an octave high
on 94% of its frames, and a synthetic sub-octave layer louder than the fundamental made every
frame read the layer. `voiced_prob` does not flag these cases (0.89 on the wrong frames of
the first, 0.28 to 0.98 on the second). `pyin` is monophonic; polyphonic material gives
whichever voice wins. Use `note_check` with the intended notes to examine the octave.

**`note_check`** takes `notes`, each `{"start_s", "end_s", "midi"}` (fractional MIDI is
allowed; A4 = 69 = 440 Hz). Per note, one zero-padded Hann spectrum of the window is taken
(zero padding of at least 4×), and the peak nearest each expected partial `h·f` is found by
parabolic interpolation within `max(±search_cents, ±2 bins of the window's own resolution)`,
never past 45% of the gap to the next partial. Window choice matters: use the steady part,
several periods of the lowest partial long, and keep a neighbouring note out of it.

| Field | Definition and measured reading |
| --- | --- |
| `sub_octave_db` | RMS of the odd multiples of `f/2` (the first `harmonics/2` of them) minus RMS of the first `harmonics/2` partials. These components exist only if a note an octave lower sounds. Clean notes: −100 to −154 dB (synthetic); a sub-octave layer: +0.1 dB in every register. |
| `odd_minus_even_db` | RMS of odd partials minus even partials of the expected note. Right octave: +4 to +31 dB on piano and Rhodes; the same notes labelled an octave too low: −34 to −78 dB; a bass with a weak fundamental: −22 dB, reporting the ambiguity; electric bass about 0 (uninformative). |
| `fundamental_db` | First partial minus the RMS of all `harmonics` partials. Missing fundamental: −115 dB or lower (synthetic). |
| `cents` | Magnitude-weighted mean offset (positive = sharp) of the partials within 30 dB of the strongest, from their expected positions. Correct with a missing fundamental. a 33-note bass stem median \|4.2\| cents; trumpet notes +12, +28, −3, 0. null when no partial is present or the window is silent. |
| `cents_start`, `cents_body` | `cents` on the first 25% and the remaining 75% of the window; each needs at least 4 periods of the expected f0, else null. A scoop shows as `cents_body − cents_start`. |

Each window is analysed on its own, so a window that includes a lower neighbouring note shows
a large `sub_octave_db`: that measures the window, not an analysis error (one note of the 33-note
bass stem did this). Partials above Nyquist count as absent. Windows too short to resolve
`f/2` from `f` (under about 4 periods) are unreliable for the octave numbers.

**`pitch_class_fit`** takes `spans`, each `{"start_s", "end_s", "pitch_classes"}` with classes
0 to 11, C = 0 (D = 2, A = 9). Per span, one zero-padded Hann magnitude spectrum, scaled so a
sine of amplitude A peaks at A, is searched by iterative harmonic-salience picking, a
simplified Klapuri-style method. For each equal-tempered semitone `p` from `fmin` to `fmax`
(A4 = 440 Hz), `salience(p) = Σ_h S(h·f_p)/h` over `h = 1 … harmonics`, where `S` is the
largest magnitude within ±40 cents (or ±2 bins, if wider) of the partial. The pitch with the
highest salience is picked, all of its partials up to Nyquist are zeroed in a working copy, and
the search repeats until `max_pitches` are picked or the best remaining salience is under 1/30
of the first pick's. `pitches` lists the picks (`midi`, `pitch_class`, `salience` in
amplitude units); `inside_share` is the salience of picks whose class is in the set over the
total, null for silence; `outside` lists the classes not in the set with their share, largest
first. Because a pitch's own partials leave with it, a single harmonic note checked against
its own class reads `inside_share` 0.9 or higher. Limits: the pitch grid is absolute, so
material tuned far from A440 spreads over neighbours; a partial shared between notes (a
bass's sixth partial on a chord's D) is removed with the lower pitch and can hide the upper
one; and it reports what sounds, not what the chord is.
