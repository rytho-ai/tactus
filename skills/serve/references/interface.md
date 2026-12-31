# Design a public operation

Start from a caller's decision. For example, a game can request a section at
a chosen intensity. The caller should not need to know how the drums are layered.

| Field | Contract for this example |
|---|---|
| Request | `{"params":{"intensity":0.6}}` |
| Control | Finite number from 0 to 1, default 0.5. Reject booleans and strings. |
| Result | One `mix` output at the work's sample rate and duration |
| Failure | A value outside the contract raises `InvalidParameters` and returns HTTP 400 |

For a work whose `song.render` accepts `drum_db` and returns a mix and stems,
add a separate `game.py` beside it. Adapt the mapping to the musical intent.

```python
from tactus.runtime import InvalidParameters
from song import render as render_song


def render(*, intensity: float = 0.5):
    if type(intensity) not in (int, float) or not 0 <= intensity <= 1:
        raise InvalidParameters("intensity must be a number from 0 to 1")
    result = render_song(drum_db=-12.0 * (1.0 - intensity))
    return {"sample_rate": result["sample_rate"], "outputs": {"mix": result["outputs"]["mix"]}}
```

Run `tactus serve game.py --out runs/game`. Inspect `GET /v1/work` and check
that only `intensity` is advertised. Try the default, both endpoints and
an invalid value. Check that `POST /v1/render` returns only the selected mix
in `outputs` and that a good request still works after a rejected one.
The adapter narrows the musical interface. The server still exposes local
[request metadata and management routes](serve.md#the-v1-api).

For an operation returning data instead of audio, isolate a plain Python
function and test it directly. For example, a separate FastAPI app could map
`POST /chords` to a chord generator, validate key and bar count, and return
chord symbols with durations. Define what happens on invalid input and whether
the same seed reproduces the result. Document this as a project-specific route.
Keep server setup out of modules imported by the render worker.
