#!/usr/bin/env python3
"""Verify that published pages, WebMCP citations and Office files line up."""
import json
import re
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree
from zipfile import ZipFile

from import_plan import ROOT, SOURCES

DIST = ROOT / "dist"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


class PublicHtml(HTMLParser):
    def __init__(self, name):
        super().__init__()
        self.ids = set()
        self.resources = []
        self.feed((DIST / name).read_text())

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        key = {"a": "href", "img": "src"}.get(tag)
        if key and key in attrs:
            self.resources.append(attrs[key])


def xml_text(archive, path, tag):
    return "".join(node.text or "" for node in ElementTree.fromstring(archive.read(path)).iter(tag))


def main():
    rows = json.loads((ROOT / "manuscript/index.json").read_text())
    manifest = json.loads((DIST / "assets/webmcp-content.json").read_text())
    pages = {page["url"]: page for page in manifest["pages"]}
    assert manifest["features"]["find_passages"]
    home = (DIST / "index.html").read_text()
    assert 'data-webmcp-content="./assets/webmcp-content.json"' in home
    assert 'data-webmcp-tools="read_page find_passages"' in home
    expected = {f"{kind}-{n:03}.html" for kind, _, _, _, count in SOURCES for n in range(1, count+1)}
    assert {row["file"] + ".html" for row in rows} == expected
    count = 0
    reader = pages["plan.html"]
    reader_html = PublicHtml("plan.html")
    assert (DIST / "plan.html").read_text().count(">原典を確認</summary>") == 43
    for row in rows:
        name = row["file"] + ".html"
        page = pages[name]
        html = PublicHtml(name)
        assert row["reference"] in html.resources, name
        passages = page.get("passages", [])
        if row["kind"] == "plan" and row["page"] >= 5:
            assert not passages, name
            passages = [item for item in reader["passages"] if item["id"].startswith(row["file"] + "/")]
            html = reader_html
        assert bool(passages) == (not row["toc"]), name
        for passage in passages:
            assert passage["sources"][0]["resource"] == row["reference"], name
            assert not passage.get("section") or passage["section"] in html.ids, name
            assert not re.search(r":::only\[|:::exclude\[", passage["text"]), name
            count += 1
    html_pages = {path.name: PublicHtml(path.name) for path in DIST.glob("*.html")}
    for source, html in html_pages.items():
        for link in html.resources:
            url = urlsplit(link)
            if url.netloc or url.scheme:
                continue
            path = unquote(url.path.lstrip("/")) or source
            assert (DIST / path).exists(), (source, link)
            if url.fragment and path in html_pages:
                assert unquote(url.fragment) in html_pages[path].ids, (source, link)
    for name in html_pages:
        page_html = (DIST / name).read_text()
        assert 'class="dads-heading' in page_html, name
        assert 'class="dads-button' in page_html, name
    assert (DIST / "media/dads/LICENSE").is_file()
    assert (DIST / "media/dads/fonts/noto-sans-jp/index.css").is_file()
    office = DIST / "media/downloads"
    with ZipFile(office / "pp2026.docx") as word:
        assert word.testzip() is None
        document = xml_text(word, "word/document.xml", W + "t")
        assert all(row["title"] in document for row in rows)
        assert len([name for name in word.namelist() if name.startswith("word/media/")]) == 5
    with ZipFile(office / "pp2026.pptx") as slides:
        assert slides.testzip() is None
        slide_names = [name for name in slides.namelist() if re.fullmatch(r"ppt/slides/slide[0-9]+.xml", name)]
        assert len(slide_names) == 9
        assert not any(re.fullmatch(r"ppt/notesSlides/notesSlide[0-9]+.xml", name) for name in slides.namelist())
        assert "概要版" in xml_text(slides, "ppt/slides/slide1.xml", A + "t")
    print(f"{len(expected)} cited source pages, {count} passages, and 9 overview slides")


if __name__ == "__main__":
    main()
