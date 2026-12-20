#!/usr/bin/env python3
"""Download open-license fonts (OFL) from Google Fonts into fonts/ as woff2.
Run once in CI, cached by Actions. Local @font-face in fonts.css; if a file is
missing the browser falls back to system fonts (QA warns via fonts.ready check)."""
import re, sys, urllib.request
from pathlib import Path
FAMILIES = {"Heebo":"Heebo:wght@400;700;800","Rubik":"Rubik:wght@400;700;800",
 "Assistant":"Assistant:wght@400;700;800","SecularOne":"Secular+One",
 "Inter":"Inter:wght@400;700;800","SpaceGrotesk":"Space+Grotesk:wght@400;700",
 "JetBrainsMono":"JetBrains+Mono:wght@400;700"}
UA={"User-Agent":"Mozilla/5.0 Chrome/120 Safari/537.36"}
def main():
    here=Path(__file__).parent; ok=0
    for name,fam in FAMILIES.items():
        dest=here/f"{name}.woff2"
        if dest.exists() and dest.stat().st_size>5000: ok+=1; continue
        try:
            css=urllib.request.urlopen(urllib.request.Request(
              f"https://fonts.googleapis.com/css2?family={fam}&display=swap",headers=UA),
              timeout=30).read().decode()
            urls=re.findall(r"url\((https://[^)]+\.woff2)\)",css)
            if not urls: raise RuntimeError("no woff2 in css")
            data=urllib.request.urlopen(urllib.request.Request(urls[-1],headers=UA),timeout=30).read()
            dest.write_bytes(data); ok+=1; print("font",name,len(data))
        except Exception as e: print("font FAIL",name,e)
    print(f"fonts ready {ok}/{len(FAMILIES)}")
    return 0 if ok>=4 else 1
if __name__=="__main__": sys.exit(main())
