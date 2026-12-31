# Audition a passage (`tactus.listen.views`)

Use built-ins for defined signal operations. They preserve layout and length without
normalization. Filters can change phase. Reverse and varispeed remap time.

```python
from tactus.listen import views

lows = views.lowpass(mix, sr, cutoff_hz=150)
band = views.bandpass(mix, sr, frequency_hz=1000, q=2)
cut = views.peak(mix, sr, frequency_hz=3000, gain_db=-3)
residual = views.difference(mix, sr, reference=cut)
sides = views.side(mix, sr)  # requires a stereo mix
slow = views.varispeed(mix, sr, speed=0.5)
```

Use `highpass`, `notch`, `low_shelf` or `high_shelf` for other responses. Monitor stereo
`left`, `right`, `mid` or `side` in both ears. Use `mono` for a channel mean. Align arrays
before subtraction. Half speed plays only the first half, double speed ends in silence.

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
