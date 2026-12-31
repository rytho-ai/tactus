---
name: tactus
description: For Tactus tasks, open this entry first and follow only the guides linked from this installation. Avoid mixing it with other installed versions. Use Tactus to create, revise, render and deliver music in Python, work with its CLI and library, or find the right Tactus workflow for listening, samples, DAWs and callable music.
---

# Make music with Tactus

Start with the user's musical goal. For an existing work, read its entry point and
the relevant section or voice before editing. Keep the author's structure and sound
unless the request calls for a change. For a new work, start with `tactus init`
and a [minimal render](../examples/minimal.py). Before the first render, commit
the source, work-local assets, `pyproject.toml` and `uv.lock` so the receipt points
to a recoverable version. The plugin and the Python
[runtime](../references/runtime.md#creating-a-work) install separately.

## Check the sound

For sound decisions, hear the passage before editing and the latest version before approving it. Use native audio input such as multimodal `read_file`, not base64 text. Check final levels and exact values with measurements. Use semantic search for large unlabeled collections. Follow the user's workflow. Without audio input, say so and use available evidence.

## Make the next edit easy

- Let `render(*, ...)` tell the story of the piece. Follow named parts down to
  their implementation. Comment on musical intent and constraints that the code
  cannot explain, such as why a pickup starts before the bar.
- Give each reusable part a small interface. Nest helpers where they belong,
  pass in song-specific data and keep paths, arrangement and delivery in the work.
- For likely revisions, expose a few musical parameters with useful defaults and
  clear units. Try the parameter change before rewriting a part. A sketch can
  stay in one file. See [deep modules and reuse](references/deep-modules.md).

## Follow the task

Read just the linked guide you need, resolving paths from this file. The four
specialists can also be opened directly. Reading a guide requires no second command.

| Goal | Start here |
|---|---|
| Compose, revise, run candidates or adopt a version | [Composition](references/compose.md) · [work layout](references/work-layout.md) · [adoption](references/adopt-a-candidate.md) |
| Use the Python API, CLI, custom analysis or export | [Runtime contract](../references/runtime.md) · [commands](../references/project-commands.md) · [package guide](../references/packages.md) |
| Spell notes, edit chord symbols or turn intervals into MIDI keys | [Music theory](references/theory.md) |
| Design a voice, instrument or effect | [Synthesis](references/synth.md) · [modal instruments and piano](references/instruments.md) · [sampler, pads and steps](references/devices.md) · [processing](references/dsp.md) |
| Write C or C++ DSP, bind a library or replace a resonator | [Native audio ABI](references/native.md) |
| Reuse local code or samples across works | [Personal library](references/deep-modules.md#keep-a-reusable-copy) |
| Hear a detail, measure a mix or compare sounds | [Listen](../listen/SKILL.md) · [mix measurements](../listen/references/metrics.md) · [loop checks](../listen/references/joins.md) |
| Find, verify and pin external audio or plugins | [Resources](../resources/SKILL.md) · [samples](../resources/references/audio-sources.md) · [free VSTs](../resources/references/vst-sources.md) |
| Hand off a project or work in an open DAW | [DAW](../daw/SKILL.md) · [identify the live target](../daw/references/first-read.md) |
| Expose part of a work to an app or agent, design inputs, or manage a render service | [Serve](../serve/SKILL.md) · [HTTP contract](../serve/references/serve.md) |
| Deliver an offline player, time map, subtitles or synced video | [Players and visuals](references/players.md) |

## Verify the change

Run the work into a fresh directory, for example `tactus run song.py --out runs/a`.
Wait for the command to exit successfully before reading files. The directory
can appear while rendering. Check the receipt, outputs and levels.
Measure the saved run with `tactus listen level rms runs/a`. Look up WAV filenames in the
[run manifest](../references/runtime.md#run-results). To reuse original arrays,
[pin the run and use `tactus.sources.load_render`](../references/runtime.md#reuse-saved-render-outputs).

Compare the same passage at matched listening gain when revising. Report what
you heard separately from measurements and anything untested.
Deliver audio from the verified run or an export derived from it.
