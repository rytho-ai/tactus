---
name: listen
description: Audition and measure audio in Tactus. Compare mixes, inspect filtered views, check rhythm and seams, and search sounds with optional semantic models.
disable-model-invocation: true
---

# Listen: Audition, Measure & Semantically Evaluate Audio

Use `tactus.listen` to gather both **objective signal measurements** (`tactus.listen`) and **semantic audio-model evidence** (`tactus.listen.models`). Models and metrics report observations; listening and the author decide musical quality.

Use [players and visuals](../tactus/references/players.md) for playback and time maps,
or [serve](../serve/SKILL.md) for live render requests.

When audio is available, listen to the relevant passage first. Use measurements to verify a specific observation. Keep measured values distinct from judgments about the music.

## Hear a passage

Open a whole WAV directly when the host supports it. For a passage,
call `listen.audition` and send its returned bytes as `audio/wav` if the
host accepts audio directly.

**File-based hosts, including Gemini Neon in Antigravity CLI (agy).**
Run this in the work's Python environment. Choose one source and save the
bytes unchanged in the workspace.

```python
from tempfile import NamedTemporaryFile
from tactus import listen

clip = listen.audition("mix.wav", range=[13, 15])
# For a published stem or a processed view, replace the line above:
# clip = listen.audition("runs/a", output="drums", range=[13, 15])
# clip = listen.audition(listen.views.side(stereo, sr), sr, range=[13, 15])

with NamedTemporaryFile(dir=".", suffix=".wav", delete=False) as preview:
    preview.write(clip)
print(preview.name)
```

Call the host's multimodal `read_file` on the printed path. Read the whole
preview as audio. Its time starts at zero, so do not apply the range again.
Remove only your temporary previews after listening. If the tool returns
only text, metadata or a path, say you received no audio and keep any
measurements separate from listening judgments.

For A/B, send each revision separately with the same interval in seconds.
Use `export.excerpt` to keep a verified passage and its source record.

## Choose the evidence

Start with a passage, a question and a comparison. Keep the input intact.
Identify the file or run, output name, sample rate and time span. For A/B
listening, align the passages and match audition gain. Keep original levels
for loudness and peak measurements.

| Question | Read |
|---|---|
| What can I hear in a frequency band, stereo component or custom stem combination? | [Listening views](references/views.md) |
| How loud, bright or wide is this passage? How does it compare to a reference? | [Measurements and custom analyses](references/metrics.md) |
| Does the beat line up? Is there a click at a transition or loop boundary? | [Rhythm measurements](references/metrics.md) and [join checks](references/joins.md) |
| Does this part play the intended notes? | [Pitch and chord checks](references/pitch.md) |
| Which clips match a description or sound like this example? | [Semantic search](references/semantic.md) and [model interfaces](references/models.md) |

Use `tactus listen --help` for the installed commands. For a custom analysis
see [registration](../references/project-commands.md#listen). Use learned
models only when requested or relevant to the question and allowed by the user.
If listening is unavailable, report measurements as measurements. State the
reference, settings, time coordinates and any uncertainty that affects the answer.
