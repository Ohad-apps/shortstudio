#!/usr/bin/env python3
"""Pass 2: procedural SFX bank + mood beds (numpy) and ffmpeg broadcast mastering.
Usage: audio_synth.py <video_dir>  (reads timeline.json, writes _audio/master.wav)
       audio_synth.py --sfx whoosh --out x.wav | --bed epic-cinematic --dur 5 --out x.wav"""
import argparse, json, subprocess, sys
from pathlib import Path
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt

SR = 48000
rng = np.random.default_rng(42)

def env(n, a=0.01, d=None):
    e = np.ones(n); ai = min(n, int(SR*a))
    if ai: e[:ai] = np.linspace(0,1,ai)
    di = n if d is None else min(n,int(SR*d))
    e[-di:] *= np.linspace(1,0,di)**1.5
    return e

def tone(freq, dur, kind="sine", slide=None):
    t = np.arange(int(SR*dur))/SR
    f = np.linspace(freq, slide, len(t)) if slide else freq
    ph = 2*np.pi*np.cumsum(f)/SR if slide else 2*np.pi*f*t
    return np.sin(ph) if kind=="sine" else np.sign(np.sin(ph))*0.6

def noise(dur, lo=None, hi=None):
    x = rng.standard_normal(int(SR*dur))
    if lo or hi:
        btype = "bandpass" if lo and hi else ("highpass" if lo else "lowpass")
        # scalar Wn for low/highpass: a 1-element list crashes newer scipy
        # ("only 0-dimensional arrays...") - boom/impact, found 2026-12-21
        wn = (lo, hi) if lo and hi else (lo or hi)
        sos = butter(4, wn, btype=btype, fs=SR, output="sos")
        x = sosfilt(sos, x)
    return x/np.max(np.abs(x)+1e-9)

def sfx(name):
    if name=="whoosh": x=noise(0.7,300,4000)*env(int(SR*0.7),0.25,0.35)
    elif name=="whoosh_low": x=noise(0.9,80,900)*env(int(SR*0.9),0.3,0.45)
    elif name=="pop": x=tone(520,0.18,slide=180)*env(int(SR*0.18),0.003,0.15)
    elif name=="chime": x=sum(tone(f,1.2)*env(int(SR*1.2),0.005,1.1)/i for i,f in enumerate([880,1320,1760],1))
    elif name=="boom": x=(tone(90,1.2,slide=35)+0.5*noise(1.2,None,300))*env(int(SR*1.2),0.005,1.1)
    elif name=="sub_drop": x=tone(160,1.0,slide=38)*env(int(SR*1.0),0.01,0.9)
    elif name=="riser": x=(noise(1.6,400,6000)*np.linspace(0,1,int(SR*1.6))**2+0.3*tone(220,1.6,slide=880)*np.linspace(0,1,int(SR*1.6)))
    elif name=="tick": x=tone(2000,0.05)*env(int(SR*0.05),0.001,0.04)
    elif name=="clock_tick": x=np.concatenate([tone(1500,0.04)*env(int(SR*0.04),0.001,0.03),np.zeros(int(SR*0.2)),tone(1200,0.04)*env(int(SR*0.04),0.001,0.03)])
    elif name=="glitch": x=np.concatenate([rng.choice([-0.7,0.7],int(SR*0.03))*rng.random() for _ in range(10)])
    elif name=="alert": x=np.concatenate([tone(880,0.15),np.zeros(int(SR*0.07)),tone(880,0.15)])*0.8
    elif name=="paper": x=noise(0.5,1500,8000)*env(int(SR*0.5),0.08,0.3)
    elif name=="shutter": x=np.concatenate([noise(0.03,2000,9000),np.zeros(int(SR*0.06)),noise(0.05,1500,7000)])
    elif name=="heartbeat": x=np.concatenate([tone(58,0.16)*env(int(SR*0.16),0.01,0.14),np.zeros(int(SR*0.14)),tone(52,0.2)*env(int(SR*0.2),0.01,0.18)])
    elif name=="impact": x=(tone(120,0.5,slide=45)+0.7*noise(0.5,None,1200))*env(int(SR*0.5),0.002,0.45)
    elif name=="swell": x=(tone(262,1.8)+tone(392,1.8)+tone(523,1.8))/3*env(int(SR*1.8),0.8,0.8)
    elif name=="type_click": x=noise(0.04,2500,9000)*env(int(SR*0.04),0.001,0.03)
    else: raise ValueError(f"unknown sfx {name}")
    return (x/np.max(np.abs(x)+1e-9)*0.9).astype(np.float32)

SFX_NAMES = ["whoosh","whoosh_low","pop","chime","boom","sub_drop","riser","tick",
 "clock_tick","glitch","alert","paper","shutter","heartbeat","impact","swell","type_click"]

MOODS = {  # chord roots (Hz), noise band, pulse bpm or 0
 "documentary-tension": ([110,130.8,164.8], (100,700), 60),
 "epic-cinematic": ([98,146.8,196,246.9], (60,500), 45),
 "tech-minimal": ([220,277.2,329.6], (800,3500), 120),
 "warm-editorial": ([174.6,220,261.6,329.6], (200,1200), 0),
 "mystery-ambient": ([87.3,130.8,155.6], (80,600), 40),
 "playful-upbeat": ([261.6,329.6,392,523.3], (500,3000), 132)}

