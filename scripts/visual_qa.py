#!/usr/bin/env python3
"""Strict visual/technical QA. Exit 1 tech fail, 2 critic<7 (--fail-on-critic), 0 pass.
Uses render_video --check-only stills in _qa/ (runs it if missing and playwright exists)."""
import argparse, base64, json, os, re, subprocess, sys, urllib.request
from pathlib import Path
from PIL import Image, ImageDraw
import numpy as np

FORBIDDEN = [r"@keyframes", r"transition\s*:(?!\s*none\b)", r"setInterval\s*\(",
             r"clock\.getDelta", r"requestAnimationFrame\s*\("]

def strip_comments(html):
    html=re.sub(r"<!--.*?-->","",html,flags=re.S)
    html=re.sub(r"/\*.*?\*/","",html,flags=re.S)
    return re.sub(r"(?m)(^|\s)//[^\n]*",r"\1",html)

def parse_score(v):
    if isinstance(v,(int,float)): return float(v)
    m=re.search(r"\d+(?:\.\d+)?",str(v)) if v is not None else None
    return float(m.group()) if m else None
W,H = 1080,1920

def lum_stats(p):
    a=np.asarray(Image.open(p).convert("L"),dtype=float)
    return float(a.mean()), float(a.std())

def frame_diff(p1,p2):
    a=np.asarray(Image.open(p1).convert("L").resize((270,480)),dtype=float)
    b=np.asarray(Image.open(p2).convert("L").resize((270,480)),dtype=float)
    return float(np.abs(a-b).mean())

def decode_audio(path):
    """Mono float samples via ffmpeg; returns (sr, np.array) or (0, None)."""
    r=subprocess.run(["ffmpeg","-v","error","-i",str(path),"-ac","1","-ar","22050",
                      "-f","f32le","-"],capture_output=True)
    if r.returncode or not r.stdout: return 0,None
    return 22050,np.frombuffer(r.stdout,dtype=np.float32).astype(float)

def rms_db(x):
    if x is None or len(x)==0: return -99.0
    return float(20*np.log10(np.sqrt(np.mean(x*x))+1e-9))

def speech_rms_db(x,sr):
    if x is None or len(x)<sr//4: return rms_db(x)
    spec=np.fft.rfft(x*np.hanning(len(x))); freqs=np.fft.rfftfreq(len(x),1/sr)
    spec[(freqs<300)|(freqs>3400)]=0
    return rms_db(np.fft.irfft(spec,len(x)))

def silence_run_s(x,sr,db=-45.0):
    win=sr//4; worst=run=0
    for i in range(0,max(len(x)-win,0),win):
        run=run+1 if rms_db(x[i:i+win])<db else 0; worst=max(worst,run)
    return worst*0.25

def audio_qa(vdir, tl, errors, warnings):
    """Narration must be present and consistently audible in every scene.
    Catches silent TTS clips and voice buried under music/SFX after scene 1."""
    report={}
    master=vdir/"_audio"/"master.wav"
    if not master.exists():
        errors.append("audio: _audio/master.wav missing, narration unverifiable"); return report
    sr,mx=decode_audio(master)
    if mx is None:
        errors.append("audio: master.wav undecodable"); return report
    levels=[]
    for sc in tl.get("scenes",[]):
        if not (sc.get("narration") or "").strip(): continue
        seg=mx[int(sc["start"]*sr):int(sc["end"]*sr)]
        info={"master_speech_db":round(speech_rms_db(seg,sr),1),
              "master_rms_db":round(rms_db(seg),1)}
        clip=vdir/sc["audio"] if sc.get("audio") else None
        if clip and clip.exists():
            csr,cx=decode_audio(clip)
            if cx is not None:
                info["voice_clip_db"]=round(rms_db(cx),1)
                info["voice_silence_run_s"]=silence_run_s(cx,csr)
                if info["voice_clip_db"]<-35:
                    errors.append(f"{sc['id']}: narration clip near-silent ({info['voice_clip_db']} dB)")
                if info["voice_silence_run_s"]>2.0:
                    errors.append(f"{sc['id']}: narration silent for {info['voice_silence_run_s']}s inside scene")
        else:
            warnings.append(f"{sc['id']}: voice clip not found for audio QA")
        if info["master_speech_db"]<-40:
            errors.append(f"{sc['id']}: narration inaudible in master ({info['master_speech_db']} dB speech band)")
        levels.append((sc["id"],info["master_speech_db"]))
        report[sc["id"]]=info
    if len(levels)>=3:
        loudest=max(v for _,v in levels)
        for sid,v in levels:
            if loudest-v>9:
                errors.append(f"{sid}: narration {round(loudest-v,1)} dB below loudest scene "
                              f"({v} vs {loudest} dB) - buried/stopped narration")
    return report

