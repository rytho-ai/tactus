---
name: serve
description: Turn a Tactus music project into a callable API. Choose what a work exposes to apps or agents, define public inputs and outputs, and run and manage a local HTTP render service.
disable-model-invocation: true
---

# Make a work callable

Start with the caller and one example request. If the request is for interface
design, deliver the proposed contract and stop before starting a server.
For using the Tactus Python SDK inside a work, see [Tactus](../tactus/SKILL.md).
For a completed render with no live requests, see [offline delivery](../tactus/references/players.md).

## Choose what to expose

1. Trace the requested behavior from `render` to the [part that owns it](../tactus/references/deep-modules.md).
   Pick the smallest useful operation. A game may need one intensity control
   for a section, even if the mix has twenty knobs.
2. Specify each input's type, unit, bounds and default. Define the output names,
   duration, sample rate, any timing map and the response to invalid input.
   Keep file paths, plugin objects and internal mix settings private.
3. Choose the boundary. For local audio renders, a dedicated entry file can
   expose just the intended keyword arguments and return only selected outputs.
   Keep full authoring controls in the original work. For a non-audio operation
   like a chord list, provide a project function or a separate application route.
   `tactus serve` exposes the render contract and its management routes. It
   does not turn arbitrary Python functions into endpoints.

## Exercise a local service

In the trusted work directory, check the dependencies before starting the server:

```bash
uv run --locked python -c "import fastapi, uvicorn"
```

If the lock is stale after a move, [check the work path](../references/project-commands.md#moving-a-local-development-work).
If either import is missing, run `uv add 'tactus[serve]'` in the work and repeat
the check. Offline, a missing cache entry requires a prepared environment or
a later online install. Report the missing package and keep the work isolated
from other projects' site-packages.

The service binds to loopback. Use a fresh output directory. With the
[minimal example](../examples/minimal.py) copied into the work as `song.py`:

```bash
tactus serve song.py --out runs/service --port 4300
```

From a second terminal, check the advertised controls and request audio:

```bash
curl -fsS http://127.0.0.1:4300/v1/work
curl -fsS http://127.0.0.1:4300/v1/render \
  -H 'Content-Type: application/json' -d '{"params":{"gain":0.1}}'
```

Verify the bound parameters, fetch `outputs.mix.url` and `receipt` relative
to the service origin, and check that the audio actually changes. Test defaults,
a changed control and an invalid request. See the [HTTP reference](references/serve.md)
for queue replacement, cancellation, reload, retention and delivery.

The local service exposes work details, files and receipts. If only a narrow
interface should be visible, use a separate application boundary that validates
inputs and returns the intended results. Keep the render service local.
For custom endpoints and a bounded render adapter, see [API design](references/interface.md).
