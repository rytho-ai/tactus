# Pictures in a page that plays

A page plays the music live while it draws; its clock is the audio clock.

- **What happens comes from the listener.** Ask how the listener's choices change the picture and whether
  it keeps a trace of this visit; where the view is and how it moves; when a change of scene lands (often
  the bar line the music changes on). Here the story is usually how this visit went rather than a line
  written in advance.
- **Time from the bundle.** Load `bundle.json` (from `tactus export web`, or a `tactus serve` request with
  `deliver`) and take bar lines, loop lengths and cues from `map_seconds`; nothing musical is restated in the
  page. Drive the picture from `audioContext.currentTime` against those times; an analyser's level may shape
  brightness, but timing comes from the map.
- **Scheduling.** Start sounds on the next bar line with a small lead: `next = t0 + ceil((now - t0)/bar)*bar`,
  scheduled a little ahead. Take a listener's choice a beat before the bar it changes. When the next part is
  rendered on request, budget render time against the time left before it must sound.
- **Checks.** Compare each decoded buffer's length with the bundle's frames. Add a capture hook that records
  what the page actually plays and compare it with the run rendered whole. Serve page and API from one
  origin (`tactus serve --static DIR`).
- **Gestures and layout.** Resume the audio context inside a real user gesture; headless synthetic clicks may
  not count, so test with real key or pointer presses. Test at a desktop size and a phone size: no horizontal
  scroll, and no invisible element catching clicks over a button.
- **Loading.** Prefer AAC or 16-bit FLAC; load what is needed first and the rest in the background.
