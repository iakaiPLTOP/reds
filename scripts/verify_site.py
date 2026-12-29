#!/usr/bin/env python3
"""Validate emitted HTML links/assets, UTF-8 and absence of SSI directives."""
from __future__ import annotations
import argparse
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit, unquote

ROOT=Path(__file__).resolve().parents[1]
class References(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links=[]
        self.ssi=[]
    def handle_starttag(self, tag, attributes):
        self.links.extend((tag,k,v) for k,v in attributes if k in {"href","src","action","data","background","poster","cite","longdesc"} and v)
    def handle_comment(self,text):
        if text.lstrip().startswith("#"):
            self.ssi.append(text)

def verify(directory, report):
    errors=[]
    count=0
    pages=report["pages"]
    expected=set(pages.values()) | set(report["public_assets"]) | {".nojekyll"}
    observed={p.relative_to(directory).as_posix() for p in directory.rglob("*") if p.is_file()}
    for extra in sorted(observed-expected):
        errors.append(f"Unexpected published file: {extra}")
    for absent in sorted(expected-observed):
        errors.append(f"Missing generated file: {absent}")
    for page in pages.values():
        base=directory/page
        if not base.is_file(): continue
        r=References()
        r.feed(base.read_bytes().decode("utf-8"))
        if r.ssi:errors.append(f"Unexpanded SSI: {page}")
        for tag, attr, url in r.links:
            if url.startswith("#"):continue
            try:
                u=urlsplit(url)
            except ValueError:
                continue
            if u.scheme or u.netloc or not u.path:continue
            # Project site is served under /reds/; absolute local paths aren't portable.
            if u.path.startswith("/"):
                errors.append(f"Root-relative link: {page} -> {url}")
                continue
            target=(base.parent/unquote(u.path)).resolve()
            if target.is_dir():target=target/"index.html"
            if not target.is_relative_to(directory.resolve()) or not target.is_file():
                errors.append(f"Broken generated link: {page} -> {url}")
            count+=1
    if errors: raise SystemExit("\n".join(errors))
    print(f"Verified {len(pages)} HTML pages, {count} local link occurrences, {len(expected)} emitted files.")
    print("External URLs and fragment anchors are not network/anchor tested.")
    print(f"{len(report['missing_local_references'])} known missing source references retained as old-server URLs.")

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=ROOT/"dist")
    parser.add_argument("--report",type=Path,default=ROOT/"build_report.json")
    args=parser.parse_args()
    verify(args.output.resolve(),json.loads(args.report.read_text(encoding="utf-8")))
