# Read native DAW API documentation

Use official documentation for semantics and the connected host for availability.
This lookup uses ordinary web/file tools and the existing native `execute` entry;
there is no separate documentation server, MCP tool or fixed API catalog.

## Find the relevant official page

| Interface | Official starting point | How to narrow the read |
| --- | --- | --- |
| REAPER ReaScript Lua | [Function reference](https://www.reaper.fm/sdk/reascript/reascripthelp.html) | Search the exact function name; read its **Lua** signature, return values, units and notes. A function URL can use an anchor, e.g. [TrackFX_SetPreset](https://www.reaper.fm/sdk/reascript/reascripthelp.html#TrackFX_SetPreset). |
| Live object relationships and Max for Live access | [Live Object Model (LOM)](https://docs.cycling74.com/apiref/lom/) | Follow the class, e.g. [Song](https://docs.cycling74.com/apiref/lom/song/), then the property/function. Check the page's stated Live version and access flags. |
| Max for Live execution and object access | [Live API overview](https://docs.cycling74.com/userguide/m4l/live_api/) and [JavaScript LiveAPI](https://docs.cycling74.com/apiref/js/liveapi/) | Read path/ID rules, scheduling and the specific Max object's documentation. |
| Max 8 installations | [Max 8 overview](https://docs.cycling74.com/legacy/max8/vignettes/live_api_overview), [LOM](https://docs.cycling74.com/legacy/max8/vignettes/live_object_model), [live.object](https://docs.cycling74.com/legacy/max8/refpages/live.object) | Check the stated **Live** version too: a Max 8 URL alone does not establish compatibility with an older Live installation. |

Fetch the relevant page with the agent's web tool; do not rely on a search-result
snippet. Without a web reader, download a selected page to a caller-chosen scratch
directory and search/read the file with ordinary tools. For example:

```bash
curl --fail --location --max-time 30 \
  'https://www.reaper.fm/sdk/reascript/reascripthelp.html' \
  --output /absolute/scratch/reaper-api.html
rg -n -A 12 -B 2 'name="APIExists"|id="APIExists"' /absolute/scratch/reaper-api.html
```

Create the scratch directory first. Record the source URL, retrieval date and stated
version with any retained local copy; it is a cache, not a maintained Tactus API spec.
Read only the relevant sections rather than putting an entire reference into context.
If the network fails and no local documentation exists, report that gap rather than
inventing a signature. Fetch/parse documentation in host Python or external tools,
not on the DAW's main thread.

## REAPER: check the installed API

With the established connection from the [REAPER reference](reaper.md), run this
read-only query. It checks availability without invoking the requested function:

```python
from tactus.bridges import reaper

info = reaper.execute("""
return {version=reaper.GetAppVersion(),
        name=args.name, available=reaper.APIExists(args.name)}
""", resource_path=resource, args={"name": "TrackFX_SetPreset"})
```

The online reference can differ from the installed version. For installed-version
documentation, REAPER's Help → ReaScript documentation generates a local page;
read that generated file with ordinary file tools. See the [official ReaScript
guide](https://www.reaper.fm/sdk/reascript/reascript.php#reascript_doc).
Generation opens a browser, so do not trigger it on every lookup. Third-party
extension functions also need that extension's own documentation. `APIExists`
proves presence, not valid arguments or successful behavior.

## Live: read the installed Python binding's help

The official LOM describes Max-facing access; it is not a complete Python Remote
Script specification. For native Python, use the established connection from the
[Ableton reference](ableton.md) to inspect the installed binding's member names and
`__doc__` (its built-in help text). This query does not create a track:

```python
from tactus.bridges import ableton

info = ableton.execute("""
import sys
cls = Live.Song.Song
member = getattr(cls, args['member'], None)
result = {
    'live_version': [app.get_major_version(), app.get_minor_version(), app.get_bugfix_version()],
    'python_version': sys.version,
    'members': sorted(name for name in dir(cls) if args['query'].lower() in name.lower()),
    'member': args['member'],
    'available': member is not None,
    'doc': getattr(member, '__doc__', None),
}
""", bridge_path=connection,
    args={'query': 'track', 'member': 'create_midi_track'})
```

Choose another class explicitly, e.g. `Live.Clip.Clip` or `Live.Track.Track`, for the
task. Inspect class descriptors before reading instance properties that may be
unavailable in the current context. Missing/empty help means unknown semantics;
Boost.Python bindings may also reject `inspect.signature`. Do not call a mutating
method merely to discover its signature. Runtime help is evidence from the installed
host, not a promise that all bindings have a documented or stable public contract.
Keep Max device-scoped IDs separate from Python native identities.

After documentation lookup, apply the host reference's ordinary fresh-target checks,
scoped edit and readback. A documented method or an available member alone does not
establish that the requested musical operation succeeded.
