#!/usr/bin/env python3
"""Build the REDS static website from the original Apache SSI files.

Standard library only. No network calls. Only entry pages listed in pages.json
and referenced public assets are emitted; include fragments are not standalone
pages. Unsupported SSI directives, missing includes and cycles fail the build.
"""
from __future__ import annotations

import argparse
import html
import json
import posixpath
import re
import shutil
import sys
import tempfile
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import quote, unquote, urljoin, urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parents[1]
OLD_BASE = "http://phys.iina.kumamoto-u.ac.jp/reds/"
OLD_HOST = urlsplit(OLD_BASE).hostname
OLD_PREFIX = urlsplit(OLD_BASE).path
SSI = re.compile(r"<!--\s*#\s*(.*?)-->", re.I | re.S)
INCLUDE = re.compile(r"""include\s+(file|virtual)\s*=\s*(["'])(.*?)\2\s*""", re.I | re.S)
CHARSET = re.compile(r"""(charset\s*=\s*["']?\s*)[\w.-]+""", re.I)
ATTR = re.compile(r"""([^\s=<>/]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?""")
CSS_URL = re.compile(r"""url\(\s*(?:"([^"]*)"|'([^']*)'|([^)'"]*))\s*\)""", re.I)
URL_ATTRS = {"href", "src", "action", "data", "background", "poster", "cite", "longdesc"}
PUBLIC_ASSETS = {".css", ".js", ".mjs", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".ico", ".pdf", ".txt", ".woff", ".woff2", ".ttf", ".mp4", ".webm", ".mp3", ".ogg"}


def safe_rel(value: str) -> str:
    p = PurePosixPath(value)
    if not value or p.is_absolute() or ".." in p.parts or "\\" in value or p.as_posix() in (".", ""):
        raise ValueError(f"Unsafe path: {value!r}")
    return p.as_posix()


def page_output(path: str) -> str:
    return path[:-6] + ".html" if path.lower().endswith(".shtml") else path


def utf8_text(path: Path) -> str:
    data = path.read_bytes()
    # All 14 current pages and their includes validate as UTF-8 (English
    # legacy HTML may declare ISO-8859-1 despite its actual UTF-8/ASCII bytes).
    # Decode UTF-8 first; never silently replace bad bytes.
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        declared = re.search(rb"charset\s*=\s*[\"']?\s*([\w.-]+)", data, re.I)
        if declared:
            return data.decode(declared[1].decode("ascii"))
        raise ValueError(f"Not UTF-8 and no charset specified: {path}")


class LinkEditor(HTMLParser):
    """Change URL attributes in actual start tags, preserving all other markup."""
    def __init__(self, text, change):
        super().__init__(convert_charrefs=False)
        self.text = text
        self.change = change
        self.starts = [0] + [m.end() for m in re.finditer("\n", text)]
        self.patches = []

    def handle_starttag(self, tag, attrs):
        raw = self.get_starttag_text()
        line, col = self.getpos()
        offset = self.starts[line-1] + col
        start = re.match(r"<\s*[^\s/>]+", raw).end()
        for m in ATTR.finditer(raw, start):
            name = m[1].lower()
            group = next((g for g in (2,3,4) if m[g] is not None), None)
            if group is None or name not in URL_ATTRS:
                continue
            value = html.unescape(m[group])
            new = self.change(value, tag, name)
            if new != value:
                new = html.escape(new, quote=True)
                if group == 4:
                    new = '"' + new + '"'
                a,b = m.span(group)
                self.patches.append((offset+a, offset+b, new))

    handle_startendtag = handle_starttag

    def result(self):
        self.feed(self.text)
        self.close()
        out = self.text
        for a,b,replacement in reversed(self.patches):
            out = out[:a]+replacement+out[b:]
        return out


