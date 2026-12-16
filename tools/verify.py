#!/usr/bin/env python3
"""Verify that published pages, WebMCP citations and Office files line up."""
import json
import re
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree
from zipfile import ZipFile

from import_plan import ROOT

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
    source_rows = json.loads((ROOT / "manuscript/policies.json").read_text())
    dataset = json.loads((DIST / "media/data/policies.json").read_text())
    policies = {item["id"]: item for item in dataset["policies"]}
    assert len(source_rows) == len(policies) == 381
    manifest = json.loads((DIST / "assets/webmcp-content.json").read_text())
    pages = {page["url"]: page for page in manifest["pages"]}
    html_pages = {path.name: PublicHtml(path.name) for path in DIST.glob("*.html")}
    home = (DIST / "index.html").read_text()
    assert manifest["features"]["find_passages"]
    assert 'data-webmcp-content="./assets/webmcp-content.json"' in home
    assert 'src="media/policy-tools.mjs"' in home
    assert not any(re.fullmatch(r"(plan|policies|registry)-\d{3}\.html", page) for page in html_pages)
    assert "原典を確認" not in (DIST / "plan.html").read_text()
    assert all("#page=" not in source["resource"] for page in pages.values() for source in page.get("sources", []))
    for row in source_rows:
        item = policies[row["id"]]
        assert item["title"] == row["title"]
        assert item["lead_agencies"] == row["lead_agencies"]
        assert item["related_agencies"] == row["related_agencies"]
        assert item["overview"] == row["overview"]
        assert [goal["text"] for goal in item["goals"]] == row["goals"]
        page = pages[item["url"]]
        assert page.get("passages"), item["id"]
        assert {"担当", "取組概要", "目標と取組期限"} <= html_pages[item["url"]].ids
        assert item["url"] in html_pages["policies.html"].resources
    terms = [goal["time_expressions"][0] for goal in policies["1-14"]["goals"]]
    assert [(term["year"], term["calendar"], term["relation"]) for term in terms] == [
        (2026, "fiscal", "reference"), (2027, "fiscal", "from"),
    ]
    assert policies["1-1"]["goals"][0]["quantity_expressions"] == [
        {"label": "27 万人以上", "value": 270000, "unit": "人", "comparison": "gte"},
    ]
    assert policies["1-14"]["goals"][1]["scheduled_action"]["period"]["relation"] == "from"
    registry = json.loads((DIST / "media/data/registry.json").read_text())
    assert len(registry["address_pilot"]["participants"]) == 32
    assert all(section["url"] in pages for section in registry["sections"])
    plan = json.loads((DIST / "media/data/plan.json").read_text())
    assert plan["sections"]
    count = sum(len(page.get("passages", [])) for page in pages.values())
    for name, page in pages.items():
        for passage in page.get("passages", []):
            assert all("#page=" not in source["resource"] for source in passage.get("sources", [])), name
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
        assert all(item["id"] + " " + item["title"] in document for item in source_rows)
        assert len([name for name in word.namelist() if name.startswith("word/media/")]) == 5
    with ZipFile(office / "pp2026.pptx") as slides:
        assert slides.testzip() is None
        slide_names = [name for name in slides.namelist() if re.fullmatch(r"ppt/slides/slide[0-9]+.xml", name)]
        assert len(slide_names) == 9
        assert not any(re.fullmatch(r"ppt/notesSlides/notesSlide[0-9]+.xml", name) for name in slides.namelist())
        assert "概要版" in xml_text(slides, "ppt/slides/slide1.xml", A + "t")
    print(f"{len(policies)} structured policies, {count} passages, and 9 overview slides")


if __name__ == "__main__":
    main()
