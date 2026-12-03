"""Optional stdio tools for an existing agent host; native execution stays in bridge.

The standalone entry uses its installed environment, independently of a song's
lock. One server can expose REAPER, Ableton and Bitwig connections together. The SDK is imported
only when creating a server; ordinary bridge/Python use needs no MCP dependency.
"""

import argparse
import asyncio
import sys
from functools import partial
from importlib.metadata import version
from pathlib import Path

from ._mcp_args import add_connection_arguments, connection_kwargs
from .bridges import ableton, bitwig, reaper

_STATUS = """
local p,path=reaper.EnumProjects(-1,'')
local projects={}
local n=0
while true do
  local tab,tab_path=reaper.EnumProjects(n,'')
  if not tab then break end
  projects[#projects+1]={project_id=tostring(tab),project_path=tab_path,
    active=tab==p}
  n=n+1
end
local tracks,items={},{}
for i=0,reaper.CountSelectedTracks(p)-1 do
  local t=reaper.GetSelectedTrack(p,i)
  local _,name=reaper.GetTrackName(t)
  tracks[#tracks+1]={guid=reaper.GetTrackGUID(t),name=name}
end
for i=0,reaper.CountSelectedMediaItems(p)-1 do
  local item=reaper.GetSelectedMediaItem(p,i)
  items[#items+1]={guid=({reaper.GetSetMediaItemInfo_String(item,'GUID','',false)})[2],
    position_s=reaper.GetMediaItemInfo_Value(item,'D_POSITION'),
    length_s=reaper.GetMediaItemInfo_Value(item,'D_LENGTH')}
end
local first,last=reaper.GetSet_LoopTimeRange2(p,false,false,0,0,false)
local num,den,tempo=reaper.TimeMap_GetTimeSigAtTime(p,reaper.GetCursorPositionEx(p))
return {version=reaper.GetAppVersion(),project_instance=tostring(p),project_path=path,
  projects=projects,
  change_count=reaper.GetProjectStateChangeCount(p),tracks=reaper.CountTracks(p),
  play_state=reaper.GetPlayStateEx(p),cursor_s=reaper.GetCursorPositionEx(p),
  time_selection_s={first,last},tempo=tempo,meter={num,den},
  selected_tracks=tracks,selected_items=items}
"""

_INSTRUCTIONS = """Use REAPER in this existing conversation; no agent session is started.
Call tactus_connections to identify bridge processes and open tabs, then reaper_status
for the intended live project/selection. Pass connection_id and project_id for guarded edits.
Explicit project_id requires that tab to remain active at execution time; switch tabs
deliberately before editing. IDs are runtime-only and change after host restart.
Then author short native
ReaScript Lua with reaper.* and explicit args. Inspect the actual target/state immediately
before mutations, read back results, and use a meaningful undo label when appropriate.
The status change counter alone is not a stale-edit guard: native setters may not bump it.
Return finite JSON data, converting native handles to GUIDs/data; an empty Lua table is {}.
Errors, cancellation and timeouts do not imply rollback. Never automatically retry a
mutation or undo a later human edit; inspect native state/late reply first. Offline renders
occupy REAPER's main thread. Connection setup does not launch/quit REAPER or save its
project; authored Lua may do so when requested.
Use Tactus skills for creation/analysis/versioning and accepted-state capture/handoff.
The live RPP remains external input; a tool response is not a Tactus render receipt.
Native reference: https://www.reaper.fm/sdk/reascript/reascripthelp.html
"""

_ABLETON_INSTRUCTIONS = """Use Ableton Live in this conversation; no agent session is started.
Call tactus_connections to identify Live processes and their active Sets. Call
ableton_status (including Live's embedded Python version), then pass connection_id
and project_id for guarded edits. One Live process has one active Set; a Set switch
invalidates its runtime project_id. Then author short
native Python using Live, song, app, state, args and result.
Status accepts scope=summary/track/notes/device/project and explicit runtime target IDs.
Summary lists tracks without scanning MIDI/parameters; request detail only when needed.
state.read uses the same fresh native reader. Observed change counters are incomplete
hints, never edit guards; unsupported listeners are reported.
Only finite JSON data crosses the bridge; convert native objects to explicit
data. Runtime object identities are not persistent IDs or comprehensive stale guards.
Inspect the actual target and relevant values immediately before edits; read back results.
Use undo to request a native Undo group (Live owns its displayed name, not the label).
Errors/cancellation/timeouts never imply rollback or cancellation of running Python.
Never automatically retry a mutation or undo a later human edit. Inspect native state
and the late response file first. Calls to one bridge process serialize; other
processes run independently. Other clients and GUI edits are not locked. Long Python blocks
Live's main thread; use short operations.
Max for Live and VST are native devices: load via native browser access, inspect exposed
parameters and use ordinary source files for custom Max patches. Plugin-private GUI
and unexposed parameters are not universally accessible. No API/musical whitelist.
Setup does not launch/quit/save Live. Live state is external input; a tool response is
not a Tactus render receipt. Use Tactus skills for creation/analysis/versioning.
Object model reference (Max-facing, not a complete Python specification):
https://docs.cycling74.com/legacy/max8/vignettes/live_api_overview
Probe native Python methods/version differences; Python runtime IDs are not Max device IDs.
"""


