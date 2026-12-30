# Objective signal measurements (`tactus.listen`)

## Python usage (exact return keys)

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
Measure the original mix. To audition the side signal in both ears, use
`from tactus import listen` and [`listen.views.side(mix, sr)`](views.md).
Use `measurements.tonal_balance(mix, sr, reference_audio=target)["delta_db"]` for a
recording at the same sample rate. Name the reference and leave missing or
negligible bands as `None`. For explicit positive weights, use `reference=` instead.

For time-varying power use `measurements.band_power_curve(mix, sr, window_s=0.1)`.
Each row starts at `starts_s` and columns follow `edges_hz`. In Python, import
`power_ratio_db` and `event_reduce` from `tactus.listen` to compare
linear powers and summarize intervals around events. For spectral bounds pass
`mean_spectrum(stft, scale="power")` to `frequency_quantiles(freqs_hz, mass, q)`.
Use `measurements.band_side_share_curve(mix, sr, window_s=0.1)["side_share"]`
for side power fractions on that same grid. Antiphase gives 1, so avoid
inferring perceived width from this number alone.
For two measurement results, use `listen.compare(current, reference, field="side_share")`
after `from tactus import listen`. Multiply the difference by 100 for percentage points.
Use `field="power", mode="power_db", floor=1e-12` for linear power ratios in dB.
The selected field descriptors, data shapes, time coordinates, window widths and
all band edges must match exactly or the call raises `ValueError`. Align music first.
For a reference set, pass one row of matched features per recording to
`tactus.listen.column_stats(rows)`. Report the per-column `counts` alongside
`values` (10th, 50th and 90th percentiles by default). See the
[copyable mix recipes](../examples/mix_measurements.py) for `compare_mix`, a multi-track
profile, event prominence and aligned spectral and envelope differences.
State the chosen splits, thresholds and time offsets.

## CLI usage & custom analyses

```bash
tactus listen --help
tactus listen level loudness runs/a --brief
tactus listen spectral peaks runs/a --min-hz 50 --brief
uv run --locked python /path/to/listen/scripts/inspect_segment.py runs/a SEGMENT
```

- **Joins & loop wraps:** Compare declared `at_s` / `wrap=True` seams against ordinary bar lines (`reference_s`). See [Join and loop checks](joins.md).
- **Pitch & chords:** Prefer known-answer `pitch.note_check` / `pitch.pitch_class_fit` over blind `pitch.pyin` (which can silently jump octaves). See [Pitch checks](pitch.md).
- **Custom `tactus listen` command:** Write `def my_metric(audio, sample_rate, *, ...) -> dict:` (attach declared coordinates via `tactus.listen.schema.attach`) and register in the work's `pyproject.toml`:
  ```toml
  [tool.tactus.analysis]
  "spectral.tilt" = "my_analysis:spectral_tilt"
  ```
  See [Project commands](../../references/project-commands.md#listen) and [Measuring audio](../../references/runtime.md#measuring-audio).
