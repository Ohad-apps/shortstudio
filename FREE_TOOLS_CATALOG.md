# Free Tools Catalog (verified from knowledge; unverified items marked)
Repo: Ohad-apps/shortstudio. All tools free/open-source/keyless unless noted.

## Agent / models
- OpenCode CLI (opencode.ai install script) — custom OpenAI-compatible provider in
  `opencode.json`: provider key `nvidia`, baseURL `https://integrate.api.nvidia.com/v1`,
  model IDs keep full `nvidia/` prefix (`nvidia/nvidia/nemotron-3-ultra-550b-a55b`
  as the OpenCode model string). Verified working in Appcreator (2026-12-20).
- Nemotron Ultra `nvidia/nemotron-3-ultra-550b-a55b` (primary; was DEGRADED on
  NVIDIA's endpoint 2026-12-18..20, workflow probes + falls back), Super VL
  `nvidia/nemotron-3.5-super-vl-120b-a12b` (fallback + VL critic; image input may
  503 — critic skips gracefully). Key via `secrets.NVIDIA_API_KEY` only.
- Polyfork (polyfork.dev): free low-poly 3D, MCP `https://polyfork.dev/mcp` no key,
  GLB at `/cdn/<id>.glb`. CC BY 4.0 credit; do not commit/redistribute model files.
  Enabled only with `polyfork` label.

## TTS / alignment
- edge-tts (pip, MIT): Microsoft Edge voices incl. he-IL-AvriNeural, he-IL-HilaNeural,
  en-US-AndrewNeural, en-US-AvaNeural; `WordBoundary` events give word timestamps.
  Caveat: needs network to Microsoft endpoints; worked in prior projects, can be
  flaky through proxies (unverified in this repo's CI yet).
- Fish Audio API (optional, `secrets.FISH_API_KEY`): expressive TTS, no word
  timestamps -> proportional alignment fallback in tts_engine.py. Paid/free-tier
  terms unverified; only used when secret set, seamless edge-tts fallback.
- faster-whisper (MIT, CTranslate2): tiny/base CPU forced alignment option;
  NOT bundled (heavy) — proportional fallback covers Fish; add only if needed.
- Piper (MIT): offline CPU TTS, many voices, Hebrew support limited/unverified.
- Kokoro (Apache-2.0): strong English CPU TTS, no Hebrew (as of knowledge).

## Visual / motion libraries (pin versions in scene.html)
- Three.js 0.174.0 (MIT) via unpkg importmap in 3d starter;
  `preserveDrawingBuffer:true`, `setPixelRatio(1)`.
- D3.js v7 (ISC) + TopoJSON/GeoJSON for maps/data. Rough.js (MIT) sketch style.
  Matter.js (MIT) physics — pre-step deterministically from t, never wall-clock.
- Canvas 2D / SVG / procedural shaders: zero deps, preferred default.

## Fonts (SIL OFL 1.1, Google Fonts)
Heebo, Rubik, Assistant, Secular One (Hebrew+Latin); Inter, Space Grotesk,
JetBrains Mono (Latin). `fonts/download_fonts.py` caches woff2 locally in CI.

## Keyless public-domain media
- Wikimedia Commons API (primary): filter license Public domain/CC0/CC BY.
- NASA Image Library `images-api.nasa.gov` (public domain).
- Met Open Access API (CC0, `isPublicDomain` filter).
- Art Institute of Chicago API (CC0 subset, IIIF images).
- Openverse API (filter `license=cc0,pdm` strictly).
All fetched locally with MIME/decode/min-res/dedupe checks + manifest.json;
zero hotlinking during render.

## Render / audio
- Playwright Chromium headless (Apache-2.0), SwiftShader WebGL flags, 1080x1920.
- FFmpeg (LGPL/GPL build on ubuntu-latest): image2pipe, libx264 crf18, AAC 192k,
  sidechaincompress ducking, loudnorm I=-14:TP=-1.5:LRA=11.
- numpy/scipy/Pillow (BSD/MIT-style) for procedural audio + QA image stats.
