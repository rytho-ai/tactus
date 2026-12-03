// Tactus native JavaScript bridge for Bitwig Studio (Controller API v25).
// Runs inside Bitwig's embedded GraalJS engine: pre-declares banks/cursors in init(),
// advertises its localhost TCP port via heartbeat.json, and executes short JS requests.

loadAPI(25);

host.defineController("Tactus", "TactusMCP", "0.1", "9f4b2c1a-7d3e-4b8f-a1c6-3e5d7f9a2b40", "Tactus");
host.defineMidiPorts(0, 0);

var PROTOCOL = 1;
var DEFAULT_PORT = 47392;
var TRACK_BANK_SIZE = 32;
var CLIP_GRID_WIDTH = 32;
var CLIP_GRID_HEIGHT = 128;

var state = {};
var instanceId = "";
var heartbeatPath = null;
var heartbeatTmpPath = null;
var shuttingDown = false;

function javaBridgeDir() {
   var System = Java.type("java.lang.System");
   var Paths = Java.type("java.nio.file.Paths");
   var override = System.getenv("TACTUS_BITWIG_BRIDGE_DIR");
   if (override && String(override).length > 0) {
      return Paths.get(String(override));
   }
   var home = String(System.getProperty("user.home"));
   if (host.platformIsLinux()) {
      return Paths.get(home, "Bitwig Studio", "Controller Scripts", "TactusMCP", "tactus-bridge");
   }
   return Paths.get(home, "Documents", "Bitwig Studio", "Controller Scripts", "TactusMCP", "tactus-bridge");
}

function writeHeartbeat() {
   if (shuttingDown || !heartbeatPath) return;
   try {
      var Files = Java.type("java.nio.file.Files");
      var StandardCopyOption = Java.type("java.nio.file.StandardCopyOption");
      var StandardCharsets = Java.type("java.nio.charset.StandardCharsets");
      var port = state.socket ? Number(state.socket.getPort()) : -1;
      if (!(port > 0)) port = DEFAULT_PORT;
      var payload = JSON.stringify({
         protocol: PROTOCOL,
         instance: instanceId,
         host: "127.0.0.1",
         port: port,
         time: Date.now() / 1000.0,
         host_product: String(host.getHostProduct()),
         host_version: String(host.getHostVersion()),
         api_version: Number(host.getHostApiVersion()),
         project_name: state.application ? String(state.application.projectName().get()) : ""
      });
      Files.createDirectories(heartbeatPath.getParent());
      Files.write(heartbeatTmpPath, new java.lang.String(payload).getBytes(StandardCharsets.UTF_8));
      Files.move(heartbeatTmpPath, heartbeatPath, StandardCopyOption.REPLACE_EXISTING);
   } catch (e) {
      host.errorln("[TactusMCP] heartbeat error: " + e);
   }
}

function scheduleHeartbeat() {
   if (shuttingDown) return;
   writeHeartbeat();
   host.scheduleTask(scheduleHeartbeat, 2000);
}

function bytesToUtf8(bytes) {
   var chars = [];
   for (var i = 0; i < bytes.length; i++) {
      chars.push(String.fromCharCode(bytes[i] & 0xff));
   }
   var raw = chars.join("");
   try {
      return decodeURIComponent(escape(raw));
   } catch (e) {
      return raw;
   }
}

function utf8ToSignedBytes(str) {
   var utf8;
   try {
      utf8 = unescape(encodeURIComponent(str));
   } catch (e) {
      utf8 = str;
   }
   var len = utf8.length;
   var out = new Array(4 + len);
   out[0] = (len >> 24) & 0xff;
   out[1] = (len >> 16) & 0xff;
   out[2] = (len >> 8) & 0xff;
   out[3] = len & 0xff;
   for (var i = 0; i < 4; i++) {
      if (out[i] > 127) out[i] -= 256;
   }
   for (var j = 0; j < len; j++) {
      var c = utf8.charCodeAt(j) & 0xff;
      out[4 + j] = c > 127 ? c - 256 : c;
   }
   return out;
}