class Builder:
    def __init__(self, src: Path, pages: list[str], out: Path):
        self.src = src.resolve()
        self.out = out
        self.pages = [safe_rel(p) for p in pages]
        self.mapping = {p: page_output(p) for p in self.pages}
        if len(set(self.mapping.values())) != len(self.pages):
            raise ValueError("Two configured source pages have the same output path")
        if "index.html" not in self.mapping.values():
            raise ValueError("A root index.html entry is required")
        self.reverse = {v:k for k,v in self.mapping.items()}
        self.used = set()
        self.included = set()
        self.assets = set()
        self.missing = set()
        self.outside = set()
        self.rewrites = Counter()
        self.ssi_counts = Counter()
        self.asset_queue = []

    def file(self, rel: str) -> Path:
        rel = safe_rel(rel)
        p = (self.src / rel).resolve()
        if not p.is_relative_to(self.src):
            raise ValueError(f"Source path leaves src/: {rel}")
        return p

    def expand(self, rel: str, entry: str, stack=()) -> str:
        if rel in stack:
            raise ValueError("SSI include cycle: " + " -> ".join((*stack, rel)))
        if not self.file(rel).is_file():
            raise FileNotFoundError(f"Missing SSI source: {rel} (included from {stack})")
        self.used.add(rel)
        text = utf8_text(self.file(rel))
        def replace(m):
            d = INCLUDE.fullmatch(m[1].strip())
            if not d:
                raise ValueError(f"Unsupported SSI directive in {rel}: {m[1]!r}")
            kind, _, ref = d.groups()
            if kind.lower() == "file":
                if ref.startswith("/") or urlsplit(ref).scheme or ".." in PurePosixPath(ref).parts:
                    raise ValueError(f"Invalid SSI file include in {rel}: {ref}")
                target = posixpath.join(posixpath.dirname(rel), ref)
            else:
                u = urlsplit(urljoin(OLD_BASE + rel, ref))
                if u.hostname != OLD_HOST or not u.path.startswith(OLD_PREFIX) or u.query or u.fragment:
                    raise ValueError(f"SSI virtual include outside source tree: {ref}")
                target = unquote(u.path[len(OLD_PREFIX):])
            target = safe_rel(target)
            self.ssi_counts[entry] += 1
            self.included.add(target)
            return self.expand(target, entry, (*stack,rel))
        return SSI.sub(replace,text)

    def rewrite(self, value: str, source: str, output: str, tag: str, attr: str) -> str:
        value = value.strip()
        if not value or value.startswith("#"):
            return value
        try:
            u = urlsplit(urljoin(OLD_BASE + quote(source,safe="/"), value))
        except ValueError:
            return value
        if u.scheme not in ("http","https") or u.hostname != OLD_HOST:
            return value
        if not u.path.startswith(OLD_PREFIX):
            absolute = u.geturl()
            self.outside.add((source, value, absolute))
            if not urlsplit(value).scheme and not value.startswith("//"):
                self.rewrites["outside_relative_to_absolute"] += 1
                return absolute
            return value
        target = unquote(u.path[len(OLD_PREFIX):])
        if not target or target.endswith("/"):
            target += "index.html"
        try:
            target = safe_rel(target)
        except ValueError:
            self.missing.add((source,value,"unsafe target"))
            return value
        actual = self.mapping.get(target)
        if actual is None and target in self.reverse:
            # E.g. canonical papers/index.html should use the current .shtml.
            actual = target
        if actual is None and self.file(target).is_file() and Path(target).suffix.lower() in PUBLIC_ASSETS:
            actual = target
            if target not in self.assets:
                self.assets.add(target)
                self.asset_queue.append(target)
                self.used.add(target)
        if actual is None:
            self.missing.add((source,value,target))
            # Preserve the original destination for absent/disallowed files.
            self.rewrites["missing_to_old_url"] += 1
            return u.geturl()
        rel = posixpath.relpath(actual,posixpath.dirname(output) or ".")
        new = urlunsplit(("", "", quote(rel,safe="/-._~"), u.query,u.fragment))
        if value != new:
            self.rewrites["local_links"] += 1
        return new

    def write(self, rel: str, text: str):
        path = self.out / safe_rel(rel)
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(text.encode("utf-8"))

    def build(self):
        for source, output in self.mapping.items():
            text = self.expand(source,source)
            text = CHARSET.sub(r"\g<1>utf-8",text)
            text = LinkEditor(text,lambda v,t,a:self.rewrite(v,source,output,t,a)).result()
            if SSI.search(text):
                raise ValueError(f"SSI remains after expansion: {source}")
            self.write(output,text)
        # The current CSS has no url() links. Future relative CSS assets work
        # as well; the queue supports dependencies added while processing CSS.
        for asset in self.asset_queue:
            if Path(asset).suffix.lower() == ".css":
                text = utf8_text(self.file(asset))
                def sub(m):
                    raw = next(g for g in m.groups() if g is not None).strip()
                    new = self.rewrite(raw,asset,asset,"css","url")
                    return m[0] if new == raw else 'url("' + new.replace('"','%22') + '")'
                self.write(asset,CSS_URL.sub(sub,text))
            else:
                out = self.out / asset
                out.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(self.file(asset),out)
        (self.out / ".nojekyll").touch()
        report = {
            "pages":self.mapping, "ssi_includes_per_page":dict(self.ssi_counts),
            "include_fragments":sorted(self.included), "public_assets":sorted(self.assets),
            "source_files_used":sorted(self.used), "link_rewrites":dict(self.rewrites),
            "missing_local_references":[{"page":p,"link":v,"target":t} for p,v,t in sorted(self.missing)],
            "same_host_outside_reds":[{"page":p,"link":v,"destination":u} for p,v,u in sorted(self.outside)],
        }
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--src",type=Path,default=ROOT/"src")
    parser.add_argument("--pages",type=Path,default=ROOT/"pages.json")
    parser.add_argument("--output",type=Path,default=ROOT/"dist")
    parser.add_argument("--report",type=Path,default=ROOT/"build_report.json")
    parser.add_argument("--strict-links",action="store_true",help="Fail if source has missing local references.")
    args=parser.parse_args()
    out=args.output.resolve()
    src=args.src.resolve()
    if out == src or out in src.parents or src in out.parents or out == ROOT or out in ROOT.parents:
        parser.error("Output must be separate from the source and repository.")
    if out.exists() and (not out.is_dir() or (any(out.iterdir()) and not (out / ".nojekyll").is_file())):
        parser.error("Refusing to replace a nonempty directory without the generated .nojekyll marker.")
    pages=json.loads(args.pages.read_text(encoding="utf-8"))
    if not isinstance(pages,list) or not all(isinstance(p,str) for p in pages):
        parser.error("pages.json must be a JSON array of source paths.")
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".reds-build-",dir=out.parent) as tmp:
        staging=Path(tmp)/"site"
        staging.mkdir()
        report=Builder(src,pages,staging).build()
        args.report.parent.mkdir(parents=True,exist_ok=True)
        args.report.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        if args.strict_links and report["missing_local_references"]:
            sys.exit("ERROR: missing local references; inspect build_report.json")
        if out.exists():
            shutil.rmtree(out)
        shutil.move(staging,out)
    print(f"Built {len(report['pages'])} pages, {sum(report['ssi_includes_per_page'].values())} SSI includes, "
          f"{len(report['public_assets'])} assets.")
    for row in report["missing_local_references"]:
        print(f"WARNING: {row['page']}: {row['link']} (not in published tree; old URL retained)")
    print(f"Output: {out}\nReport: {args.report.resolve()}")


if __name__ == "__main__":
    main()