def bed(mood, dur):
    if mood in ("none","",None): return np.zeros(int(SR*dur),dtype=np.float32)
    roots,(lo,hi),bpm = MOODS[mood]
    n=int(SR*dur); t=np.arange(n)/SR; x=np.zeros(n)
    for i,f in enumerate(roots):
        x += 0.16*np.sin(2*np.pi*f*t + 0.4*np.sin(2*np.pi*0.07*(i+1)*t))  # slow detune drift
        x += 0.05*np.sin(2*np.pi*f*2*t)
    x += 0.05*noise(dur,lo,hi)
    if bpm:
        beat = 60/bpm; pos = beat/2
        while pos < dur:
            i0=int(pos*SR); seg=tone(65,0.18,slide=45)*env(int(SR*0.18),0.005,0.16)*0.35
            x[i0:i0+len(seg)] += seg[:max(0,n-i0)]; pos += beat
    fade=min(int(SR*0.8),n//2); x[:fade]*=np.linspace(0,1,fade); x[-fade:]*=np.linspace(1,0,fade)
    return (x/np.max(np.abs(x)+1e-9)*0.8).astype(np.float32)

def write_wav(path, x):
    wavfile.write(str(path), SR, (np.clip(x,-1,1)*32767).astype(np.int16))

def clip_gain_db(path, target_db=-20.0):
    """Gain so a narration clip's active-speech RMS hits target_db.

    TTS clips vary several dB scene to scene; without this the QA
    narration-spread check fails and builders loop chasing dB they
    cannot control from script.json (found 2026-12-21, runs
    50771995021/50784545580). Silence windows are excluded so pauses
    do not drag the measurement down. Clamped to +-12 dB."""
    r = subprocess.run(["ffmpeg","-v","error","-i",str(path),"-ac","1",
                        "-ar","22050","-f","f32le","-"], capture_output=True)
    if r.returncode or len(r.stdout) < 4096: return 0.0
    x = np.frombuffer(r.stdout, dtype=np.float32).astype(float)
    w = 22050//4
    wins = [x[i:i+w] for i in range(0, len(x)-w+1, w)]
    levels = [20*np.log10(np.sqrt(np.mean(s*s))+1e-9) for s in wins]
    active = [l for l in levels if l > -50]
    if not active: return 0.0
    gain = target_db - float(np.median(active))
    return float(min(max(gain, -12.0), 12.0))

def master(vdir):
    tl = json.loads((vdir/"timeline.json").read_text(encoding="utf-8"))
    work = vdir/"_audio"; work.mkdir(exist_ok=True)
    total = tl["total_duration"]
    # voice track: place scene clips at exact starts via adelay+amix
    inputs, filters = [], []
    for i,sc in enumerate(tl["scenes"]):
        inputs += ["-i", str(vdir/sc["audio"])]
        ms = int(sc["start"]*1000)
        g = clip_gain_db(vdir/sc["audio"])
        print(f"voice scene {i}: gain {g:+.1f} dB")
        filters.append(f"[{i}:a]aresample={SR},volume={g:.2f}dB,adelay={ms}|{ms}[v{i}]")
    nv = len(tl["scenes"])
    filters.append("".join(f"[v{i}]" for i in range(nv))+
        f"amix=inputs={nv}:normalize=0,highpass=f=80,"
        "acompressor=threshold=-18dB:ratio=3:attack=8:release=180,"
        "equalizer=f=4500:t=q:w=1:g=2[voice]")
    bedf = work/"bed.wav"; write_wav(bedf, bed(tl.get("music_mood","none"), total))
    inputs += ["-i", str(bedf)]; bi = nv
    vol = tl.get("music_volume",0.18)
    filters.append(f"[{bi}:a]volume={vol}[bed]")
    # asplit: [voice] feeds both the sidechain and the final mix; without
    # it ffmpeg starves the main voice after the first clip (narration
    # "stopped after two sentences" in every video until 2026-12-21)
    filters.append("[voice]asplit=2[voice_main][voice_sc]")
    filters.append("[bed][voice_sc]sidechaincompress=threshold=0.02:ratio=8:attack=15:release=350[ducked]")
    sfx_labels = []
    for j,cue in enumerate(tl.get("sfx",[])):
        f = work/f"sfx_{j:02d}_{cue['name']}.wav"; write_wav(f, sfx(cue["name"]))
        inputs += ["-i", str(f)]; idx = nv+1+j
        v = min(max(cue.get("volume",0.3),0.05),0.6); ms=int(cue["at"]*1000)
        filters.append(f"[{idx}:a]volume={v},adelay={ms}|{ms}[s{j}]"); sfx_labels.append(f"[s{j}]")
    mix_in = "[voice_main][ducked]"+"".join(sfx_labels)
    filters.append(f"{mix_in}amix=inputs={2+len(sfx_labels)}:normalize=0,"
        f"apad=whole_dur={total},atrim=0:{total},"
        f"afade=t=out:st={max(total-0.35,0)}:d=0.35,"
        "loudnorm=I=-14:TP=-1.5:LRA=11[out]")
    cmd = ["ffmpeg","-y",*inputs,"-filter_complex",";".join(filters),
           "-map","[out]","-ar",str(SR),"-ac","2",str(work/"master.wav")]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode: print(r.stderr[-3000:]); return 1
    print(f"MASTER OK {work/'master.wav'} mood={tl.get('music_mood')} sfx={len(sfx_labels)}")
    return 0

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("video_dir",nargs="?")
    ap.add_argument("--sfx"); ap.add_argument("--bed"); ap.add_argument("--dur",type=float,default=5)
    ap.add_argument("--out")
    a=ap.parse_args()
    if a.sfx: write_wav(a.out, sfx(a.sfx)); print("sfx",a.sfx,"->",a.out); return 0
    if a.bed: write_wav(a.out, bed(a.bed,a.dur)); print("bed",a.bed,"->",a.out); return 0
    return master(Path(a.video_dir))

if __name__=="__main__": sys.exit(main())