function currentProjectId() {
   var name = state.application ? String(state.application.projectName().get()) : "";
   return instanceId + ":" + name;
}

function readSummary() {
   var tracks = [];
   for (var i = 0; i < TRACK_BANK_SIZE; i++) {
      var t = state.trackBank.getItemAt(i);
      if (t.exists().get()) {
         tracks.push({
            index: i,
            name: String(t.name().get()),
            type: String(t.trackType().get()),
            volume: Number(t.volume().value().get()),
            pan: Number(t.pan().value().get()),
            mute: Boolean(t.mute().get()),
            solo: Boolean(t.solo().get()),
            arm: Boolean(t.arm().get())
         });
      }
   }
   return {
      host_product: String(host.getHostProduct()),
      host_version: String(host.getHostVersion()),
      api_version: Number(host.getHostApiVersion()),
      project_id: currentProjectId(),
      project_name: String(state.application.projectName().get()),
      engine_active: Boolean(state.application.hasActiveEngine().get()),
      panel_layout: String(state.application.panelLayout().get()),
      is_modified: Boolean(state.project.isModified().get()),
      can_undo: Boolean(state.application.canUndo().get()),
      can_redo: Boolean(state.application.canRedo().get()),
      tempo_display: String(state.transport.tempo().displayedValue().get()),
      tempo_norm: Number(state.transport.tempo().value().get()),
      time_signature: [
         Number(state.transport.timeSignature().numerator().get()),
         Number(state.transport.timeSignature().denominator().get())
      ],
      is_playing: Boolean(state.transport.isPlaying().get()),
      play_position_beats: Number(state.transport.playPosition().get()),
      play_position_s: Number(state.transport.playPositionInSeconds().get()),
      track_count: Number(state.trackBank.itemCount().get()),
      tracks: tracks,
      cursor_track: state.cursorTrack.exists().get() ? {
         name: String(state.cursorTrack.name().get()),
         type: String(state.cursorTrack.trackType().get()),
         position: Number(state.cursorTrack.position().get())
      } : null,
      cursor_device: state.cursorDevice.exists().get() ? {
         name: String(state.cursorDevice.name().get()),
         type: String(state.cursorDevice.deviceType().get()),
         enabled: Boolean(state.cursorDevice.isEnabled().get()),
         is_plugin: Boolean(state.cursorDevice.isPlugin().get()),
         preset_name: String(state.cursorDevice.presetName().get())
      } : null,
      launcher_clip_exists: Boolean(state.launcherClip.exists().get()),
      arranger_clip_exists: Boolean(state.arrangerClip.exists().get()),
      master_recorder_active: Boolean(state.masterRecorder.isActive().get())
   };
}

function readDevice() {
   var rc = [];
   for (var p = 0; p < 8; p++) {
      var param = state.remoteControls.getParameter(p);
      if (param.exists().get()) {
         rc.push({
            index: p,
            name: String(param.name().get()),
            value: Number(param.value().get()),
            displayed_value: String(param.displayedValue().get())
         });
      }
   }
   var direct = [];
   for (var k = 0; k < state.directParams.ids.length; k++) {
      var id = state.directParams.ids[k];
      direct.push({
         id: id,
         name: state.directParams.names[id] || "",
         value: state.directParams.values[id] !== undefined ? state.directParams.values[id] : null,
         displayed_value: state.directParams.displays[id] || ""
      });
   }
   return {
      project_id: currentProjectId(),
      exists: Boolean(state.cursorDevice.exists().get()),
      name: state.cursorDevice.exists().get() ? String(state.cursorDevice.name().get()) : null,
      type: state.cursorDevice.exists().get() ? String(state.cursorDevice.deviceType().get()) : null,
      enabled: state.cursorDevice.exists().get() ? Boolean(state.cursorDevice.isEnabled().get()) : null,
      is_plugin: state.cursorDevice.exists().get() ? Boolean(state.cursorDevice.isPlugin().get()) : null,
      preset_name: state.cursorDevice.exists().get() ? String(state.cursorDevice.presetName().get()) : null,
      remote_controls: rc,
      direct_parameters: direct
   };
}

