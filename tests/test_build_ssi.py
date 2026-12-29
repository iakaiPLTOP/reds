import tempfile
import unittest
from pathlib import Path
from scripts.build_ssi import Builder, SSI, page_output, safe_rel
from scripts.verify_site import verify

class BuildTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.src=self.root/"src"
        self.src.mkdir()
        self.dist=self.root/"dist"
        self.dist.mkdir()
    def put(self,p,text):
        t=self.src/p
        t.parent.mkdir(parents=True,exist_ok=True)
        if isinstance(text,bytes):t.write_bytes(text)
        else:t.write_text(text,encoding="utf-8")
    def test_nested_include_and_links(self):
        self.put("index.html", '<!DOCTYPE html><a href="papers/index.shtml#top">論文</a><a href="../dds/index.html">DDS</a>')
        self.put("papers/index.shtml",'<meta http-equiv="Content-Type" content="text/html; charset=iso-8859-1"><p id="top">論文</p><!--#include file="years/2027.html" --><a href="http://phys.iina.kumamoto-u.ac.jp/reds/index.html">Top</a>')
        self.put("papers/years/2027.html",'<p>2027</p><!--#include file="nested.html" -->')
        self.put("papers/years/nested.html",'<img SRC="../img/photo.png">')
        self.put("img/photo.png",b"asset bytes")
        self.put("papers/index.html","stale file, must never win")
        b=Builder(self.src,["index.html","papers/index.shtml"],self.dist)
        r=b.build()
        verify(self.dist,r)
        p=(self.dist/"papers/index.html").read_text(encoding="utf-8")
        self.assertIn("2027",p)
        self.assertIn("charset=utf-8",p)
        self.assertIn('href="../index.html"',p)
        self.assertNotIn("stale file",p)
        self.assertFalse(SSI.search(p))
        self.assertEqual(r["ssi_includes_per_page"]["papers/index.shtml"],2)
        self.assertEqual((self.dist/"img/photo.png").read_bytes(),b"asset bytes")
        self.assertIn("papers/index.html#top",(self.dist/"index.html").read_text())
        self.assertIn("http://phys.iina.kumamoto-u.ac.jp/dds/index.html",(self.dist/"index.html").read_text())
        self.assertFalse((self.dist/"papers/index.shtml").exists())
        self.assertFalse((self.dist/"papers/years/2027.html").exists())
    def test_missing_include_fails(self):
        self.put("index.html",'<!--#include file="missing.html" -->')
        with self.assertRaises(FileNotFoundError):
            Builder(self.src,["index.html"],self.dist).build()
    def test_cycle_fails(self):
        self.put("index.html",'<!--#include file="other.html" -->')
        self.put("other.html",'<!--#include file="index.html" -->')
        with self.assertRaisesRegex(ValueError,"cycle"):
            Builder(self.src,["index.html"],self.dist).build()
    def test_unsupported_directive_fails(self):
        self.put("index.html",'<!--#exec cmd="never execute" -->')
        with self.assertRaisesRegex(ValueError,"Unsupported"):
            Builder(self.src,["index.html"],self.dist).build()
    def test_virtual_include(self):
        self.put("index.html",'<!--#include virtual="/reds/fragments/a.html" -->')
        self.put("fragments/a.html","OK")
        Builder(self.src,["index.html"],self.dist).build()
        self.assertEqual((self.dist/"index.html").read_text(),"OK")
    def test_missing_href_and_archive_not_published(self):
        self.put("index.html",'<a href="KSR/a.pdf">missing</a>')
        self.put("backup.html","do not publish")
        r=Builder(self.src,["index.html"],self.dist).build()
        self.assertIn("http://phys.iina.kumamoto-u.ac.jp/reds/KSR/a.pdf",(self.dist/"index.html").read_text())
        self.assertEqual(len(r["missing_local_references"]),1)
        self.assertFalse((self.dist/"backup.html").exists())
    def test_reject_output_collision(self):
        with self.assertRaisesRegex(ValueError,"same output"):
            Builder(self.src,["index.html","index.shtml"],self.dist)
    def test_unsafe_path(self):
        for p in ("../secret","/outside","a/../../b"):
            with self.assertRaises(ValueError):safe_rel(p)
        self.assertEqual(page_output("papers/index.shtml"),"papers/index.html")
if __name__=="__main__":unittest.main()
