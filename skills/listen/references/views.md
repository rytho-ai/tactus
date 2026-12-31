# Audition a passage (`tactus.listen.views`)

Built-ins preserve channel layout without normalization. Filters can change phase.
Trimming and speed changes can change the frame count.

```python
from tactus.listen import views

lows = views.lowpass(mix, sr, cutoff_hz=150)
band = views.bandpass(mix, sr, frequency_hz=1000, q=2)
cut = views.peak(mix, sr, frequency_hz=3000, gain_db=-3)
residual = views.difference(mix, sr, reference=cut)
sides = views.side(mix, sr)  # requires a stereo mix
slow = views.stretch(mix, sr, speed=0.5)  # keep pitch
slow_and_low = views.varispeed(mix, sr, speed=0.5)  # lower pitch one octave
```

Use `highpass`, `notch`, `low_shelf` or `high_shelf` for other responses. Monitor stereo
`left`, `right`, `mid` or `side` in both ears. Use `mono` for a channel mean. Align arrays
before subtraction.

## Combine steps

Use `views.trim(start, *, end=None, duration=None)` in seconds. Supply exactly
one of `end=` or `duration=`. For “8 to 10 seconds” use `trim(8, end=10)`.
For “two seconds starting at 8” use `trim(8, duration=2)`.

```python
from tactus.listen import views

detail = views.apply(mix, sr, views.trim(8, end=10), views.highpass(1500), views.tempo(0.5))
steps = [views.trim(8, duration=2), views.speed(0.5), views.reverse()]
backwards = views.apply(mix, sr, steps)
```

`apply` runs steps in order. Trim first for source times or after changing
speed for playback times. `tempo(factor)` keeps pitch, `speed(factor)` changes
pitch too. Audition the whole transformed result.

## Direct playback calls

Choose `views.stretch` to hear details at the original pitch or `views.varispeed`
to let pitch follow speed. Both double the duration at half speed. Use the
original for exact timing and level measurements. For fixed-length playback, pass an explicit
speed curve to `process.varispeed`. Apply variable-length playback after a
custom view has rendered so its registered output stays aligned.

For a side-only monitor, `views.side` sends `S = (L - R) / 2` to both ears.
A mono fold-down still plays S. Use `(S, -S)` only to reconstruct the stereo
side component, which cancels when summed to mono.

For percussive, harmonic or attack estimates, copy [estimated_views.py](../examples/estimated_views.py)
into the work and call its local registry, e.g. `estimates.render("attacks", mix, None, sr)`
after `from estimated_views import estimates`. Expect leakage. Use `rhythm.onsets` for timestamps.

## Reuse a named view across songs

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
