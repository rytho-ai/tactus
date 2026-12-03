# Check joins and loop wraps

The Python example below uses NumPy and the existing join analysis:

```python
import numpy as np
from tactus.listen.analysis import join
```

Where the work says audio is joined, measure the joined signal at the declared positions
with `tactus listen join seams` (step, prediction error and high-frequency burst), `fades`
(dip or bump through a crossfade) and `onset_phase` (onsets against a beat grid you give).
Positions are seconds on the input's clock; nothing is estimated. Compare each join with
ordinary positions of the same music, passed as `--reference-s` (usually bar lines; beats or
sixteenths when a short loop has only a few bar lines, so a maximum means something), not
with "the largest step inside": that is one drum attack and hid 0.15–0.25 FS wrap steps in
One Tape. The threshold belongs to the work; the analysis only reports.

```bash
tactus listen join seams runs/a --wrap --reference-s '[1.5, 3.0, 4.5]' --brief  # loop run
```

A run whose `render` returned a map already holds the positions. Use the installed
[segment inspector](../scripts/inspect_segment.py) with the work's environment:

```sh
uv run --locked python /path/to/skills/listen/scripts/inspect_segment.py runs/a SEGMENT
```

It verifies the saved map and published audio, resolves the segment's join offsets
and bar lines on its named output, and prints its output hash, positions and
`join.seams` measurements. For a loop, the report includes the wrap. The same bar
lines are ordinary references for comparison. This covers joins inside one output.

An exit into another segment joins two clips, and is often where the click is (a clip
ending on a held value into one starting at another): join them as the player does and measure
the seam. This joins them as a hard switch; change it to your player's rule:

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

Call `join.seams(audio, rate, at_s=[frame / rate])` on each yielded pair.
Measure whole outputs rather than excerpts, whose summaries cover only the excerpt. A codec
can break an exact loop: `tactus export web` AAC files keep the source length, so decode a
delivered file to WAV outside Tactus (with the decoder that matters, such as the browser's)
and measure it with `--wrap`. `analyze` itself does not read AAC.
