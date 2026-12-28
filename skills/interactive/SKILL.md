---
name: interactive
description: Connect a Tactus work's musical time map to interactive players, on-demand `tactus serve`, browser UIs, synced video/visuals (`export curves`), subtitles (`export srt`), and runtime loop/switch continuity checks.
---

# Interactive Music & Time-Synced Visuals

A work that drives a player, game, browser page, or video exposes **one source of musical truth**: its `"map"` returned by `render()`. Never duplicate tempo, bar lengths, or lyric timestamps as hardcoded constants in JavaScript or video scripts.

*Boundary:* `interactive` owns time maps, browser/live delivery (`export web`, `tactus serve`), synced visuals (`export curves`, `export srt`), and runtime transition continuity. Offline audio-buffer signal/seam inspection belongs to [listen](../listen/SKILL.md).

## 1. Return and validate a time map (`render` → `"map"`)

```python
import numpy as np
from tactus.runtime import RenderResult
from tactus.timing import timemap
from tactus.timing import Clock


def render(*, gain: float = 0.2) -> RenderResult:
    sr = 48_000
    clock = Clock(sample_rate=sr, tempo=120.0, meter=4.0)
    _, frames = clock.span(1, 9)  # 8 bars
    seg_a_end = clock.frame(5, 0.0)
    mix = gain * np.sin(2 * np.pi * 220 * np.arange(frames) / sr)
    time_map = {
        "outputs": {
            "mix": {
                "grid": clock.grid(1, 8),
                "lanes": {
                    "sections": {
                        "kind": "spans",
                        "items": [
                            {"start": 0, "end": seg_a_end, "label": "verse"},
                            {"start": seg_a_end, "end": frames, "label": "chorus"},
                        ],
                    }
                },
            }
        },
        "segments": {
            "verse": {"output": "mix", "start": 0, "end": seg_a_end, "loop": True,
                      "joins": [{"at": [seg_a_end], "to": ["chorus"]}]},
            "chorus": {"output": "mix", "start": seg_a_end, "end": frames,
                       "loop": True, "joins": []},
        },
    }
    timemap.validate(time_map, {"mix": mix})  # validate against actual audio arrays
    return {"sample_rate": sr, "outputs": {"mix": mix}, "map": time_map}
```

- For a work that accepts a saved performance, bind the file to its actual render parameter. The [route example](../examples/route.py) accepts `--param-file route=walk.json`; the tone example above accepts only `gain`. Use `timemap.from_seconds(...)` when starting from seconds/SRT. Full schema: [The time map](../references/runtime.md#the-time-map-optional).

## 2. Choose delivery mode

| Goal | Command | Output |
|---|---|---|
| Static browser player / enumerated clips | `tactus export web runs/a --codec flac --out exports/web` | Audio + `bundle.json` (frames, seconds, peaks, map, hashes; add `--replace` to update) |
| Live on-demand / history-dependent rendering | `tactus serve song.py --static player --out runs/serve` | Same-origin UI + `POST /v1/render` (`{"params": {...}, "deliver": {"codec": "flac"}}`) |
| Frame-synced video / shader / animation | `tactus export curves runs/a --fps 30 --out exports/curves` | `curves.json` (one entry per video frame) |
| Subtitles / lyric film | `tactus export srt runs/a --output mix --lane lyrics --out exports/srt` | `lyrics.srt` from a spans lane |

See [Rendering on request](../references/serve.md) and [Delivering with the map](../references/project-commands.md#delivering-with-the-map-web-srt-curves).

## 3. Drive visuals deterministically from `curves.json`

`curves.json` provides parallel per-frame arrays (`len == frames`):

```json
{"fps": 30.0, "frames": 4526, "frame_time": "start",
 "measures": {"mix.rms_dbfs": {"values": [-17.4, -16.9, "..."], "window_s": 0.0333}},
 "grid": {"output": "mix", "bar": [1, 1, "..."], "bar_phase": [0.0, 0.0167, "..."], "beat_phase": ["..."]},
 "spans": {"output": "mix", "sections": {"index": [0, 0, "..."], "labels": ["verse", "chorus"]}}}
```

Render every frame purely from its index `i` (seeded randomness, no wall clock) so any single frame can be re-rendered identically, then mux with the run's WAV:

```python
import json
curves = json.loads((curves_dir / "curves.json").read_text())
rms = curves["measures"]["mix.rms_dbfs"]["values"]
bar_phase = curves["grid"]["bar_phase"]
for i in range(curves["frames"]):
    render_frame(i, t=i / curves["fps"], rms_db=rms[i], bar_phase=bar_phase[i])
```

```bash
ffmpeg -y -framerate 30 -i frames/%05d.png -i runs/a/mix.wav \
  -frames:v FRAME_COUNT -c:v libx264 -pix_fmt yuv420p -c:a aac -b:a 256k out.mp4
```

Replace `FRAME_COUNT` with `curves["frames"]` and use the actual output WAV path
printed by `tactus run`. Keep a lossless PCM master separately; AAC delivery is lossy.

## 4. Check transitions & visual sync

- **Audio joins:** Verify both loop wraps and cross-segment switches with `tactus listen join seams` ([Join and loop checks](../listen/references/joins.md)); for free-running plugins, freeze reproducible parts as [saved takes](../references/runtime.md#saved-takes).
- **Visual sync & pages:** Measure actual visual cut/flash frame times numerically against `map.json` or onsets in the encoded video, not just by eye. See [Fixed-time video](references/video.md), [Visual tool choices](references/tools.md), [Pictures in a page that plays](references/playing-page.md).
- Always state what was verified numerically vs actually watched/heard in real time.
