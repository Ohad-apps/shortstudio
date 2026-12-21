#!/usr/bin/env python3
"""Pass 3: deterministic Playwright renderer 1080x1920.
render_video.py <video_dir> [--fps 30] [--dump-frames] [--out file.mp4]
render_video.py <video_dir> --check-only --multi-sample --strict-spatial --timeout 45
Writes <video_dir>/out.mp4, thumbnail.png; check mode writes qa stills + qa_sheet.png."""
import argparse, functools, http.server, json, subprocess, sys, threading
from pathlib import Path

W,H = 1080,1920
FLAGS = ["--use-gl=angle","--use-angle=swiftshader-webgl","--enable-webgl",
         "--ignore-gpu-blocklist","--enable-unsafe-swiftshader","--no-sandbox"]

# DOM audit at each scene midpoint: literal HTML entities shown as text,
# clipped/overlapping text, tiny images, and solid overlay elements that
# persist across scenes (e.g. a prop appended to the stage, never hidden).
DOM_AUDIT_JS = r"""() => {
  const W=1080,H=1920;
  const effOp=e=>{let o=1;for(let n=e;n&&n!==document.body;n=n.parentElement){
    const s=getComputedStyle(n); if(s.display==='none'||s.visibility==='hidden')return 0;
    o*=parseFloat(s.opacity); if(o<=0.05)return 0;} return o;};
  const els=[...document.querySelectorAll('body *')].filter(e=>{
    const r=e.getBoundingClientRect(); return r.width>0&&r.height>0&&effOp(e)>0.05;});
  const directText=e=>[...e.childNodes].some(n=>n.nodeType===3&&n.textContent.trim());
  const cls=e=>String((e.className&&e.className.baseVal!==undefined)?e.className.baseVal:(e.className||'')).slice(0,40);
  const texts=els.filter(directText).map(e=>{const r=e.getBoundingClientRect();
    return {el:e,tag:e.tagName,id:e.id||'',cls:cls(e),
      text:(e.innerText||'').trim().replace(/\s+/g,' ').slice(0,80),
      x:r.x,y:r.y,w:r.width,h:r.height,fs:parseFloat(getComputedStyle(e).fontSize)||0};});
  const pub=t=>({tag:t.tag,id:t.id,cls:t.cls,text:t.text,
    rect:[t.x,t.y,t.w,t.h].map(v=>Math.round(v)),fs:Math.round(t.fs)});
  const entities=texts.filter(t=>/&(?:[a-zA-Z]+|#\d+);/.test(t.text)).map(pub);
  const clipped=texts.filter(t=>t.fs>=20&&(t.x<-2||t.y<-2||t.x+t.w>W+2||t.y+t.h>H+2)).map(pub);
  const overlaps=[];
  const big=texts.filter(t=>t.fs>=28);
  for(let i=0;i<big.length;i++)for(let j=i+1;j<big.length;j++){
    const a=big[i],b=big[j];
    if(a.el.contains(b.el)||b.el.contains(a.el))continue;
    const ix=Math.max(0,Math.min(a.x+a.w,b.x+b.w)-Math.max(a.x,b.x));
    const iy=Math.max(0,Math.min(a.y+a.h,b.y+b.h)-Math.max(a.y,b.y));
    const inter=ix*iy;
    if(inter>800&&inter>0.25*Math.min(a.w*a.h,b.w*b.h))
      overlaps.push({a:pub(a),b:pub(b),overlap_px:Math.round(inter)});}
  const images=els.filter(e=>e.tagName==='IMG').map(e=>{const r=e.getBoundingClientRect();
    return {src:(e.getAttribute('src')||'').slice(0,80),
      rect:[r.x,r.y,r.width,r.height].map(v=>Math.round(v)),
      area_frac:+(r.width*r.height/(W*H)).toFixed(4)};});
  const overlays=els.filter(e=>{
    if(['IMG','CANVAS','SVG','VIDEO'].includes(e.tagName)||directText(e))return false;
    const bg=getComputedStyle(e).backgroundColor;
    if(!bg||bg==='transparent'||bg==='rgba(0, 0, 0, 0)')return false;
    const r=e.getBoundingClientRect(),frac=r.width*r.height/(W*H);
    return frac>=0.003&&frac<=0.4&&((r.width>=40&&r.height>=80)||(r.width>=80&&r.height>=40))
      &&r.x+r.width>216&&r.x<864&&r.y+r.height>288&&r.y<1632;
  }).map(e=>{const r=e.getBoundingClientRect();
    const sig=[e.tagName,e.id||'',cls(e),Math.round(r.x/4),Math.round(r.y/4),
      Math.round(r.width/4),Math.round(r.height/4)].join('|');
    return {sig,tag:e.tagName,id:e.id||'',cls:cls(e),
      rect:[r.x,r.y,r.width,r.height].map(v=>Math.round(v))};});
  return {entities,clipped,overlaps,images,overlays};
}"""

