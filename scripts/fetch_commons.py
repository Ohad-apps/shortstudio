#!/usr/bin/env python3
"""Wikimedia Commons fetcher (label `commons`): --query --count --slug [--clean]
Saves to videos/<slug>/assets/commons/ + manifest.json."""
import argparse, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from fetch_media import fetch

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--query",required=True); ap.add_argument("--count",type=int,default=4)
    ap.add_argument("--slug",required=True); ap.add_argument("--clean",action="store_true")
    a=ap.parse_args()
    return fetch("commons",a.query,a.count,f"videos/{a.slug}/assets/commons",a.clean)

if __name__=="__main__": sys.exit(main())
