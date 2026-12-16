#!/usr/bin/env python3
"""Verify that published pages, WebMCP citations and Markdown viewer assets line up."""
import base64
import json
import re
from html.parser import HTMLParser
from urllib.parse import parse_qs, unquote, urlsplit
from xml.etree import ElementTree

from import_plan import OFFICIAL, ROOT, TITLE

DIST = ROOT / "dist"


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


def outlined_visuals(markdown):
    for encoded in re.findall(r"\]\(data:image/svg\+xml;base64,([A-Za-z0-9+/=]+)\)", markdown):
        svg = ElementTree.fromstring(base64.b64decode(encoded, validate=True))
        elements = {node.tag.rsplit("}", 1)[-1] for node in svg.iter()}
        assert "path" in elements and not elements.intersection({"text", "image"}), elements
        yield svg


def main():
    source_rows = json.loads((ROOT / "manuscript/policies.json").read_text())
    dataset = json.loads((DIST / "media/data/policies.json").read_text())
    policies = {item["id"]: item for item in dataset["policies"]}
    assert len(source_rows) == len(policies) == 381
    assert {pillar["id"] for pillar in dataset["pillars"]} == {item["pillar"] for item in policies.values()}
    manifest = json.loads((DIST / "assets/webmcp-content.json").read_text())
    pages = {page["url"]: page for page in manifest["pages"]}
    html_pages = {path.name: PublicHtml(path.name) for path in DIST.glob("*.html")}
    home = (DIST / "index.html").read_text()
    assert manifest["features"]["find_passages"]
    assert 'data-webmcp-content="./assets/webmcp-content.json"' in home
    assert 'src="media/policy-tools.mjs"' in home
    assert re.search(r'class="pp-edition-links".*?>本文を開く</a>.*?>概要を開く</a>', home)
    assert not any(label in home for label in ("soraneDocsで閲覧", "Word版を開く", "PowerPoint版を開く", "掲載資料の出典"))
    assert "plan-structure" in html_pages["plan.html"].ids
    assert 'src="media/policy-explorer.mjs"' in (DIST / "data.html").read_text()
    assert (DIST / "media/policy-explorer.mjs").is_file()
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
        assert (f'<footer class="site-footer"><p><a href="{OFFICIAL}">'
                f'デジタル庁「{TITLE}」 2026年7月21日閣議決定</a></p>') in page_html, name
    assert (DIST / "media/dads/LICENSE").is_file()
    assert (DIST / "media/dads/fonts/noto-sans-jp/index.css").is_file()
    office = DIST / "media/office"
    viewer_urls = set()
    for link in html_pages["index.html"].resources:
        url = urlsplit(link)
        if (url.scheme, url.netloc, url.path) == ("https", "docs.sorane.dev", "/editor"):
            viewer_urls.update(parse_qs(url.query).get("open", []))
    headers = (DIST / "_headers").read_text()
    for edition in ("document", "slides"):
        asset = f"media/office/pp2026-{edition}.md"
        assert f"https://pp2026.sorane.dev/{asset}" in viewer_urls
        assert f"/{asset}\n  Access-Control-Allow-Origin: https://docs.sorane.dev\n" in headers
        assert f"https://pp2026.sorane.dev/{asset}" not in html_pages["index.html"].resources
    assert not any((DIST / "media").rglob("pp2026.docx"))
    assert not any((DIST / "media").rglob("pp2026.pptx"))
    document = (office / "pp2026-document.md").read_text()
    assert "\ndesign_system: dads\ndoc_template: report\n" in document
    assert all(f'## {row["id"]} {row["title"]}\n' in document for row in source_rows)
    assert document.count("](data:image/png;base64,") == 5
    assert len(list(outlined_visuals(document))) == 2
    slide_front, slide_body = (office / "pp2026-slides.md").read_text().removeprefix("---\n").split("\n---\n", 1)
    assert "marp: true" in slide_front and "theme: dads" in slide_front
    slides = re.split(r"(?m)^---$", slide_body)
    assert len(slides) == 9
    assert not re.search(r"!\[|<img\b|data:image/", slide_body, re.I)
    assert sum(slide.count("<!-- _chart: column ") for slide in slides) == 2
    assert "<!-- _layout: timeline -->" in slide_body
    assert "<!-- _layout: compare -->" in slide_body
    print(f"{len(policies)} structured policies, {count} passages, and 9 overview slides")


if __name__ == "__main__":
    main()
