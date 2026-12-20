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

## Speed rules
Copy a template, never scaffold. Batch file writes. Fixing: smallest diff, edit
lines, never rewrite whole files. Final summary max 3 lines.
