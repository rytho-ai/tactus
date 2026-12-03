---
name: interactive
description: Connect a Tactus work's musical time map to interactive players, on-demand `tactus serve`, browser UIs, synced video/visuals (`export curves`), subtitles (`export srt`), and runtime loop/switch continuity checks.
---

# Interactive Music & Time-Synced Visuals

A work that drives a player, game, browser page, or video exposes **one source of musical truth**: its `"map"` returned by `render()`. Never duplicate tempo, bar lengths, or lyric timestamps as hardcoded constants in JavaScript or video scripts.

*Boundary:* `interactive` owns time maps, browser/live delivery (`export web`, `tactus serve`), synced visuals (`export curves`, `export srt`), and runtime transition continuity. Offline audio-buffer signal/seam inspection belongs to [listen](../listen/SKILL.md).

## 1. Return and validate a time map (`render` → `"map"`)

```python
import tactus
from tactus import RenderResult, timemap
from tactus.timing import Clock


def render(*, route: list[str] | None = None) -> RenderResult:
    sr = 48_000
    clock = Clock(sample_rate=sr, tempo=120.0, meter=4.0)
    if route is not None and not route:
        raise tactus.InvalidParameters("route must be nonempty")

    _, frames = clock.span(1, 9)  # 8 bars
    seg_a_end = clock.frame(5, 0.0)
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
                "segments": [
                    {"id": "verse", "start": 0, "end": seg_a_end, "loop": True,
                     "joins": [{"at": seg_a_end, "to": "chorus"}]},
                    {"id": "chorus", "start": seg_a_end, "end": frames, "loop": True, "joins": []},
                ],
            }
        }
    }
    timemap.validate(time_map, {"mix": frames})  # fail fast before long renders
    return {"sample_rate": sr, "outputs": {"mix": mix}, "map": time_map}
```

- Pass a saved performance/route via `tactus run song.py --out runs/t1 --param-file tape=tapes/t1.json` (or `timemap.from_seconds(...)` when starting from seconds/SRT). Full schema: [The time map](../references/runtime.md#the-time-map-optional).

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
  -c:v libx264 -pix_fmt yuv420p -c:a aac -b:a 256k -shortest out.mp4
```

## 4. Check transitions & visual sync

- **Audio joins:** Verify both loop wraps and cross-segment switches with `tactus listen join seams` ([Join and loop checks](../listen/references/joins.md)); for free-running plugins, freeze reproducible parts as [saved takes](../references/runtime.md#saved-takes).
- **Visual sync & pages:** Measure actual visual cut/flash frame times numerically against `map.json` or onsets in the encoded video, not just by eye. See [Fixed-time video](references/video.md), [Visual tool choices](references/tools.md), [Pictures in a page that plays](references/playing-page.md).
- Always state what was verified numerically vs actually watched/heard in real time.
