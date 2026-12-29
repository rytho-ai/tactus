# Deep modules for music

A deep module hides detailed decisions behind a small musical interface. Start
at the call site. Can another author find the right part, change it and reuse
it without tracing every helper?

## Trace one change

For “soften the hats in the verse”, start at `render`, follow the verse to its
hat part and find the brightness control. If it is missing, put the filter and
blend inside the part. Leave the choice of *where* to use it in the arrangement.
A reusable processor in `tone.py` might look like this:

```python
from tactus import process


def soften(audio, sr, *, amount=0.0):
    """Blend in a darker signal. Preserve the input length and channel layout."""
    if not 0 <= amount <= 1:
        raise ValueError("amount must be between 0 and 1")
    if amount == 0:
        return audio.copy()
    # Blend back some attack so the quiet hats still mark the subdivision.
    dark, _ = process.biquad(audio, sr, kind="lowpass", frequency_hz=min(4500, sr / 4))
    return audio + amount * (dark - audio)
```

The song can call `soften(verse_hats, sr, amount=verse_softness)` inside a drum
part, then pass the result into a bus. A revision can change just
`verse_softness`. Keep the filter settings internal until the user needs to
control them. Nested parts can be functions, objects or packages. Give each
a clear input, output and owner for any state carried between calls.

For a control you want to audition from the CLI, add a keyword-only parameter
with the original behavior as the default to the work's `render`. Wire it
through to the call site, then compare the baseline with a candidate:

```bash
tactus run song.py --out runs/original
tactus run song.py --out runs/softer --params '{"verse_softness": 0.35}'
```

Check that the default preserves the old output for deterministic inputs,
the intended passage changes, and unrelated parts remain stable. For an
external caller, choose a separate [public interface](../../serve/SKILL.md).

## Keep a reusable copy

A work should run from its own files and declared dependencies. Extract a
reusable part when another song could use it. Pass the sample rate, notes or
audio into the part instead of importing a particular song. Keep companion
assets together with the code, document units and required packages, and
test the copy from a different work.

```bash
tactus library add tone.py
tactus library list
tactus library show tone.py
# In the destination work:
tactus library copy tone.py --into parts
```

A loose sample works the same way. For a folder, add an optional `ITEM.md`
with usage notes and an optional YAML `alias`, `type` or `description`.
Inspect unfamiliar tools before running them. Preserve asset licenses and
[provenance](../../resources/SKILL.md). Commit redistributable copies with
the work or pin inputs via [materials](../../references/runtime.md#inputs).
Later edits to the personal library do not update those copies.