def dom_qa(vdir, errors, warnings):
    """Read _qa/dom_report.json written by render_video --check-only."""
    p=vdir/"_qa"/"dom_report.json"
    if not p.exists():
        warnings.append("dom_report.json missing - rerun render --check-only for DOM QA")
        return {}
    try: dom=json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        warnings.append(f"dom_report.json unreadable: {e}"); return {}
    for sid,d in dom.get("scenes",{}).items():
        if d.get("audit_error"): warnings.append(f"{sid}: DOM audit failed: {d['audit_error']}")
        for e in d.get("entities",[]):
            errors.append(f"{sid}: literal HTML entity shown as text: {e['text']!r}")
        for c in d.get("clipped",[]):
            errors.append(f"{sid}: text clipped off-stage: {c['text']!r} rect={c['rect']}")
        for o in d.get("overlaps",[]):
            errors.append(f"{sid}: overlapping text {o['a']['text']!r} x {o['b']['text']!r}")
        for im in d.get("images",[]):
            if im["area_frac"]<0.06:
                warnings.append(f"{sid}: image only {round(im['area_frac']*100,1)}% of frame: {im['src']}")
    for po in dom.get("persistent_overlays",[]):
        errors.append(f"solid overlay element stuck across scenes {po['scenes']}: {po['sig']}")
    return dom

