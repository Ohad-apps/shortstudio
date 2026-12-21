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
    assert tl["sfx"], "expected sfx cues"
    import audio_synth
    for name in audio_synth.SFX_NAMES:
        x=audio_synth.sfx(name); assert len(x)>1000 and abs(x).max()>0.1, name
    for mood in audio_synth.MOODS:
        x=audio_synth.bed(mood,2.0); assert len(x)==96000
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
    print("SELFTEST PASS"); return 0

if __name__=="__main__": sys.exit(main())
