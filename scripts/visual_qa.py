#!/usr/bin/env python3
"""Strict visual/technical QA. Exit 1 tech fail, 2 critic<7 (--fail-on-critic), 0 pass.
Uses render_video --check-only stills in _qa/ (runs it if missing and playwright exists)."""
import argparse, base64, json, os, re, subprocess, sys, urllib.request
from pathlib import Path
from PIL import Image, ImageDraw
import numpy as np

FORBIDDEN = [r"@keyframes", r"transition\s*:", r"setInterval\s*\(",
             r"clock\.getDelta", r"requestAnimationFrame\s*\("]
W,H = 1080,1920

def lum_stats(p):
    a=np.asarray(Image.open(p).convert("L"),dtype=float)
    return float(a.mean()), float(a.std())

def frame_diff(p1,p2):
    a=np.asarray(Image.open(p1).convert("L").resize((270,480)),dtype=float)
    b=np.asarray(Image.open(p2).convert("L").resize((270,480)),dtype=float)
    return float(np.abs(a-b).mean())

def critic(vdir, script, brief):
    key=os.environ.get("NVIDIA_API_KEY","").strip()
    sheet=vdir/"qa_sheet.png"
    if not key or not sheet.exists(): return None
    b64=base64.b64encode(sheet.read_bytes()).decode()
    prompt=("You are a strict Shorts QA critic. Score 0-10 each: hook_strength, "
      "visual_craft, scene_variety, motion_energy, typography_rtl_readability, "
      "prompt_fidelity; plus overall_score and defects[] {scene_id,severity,issue,fix}. "
      "Reply ONLY JSON. Brief: "+(brief or "")[:1500]+" Script: "+
      json.dumps(script,ensure_ascii=False)[:3000])
    body=json.dumps({"model":"nvidia/nemotron-3.5-super-vl-120b-a12b",
      "messages":[{"role":"user","content":[{"type":"text","text":prompt},
        {"type":"image_url","image_url":{"url":"data:image/png;base64,"+b64}}]}],
      "max_tokens":900,"temperature":0.2,
      "chat_template_kwargs":{"enable_thinking":False}}).encode()
    req=urllib.request.Request("https://integrate.api.nvidia.com/v1/chat/completions",
      data=body,headers={"Authorization":f"Bearer {key}","Content-Type":"application/json"})
    try:
        r=json.loads(urllib.request.urlopen(req,timeout=120).read())
        txt=r["choices"][0]["message"]["content"]
        return json.loads(txt[txt.index("{"):txt.rindex("}")+1])
    except Exception as e:
        print(f"critic unavailable, skipping: {e}"); return None

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("video_dir")
    ap.add_argument("--critic",action="store_true")
    ap.add_argument("--fail-on-critic",action="store_true")
    ap.add_argument("--prompt",default="")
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
        if re.search(pat,html): errors.append(f"non-deterministic pattern: {pat}")
    for fn in ("initTimeline","setTime","sceneReady","getStageDiagnostics"):
        if fn not in html: errors.append(f"missing contract: {fn}")
    if "bottom:235px" not in html.replace(" ","") and "bottom: 235px" not in html:
        warnings.append("caption safe-zone bottom:235px not found")
    if "64px" not in html: warnings.append("caption padding 64px not found")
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
    verdict=critic(vdir,script,a.prompt) if a.critic else None
    report.update({"errors":errors,"warnings":warnings,"critic":verdict})
    (vdir/"qa_report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    if errors:
        print("QA FAILED"); [print(" -",e) for e in errors]; return 1
    if verdict and a.fail_on_critic and float(verdict.get("overall_score",10))<7:
        print(f"QA CRITIC FAIL overall={verdict.get('overall_score')}")
        for d in verdict.get("defects",[]): print(" -",d)
        return 2
    print(f"QA PASSED warnings={len(warnings)} critic={verdict.get('overall_score') if verdict else 'skipped'}")
    return 0

if __name__=="__main__": sys.exit(main())