def serve(root):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1",0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"

def open_page(pw, base, vdir_name, timeout):
    browser = pw.chromium.launch(args=FLAGS)
    page = browser.new_page(viewport={"width":W,"height":H}, device_scale_factor=1)
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type=="error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("requestfailed", lambda r: errors.append("reqfail "+r.url))
    page.goto(f"{base}/{vdir_name}/scene.html", timeout=timeout*1000)
    page.evaluate("document.fonts.ready.then(()=>true)")
    # NOTE: templates keep sceneReady=false until initTimeline runs, so the
    # sceneReady wait + broken-image check live in init_page(), after init.
    return browser, page, errors

def init_page(page, tl, timeout, errors):
    page.evaluate("(tl)=>window.initTimeline(tl)", tl)
    page.wait_for_function("window.sceneReady===true", timeout=timeout*1000)
    bad = page.evaluate("""[...document.images].filter(i=>!(i.complete&&i.naturalWidth>0)).map(i=>i.src)""")
    if bad: errors.append("broken images: "+",".join(bad))
    return page.evaluate("window.getStageDiagnostics ? window.getStageDiagnostics() : null")

def strict_spatial_errors(diag):
    """--strict-spatial validation; 2D mode unaffected."""
    import math
    if not diag or diag.get("mode") != "3d": return []
    errs=[]
    pitch=diag.get("cameraPitchDeg")
    if not isinstance(pitch,(int,float)) or not math.isfinite(pitch):
        errs.append(f"strict-spatial: cameraPitchDeg not finite: {pitch!r}")
    elif not -25 <= pitch <= 15:
        errs.append(f"strict-spatial: cameraPitchDeg {pitch} outside -25..+15")
    y=diag.get("heroScreenY")
    if not isinstance(y,(int,float)) or not math.isfinite(y) or not 0.12 <= y <= 0.68:
        errs.append(f"strict-spatial: heroScreenY {y!r} outside 0.12..0.68")
    for p in diag.get("props",[]):
        bbox=p.get("bbox") or []
        if not bbox or any(not isinstance(v,(int,float)) or not math.isfinite(v) for v in bbox):
            errs.append(f"strict-spatial: prop {p.get('name')} bbox not finite: {bbox!r}")
    return errs

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("video_dir")
    ap.add_argument("--fps",type=int); ap.add_argument("--out")
    ap.add_argument("--dump-frames",action="store_true")
    ap.add_argument("--check-only",action="store_true")
    ap.add_argument("--multi-sample",action="store_true")
    ap.add_argument("--strict-spatial",action="store_true")
    ap.add_argument("--timeout",type=int,default=45)
    ap.add_argument("--workers",type=int,default=4)
    a=ap.parse_args()
    vdir=Path(a.video_dir).resolve(); root=vdir.parent.parent  # repo root (fonts/ relative)
    tl=json.loads((vdir/"timeline.json").read_text(encoding="utf-8"))
    script=json.loads((vdir/"script.json").read_text(encoding="utf-8"))
    fps=a.fps or tl.get("fps",30); total=tl["total_duration"]
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("ERROR: playwright not installed (CI installs it)"); return 1
    srv,base=serve(root)
    rel=str(vdir.relative_to(root))
    with sync_playwright() as pw:
        browser,page,errors=open_page(pw,base,rel,a.timeout)
        diag=init_page(page,tl,a.timeout,errors)
        print("diagnostics:",json.dumps(diag)[:400])
        if a.strict_spatial:
            spatial=strict_spatial_errors(diag)
            if spatial:
                print("CHECK FAIL strict-spatial:",spatial)
                browser.close(); srv.shutdown(); return 1
        if a.check_only:
            qa=vdir/"_qa"; qa.mkdir(exist_ok=True); shots=[]; dom={}
            for sc in tl["scenes"]:
                times=[sc["start"]+0.05,(sc["start"]+sc["end"])/2,sc["end"]-0.05] if a.multi_sample else [(sc["start"]+sc["end"])/2]
                for k,t in enumerate(times):
                    page.evaluate("(t)=>window.setTime(t)",round(t,3))
                    p=qa/f"{sc['id']}_{k}.png"; page.screenshot(path=str(p))
                    shots.append((sc["id"],t,p))
                    if k==len(times)//2:
                        try: dom[sc["id"]]=page.evaluate(DOM_AUDIT_JS)
                        except Exception as e: dom[sc["id"]]={"audit_error":str(e)[:300]}
            # solid overlay stuck at the same rect across many scenes = defect
            from collections import Counter
            sig_scenes={}
            for sid,d in dom.items():
                for o in d.get("overlays",[]): sig_scenes.setdefault(o["sig"],set()).add(sid)
            need=max(3,(len(tl["scenes"])+1)//2)
            persistent=[{"sig":s,"scenes":sorted(v)} for s,v in sig_scenes.items()
                        if len(v)>=need]
            (qa/"dom_report.json").write_text(json.dumps(
                {"scenes":dom,"persistent_overlays":persistent},indent=1),encoding="utf-8")
            print(f"DOM audit: persistent_overlays={len(persistent)}")
            from PIL import Image, ImageDraw
            cols=3; tw,th=270,480
            rows=(len(shots)+cols-1)//cols
            sheet=Image.new("RGB",(cols*tw,rows*(th+28)),(20,20,20)); d=ImageDraw.Draw(sheet)
            for i,(sid,t,p) in enumerate(shots):
                im=Image.open(p).resize((tw,th)); x,y=(i%cols)*tw,(i//cols)*(th+28)
                sheet.paste(im,(x,y+28)); d.text((x+6,y+6),f"{sid} t={t:.2f}",fill=(255,255,0))
            sheet.save(vdir/"qa_sheet.png")
            browser.close(); srv.shutdown()
            if errors: print("CHECK FAIL:",errors[:5]); return 1
            print(f"CHECK OK shots={len(shots)} qa_sheet.png"); return 0
        out=Path(a.out) if a.out else vdir/"out.mp4"
        master=vdir/"_audio"/"master.wav"
        nframes=int(total*fps)
        thumb_t=float(script.get("thumb_time",min(0.8,total/2)))
        workers=max(1,min(a.workers,8))
        if a.dump_frames: workers=1
        segdir=vdir/"_segments"; segdir.mkdir(exist_ok=True)
        bounds=[(round(i*nframes/workers),round((i+1)*nframes/workers)) for i in range(workers)]
        seg_errors=[]
        def render_range(idx,start,end):
            seg=segdir/f"seg{idx}.mp4"
            if a.dump_frames:
                fd=vdir/"_frames"; fd.mkdir(exist_ok=True)
                with sync_playwright() as pw2:
                    b2,pg2,e2=open_page(pw2,base,rel,a.timeout)
                    init_page(pg2,tl,a.timeout,e2)
                    for i in range(start,end):
                        t=i/fps; pg2.evaluate("(t)=>window.setTime(t)",t)
                        pg2.screenshot(path=str(fd/f"{i:05d}.png"))
                        if abs(t-thumb_t)<1/(2*fps):
                            pg2.screenshot(path=str(vdir/"thumbnail.png"))
                    b2.close()
                seg_errors.extend(e2); return None
            cmd=["ffmpeg","-y","-f","image2pipe","-framerate",str(fps),"-i","-",
                 "-an","-c:v","libx264","-pix_fmt","yuv420p","-crf","18",
                 "-preset","veryfast",str(seg)]
            proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=subprocess.PIPE)
            with sync_playwright() as pw2:
                b2,pg2,e2=open_page(pw2,base,rel,a.timeout)
                init_page(pg2,tl,a.timeout,e2)
                for i in range(start,end):
                    t=i/fps; pg2.evaluate("(t)=>window.setTime(t)",t)
                    jpg=pg2.screenshot(type="jpeg",quality=92)
                    if abs(t-thumb_t)<1/(2*fps):
                        pg2.screenshot(path=str(vdir/"thumbnail.png"))
                    proc.stdin.write(jpg)
                b2.close()
            seg_errors.extend(e2)
            proc.stdin.close(); err=proc.stderr.read().decode(errors="replace")
            if proc.wait(): raise RuntimeError(f"segment {idx} ffmpeg: "+err[-800:])
            return seg
        browser.close()
        import concurrent.futures as cf
        with cf.ThreadPoolExecutor(max_workers=workers) as ex:
            futs=[ex.submit(render_range,i,st,en) for i,(st,en) in enumerate(bounds) if en>st]
            segs=[f.result() for f in futs]
        srv.shutdown()
        errors.extend(seg_errors)
        if a.dump_frames:
            r=subprocess.run(["ffmpeg","-y","-framerate",str(fps),"-i",str(vdir/"_frames"/"%05d.png"),
                "-i",str(master),"-c:v","libx264","-pix_fmt","yuv420p","-crf","18",
                "-preset","veryfast","-c:a","aac","-b:a","192k","-shortest",
                "-movflags","+faststart",str(out)],capture_output=True,text=True)
        else:
            lst=segdir/"list.txt"
            lst.write_text("".join(f"file '{s.name}'\n" for s in segs))
            r=subprocess.run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(lst),
                "-i",str(master),"-c:v","copy","-c:a","aac","-b:a","192k","-shortest",
                "-movflags","+faststart",str(out)],capture_output=True,text=True)
        if r.returncode: print(r.stderr[-2500:]); return 1
        if errors: print("WARNING console errors:",errors[:5])
        print(f"RENDER OK {out} frames={nframes} fps={fps} dur={total}")
        return 0

if __name__=="__main__": sys.exit(main())
