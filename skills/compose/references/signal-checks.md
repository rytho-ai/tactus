# Check a processor with a known signal

Choose the input for the fault you suspect. Use one nonzero sample to see
where delay repeats land, or known tones to see whether a filter changes them.

```sh
uv run --locked python /path/to/skills/examples/delay_probe.py
uv run --locked python /path/to/skills/examples/filter_probe.py
```

| Suspected fault | Use | Read the result |
| --- | --- | --- |
| A delay repeat lands late, the tail is cut, or the other channel receives signal | [Impulse probe](../../examples/delay_probe.py) | The known feedback gives three repeats at frames 480, 960 and 1440 with amplitudes 1, 0.5 and 0.25. The right channel stays silent. |
| A low-pass has no effect or the wrong cutoff | [Filter probe](../../examples/filter_probe.py) | For the example's 1.6 kHz cutoff, the 400 Hz tone stays near its input level, 1.6 kHz is about −3 dB and 6.4 kHz is about −25 dB. A bypass gives 0 dB at all three. |
| A streaming filter clicks at block boundaries | [Filter probe](../../examples/filter_probe.py) | Compare one whole call with 127-frame blocks. Carrying the returned state should match the whole call. The deliberate reset control shows the sample error if that state is thrown away. |

To adapt the filter probe, copy it into your work and replace its `process`
adapter. Choose frequencies and expected gains from your processor's intended
response. The example's formula applies to its own Butterworth filter. Measure
after the startup transient, and test block parity when your processor promises
streaming continuity. Use the deliberate failure cases to check that the probe
can detect the fault before trusting a passing result. Then audition the
processor on the material it will actually process.
