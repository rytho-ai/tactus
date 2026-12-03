# Fixed-time video

A video's time is fixed, so the author decides everything that happens in it, like a director. These are
decisions to make, not a recipe: any answer is fine, including one that breaks film convention, as long as
it was chosen.

- **What happens.** What do we follow, and what has changed by the end? It may be a story, a transformation,
  a journey, an argument with the words, or something with no name yet.
- **How it is filmed.** Where is the viewer, and how does the view change over time: framing, movement,
  cuts, or one unbroken take? Write the plan on the map (each shot or movement with its music time and the
  music event it meets, if any) and compute camera paths from `t` like any motion. The plan is what the
  build and the review follow.
- **Words on screen.** If lyrics appear, they are part of the design, timed from the lyrics lane; say when a
  line counts as on time (for example the first frame it is fully shown) and measure that.

Render offline, frame by frame, never by screen-recording real time.

- **Two pipelines.** Drawing on the CPU (Skia, Cairo, Pillow) and piping raw frames into ffmpeg is simple,
  fast for 2D work, parallel across worker processes and needs no GPU or browser. A browser program
  (Canvas, WebGL, three.js) renders `frame(t)` in a headless browser that posts each frame to a small local
  endpoint, or uses a frame-accurate capture tool. Either way mux with the run's audio unchanged (for a wrapped recording that is the run's PCM, not the
  original file). Do not mux with `-shortest`: it dropped the last frames twice; cut to the frame count instead.
- **Check the file.** Frame count against the duration; decoded audio identical to the run (hash it). MP4
  cannot carry the lossless PCM: keep a master in MKV or MOV with the run's PCM and share an MP4 with AAC.
  Some video tools limit or resample audio; remux the original. Extract frames from the encoded file, not
  only from your renderer: a whole film once came out blue because the drawing library's pixels were BGRA
  and ffmpeg was told RGB. Keep entry points for one frame at a given time, a contact sheet of chosen times,
  and the frame without titles. Load fonts before the first frame.
- **Browser and GPU traps.** Most failures here are silent: the frame is black, white, fogged or wrong and
  nothing reports an error. Look at frames extracted from the encoded file every time.
  - Headless Chrome with the GPU: `--use-angle=vulkan --enable-features=Vulkan --ignore-gpu-blocklist
    --disable-gpu-compositing`. Without the last flag the WebGL context was lost after a while (whole
    frames black or white); it can still drop once early and recover, so check each read-back frame (an
    alpha that is not 255 means a blank frame: wait and render it again). Log the WebGL renderer string;
    software GL is about 4 frames/s. Shadow maps can come out black; bake or fake shadows.
  - Drive time yourself: stop the library's own render loop and render once per captured frame from the
    song time you inject. Never rely on its clock, animation system or particle system.
  - Read frames back over a WebSocket or as a Blob: posting a typed array with `fetch` cost 0.5 s per
    1080p frame. Blobs fill Chrome's memory unless garbage is collected every few frames.
  - One render at a time on a GPU: two renders, or a leftover browser, slow to ~1 frame/s and corrupt the
    file. Take a lock that waits (`flock /shared/path/gpu.lock CMD`, without `-n`) around every render,
    in one path all renders on the machine share.
  - A JavaScript module with a syntax error or a failed import stops a page silently and the render waits
    forever: check modules (`node --check`), forward console and page errors to the capture log, and give
    the capture a timeout.
  - Keep Chrome's temporary folder on a short path (a long one breaks its socket), and pin the port.
- **Audio and telemetry.** Do not let a video tool mux the sound: several resample, limit or re-encode it.
  Mux the run's original audio with ffmpeg yourself. Turn telemetry off in every tool that has it, and keep
  its home and cache folders inside the project.
- **Disk.** Frame folders and masters are large (a grainy 3-minute 1080p master can pass 1 GB). Delete frames
  after muxing; deliver a two-pass encode tuned to the picture (`-tune grain` keeps halftone dots).
- **Figures** read stiff when cut from single shapes; joint them (shoulder, elbow, wrist, fingers).
- **Projects.** Scripts must not depend on one session's scratch paths. A picture project created inside
  another uv project (for example under a Tactus checkout) joins that workspace silently: use
  `uv init --no-workspace`, or `tactus init` for a Tactus work.
- **Review and revise.** Review the cut against the plan (a video-watching model can report per shot; a
  person judges taste), fix, and show before/after stills of each change. Drop a direction that stays ugly
  after a few rounds: in one trial a realistic bell chamber kept looking like a game set, and the film
  became beautiful only after the agent switched to a different scene. Review what happens and how it is
  filmed against the plan, not only the look.
