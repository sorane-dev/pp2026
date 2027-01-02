#!/usr/bin/env python3
"""Verify that published pages, WebMCP citations and Markdown viewer assets line up."""
import json
import re
from html.parser import HTMLParser
from urllib.parse import parse_qs, unquote, urlsplit

from build import WEBMCP_ORIGIN_TRIAL_TOKEN
from import_plan import OFFICIAL, ROOT, TITLE

DIST = ROOT / "dist"


class PublicHtml(HTMLParser):
    def __init__(self, name):
        super().__init__()
        self.html = (DIST / name).read_text()
        self.ids = set()
        self.resources = []
        self.feed(self.html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        key = {"a": "href", "img": "src"}.get(tag)
        if key and key in attrs:
            self.resources.append(attrs[key])


def main():
    source_rows = json.loads((ROOT / "manuscript/policies.json").read_text())
    dataset = json.loads((DIST / "media/data/policies.json").read_text())
    policies = {item["id"]: item for item in dataset["policies"]}
    assert len(source_rows) == len(policies) == 381
    assert {pillar["id"] for pillar in dataset["pillars"]} == {item["pillar"] for item in policies.values()}
    manifest = json.loads((DIST / "assets/webmcp-content.json").read_text())
    pages = {page["url"]: page for page in manifest["pages"]}
    html_pages = {path.name: PublicHtml(path.name) for path in DIST.glob("*.html")}
    home = html_pages["index.html"].html
    assert manifest["features"]["find_passages"]
    assert f"<title>{TITLE}</title>" in home
    assert f'<meta property="og:title" content="{TITLE}">' in home
    assert f'<a class="site-title" href="./index.html">{TITLE}</a>' in home
    assert ">DXも活用しつつ、AIの利活用を一体的に推進するAX</h1>" in home
    assert 'data-webmcp-content="./assets/webmcp-content.json"' in home
    assert 'src="media/policy-tools.mjs"' in home
    assert '<link rel="icon" href="./media/favicon.svg" type="image/svg+xml">' in home
    assert (DIST / "media/favicon.svg").is_file()
    assert (DIST / "favicon.ico").is_file()
    sw_js = (DIST / "sw.js").read_text()
    assert (DIST / "assets/webmcp.css").is_file()
    assert "assets/webmcp.css" in sw_js
    assert (DIST / "assets/ai-answer.mjs").is_file()
    assert "assets/ai-answer.mjs" in sw_js
    search_page = html_pages["search.html"].html
    assert 'data-ai-answer="true"' in search_page
    assert "data-search-ai" in search_page
    assert re.search(
        r'class="pp-edition-links">.*?data-type="solid-fill"[^>]*>概要を開く</a>'
        r'.*?data-type="outline"[^>]*>本文を開く</a>',
        home,
    )
    assert not any(label in home for label in ("soraneDocsで閲覧", "Word版を開く", "PowerPoint版を開く", "掲載資料の出典"))
    assert "plan-structure" not in html_pages["index.html"].ids
    assert "plan-structure" not in html_pages["plan.html"].ids
    assert "assistant.html" in html_pages["index.html"].resources
    intro = re.search(r'<div class="docs-intro">(.*?)</div></header>', home, re.S)
    assert intro
    assert "<li>" not in intro[1]
    assert {"参考資料", "過去資料"} <= html_pages["index.html"].ids
    expected_resources = {
        "https://www.digital.go.jp/assets/contents/node/basic_page/field_ref_resources/5ecac8cc-50f1-4168-b989-2bcaabffe870/dfa46b35/20260721_policies_priority_outline_07.pdf",
        "https://www.digital.go.jp/assets/contents/node/basic_page/field_ref_resources/7467df78-9b12-485b-b23e-f4aba31bd01f/51667311/20260522_meeting_conception_outline_06.pdf",
        "https://www.digital.go.jp/assets/contents/node/basic_page/field_ref_resources/5ecac8cc-50f1-4168-b989-2bcaabffe870/fe8bbfde/20261106_policies_priority_outline_01.pdf",
        "https://www.digital.go.jp/assets/contents/node/basic_page/field_ref_resources/5ecac8cc-50f1-4168-b989-2bcaabffe870/7392dd6f/20261106_policies_priority_outline_03.txt",
        "https://www.digital.go.jp/assets/contents/node/basic_page/field_ref_resources/5ecac8cc-50f1-4168-b989-2bcaabffe870/6008b3e0/20261106_policies_priority_outline_02.pdf",
        "https://www.digital.go.jp/policies/priority-policy-program-past",
    }
    assert expected_resources <= set(html_pages["index.html"].resources)
    assert 'src="media/policy-explorer.mjs"' in html_pages["data.html"].html
    assert (DIST / "media/policy-explorer.mjs").is_file()
    assert (DIST / "media/policy-data.mjs").is_file()
    assert not any(re.fullmatch(r"(plan|policies|registry)-\d{3}\.html", page) for page in html_pages)
    assert "原典を確認" not in html_pages["plan.html"].html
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
    origin_trial_meta = f'<meta http-equiv="origin-trial" content="{WEBMCP_ORIGIN_TRIAL_TOKEN}">'
    for name, page_obj in html_pages.items():
        page_html = page_obj.html
        assert origin_trial_meta in page_html, name
        search_src = '<script type="module" src="/assets/search.mjs"' if name == "404.html" else '<script type="module" src="./assets/search.mjs"'
        assert page_html.index(origin_trial_meta) < page_html.index(search_src), name
        assert 'class="dads-heading' in page_html, name
        assert 'class="dads-button' in page_html, name
        assert (f'<footer class="site-footer"><p><a href="{OFFICIAL}">'
                f'デジタル庁「{TITLE}」 2026年7月21日閣議決定</a></p>') in page_html, name
    assert (DIST / "media/dads/LICENSE").is_file()
    assert (DIST / "media/dads/fonts/noto-sans-jp/index.css").is_file()
    office = DIST / "media/office"
    slides_page_path = DIST / "slides/index.html"
    assert slides_page_path.is_file()
    slides_parsed = PublicHtml("slides/index.html")
    slides_page_html = slides_parsed.html
    slides_lower = slides_page_html.lower()
    assert "<style" not in slides_lower
    assert " style=" not in slides_lower
    assert " onclick=" not in slides_lower
    for part in slides_lower.split("<script")[1:]:
        attrs = part[:part.index(">")]
        assert "src=" in attrs, f"inline script forbidden in slides/index.html: {attrs}"
    assert slides_page_html.count('<section class="slide ') == 10
    assert slides_page_html.count("data:image/svg+xml;base64,") == 2
    assert 'href="../assets/slides-viewer/slides.css"' in slides_page_html
    assert 'src="../assets/slides-viewer/slides.js"' in slides_page_html
    assert 'href="../media/dads/fonts/noto-sans-jp/index.css"' in slides_page_html
    assert 'href="../index.html"' in slides_page_html
    assert 'href="../plan.html"' in slides_page_html
    assert (DIST / "assets/slides-viewer/slides.css").is_file()
    assert (DIST / "assets/slides-viewer/slides.js").is_file()
    assert "slides/index.html" in html_pages["index.html"].resources
    viewer_queries = {}
    for link in [*html_pages["index.html"].resources, *slides_parsed.resources]:
        url = urlsplit(link)
        if (url.scheme, url.netloc, url.path) == ("https", "docs.sorane.dev", "/editor"):
            params = parse_qs(url.query)
            for target in params.get("open", []):
                viewer_queries[target] = params
    headers = (DIST / "_headers").read_text()
    assert f"  Origin-Trial: {WEBMCP_ORIGIN_TRIAL_TOKEN}\n" in headers
    assert "Strict-Transport-Security: max-age=63072000; includeSubDomains; preload" in headers
    assert "cloudflareinsights" not in headers
    assert (DIST / ".well-known/security.txt").is_file()
    for edition in ("document", "slides"):
        asset = f"media/office/pp2026-{edition}.md"
        target = f"https://pp2026.sorane.dev/{asset}"
        assert target in viewer_queries
        params = viewer_queries[target]
        assert params.get("md") == ["visual"]
        assert params.get("brand") == ["デジタル庁"]
        assert params.get("brandUrl") == ["https://pp2026.sorane.dev/"]
        assert f"/{asset}\n  Access-Control-Allow-Origin: https://docs.sorane.dev\n" in headers
        assert target not in html_pages["index.html"].resources
    assert not any((DIST / "media").rglob("pp2026.docx"))
    assert not any((DIST / "media").rglob("pp2026.pptx"))
    document = (office / "pp2026-document.md").read_text()
    assert '\nsubtitle: "2026年7月21日閣議決定"\n' in document
    assert "\ndesign_system: dads\ndoc_template: report\n" in document
    assert all(f'## {row["id"]} {row["title"]}\n' in document for row in source_rows)
    assert document.count("](data:image/png;base64,") == 5
    assert "data:image/svg" not in document
    figures = re.findall(r"(?ms)^```mermaid[ \t]*\n(.*?)^```[ \t]*$", document)
    assert len(figures) == 2
    assert "foundations --> pillars" in figures[0]
    assert "step1 --> step2" in figures[1]
    for goal in policies["1-14"]["goals"]:
        action = goal.get("scheduled_action")
        if action:
            assert action["period"]["label"] in figures[1]
            assert action["action"].removeprefix("AI エージェント活用の") in figures[1]
    slide_front, slide_body = (office / "pp2026-slides.md").read_text().removeprefix("---\n").split("\n---\n", 1)
    assert "marp: true" in slide_front and "theme: dads" in slide_front
    slides = re.split(r"(?m)^---$", slide_body)
    assert len(slides) == 10
    assert "# 計画の全体像" in slides[1]
    assert "<!-- _layout: layers -->" in slides[1]
    assert not re.search(r"!\[|<img\b|data:image/", slide_body, re.I)
    assert sum(slide.count("<!-- _chart: column ") for slide in slides) == 2
    assert "<!-- _layout: timeline -->" in slide_body
    assert "<!-- _layout: compare -->" in slide_body
    print(f"{len(policies)} structured policies, {count} passages, and {len(slides)} overview slides")


if __name__ == "__main__":
    main()
