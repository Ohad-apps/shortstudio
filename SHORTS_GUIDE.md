# Shorts Studio — strict contract (read before every run)
Repo: Ohad-apps/shortstudio. One video per `videos/<issue>-<slug>/`. Never overwrite
earlier videos. Never touch `.github/workflows/`, `scripts/`, `templates/`, `fonts/`,
`opencode.json`, or these guides. Commit only compact sources: `script.json`,
`scene.html`, `meta.json`, `publish_pack.md`, `thumb.png`, `assets/*/manifest.json`.
Never commit `.mp4/.wav/.mp3`/frame dumps. Zero secrets in frontend code.

## Pipeline (audio-first, frame-accurate)
1. You write `script.json` + `scene.html` (+ optional local assets).
2. CI: `tts_engine.py` (real voice + word timestamps -> `timeline.json`, captions),
   `audio_synth.py` (SFX + mood bed + ffmpeg mastering), `render_video.py`
   (deterministic 1080x1920 frames -> mp4), `visual_qa.py --critic`.
3. QA/critic failures come back as repair prompts: smallest possible diff, max 2 rounds.

## Browser contract (scene.html) — pure function of t
- `window.initTimeline(timeline)`, `window.setTime(tSeconds)`, `window.sceneReady`,
  `window.getStageDiagnostics()`. No other time source.
- FORBIDDEN: CSS `@keyframes`/`transition`, `setInterval`, `clock.getDelta()`,
  continuous `requestAnimationFrame` loops, `Date.now()`-driven motion.
- Pure 2D (default): zero Three.js/WebGL/importmap/Polyfork leftovers; diagnostics
  `{mode:"2d",totalMeshes:0,assetStatus:{procedural_stage:"pure-2d"},props:[]}`.
- 3D only when Issue asks: name the scene `threeScene` (never `scene`), timeline item
  `activeScene`; `GROUND_Y=0.0`, `placeOnGround`/`snapToGroundY` + `registerProp`;
  diagnostics `{mode:"3d",...}` with camera pitch and hero screenY.
- Polyfork ONLY with `polyfork` label; use `templates/polyfork_helper.js`
  (timeout + fallback + sceneReady), credit "3D models: Polyfork (polyfork.dev)".
- Media only local relative paths (`assets/commons/...`, `assets/media/...`),
  fetched by CI when `commons`/`media` labels present. Zero hotlinking at render.
- Fonts: `../../fonts/fonts.css` (Heebo/Rubik/Assistant/Secular One/Inter/
  Space Grotesk/JetBrains Mono). Wait for `document.fonts.ready` before sceneReady.

## Captions (karaoke, RTL excellence)
- Safe zone: `bottom:235px`, horizontal padding `64px`, right rail ~120px and top
  ~140px kept clear of critical text.
- 2–4 word chunks, active word highlighted, dark scrim behind text.
- Hebrew `dir="rtl"`; wrap embedded English/numbers in `unicode-bidi:isolate`.

## script.json
`title, slug, language (he-IL/en-US), direction, voice, rate, pitch, music_mood,
music_volume, aspect "9:16", fps 30|60, style, thumb_time, scenes[]` where each scene:
`id, narration, tts_text?, pause_before?, pause_after?, visual_notes, transition,
transition_sfx?, sfx[] {name, offset_s|word_index, volume}`.
SFX names: whoosh whoosh_low pop chime boom sub_drop riser tick clock_tick glitch
alert paper shutter heartbeat impact swell type_click (volume 0.15–0.45).
Moods: none documentary-tension epic-cinematic tech-minimal warm-editorial
mystery-ambient playful-upbeat. Voices: he-IL-AvriNeural, he-IL-HilaNeural,
en-US-AndrewNeural, en-US-AvaNeural.

## Defects QA hard-fails (learned from the first video, 2026-12-21)
- Never put HTML entities (`&ndash;`, `&nbsp;`, ...) in JS strings: set via
  `textContent` they render literally. Use the real character (`–`, space).
- Scene elements live inside their scene container and are hidden outside it.
  A prop appended to the stage and animated in one scene must not stay visible
  in the others (QA flags solid overlays stuck across scenes).
- No overlapping text, no text clipped off the 1080×1920 stage, no mostly
  empty black frames, images must fill a real share of the frame.
- Narration must stay clearly audible in EVERY scene: QA measures per-scene
  speech level in the master and the voice clips, and fails silent clips,
  long in-scene silence, or narration >9 dB below the loudest scene.
- The VL critic scores overall ≤4 for any of: literal entities/code as text,
  shapes obscuring titles/images, overlapping/clipped text, empty frames.

## Speed rules
Copy a template, never scaffold. Batch file writes. Fixing: smallest diff, edit
lines, never rewrite whole files. Final summary max 3 lines.

**Anti-loop (learned 2026-12-21, Earth video burned 60 min):** write
script.json/scene.html/meta.json/publish_pack.md and FINISH. Do NOT run
tts_engine/audio_synth/render_video/visual_qa yourself — the workflow pipeline
does that and feeds failures back as repair rounds. No probe/debug/measure
scripts, no clip cleaning, no editing generated timeline.json or master.wav,
no investigating platform scripts. If something in the platform looks broken,
note it in your final summary and finish anyway. OpenCode runs are hard-capped
(20 min create, 7 min repair); a finished imperfect video beats a killed one.
