# Shorts Studio 🎬
מנוע סרטוני ורטיקל 9:16 (1080x1920) אוטומטי — YouTube Shorts / Reels / TikTok.
ריפו: `Ohad-apps/shortstudio`.

## איך זה עובד
1. פותחים Issue עם רעיון לסרטון (עברית או אנגלית).
2. מגיבים `/oc` — OpenCode עם Kimi (בלי גיבוי — כשל עוצר את הבנייה) כותב `script.json` + `scene.html`.
3. ה־CI מייצר קריינות אמיתית (edge-tts / Fish Audio), כתוביות קריוקי מסונכרנות למילים,
   אפקטי סאונד ומוזיקה פרוצדורליים, מרנדר דטרמיניסטית ב־Playwright, ובודק QA + מבקר חזותי.
4. התוצאה: PR שמתמזג אוטומטית (אלא אם לייבל `no-merge`) + קובץ mp4 ותמונה ממוזערת
   כ־Actions artifacts, עם קישור בתגובה ל־Issue.

## לייבלים
- `polyfork` — מאפשר מודלים תלת־ממדיים מ־Polyfork (בלעדיו: דו־ממדי בלבד)
- `commons` — מוריד תמונות מ־Wikimedia Commons
- `media` — מוריד מדיה ציבורית (NASA / Met / Art Institute / Openverse)
- `no-merge` — לא למזג אוטומטית, להשאיר PR לבדיקה

## סודות (Settings → Secrets → Actions)
- `NVIDIA_API_KEY` — חובה (Kimi)
- `FISH_API_KEY` — אופציונלי (קריינות Fish Audio, גיבוי edge-tts)

## הרצה ידנית
Actions → Shorts → Run workflow: `mode` (create/rerender/redo-audio),
`video_dir`, `issue_number`, `fps` (30/60).

מדריכים: `SHORTS_GUIDE.md` (חוזה טכני), `DESIGN_PLAYBOOK.md` (קריאייטיב),
`FREE_TOOLS_CATALOG.md` (כלים חינמיים).
