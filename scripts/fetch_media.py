#!/usr/bin/env python3
"""Keyless public-domain media fetcher with hygiene checks.
--source commons|nasa|met|artic|openverse --query X --count N --slug S [--clean]
Saves to videos/<slug>/assets/media/ (or --out DIR) + manifest.json. No hotlinking."""
import argparse, hashlib, io, json, re, shutil, sys, urllib.parse, urllib.request
from pathlib import Path
from PIL import Image

UA={"User-Agent":"ShortsStudio/1.0 (github Ohad-apps/shortstudio)"}
def get_json(url):
    req=urllib.request.Request(url,headers=UA)
    return json.loads(urllib.request.urlopen(req,timeout=30).read())

def candidates(source, query, count):
    q=urllib.parse.quote(query); out=[]
    if source=="commons":
        d=get_json(f"https://commons.wikimedia.org/w/api.php?action=query&generator=search"
          f"&gsrsearch={q}%20filetype:bitmap&gsrnamespace=6&gsrlimit={count*3}"
          "&prop=imageinfo&iiprop=url|size|extmetadata&iiurlwidth=2160&format=json")
        for p in (d.get("query",{}).get("pages") or {}).values():
            ii=(p.get("imageinfo") or [{}])[0]; md=ii.get("extmetadata") or {}
            lic=(md.get("LicenseShortName") or {}).get("value","")
            # free/commercial-safe only: public domain, CC0, CC BY / BY-SA (no NC/ND)
            if not re.search(r"public domain|cc0|cc by(?!-nc|-nd)",lic,re.I): continue
            if re.search(r"-nc|-nd|noncommercial|no derivatives",lic,re.I): continue
            out.append({"url":ii.get("thumburl") or ii.get("url"),"title":p.get("title",""),
              "author":re.sub("<[^>]+>","",(md.get("Artist") or {}).get("value","")),
              "license":lic,"page":ii.get("descriptionurl","")})
    elif source=="nasa":
        d=get_json(f"https://images-api.nasa.gov/search?q={q}&media_type=image&page_size={count*3}")
        for it in d.get("collection",{}).get("items",[]):
            links=it.get("links") or []; data=(it.get("data") or [{}])[0]
            if links: out.append({"url":links[0]["href"],"title":data.get("title",""),
              "author":"NASA","license":"Public domain (NASA)","page":data.get("nasa_id","")})
    elif source=="met":
        d=get_json(f"https://collectionapi.metmuseum.org/public/collection/v1.1/search?q={q}&hasImages=true&offset=0&limit={count*3}")
        for oid in (d.get("objectIDs") or [])[:count*3]:
            o=get_json(f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{oid}")
            if o.get("isPublicDomain") and o.get("primaryImage"):
                out.append({"url":o["primaryImage"],"title":o.get("title",""),
                  "author":o.get("artistDisplayName",""),"license":"CC0 (Met Open Access)",
                  "page":o.get("objectURL","")})
    elif source=="artic":
        d=get_json(f"https://api.artic.edu/api/v1/artworks/search?q={q}&limit={count*3}"
                   "&fields=id,title,image_id,is_public_domain,artist_title")
        for a in d.get("data",[]):
            if a.get("is_public_domain") and a.get("image_id"):
                out.append({"url":f"https://www.artic.edu/iiif/2/{a['image_id']}/full/1686,/0/default.jpg",
                  "title":a.get("title",""),"author":a.get("artist_title",""),
                  "license":"CC0 (Art Institute of Chicago)","page":f"https://www.artic.edu/artworks/{a['id']}"})
    elif source=="openverse":
        d=get_json(f"https://api.openverse.org/v1/images/?q={q}&license=cc0,pdm&page_size={count*3}")
        for r in d.get("results",[]):
            out.append({"url":r.get("url"),"title":r.get("title",""),
              "author":r.get("creator",""),"license":r.get("license","cc0"),
              "page":r.get("foreign_landing_url","")})
    return [c for c in out if c.get("url")]

def fetch(source, query, count, outdir, clean=False):
    outdir=Path(outdir)
    if clean and outdir.exists(): shutil.rmtree(outdir)
    outdir.mkdir(parents=True,exist_ok=True)
    manifest_p=outdir/"manifest.json"
    manifest=json.loads(manifest_p.read_text()) if manifest_p.exists() else []
    seen={m["url"] for m in manifest}; hashes=set(); saved=0
    for c in candidates(source,query,count):
        if saved>=count: break
        if c["url"] in seen: continue
        try:
            req=urllib.request.Request(c["url"],headers=UA)
            with urllib.request.urlopen(req,timeout=45) as r:
                ctype=r.headers.get_content_type(); data=r.read()
            if not ctype.startswith("image/"): continue
            im=Image.open(io.BytesIO(data)); im.verify()
            im=Image.open(io.BytesIO(data)).convert("RGB")
        except Exception as e:
            print("skip",c["url"][:80],e); continue
        if max(im.size)<800: print("skip small",im.size,c["title"][:50]); continue
        h=hashlib.md5(im.resize((16,16)).tobytes()).hexdigest()
        if h in hashes: continue
        hashes.add(h)
        if max(im.size)>2160: im.thumbnail((2160,2160))
        name=re.sub(r"[^a-z0-9]+","-",c["title"].lower()).strip("-")[:50] or "image"
        fn=f"{source}-{name}-{h[:6]}.jpg"; im.save(outdir/fn,quality=88)
        manifest.append({"filename":fn,"source":source,"title":c["title"],
          "author":c["author"],"license":c["license"],
          "attribution_required":bool(re.search(r"cc[ -]by",c["license"],re.I))
            and "cc0" not in c["license"].lower(),
          "url":c["url"],"page":c.get("page",""),
          "width":im.size[0],"height":im.size[1],
          "aspect":round(im.size[0]/im.size[1],3)})
        seen.add(c["url"]); saved+=1; print("saved",fn,im.size)
    manifest_p.write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
    print(f"FETCH {source} saved={saved}/{count} -> {outdir}")
    return 0 if saved else 1

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--source",default="commons",
      choices=["commons","nasa","met","artic","openverse"])
    ap.add_argument("--query",required=True); ap.add_argument("--count",type=int,default=4)
    ap.add_argument("--slug"); ap.add_argument("--out"); ap.add_argument("--clean",action="store_true")
    a=ap.parse_args()
    out=a.out or f"videos/{a.slug}/assets/media"
    return fetch(a.source,a.query,a.count,out,a.clean)

if __name__=="__main__": sys.exit(main())