_BITWIG_INSTRUCTIONS = """Use Bitwig Studio in this conversation; no agent session is started.
Call tactus_connections to identify Bitwig processes and their active projects. Call
bitwig_status (scope=summary/device/notes), then pass connection_id and project_id for
guarded edits. Then author short native JavaScript using host, state, args and return.
`state` exposes pre-declared Controller API handles: application, project, transport,
arranger, masterTrack, masterRecorder, trackBank, cursorTrack, cursorDevice,
remoteControls, launcherClip, arrangerClip, directParams and state.read(scope).
Do NOT call host.create* at runtime: Bitwig only allows section creation during init().
Mutations settle asynchronously (~100-400ms); wait and read back before assuming new values.
Bitwig has no multi-operation Undo grouping: each edit is its own Undo step.
No offline render/export API exists; real-time capture uses state.masterRecorder.
Errors/cancellation/timeouts never imply rollback or cancellation. Never automatically
retry a mutation or undo a later human edit. Inspect Bitwig state first.
"""


def create_server(*, resource_path: str | Path | None = None,
                  ableton_path: str | Path | None = None,
                  bitwig_path: str | Path | None = None,
                  allow_missing: bool = False):
    """Create tools for one or more supported DAWs, without contacting or launching them."""
    try:
        import anyio
        from mcp import types
        from mcp.server.lowlevel import Server
    except ImportError as exc:
        raise ImportError(
            'MCP requires the optional SDK: install "tactus[mcp]" in this command\'s '
            'environment (from a checkout: uv sync --extra mcp).'
        ) from exc

    if resource_path is None and ableton_path is None and bitwig_path is None:
        raise ValueError("Choose at least one of resource_path, ableton_path or bitwig_path")
    specs = {
        "reaper": {
            "native": reaper,
            "conn_key": "resource_path",
            "setup_key": "resource_path",
            "instructions": _INSTRUCTIONS,
        },
        "ableton": {
            "native": ableton,
            "conn_key": "bridge_path",
            "setup_key": "ableton_path",
            "instructions": _ABLETON_INSTRUCTIONS,
        },
        "bitwig": {
            "native": bitwig,
            "conn_key": "bridge_path",
            "setup_key": "bitwig_path",
            "instructions": _BITWIG_INSTRUCTIONS,
        },
    }
    targets = {}
    for prefix, path in (("reaper", resource_path),
                         ("ableton", ableton_path),
                         ("bitwig", bitwig_path)):
        if path is None:
            continue
        spec = specs[prefix]
        native = spec["native"]
        resource = Path(path).expanduser().resolve()
        if not allow_missing and not resource.is_dir():
            raise ValueError(f"{prefix} connection directory does not exist: {resource}")
        targets[prefix] = {
            "native": native,
            "connection": {spec["conn_key"]: resource},
            "setup": {spec["setup_key"]: str(resource),
                      "bridge_script": str(native.script())},
            "lock": anyio.Lock(),
            "locks": {},
        }
    instructions = "\n".join(specs[prefix]["instructions"] for prefix in targets)
    server = Server("tactus-mcp", version=version("tactus"), instructions=instructions)

    @server.list_tools()
    async def list_tools():
        tools = [types.Tool(
            name="tactus_connections",
            description="Discover ready REAPER/Live/Bitwig bridge processes and their current projects. "
                        "Connection and project IDs are runtime-only; inspect again before edits.",
            inputSchema={"type": "object", "properties": {}, "additionalProperties": False},
            outputSchema={"type": "object"},
            annotations=types.ToolAnnotations(readOnlyHint=True, openWorldHint=True),
        )]
        for prefix in targets:
            if prefix == "ableton":
                status_desc = (
                    "Read fresh Live state: shallow summary by default, or track/notes/device/project "
                    "detail using scope and optional target IDs. Observed revisions are incomplete "
                    "notification hints, never edit guards. Runtime IDs "
                    "are not persistent; unsupported project path is null. Does not save/edit. "
                    "If unavailable, return setup paths and reason."
                )
                status_props = {
                    "connection_id": {"type": "string", "minLength": 1},
                    "project_id": {"type": "string", "minLength": 1},
                    "scope": {"type": "string", "enum": ["summary", "track", "notes", "device", "project"],
                              "default": "summary"},
                    "track_id": {"type": "string", "minLength": 1},
                    "device_id": {"type": "string", "minLength": 1},
                }
                exec_desc = (
                    "Execute native Python using Live, song, app, state, args; assign result. "
                    "Live owns the Undo description. return {result: native JSON value}. "
                    "Use an undo label to group mutations. Timeout is seconds. "
                    "Errors/cancellation/timeouts never imply rollback; inspect native state/late reply before retry."
                )
                exec_props = {
                    "code": {"type": "string", "minLength": 1},
                    "args": {"description": "Native args: finite JSON data; preserved as given"},
                    "timeout": {"type": "number", "exclusiveMinimum": 0, "default": 30},
                    "undo": {"type": ["string", "null"], "minLength": 1, "default": None},
                    "connection_id": {"type": "string", "minLength": 1},
                    "project_id": {"type": "string", "minLength": 1},
                }
            elif prefix == "bitwig":
                status_desc = (
                    "Read Bitwig Studio state from pre-declared Controller API observers: "
                    "summary (default), device, or notes. Observer updates settle asynchronously. "
                    "Runtime IDs are not persistent. Does not save/edit. "
                    "If unavailable, return setup paths and reason."
                )
                status_props = {
                    "connection_id": {"type": "string", "minLength": 1},
                    "project_id": {"type": "string", "minLength": 1},
                    "scope": {"type": "string", "enum": ["summary", "device", "notes"],
                              "default": "summary"},
                }
                exec_desc = (
                    "Execute native Bitwig Controller API JavaScript with host, state and args; "
                    "return {result: native JSON value}. Do not call host.create* outside init(). "
                    "Mutations settle asynchronously (~100-400ms) and have no multi-op Undo grouping. "
                    "Errors/cancellation/timeouts never imply rollback; inspect Bitwig state before retry."
                )
                exec_props = {
                    "code": {"type": "string", "minLength": 1},
                    "args": {"description": "Native args: finite JSON data; preserved as given"},
                    "timeout": {"type": "number", "exclusiveMinimum": 0, "default": 30},
                    "connection_id": {"type": "string", "minLength": 1},
                    "project_id": {"type": "string", "minLength": 1},
                }
            else:
                status_desc = (
                    "Read live project/selection. If unavailable, return setup paths "
                    "and reason. Empty native lists are {}. Project instance is runtime-only; "
                    "the change counter alone is not a stale-edit guard. Does not save/edit."
                )
                status_props = {
                    "connection_id": {"type": "string", "minLength": 1},
                    "project_id": {"type": "string", "minLength": 1},
                }
                exec_desc = (
                    "Execute ordinary native ReaScript Lua with args; return "
                    "{result: native JSON value}. Use an undo label to group mutations. "
                    "Timeout is seconds. Errors/cancellation/timeouts never imply rollback; "
                    "inspect native state/late reply before retry. Calls to the same DAW are "
                    "serialized per connection; other processes proceed independently. Other clients "
                    "and human edits are not locked."
                )
                exec_props = {
                    "code": {"type": "string", "minLength": 1},
                    "args": {"description": "Native args: finite JSON data; preserved as given"},
                    "timeout": {"type": "number", "exclusiveMinimum": 0, "default": 30},
                    "undo": {"type": ["string", "null"], "minLength": 1, "default": None},
                    "connection_id": {"type": "string", "minLength": 1},
                    "project_id": {"type": "string", "minLength": 1},
                }
            tools.extend([
                types.Tool(
                    name=f"{prefix}_status",
                    description=status_desc,
                    inputSchema={"type": "object", "properties": status_props,
                                 "additionalProperties": False},
                    outputSchema={"type": "object"},
                    annotations=types.ToolAnnotations(readOnlyHint=True, openWorldHint=True),
                ),
                types.Tool(
                    name=f"{prefix}_execute",
                    description=exec_desc,
                    inputSchema={
                        "type": "object", "required": ["code"], "additionalProperties": False,
                        "properties": exec_props,
                    },
                    outputSchema={"type": "object", "required": ["result"],
                                  "properties": {"result": {}}},
                    annotations=types.ToolAnnotations(
                        readOnlyHint=False, destructiveHint=True,
                        idempotentHint=False, openWorldHint=True,
                    ),
                ),
            ])
        return tools

    @server.call_tool()
    async def call_tool(name, arguments):
        if name == "tactus_connections":
            rows = []
            for prefix, target in targets.items():
                native = target["native"]
                for endpoint in native.connections(**target["connection"]):
                    connection_id = endpoint["connection_id"]
                    guarded_id = connection_id if endpoint["isolated"] else None
                    try:
                        if prefix == "reaper":
                            state = await anyio.to_thread.run_sync(partial(
                                reaper.execute, _STATUS, **target["connection"],
                                connection_id=guarded_id, timeout=3))
                            projects = state["projects"]
                        elif prefix == "bitwig":
                            state = await anyio.to_thread.run_sync(partial(
                                bitwig.read, **target["connection"],
                                connection_id=guarded_id, timeout=3))
                            projects = [{"project_id": state["project_id"],
                                         "project_name": state.get("project_name"),
                                         "active": True}]
                        else:
                            state = await anyio.to_thread.run_sync(partial(
                                ableton.read, **target["connection"],
                                connection_id=guarded_id, timeout=3))
                            projects = [{"project_id": state["project_instance"],
                                         "project_path": state.get("project_path"),
                                         "active": True}]
                        rows.append({"daw": prefix, "connection_id": connection_id,
                                     "status": "ready", "guarded": endpoint["isolated"],
                                     "projects": projects})
                    except (native.BridgeError, native.BridgeTimeout, ValueError, TypeError) as exc:
                        rows.append({"daw": prefix, "connection_id": connection_id,
                                     "status": "unavailable", "error": str(exc)})
            return {"connections": rows}
        prefix, _, action = name.partition("_")
        if prefix not in targets or action not in {"status", "execute"}:
            raise ValueError(f"Unknown tool: {name}")
        target = targets[prefix]
        native = target["native"]
        connection = target["connection"]
        setup = target["setup"]
        status = action == "status"
        try:
            # The SDK validates the schema without reinterpreting JSON-looking
            # string args/labels. Keep the worker/lock until completion or native
            # timeout even on MCP cancellation: running native code cannot be cancelled.
            lock_id = arguments.get("connection_id") or "default"
            lock = target["locks"].setdefault(lock_id, target["lock"] if lock_id == "default"
                                               else anyio.Lock())
            async with lock:
                try:
                    with anyio.CancelScope(shield=True):
                        if status and prefix in {"ableton", "bitwig"}:
                            operation = partial(native.read, **connection, **arguments)
                        else:
                            operation = partial(
                                native.execute, _STATUS if status else arguments["code"],
                                **connection,
                                **({k: v for k, v in arguments.items()
                                   if k in {"connection_id", "project_id"}} if status else
                                   {k: v for k, v in arguments.items() if k != "code"}),
                            )
                        value = await anyio.to_thread.run_sync(operation)
                finally:
                    # Deliver deferred cancellation before the SDK attempts a
                    # normal reply to a request it already acknowledged cancelled.
                    await anyio.lowlevel.checkpoint_if_cancelled()
            return {"status": "ready", **setup, "project": value} if status else {"result": value}
        except (native.BridgeError, native.BridgeTimeout, ValueError, TypeError) as exc:
            if status:
                return {
                    "status": "completion_unknown" if isinstance(exc, native.BridgeTimeout)
                    else "unavailable",
                    **setup, "error": {"type": type(exc).__name__, "message": str(exc)},
                }
            # An MCP tool error, preserving the bridge's native/late-reply details.
            raise RuntimeError(f"{type(exc).__name__}: {exc}") from exc

    return server


def serve(*, resource_path: str | Path | None = None,
          ableton_path: str | Path | None = None,
          bitwig_path: str | Path | None = None,
          allow_missing: bool = False) -> int:
    """Run stdio only; startup diagnostics go to stderr, never protocol stdout."""
    try:
        server = create_server(resource_path=resource_path, ableton_path=ableton_path,
                               bitwig_path=bitwig_path, allow_missing=allow_missing)
    except (ImportError, ValueError, OSError) as exc:
        print(f"tactus MCP: {exc}", file=sys.stderr)
        return 2
    from mcp.server.stdio import stdio_server

    async def run():
        async with stdio_server() as (read, write):
            await server.run(read, write, server.create_initialization_options())

    asyncio.run(run())
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    add_connection_arguments(parser)
    options = parser.parse_args(argv)
    try:
        connection = connection_kwargs(daw=options.daw, path=options.path,
                                       resource_path=options.resource_path,
                                       ableton_path=options.ableton_path,
                                       reaper_path=options.reaper_path,
                                       live_path=options.live_path,
                                       bitwig_path=options.bitwig_path)
    except ValueError as exc:
        parser.error(str(exc))
    return serve(**connection)


if __name__ == "__main__":
    raise SystemExit(main())