def critic(vdir, script, brief):
    key=os.environ.get("NVIDIA_API_KEY","").strip()
    sheet=vdir/"qa_sheet.png"
    if not key or not sheet.exists(): return None
    b64=base64.b64encode(sheet.read_bytes()).decode()
    prompt=("You are a strict Shorts QA critic. Score 0-10 each: hook_strength, "
      "visual_craft, scene_variety, motion_energy, typography_rtl_readability, "
      "prompt_fidelity; plus overall_score and defects[] {scene_id,severity,issue,fix}. "
      "HARD DEFECTS - if any is visible, overall_score MUST be <=4 and each must be "
      "listed in defects: literal HTML entities or code shown as text (e.g. &ndash; "
      "&nbsp;), a solid shape/bar obscuring titles or images, overlapping or "
      "clipped-off text, mostly empty black frame, tiny images lost in empty space, "
      "unreadable typography. Judge only what the frames show; do not assume audio. "
      "Reply ONLY JSON. Brief: "+(brief or "")[:1500]+" Script: "+
      json.dumps(script,ensure_ascii=False)[:3000])
    for model in ("moonshotai/kimi-k3.1-pro","nvidia/nemotron-3.5-super-vl-120b-a12b"):
        payload={"model":model,
          "messages":[{"role":"user","content":[{"type":"text","text":prompt},
            {"type":"image_url","image_url":{"url":"data:image/png;base64,"+b64}}]}],
          "max_tokens":2000,"temperature":0.2}
        if model.startswith("moonshotai/"):
            payload["reasoning_effort"]="low"
        else:
            payload["chat_template_kwargs"]={"enable_thinking":False}
        req=urllib.request.Request("https://integrate.api.nvidia.com/v1/chat/completions",
          data=json.dumps(payload).encode(),
          headers={"Authorization":f"Bearer {key}","Content-Type":"application/json"})
        try:
            r=json.loads(urllib.request.urlopen(req,timeout=120).read())
            txt=r["choices"][0]["message"]["content"]
            print(f"critic model: {model}")
            return json.loads(txt[txt.index("{"):txt.rindex("}")+1])
        except Exception as e:
            print(f"critic {model} unavailable: {e}")
    print("critic unavailable, skipping"); return None

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("video_dir")
    ap.add_argument("--critic",action="store_true")
    ap.add_argument("--fail-on-critic",action="store_true")
    ap.add_argument("--prompt",default="")
    ap.add_argument("--allow-stub-audio",action="store_true",
                    help="offline selftest only: skip narration-level errors")
    a=ap.parse_args(); vdir=Path(a.video_dir)
    errors,warnings,report=[],[],{"scenes":{}}
    try: script=json.loads((vdir/"script.json").read_text(encoding="utf-8"))
    except Exception as e: print("QA FAIL script.json:",e); return 1
    if not script.get("scenes"): errors.append("empty scenes[]")
    raw=(vdir/"script.json").read_text(encoding="utf-8")
    if re.search(r"TODO|lorem ipsum",raw,re.I): errors.append("placeholder text in script.json")
    html=(vdir/"scene.html").read_text(encoding="utf-8") if (vdir/"scene.html").exists() else ""
    if not html: errors.append("scene.html missing")
    for pat in FORBIDDEN:
        if re.search(pat,strip_comments(html)):
            errors.append(f"non-deterministic pattern: {pat}")
    for fn in ("initTimeline","setTime","sceneReady","getStageDiagnostics"):
        if fn not in html: errors.append(f"missing contract: {fn}")
    if "bottom:235px" not in html.replace(" ","") and "bottom: 235px" not in html:
        warnings.append("caption safe-zone bottom:235px not found")
    if "64px" not in html: warnings.append("caption padding 64px not found")
    # HTML entities inside JS strings render literally when set via textContent
    for js in re.findall(r"<script[^>]*>(.*?)</script>",html,re.S|re.I):
        for ent in sorted(set(re.findall(r"&(?:ndash|mdash|nbsp|hellip|rsquo|lsquo|rdquo|ldquo);",js))):
            if "textContent" in js:
                errors.append(f"HTML entity {ent} in JS string with textContent use - "
                              "use the literal character instead")
    qa=vdir/"_qa"
    if not qa.exists() or not list(qa.glob("*.png")):
        r=subprocess.run([sys.executable,str(Path(__file__).parent/"render_video.py"),
            str(vdir),"--check-only","--multi-sample","--strict-spatial","--timeout","45"],
            capture_output=True,text=True)
        print(r.stdout[-800:]); 
        if r.returncode: errors.append("render check-only failed")
    tl=json.loads((vdir/"timeline.json").read_text(encoding="utf-8")) if (vdir/"timeline.json").exists() else {"scenes":[]}
    prev_mid=None
    for sc in tl["scenes"]:
        shots=sorted(qa.glob(f"{sc['id']}_*.png")) if qa.exists() else []
        info={"shots":[str(s) for s in shots]}
        if len(shots)>=3:
            means=[lum_stats(s) for s in shots]
            info["luminance"]=[round(m,1) for m,_ in means]
            if all(sd<2 for _,sd in means): errors.append(f"{sc['id']}: blank scene")
            d01,d12=frame_diff(shots[0],shots[1]),frame_diff(shots[1],shots[2])
            info["motion"]=[round(d01,2),round(d12,2)]
            if d01<0.15 and d12<0.15: errors.append(f"{sc['id']}: frozen scene")
            if prev_mid and frame_diff(prev_mid,shots[1])<0.15:
                errors.append(f"{sc['id']}: duplicate of previous scene")
            prev_mid=shots[1]
            # caption-zone contrast estimate: bottom band variance
            im=np.asarray(Image.open(shots[1]).convert("L"),dtype=float)
            band=im[H-500:H-200,64:W-64]
            info["caption_band_std"]=round(float(band.std()),1)
            if band.std()<3: warnings.append(f"{sc['id']}: caption band looks empty/flat")
            # content coverage: fraction of mid-frame differing from border bg
            bg=float(np.median(np.concatenate([im[0,:],im[-1,:],im[:,0],im[:,-1]])))
            cover=float(np.mean(np.abs(im-bg)>18))
            info["content_coverage"]=round(cover,4)
            if cover<0.015: errors.append(f"{sc['id']}: mostly empty frame "
                                           f"({round(cover*100,1)}% non-background)")
            elif cover<0.03: warnings.append(f"{sc['id']}: sparse frame "
                                             f"({round(cover*100,1)}% non-background)")
        report["scenes"][sc["id"]]=info
    # safe-zone overlay sheet from first still
    stills=sorted(qa.glob("*.png")) if qa.exists() else []
    if stills:
        im=Image.open(stills[len(stills)//2]).convert("RGB").resize((540,960))
        ov=Image.new("RGBA",im.size,(0,0,0,0)); d=ImageDraw.Draw(ov)
        d.rectangle([0,0,540,70],fill=(255,0,0,90))            # top header 140px@1080
        d.rectangle([480,480,540,960],fill=(255,0,0,90))       # right rail 120px
        d.rectangle([0,960-118,540,960],fill=(255,0,0,90))     # bottom UI ~235px
        d.rectangle([32,960-260,508,960-118],outline=(0,255,0,200),width=3)  # caption zone
        Image.alpha_composite(im.convert("RGBA"),ov).convert("RGB").save(vdir/"qa_safezone.png")
    report["dom"]=dom_qa(vdir,errors,warnings)
    if a.allow_stub_audio:
        warnings.append("audio QA skipped (--allow-stub-audio, selftest only)")
        report["audio"]={"skipped":"stub"}
    else:
        report["audio"]=audio_qa(vdir,tl,errors,warnings)
    verdict=critic(vdir,script,a.prompt) if a.critic else None
    report.update({"errors":errors,"warnings":warnings,"critic":verdict})
    (vdir/"qa_report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    if errors:
        print("QA FAILED"); [print(" -",e) for e in errors]; return 1
    score=parse_score(verdict.get("overall_score")) if verdict else None
    if verdict and a.fail_on_critic and score is not None and score<7:
        print(f"QA CRITIC FAIL overall={verdict.get('overall_score')}")
        for d in verdict.get("defects",[]): print(" -",d)
        return 2
    print(f"QA PASSED warnings={len(warnings)} critic={score if verdict else 'skipped'}")
    return 0

if __name__=="__main__": sys.exit(main())
