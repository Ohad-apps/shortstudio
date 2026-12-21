#!/usr/bin/env python3
"""Pass 1: script.json -> per-scene voice audio + timeline.json + captions.srt/vtt.
Fish Audio if FISH_API_KEY set (fallback edge-tts), edge-tts WordBoundary timing,
proportional word fallback, --stub-audio silent timed WAVs for offline tests."""
import argparse, asyncio, json, os, re, subprocess, sys, urllib.request, wave
from pathlib import Path

def ffprobe_dur(p):
    out = subprocess.run(["ffprobe","-v","error","-show_entries","format=duration",
        "-of","csv=p=0",str(p)], capture_output=True, text=True)
    return float(out.stdout.strip() or 0)

def proportional_words(text, dur):
    words = text.split()
    if not words: return []
    weights = [max(len(w),2) for w in words]; total = sum(weights); t = 0.0; out=[]
    for w,wt in zip(words,weights):
        d = dur*wt/total; out.append({"text":w,"start":round(t,3),"end":round(t+d,3)}); t+=d
    return out

def stub_wav(path, text, rate="+0%"):
    # ~2.6 words/sec Hebrew/English average, min 1.2s
    dur = max(1.2, len(text.split())/2.6)
    sr = 24000
    with wave.open(str(path),"wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(b"\x00\x00"*int(sr*dur))
    return dur

async def edge_tts_scene(text, voice, rate, pitch, out_mp3):
    import edge_tts  # guarded: only in CI
    comm = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
    words = []
    with open(out_mp3,"wb") as f:
        async for chunk in comm.stream():
            if chunk["type"]=="audio": f.write(chunk["data"])
            elif chunk["type"]=="WordBoundary":
                s = chunk["offset"]/1e7; d = chunk["duration"]/1e7
                words.append({"text":chunk["text"],"start":round(s,3),"end":round(s+d,3)})
    return words

async def edge_tts_scene_retry(text, voice, rate, pitch, out_mp3, attempts=3):
    last=None
    for i in range(attempts):
        try: return await edge_tts_scene(text, voice, rate, pitch, out_mp3)
        except Exception as e:
            last=e
            if i<attempts-1: await asyncio.sleep(1.5*(i+1))
    raise last

def phrase_cues(words):
    """Split word timestamps into 3-4 word caption cues."""
    cues=[]; i=0
    while i<len(words):
        rem=len(words)-i
        take=3 if rem==5 else min(4,rem)
        chunk=words[i:i+take]
        cues.append({"start":chunk[0]["start"],
                     "end":max(chunk[-1]["end"],chunk[0]["start"]+0.1),
                     "text":" ".join(w["text"] for w in chunk)})
        i+=take
    return cues

def fish_tts(text, out_mp3):
    key = os.environ.get("FISH_API_KEY","").strip()
    if not key: raise RuntimeError("no FISH_API_KEY")
    body = json.dumps({"text":text,"format":"mp3"}).encode()
    last = None
    for _ in range(2):
        try:
            req = urllib.request.Request("https://api.fish.audio/v1/tts", data=body,
                headers={"Authorization":f"Bearer {key}","Content-Type":"application/json"})
            data = urllib.request.urlopen(req, timeout=60).read()
            if len(data) < 1000: raise RuntimeError("fish audio too small")
            Path(out_mp3).write_bytes(data); return
        except Exception as e: last = e
    raise last

def fmt_ts(s, vtt=False):
    h,m = int(s//3600), int(s%3600//60); sec = s%60
    return f"{h:02d}:{m:02d}:{sec:06.3f}".replace(".", "," if not vtt else ".")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video_dir"); ap.add_argument("--stub-audio", action="store_true")
    args = ap.parse_args()
    vdir = Path(args.video_dir); script = json.loads((vdir/"script.json").read_text(encoding="utf-8"))
    scenes = script.get("scenes") or []
    if not scenes: print("ERROR: script.json has no scenes"); return 1
    voice = script.get("voice") or ("he-IL-AvriNeural" if script.get("language","he-IL").startswith("he") else "en-US-AndrewNeural")
    rate, pitch = script.get("rate","+0%"), script.get("pitch","+0Hz")
    work = vdir/"_audio"; work.mkdir(exist_ok=True)
    timeline_scenes, sfx_abs, transitions = [], [], []
    t = 0.0
    for i, sc in enumerate(scenes):
        narration = (sc.get("narration") or "").strip()
        if not narration: print(f"ERROR: scene {sc.get('id',i)} empty narration"); return 1
        t += float(sc.get("pause_before", 0.15 if i else 0))
        start = t; ext = "wav" if args.stub_audio else "mp3"
        audio = work/f"scene_{i:02d}.{ext}"; words = []
        if args.stub_audio:
            dur = stub_wav(audio, narration)
        else:
            tts_text = sc.get("tts_text") or narration
            try:
                if os.environ.get("FISH_API_KEY","").strip():
                    fish_tts(tts_text, audio)
                else: raise RuntimeError("no fish key")
            except Exception as e:
                print(f"scene {i}: fish unavailable ({e}), edge-tts")
                words = asyncio.run(edge_tts_scene_retry(tts_text, voice, rate, pitch, audio))
            dur = ffprobe_dur(audio)
        if dur <= 0: print(f"ERROR: scene {i} zero duration"); return 1
        if not words: words = proportional_words(narration, dur)
        # align word count to narration when tts_text differed
        nw = narration.split()
        if len(words) != len(nw): words = proportional_words(narration, dur)
        else:
            for w,txt in zip(words,nw): w["text"]=txt
        end = start + dur
        timeline_scenes.append({"id":sc.get("id",f"scene{i+1}"),"index":i,
            "narration":narration,"audio":f"_audio/{audio.name}",
            "start":round(start,3),"end":round(end,3),"duration":round(dur,3),
            "words":[{"text":w["text"],"start":round(start+w["start"],3),
                      "end":round(start+w["end"],3)} for w in words],
            "visual_notes":sc.get("visual_notes",""),"transition":sc.get("transition","cut")})
        for cue in sc.get("sfx",[]):
            if "word_index" in cue and words:
                wi = min(int(cue["word_index"]), len(words)-1); at = start+words[wi]["start"]
            else: at = start+float(cue.get("offset_s",0))
            sfx_abs.append({"name":cue["name"],"at":round(at,3),
                            "volume":float(cue.get("volume",0.3))})
        if sc.get("transition_sfx") and i:
            sfx_abs.append({"name":sc["transition_sfx"],"at":round(start,3),"volume":0.3})
        if i: transitions.append({"at":round(start,3),"type":sc.get("transition","cut"),
                                    "from":timeline_scenes[i-1]["id"],"to":timeline_scenes[i]["id"]})
        t = end + float(sc.get("pause_after", 0.25))
    total = round(timeline_scenes[-1]["end"] + 0.35, 3)
    timeline = {"title":script.get("title",""),"slug":script.get("slug",vdir.name),
        "language":script.get("language","he-IL"),"direction":script.get("direction","rtl"),
        "aspect":script.get("aspect","9:16"),"fps":int(script.get("fps",30)),
        "music_mood":script.get("music_mood","none"),
        "music_volume":float(script.get("music_volume",0.18)),
        "total_duration":total,"scenes":timeline_scenes,
        "sfx":sorted(sfx_abs,key=lambda x:x["at"]),"transitions":transitions}
    (vdir/"timeline.json").write_text(json.dumps(timeline,ensure_ascii=False,indent=2),encoding="utf-8")
    srt, vtt = [], ["WEBVTT",""]
    n=0
    for sc in timeline_scenes:
        for cue in phrase_cues(sc["words"]):
            n+=1
            srt += [str(n), f"{fmt_ts(cue['start'])} --> {fmt_ts(cue['end'])}", cue["text"], ""]
            vtt += [f"{fmt_ts(cue['start'],True)} --> {fmt_ts(cue['end'],True)}", cue["text"], ""]
    (vdir/"captions.srt").write_text("\n".join(srt),encoding="utf-8")
    (vdir/"captions.vtt").write_text("\n".join(vtt),encoding="utf-8")
    print(f"TIMELINE OK scenes={len(scenes)} total={total}s voice={voice} stub={args.stub_audio}")
    return 0

if __name__ == "__main__": sys.exit(main())