function readClipNotes(clip) {
   if (!clip.exists().get()) {
      return { exists: false, notes: [] };
   }
   var notes = [];
   for (var x = 0; x < CLIP_GRID_WIDTH; x++) {
      for (var y = 0; y < CLIP_GRID_HEIGHT; y++) {
         var ns = clip.getStep(0, x, y);
         if (String(ns.state()) === "NoteOn") {
            notes.push({
               x: x,
               y: y,
               velocity: Number(ns.velocity()),
               duration: Number(ns.duration()),
               chance: Number(ns.chance())
            });
         }
      }
   }
   return {
      exists: true,
      loop_start: Number(clip.getLoopStart().get()),
      loop_length: Number(clip.getLoopLength().get()),
      play_start: Number(clip.getPlayStart().get()),
      play_stop: Number(clip.getPlayStop().get()),
      notes: notes
   };
}

function readState(scope) {
   var s = scope || "summary";
   if (s === "summary") return readSummary();
   if (s === "device") return readDevice();
   if (s === "notes") {
      return {
         project_id: currentProjectId(),
         launcher: readClipNotes(state.launcherClip),
         arranger: readClipNotes(state.arrangerClip)
      };
   }
   throw new Error("Unsupported Bitwig read scope: " + s);
}

function init() {
   var UUID = Java.type("java.util.UUID");
   instanceId = String(UUID.randomUUID()).replace(/-/g, "").slice(0, 16);

   var baseDir = javaBridgeDir();
   var instDir = baseDir.resolve("instances").resolve(instanceId);
   heartbeatPath = instDir.resolve("heartbeat.json");
   heartbeatTmpPath = instDir.resolve("heartbeat.json.tmp");

   state.application = host.createApplication();
   state.project = host.getProject();
   state.transport = host.createTransport();
   state.arranger = host.createArranger();
   state.masterTrack = host.createMasterTrack(0);
   state.masterRecorder = host.createMasterRecorder();
   state.trackBank = host.createMainTrackBank(TRACK_BANK_SIZE, 4, 8);
   state.cursorTrack = host.createCursorTrack("TACTUS_MCP", "Tactus MCP", 4, 8, true);
   state.cursorDevice = state.cursorTrack.createCursorDevice(
      "TACTUS_MCP_DEV", "Tactus MCP Device", 0, CursorDeviceFollowMode.FOLLOW_SELECTION
   );
   state.remoteControls = state.cursorDevice.createCursorRemoteControlsPage(8);
   state.launcherClip = host.createLauncherCursorClip(CLIP_GRID_WIDTH, CLIP_GRID_HEIGHT);
   state.arrangerClip = host.createArrangerCursorClip(CLIP_GRID_WIDTH, CLIP_GRID_HEIGHT);
   state.read = readState;

   state.application.projectName().markInterested();
   state.application.canUndo().markInterested();
   state.application.canRedo().markInterested();
   state.application.hasActiveEngine().markInterested();
   state.application.panelLayout().markInterested();

   state.project.isModified().markInterested();

   state.transport.isPlaying().markInterested();
   state.transport.tempo().value().markInterested();
   state.transport.tempo().displayedValue().markInterested();
   state.transport.playPosition().markInterested();
   state.transport.playPositionInSeconds().markInterested();
   state.transport.timeSignature().numerator().markInterested();
   state.transport.timeSignature().denominator().markInterested();

   state.masterRecorder.isActive().markInterested();
   state.masterRecorder.duration().markInterested();

   state.trackBank.itemCount().markInterested();
   for (var i = 0; i < TRACK_BANK_SIZE; i++) {
      var t = state.trackBank.getItemAt(i);
      t.exists().markInterested();
      t.name().markInterested();
      t.trackType().markInterested();
      t.volume().value().markInterested();
      t.pan().value().markInterested();
      t.mute().markInterested();
      t.solo().markInterested();
      t.arm().markInterested();
      t.clipLauncherSlotBank().itemCount().markInterested();
   }

   state.cursorTrack.exists().markInterested();
   state.cursorTrack.name().markInterested();
   state.cursorTrack.trackType().markInterested();
   state.cursorTrack.position().markInterested();

   state.cursorDevice.exists().markInterested();
   state.cursorDevice.name().markInterested();
   state.cursorDevice.isEnabled().markInterested();
   state.cursorDevice.isPlugin().markInterested();
   state.cursorDevice.deviceType().markInterested();
   state.cursorDevice.presetName().markInterested();

   state.directParams = { ids: [], names: {}, values: {}, displays: {} };
   state.cursorDevice.addDirectParameterIdObserver(function(ids) {
      state.directParams.ids = [];
      for (var k = 0; k < ids.length; k++) state.directParams.ids.push(String(ids[k]));
   });
   state.cursorDevice.addDirectParameterNameObserver(64, function(id, name) {
      state.directParams.names[String(id)] = String(name);
   });
   state.cursorDevice.addDirectParameterNormalizedValueObserver(function(id, val) {
      state.directParams.values[String(id)] = Number(val);
   });
   state.cursorDevice.addDirectParameterValueDisplayObserver(64, function(id, disp) {
      state.directParams.displays[String(id)] = String(disp);
   });

   for (var p = 0; p < 8; p++) {
      var param = state.remoteControls.getParameter(p);
      param.exists().markInterested();
      param.name().markInterested();
      param.value().markInterested();
      param.displayedValue().markInterested();
   }

   state.launcherClip.exists().markInterested();
   state.launcherClip.getLoopLength().markInterested();
   state.launcherClip.getLoopStart().markInterested();
   state.launcherClip.getPlayStart().markInterested();
   state.launcherClip.getPlayStop().markInterested();
   state.arrangerClip.exists().markInterested();
   state.arrangerClip.getLoopLength().markInterested();
   state.arrangerClip.getLoopStart().markInterested();
   state.arrangerClip.getPlayStart().markInterested();
   state.arrangerClip.getPlayStop().markInterested();

   state.socket = host.createRemoteConnection("TactusMCP", DEFAULT_PORT);
   state.socket.setClientConnectCallback(function(conn) {
      conn.setReceiveCallback(function(data) {
         var resp;
         var reqId = null;
         try {
            var req = JSON.parse(bytesToUtf8(data));
            reqId = req.id || null;
            if (req.protocol !== PROTOCOL) {
               throw new Error("Unsupported protocol: " + req.protocol);
            }
            if (req.instance && req.instance !== instanceId) {
               throw new Error("Instance mismatch: expected " + instanceId + ", got " + req.instance);
            }
            if (req.project_id && req.project_id !== currentProjectId()) {
               throw new Error("Active Bitwig project changed: expected " + req.project_id + ", active is " + currentProjectId());
            }
            var out;
            if (req.op === "ping") {
               out = { ready: true };
            } else if (req.op === "read") {
               out = readState(req.scope || "summary");
            } else if (req.op === "eval") {
               var fn = new Function("host", "state", "args", req.code);
               out = fn(host, state, req.args || {});
            } else {
               throw new Error("Unsupported op: " + req.op);
            }
            resp = { id: reqId, instance: instanceId, ok: true, result: out === undefined ? null : out };
         } catch (err) {
            resp = { id: reqId, instance: instanceId, ok: false, error: String(err) };
         }
         try {
            conn.send(utf8ToSignedBytes(JSON.stringify(resp)));
         } catch (sendErr) {
            host.errorln("[TactusMCP] send error: " + sendErr);
         }
      });
   });

   host.scheduleTask(scheduleHeartbeat, 250);
   host.println("[TactusMCP] initialized instance=" + instanceId);
}

function flush() {}

function exit() {
   shuttingDown = true;
   try {
      if (heartbeatPath) {
         var Files = Java.type("java.nio.file.Files");
         Files.deleteIfExists(heartbeatPath);
         Files.deleteIfExists(heartbeatTmpPath);
      }
   } catch (e) {}
   host.println("[TactusMCP] exited instance=" + instanceId);
}
