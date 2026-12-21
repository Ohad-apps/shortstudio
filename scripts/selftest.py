#!/usr/bin/env python3
"""Offline selftest: stub timeline + SFX/bed/master + static checks. No network,
no playwright/edge-tts needed. Exit 0 = PASS."""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT/"scripts"))

def run(*cmd):
    r=subprocess.run(cmd,capture_output=True,text=True)
    print("$"," ".join(map(str,cmd[1:]))); print((r.stdout+r.stderr).strip()[-600:])
    assert r.returncode==0, f"failed: {cmd}"
    return r

def main():
    tmp=Path(tempfile.mkdtemp(prefix="shorts-selftest-"))
    vdir=tmp/"videos"/"0-example"; vdir.mkdir(parents=True)
    shutil.copy(ROOT/"templates"/"script_template.json", vdir/"script.json")
    shutil.copy(ROOT/"templates"/"2d_starter.html", vdir/"scene.html")
    run(sys.executable, ROOT/"scripts"/"tts_engine.py", vdir, "--stub-audio")
    tl=json.loads((vdir/"timeline.json").read_text(encoding="utf-8"))
    assert tl["total_duration"]>3 and len(tl["scenes"])==3
    for sc in tl["scenes"]:
        assert sc["end"]>sc["start"] and sc["words"], sc
        assert abs(sc["words"][-1]["end"]-sc["end"])<0.6
    assert (vdir/"captions.srt").exists() and (vdir/"captions.vtt").exists()
    # captions are 3-4 word phrase cues, not one cue per scene
    cues=[b for b in (vdir/"captions.srt").read_text().split("\n\n") if "-->" in b]
    assert len(cues)>len(tl["scenes"]), cues
    for c in cues:
        assert len(c.splitlines()[-1].split())<=4, c
    assert tl["sfx"], "expected sfx cues"
    import audio_synth
    for name in audio_synth.SFX_NAMES:
        x=audio_synth.sfx(name); assert len(x)>1000 and abs(x).max()>0.1, name
    for mood in audio_synth.MOODS:
        x=audio_synth.bed(mood,2.0); assert len(x)==96000
    assert len(audio_synth.bed("warm-editorial",0.5))==24000  # short-bed fade
    print(f"SFX bank {len(audio_synth.SFX_NAMES)} sounds, beds {len(audio_synth.MOODS)} moods OK")
    run(sys.executable, ROOT/"scripts"/"audio_synth.py", vdir)
    master=vdir/"_audio"/"master.wav"; assert master.stat().st_size>100000
    dur=float(subprocess.run(["ffprobe","-v","error","-show_entries","format=duration",
        "-of","csv=p=0",str(master)],capture_output=True,text=True).stdout)
    assert abs(dur-tl["total_duration"])<0.6, (dur,tl["total_duration"])
    print(f"master.wav duration {dur:.2f}s vs timeline {tl['total_duration']}s OK")
    # visual QA static path with synthetic stills (no playwright)
    from PIL import Image
    qa=vdir/"_qa"; qa.mkdir()
    import numpy as np
    rng=np.random.default_rng(1)
    for sc in tl["scenes"]:
        for k in range(3):
            a=(rng.random((1920,1080,3))*120+60).astype("uint8")
            Image.fromarray(a).save(qa/f"{sc['id']}_{k}.png")
    shutil.copy(qa/f"{tl['scenes'][0]['id']}_1.png", vdir/"qa_sheet.png")
    run(sys.executable, ROOT/"scripts"/"visual_qa.py", vdir, "--allow-stub-audio")
    assert (vdir/"qa_report.json").exists() and (vdir/"qa_safezone.png").exists()
    # templates contract
    for f in ("2d_starter.html","3d_starter.html"):
        h=(ROOT/"templates"/f).read_text(encoding="utf-8")
        for fn in ("initTimeline","setTime","sceneReady","getStageDiagnostics","235px","64px"):
            assert fn in h, (f,fn)
    print("templates contract OK")
    # font subset parser keeps hebrew + latin (not just the last URL)
    sys.path.insert(0,str(ROOT/"fonts"))
    import download_fonts
    mock="""/* hebrew */ @font-face { font-family: 'Heebo'; font-style: normal;
      font-weight: 400; src: url(https://fonts.gstatic.com/heebo-hebrew.woff2) format('woff2');
      unicode-range: U+0590-05FF; }
    /* latin-ext */ @font-face { font-family: 'Heebo'; font-style: normal;
      font-weight: 400; src: url(https://fonts.gstatic.com/heebo-latinext.woff2) format('woff2');
      unicode-range: U+0100-02BA; }
    /* latin */ @font-face { font-family: 'Heebo'; font-style: normal;
      font-weight: 400; src: url(https://fonts.gstatic.com/heebo-latin.woff2) format('woff2');
      unicode-range: U+0000-00FF; }"""
    faces=download_fonts.parse_font_faces(mock)
    assert {x["subset"] for x in faces}>={"hebrew","latin"}, faces
    assert all(x["range"] for x in faces)
    print("font subset parser OK")
    # render: initTimeline runs before the sceneReady wait (no deadlock)
    src=(ROOT/"scripts"/"render_video.py").read_text()
    init=src.index("def init_page")
    assert src.index("window.initTimeline",init) < src.index("sceneReady===true",init)
    assert src.count("init_page(")>=3
    # visual_qa helpers: comment stripping + safe score parsing
    import visual_qa
    assert visual_qa.parse_score("5/10")==5 and visual_qa.parse_score(None) is None
    assert "transition" not in visual_qa.strip_comments("/* transition: all */ x")
    print("render order + qa helpers OK")
    print("SELFTEST PASS"); return 0

if __name__=="__main__": sys.exit(main())
