#!/usr/bin/env python3
"""Build the website and editable office documents from the same manuscript."""
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from html import escape as escape_html, unescape as unescape_html
from pathlib import Path
from xml.etree import ElementTree

from dads import copy_fonts, style_html
from import_plan import BASE, OFFICIAL, ROOT, SOURCES, TITLE, escape
from structured import document, dump_json, load_policies, policy_body

WORK = ROOT / ".work"
MANUSCRIPT = ROOT / "manuscript"
PAGES = MANUSCRIPT / "pages"
MEDIA = ROOT / "media"
MARK = os.environ.get("SORANE_MARKUP_BIN", str(WORK / "toolchain/mark/target/release/sorane-render"))
MARK_WORKERS = min(8, os.cpu_count() or 4)
SOURCE_LABEL = f"デジタル庁「{TITLE}」"
HOME_HEADING = "DXも活用しつつ、AIの利活用を一体的に推進するAX"
EDITION = "2026-07-21"
DECISION_DATE = "2026年7月21日閣議決定"
MCP_PARAGRAPH = "○AI エージェントがセキュリティの確保を前提としつつ"
ATTRIBUTION = f"出典 [{SOURCE_LABEL}]({OFFICIAL})。"
WEBMCP_ORIGIN_TRIAL_TOKEN = (
    "AmPI4v0ZQEVdBuc96jeQo13MQj9oBj0K2uDRcJURgqWMpTdWUEfWD+rpRqArqhJp"
    "AcmTWkgxGPegBGqXqK9mUAMAAABdeyJvcmlnaW4iOiJodHRwczovL3NvcmFuZS5k"
    "ZXY6NDQzIiwiZmVhdHVyZSI6IldlYk1DUCIsImV4cGlyeSI6MTgxMTIwMzIwMCwi"
    "aXNTdWJkb21haW4iOnRydWV9"
)
PILLARS = [
    "国の AX/DX 基盤の高度化・強靱化",
    "自治体の AX/DX 基盤の高度化・強靱化",
    "国民の暮らしの AX/DX 推進",
    "AX/DX の徹底的推進による経済成長の加速",
    "サイバーセキュリティの確保",
    "デジタル人材の確保・育成",
    "デジタル・AI への受容性の向上",
    "デジタル行政の推進体制整備",
]


def mark(args, *, data=None):
    return subprocess.run(
        [MARK, "--no-config", *args], cwd=ROOT, text=True, input=data,
        stdout=subprocess.PIPE, check=True,
    ).stdout


def resolve_page(target, path):
    return mark(["--target", target, "--resolved-markdown", str(path)])


def heading_slug(heading):
    # Sites' default heading anchor, with a unique policy number in the title.
    base = re.sub(r"[*_`~]", "", heading.strip().lower())
    base = re.sub(r"\s+", "-", base)
    base = re.sub(r"[^A-Za-z0-9_぀-ヿ㐀-鿿豈-﫿ｦ-ﾟ-]", "", base)
    return re.sub(r"-+", "-", base).strip("-")


def resolved_body(entry):
    _, _, body = resolve_page("web", PAGES / (entry["file"] + ".md")).split("\n\n", 2)
    return body.replace("](figures/", "](media/figures/").strip()


def source_for(kind):
    label, name = next(row[1:3] for row in SOURCES if row[0] == kind)
    return {"title": f"デジタル庁「{label}」", "resource": BASE + name}


def write_retrievable(stem, title, body, kind):
    path = WORK / "content" / (stem + ".md")
    path.write_text(document(title, body, source_for(kind)))
    data = mark(["--target", "rag", "--chunks-json", "--max-chunk-chars", "620",
                 "--chunk-overlap", "55", "--max-heading-level", "4", "--attach-footnotes",
                 "--repeat-table-headers", str(path)])
    (WORK / "passages" / (stem + ".chunks.json")).write_text(data)


def write_plan_reader(index, policies, executor):
    chapter_pages = dict(zip([11, 15, 18, 29, 36, 40, 42, 45], "１２３４５６７８"))
    chapters, blocks = [], []
    ids = {item["id"] for item in policies}

    def link_policy(match):
        id_ = unicodedata.normalize("NFKC", match[2] + "-" + match[3])
        return f"- [{match[1]}](policy-{id_}.md)" if id_ in ids else match[0]

    legal = next(entry for entry in index if entry["file"] == "plan-002")
    plan_entries = [entry for entry in index if entry["kind"] == "plan" and entry["page"] >= 5]
    resolved = list(executor.map(resolved_body, [legal, *plan_entries]))
    legal_body, *plan_bodies = resolved

    for entry, body in zip(plan_entries, plan_bodies):
        pillar = chapter_pages.get(entry["page"])

        def choose_heading(match):
            heading = match[1]
            major = re.match(r"^[１-４]．", heading) or (pillar and heading.startswith(f"（{pillar}）"))
            if major:
                title = re.sub(r"^(?:[１-４]．|（[１-８]）)\s*", "", heading)
                chapters.append((title, heading_slug(heading)))
            return ("### " if major else "#### ") + heading

        text = re.sub(r"(?m)^### (.+)$", choose_heading, body)
        blocks.append(re.sub(r"(?m)^[・][ \t]*(([１-８])[－-]([０-９0-9]+)[ \t]+.+)$", link_policy, text))
    if len(chapters) != 12:
        raise ValueError(f"Expected 12 reading sections, found {len(chapters)}")
    jump_list = "\n".join(f"- [{title}](#{slug})" for title, slug in chapters)
    full_text = "\n\n".join(["### 計画の法的位置付け", legal_body, *blocks])
    write_retrievable("plan", "本文", f"## 章を選ぶ\n\n{jump_list}\n\n{full_text}", "plan")
    return full_text


REGISTRY_PARTS = [
    ("principles", "計画期間・基本方針", 3, 3),
    ("corporations", "法人ベース・レジストリ", 4, 11),
    ("property", "不動産ベース・レジストリ", 12, 16),
    ("addresses", "アドレス・ベース・レジストリ", 17, 19),
    ("other", "その他のデータベース", 20, 23),
    ("outcomes", "政策効果の目標", 24, 25),
    ("transitions", "利用切替の予定", 26, 26),
    ("participants", "住所・所在地情報管理システムの実証参加団体", 27, 28),
]


def write_registry(index, executor):
    reg_entries = [entry for entry in index if entry["kind"] == "registry" and not entry["toc"]]
    pages = dict(zip((entry["page"] for entry in reg_entries), executor.map(resolved_body, reg_entries)))
    pages[3], marker, corporation_start = pages[3].partition("### （１）法人ベース・レジストリ")
    if not marker:
        raise ValueError("Missing opening subsection of the corporation registry")
    pages[4] = marker + corporation_start + "\n\n" + pages[4]
    pages[19], marker, other_start = pages[19].partition("### （４）その他整備を行うデータベース")
    if not marker:
        raise ValueError("Missing opening subsection of the other registries")
    pages[20] = marker + other_start + "\n\n" + pages[20]
    sections, links, tasks = [], [], []
    for id_, title, start, stop in REGISTRY_PARTS:
        body = "\n\n".join(pages[number] for number in range(start, stop + 1))
        stem = f"registry-{id_}"
        tasks.append((stem, title, body, "registry"))
        links.append(f"- [{title}]({stem}.md)")
        sections.append({"id": id_, "title": title, "url": stem + ".html", "markdown": body})
    list(executor.map(lambda args: write_retrievable(*args), tasks))
    (WORK / "content/registry.md").write_text(document(
        "公的基礎情報データベース整備改善計画", "\n".join(links), source_for("registry")))
    participants = [
        {"prefecture": pref, "municipality": municipality, "activities": activities.split("、")}
        for pref, municipality, activities in re.findall(
            r"(?m)^\| \d+ \| ([^|]+?) \| ([^|]+?) \| ([^|]+?) \|$", sections[-1]["markdown"])
    ]
    if len(participants) != 32:
        raise ValueError("Expected 32 registry demonstration participants")
    return sections, participants


def write_policies(policies, executor):
    parts = []
    for number, label in enumerate(PILLARS, 1):
        rows = [item for item in policies if item["pillar"] == number]
        parts.extend([f"## {label}", "", *(
            f'- [{item["id"]} {escape(item["title"])}](policy-{item["id"]}.md)' for item in rows), ""])
    tasks = [(f'policy-{item["id"]}', f'{item["id"]} {item["title"]}', policy_body(item), "policies")
             for item in policies]
    list(executor.map(lambda args: write_retrievable(*args), tasks))
    intro = ("[施策を絞り込んで見る](data.md) · [施策データ（JSON）](media/data/policies.json)\n\n")
    (WORK / "content/policies.md").write_text(document(
        "重点政策一覧", intro + "\n".join(parts), source_for("policies")))


def render_visual(source):
    rendered = mark(["--theme", "light", "-"], data=source)
    images = re.findall(
        r'<img src="data:image/svg\+xml;base64,([A-Za-z0-9+/=]+)" alt="([^"]+)"',
        rendered,
    )
    if len(images) != 1:
        raise ValueError(f"Expected one Mark SVG with alternative text: {source.splitlines()[0]}")
    encoded, alt = images[0]
    svg = base64.b64decode(encoded, validate=True)
    root = ElementTree.fromstring(svg)
    _, _, width, height = map(float, root.attrib["viewBox"].split())
    return svg, unescape_html(alt), width, height


def structure_groups(nodes):
    return [
        (group, [node for node in nodes if node["type"] == "text"
                 and group["x"] <= node["x"] < group["x"] + group["width"]
                 and group["y"] <= node["y"] < group["y"] + group["height"]])
        for group in nodes if group["type"] == "group"
    ]


def plan_mermaid(groups):
    lines = ["```mermaid", "flowchart RL"]
    for group, nodes in groups:
        lines.append(f'  subgraph {group["id"]}["{escape_html(group["label"])}"]')
        lines.extend(f'    {node["id"]}["{escape_html(node["text"])}"]' for node in nodes)
        lines.append("  end")
    # The second group comprises the shared measures supporting the four pillars.
    lines.extend(['  foundations --> pillars', "```"])
    return "\n".join(lines)


def write_office_markdown(plan, policies, registry, structure, schedule):
    """Publish the two Markdown editions that soraneDocs opens directly."""
    viewer_assets = MEDIA / "office"
    viewer_assets.mkdir(parents=True, exist_ok=True)
    front = (
        f'---\ntitle: "{TITLE}"\nsubtitle: "{DECISION_DATE}"\n'
        'lang: ja-JP\ndesign_system: dads\ndoc_template: report\n---'
    )
    word_plan = re.sub(
        r"\(policy-([1-8]-\d+)\.md\)", r"(https://pp2026.sorane.dev/policy-\1.html)", plan)
    word_plan, count = re.subn(
        rf"(?m)^({re.escape(MCP_PARAGRAPH)}.+)$",
        lambda match: match[0] + "\n\n**行政システムのMCP等対応の工程**\n\n" + schedule,
        word_plan,
    )
    if count != 1:
        raise ValueError(f"Expected one matching paragraph for the MCP timeline, found {count}")
    doc = [front, "# 本文", "## 計画の全体像",
           structure, ATTRIBUTION, word_plan]
    doc.extend(["# 重点政策一覧", *(
        f'## {item["id"]} {item["title"]}\n\n'
        + re.sub(r"(?m)^## ", "### ", policy_body(item)) for item in policies)])
    doc.append("# 公的基礎情報データベース整備改善計画")

    def embed_figure(match):
        # The Markdown viewer receives bytes without the source directory.
        image = (MANUSCRIPT / "figures" / match[1]).read_bytes()
        return "](data:image/png;base64," + base64.b64encode(image).decode("ascii") + ")"

    for section in registry:
        body = re.sub(r"\]\(media/figures/([a-z0-9-]+\.png)\)", embed_figure, section["markdown"])
        doc.extend(["## " + section["title"], body])
    (viewer_assets / "pp2026-document.md").write_text("\n\n".join(doc) + "\n")
    # Preserve the Marp comments that select native slide layouts and charts.
    shutil.copyfile(MANUSCRIPT / "overview.md", viewer_assets / "pp2026-slides.md")

    for ext in ("docx", "pptx"):
        (MEDIA / "downloads" / f"pp2026.{ext}").unlink(missing_ok=True)


def rewrite_published_html(dist):
    plan = dist / "plan.html"
    plan.write_text(plan.read_text().replace(
        "</head>", '<script type="module" src="media/plan-reader.mjs"></script>\n</head>', 1))

    scripts = set()
    for page in dist.glob("*.html"):
        html = style_html(page.read_text())
        meta_count = html.count('<meta charset="utf-8">\n')
        if meta_count != 1:
            raise ValueError(f"Expected one <meta charset> in {page.name}")
        html = html.replace(
            '<meta charset="utf-8">\n',
            f'<meta charset="utf-8">\n<meta http-equiv="origin-trial" content="{WEBMCP_ORIGIN_TRIAL_TOKEN}">\n',
            1,
        )
        html = html.replace(
            "</head>", '<script type="module" src="media/policy-tools.mjs"></script>\n</head>', 1)
        html = re.sub(
            r'(<footer class="site-footer">)<p><a [^>]*>[^<]+</a></p>',
            lambda match: match[1] + (
                f'<p><a href="{OFFICIAL}">{escape_html(SOURCE_LABEL)} {DECISION_DATE}</a></p>'
            ),
            html, count=1,
        )
        if page.name == "index.html":
            html, heading_count = re.subn(
                r'(<h1\b[^>]*>)[^<]+(</h1>)',
                rf'\1{escape_html(HOME_HEADING)}\2',
                html,
                count=1,
            )
            if heading_count != 1:
                raise ValueError("Expected one h1 in index.html")
            html, count = re.subn(
                r'(<h2 id="参考資料".*?)</div></header>',
                r'</div></header>\n<section class="pp-index-resources">\1</section>',
                html,
                count=1,
                flags=re.S,
            )
            if count != 1:
                raise ValueError("Expected 参考資料 section inside index.html header")
        if page.name == "data.html":
            html = html.replace(
                "</head>", '<script type="module" src="media/policy-explorer.mjs"></script>\n</head>', 1)
        page.write_text(html)
        for script in re.findall(r'<script type="module">(if\("serviceWorker".*?)</script>', html, re.S):
            digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
            scripts.add(f"'sha256-{digest}'")
    return scripts


def emit_security_txt(dist):
    path = dist / ".well-known" / "security.txt"
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join([
        "Contact: mailto:security@sorane.dev",
        "Contact: https://github.com/sorane-dev/pp2026/security/advisories/new",
        "Preferred-Languages: ja, en",
        "Canonical: https://pp2026.sorane.dev/.well-known/security.txt",
        "Policy: https://sorane.dev/security.html",
        "Expires: 2027-06-30T00:00:00Z",
        "",
    ]))


def inject_local_sri(dist):
    dist_resolved = dist.resolve()
    sri_cache = {}

    def get_attr(attrs, name):
        m = re.search(rf"""(?:^|\s){name}\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+))""", attrs, re.I)
        if not m:
            return None
        return m.group(1) if m.group(1) is not None else (m.group(2) if m.group(2) is not None else m.group(3))

    def has_attr(attrs, name):
        return bool(re.search(rf"(?:^|\s){name}(?:\s*=|\s|$)", attrs, re.I))

    def compute_sri(page_path, raw_url):
        cleaned = raw_url.strip()
        if not cleaned or re.match(r"^(?:[a-z][a-z0-9+.-]*:|//)", cleaned, re.I):
            return None
        rel = cleaned.split("#", 1)[0].split("?", 1)[0]
        if not rel or "\\" in rel:
            return None
        target = (dist_resolved / rel.lstrip("/")) if rel.startswith("/") else (page_path.parent / rel)
        try:
            resolved = target.resolve(strict=True)
            resolved.relative_to(dist_resolved)
        except (FileNotFoundError, ValueError):
            return None
        if not resolved.is_file():
            return None
        cached = sri_cache.get(resolved)
        if cached is None:
            digest = base64.b64encode(hashlib.sha384(resolved.read_bytes()).digest()).decode("ascii")
            cached = f"sha384-{digest}"
            sri_cache[resolved] = cached
        return cached

    for page in dist.rglob("*.html"):
        original = page.read_text()
        def repl_link(match):
            attrs, close = match.group(1), match.group(2)
            if has_attr(attrs, "integrity"):
                return match.group(0)
            rel_tokens = (get_attr(attrs, "rel") or "").lower().split()
            if "stylesheet" not in rel_tokens and "modulepreload" not in rel_tokens:
                return match.group(0)
            href = get_attr(attrs, "href")
            sri = compute_sri(page, href or "")
            if not sri:
                return match.group(0)
            extra = f' integrity="{sri}"' if has_attr(attrs, "crossorigin") else f' integrity="{sri}" crossorigin="anonymous"'
            return f"<link{attrs}{extra}{close}>"

        def repl_script(match):
            attrs = match.group(1)
            if has_attr(attrs, "integrity"):
                return match.group(0)
            src = get_attr(attrs, "src")
            sri = compute_sri(page, src or "")
            if not sri:
                return match.group(0)
            extra = f' integrity="{sri}"' if has_attr(attrs, "crossorigin") else f' integrity="{sri}" crossorigin="anonymous"'
            return f"<script{attrs}{extra}>"

        updated = re.sub(r"<link\b([^>]*?)(\s*/?)>", repl_link, original, flags=re.I)
        updated = re.sub(r"<script\b([^>]*)>", repl_script, updated, flags=re.I)
        if updated != original:
            page.write_text(updated)


def patch_security_headers(dist, scripts):
    path = dist / "_headers"
    headers = path.read_text()
    # Sites emits these assets at stable URLs. Browsers should revalidate them
    # as new editions of the site are uploaded.
    headers = headers.replace("public, max-age=31536000, immutable", "public, max-age=0, must-revalidate")
    if not re.search(r"^  Strict-Transport-Security:.*preload", headers, re.M):
        headers = re.sub(
            r"^  Strict-Transport-Security: max-age=\d+; includeSubDomains$",
            "  Strict-Transport-Security: max-age=63072000; includeSubDomains; preload",
            headers,
            count=1,
            flags=re.M,
        )
    if scripts:
        hashes = " ".join(sorted(scripts))
        headers = re.sub(r"script-src ([^;]+);", rf"script-src \1 {hashes};", headers)
    headers, ot_count = re.subn(
        r"(  X-Frame-Options: DENY\n)",
        rf"\1  Origin-Trial: {WEBMCP_ORIGIN_TRIAL_TOKEN}\n",
        headers,
        count=1,
    )
    if ot_count != 1:
        raise ValueError("Expected one X-Frame-Options header in _headers")
    if "/.well-known/security.txt" not in headers:
        headers += (
            "\n/.well-known/security.txt\n"
            "  Content-Type: text/plain; charset=utf-8\n"
            "  Cache-Control: public, max-age=3600\n"
        )
    for edition in ("document", "slides"):
        headers += (f"\n/media/office/pp2026-{edition}.md\n"
                    "  Access-Control-Allow-Origin: https://docs.sorane.dev\n"
                    "  Content-Type: text/plain; charset=utf-8\n")
    path.write_text(headers)


def publication_routing():
    dist = ROOT / "dist"
    shutil.copyfile(ROOT / "static/favicon.ico", dist / "favicon.ico")
    # Serve the home page at / while keeping the cited .html paths stable.
    redirects = dist / "_redirects"
    other_rules = redirects.read_text() if redirects.exists() else ""
    redirects.write_text("/ /index.html 200\n/slides /slides/index.html 200\n" + other_rules)
    scripts = rewrite_published_html(dist)
    emit_security_txt(dist)
    inject_local_sri(dist)
    patch_security_headers(dist, scripts)


def schedule_actions(policy):
    actions = [goal["scheduled_action"] for goal in policy["goals"] if "scheduled_action" in goal]
    if not actions:
        raise ValueError(f'No explicit schedule for {policy["id"]}')
    return actions


def schedule_mermaid(actions):
    lines = ["```mermaid", "flowchart LR"]
    for index, item in enumerate(actions, start=1):
        action = item["action"].removeprefix("AI エージェント活用の")
        label = f'{item["period"]["label"]}：{action}'
        lines.append(f'  step{index}["{escape_html(label)}"]')
    if len(actions) > 1:
        lines.append("  " + " --> ".join(f"step{index}" for index in range(1, len(actions) + 1)))
    return "\n".join([*lines, "```"])


def schedule_diagram(actions):
    alt = "。".join(f'{item["period"]["label"]} {item["action"]}' for item in actions)
    lines = [f'```chart alt={json.dumps(alt, ensure_ascii=False)}', "type: timeline", "width: 430", "periods:"]
    for item in actions:
        action = item["action"].removeprefix("AI エージェント活用の")
        events = re.split(r"及び\s*", action)
        lines.extend([
            "  - label: " + json.dumps(item["period"]["label"], ensure_ascii=False),
            "    events: " + json.dumps(events, ensure_ascii=False),
        ])
    return "\n".join([*lines, "```", ""])


def publish_reader_diagrams(dist, schedule):
    """Add editorial figures to the reading view after Sites builds retrieval data."""
    diagrams = (
        ("mcp-schedule", "plan.html",
         MCP_PARAGRAPH,
         "行政システムのMCP等対応の工程",
         "policy-1-14.html#目標と取組期限", "根拠となる施策 1-14 の目標と取組期限", (430, 140)),
        ("registry-prefill", "registry-corporations.html", "(b) 申請項目の入力の省略",
         "電子申請で登記情報を使う流れ", "#registry-prefill-text",
         "根拠となる「申請項目の入力の省略」", (208, 362)),
    )
    assets = dist / "media/diagrams"
    assets.mkdir(parents=True, exist_ok=True)
    (assets / "plan-structure.svg").unlink(missing_ok=True)
    for name, page, start, caption, href, link, (width, height) in diagrams:
        visual = schedule if name == "mcp-schedule" else render_visual(
            (MANUSCRIPT / "diagrams" / f"{name}.md").read_text()
        )
        svg, alt, _, _ = visual
        (assets / f"{name}.svg").write_bytes(svg)
        path = dist / page
        figure = (
            f'<figure class="pp-reader-diagram" id="{name}">\n'
            f'<img src="media/diagrams/{name}.svg" width="{width}" height="{height}" '
            f'alt="{escape_html(alt)}" loading="lazy" decoding="async">\n'
            f'<figcaption><strong>{caption}</strong> <a href="{href}">{link}</a></figcaption>\n'
            '</figure>'
        )
        html, count = re.subn(
            r'<p>(' + re.escape(start) + r'[^\n]*?)</p>',
            lambda match: f'<p id="{name}-text">{match[1]}</p>\n{figure}',
            path.read_text(),
        )
        if count != 1:
            raise ValueError(f"{page}: expected exactly one source paragraph for {name}, found {count}")
        path.write_text(html)


def main():
    for directory in ["content", "passages"]:
        shutil.rmtree(WORK / directory, ignore_errors=True)
        (WORK / directory).mkdir(parents=True)
    shutil.copytree(ROOT / "content", WORK / "content", dirs_exist_ok=True)
    shutil.rmtree(MEDIA / "figures", ignore_errors=True)
    shutil.copytree(MANUSCRIPT / "figures", MEDIA / "figures")
    shutil.copytree(ROOT / "static", MEDIA, dirs_exist_ok=True)
    copy_fonts(MEDIA)
    index = json.loads((MANUSCRIPT / "index.json").read_text())
    policies = load_policies()
    with ThreadPoolExecutor(max_workers=MARK_WORKERS) as executor:
        write_policies(policies, executor)
        plan = write_plan_reader(index, policies, executor)
        registry, participants = write_registry(index, executor)
    data = MEDIA / "data"
    dump_json(data / "policies.json", {"schema_version": 1, "edition": EDITION,
                                     "source": source_for("policies"),
                                     "pillars": [{"id": i, "title": title}
                                                 for i, title in enumerate(PILLARS, 1)],
                                     "policies": policies})
    headings = list(re.finditer(r"(?m)^(#{3,4}) (.+)$", plan))
    sections = [{
        "title": heading[2], "level": len(heading[1]),
        "markdown": plan[heading.end():headings[i + 1].start() if i + 1 < len(headings) else len(plan)].strip(),
    } for i, heading in enumerate(headings)]
    for section in sections:
        section["policy_ids"] = list(dict.fromkeys(re.findall(r"\(policy-([1-8]-\d+)\.md\)", section["markdown"])))
    dump_json(data / "plan.json", {"schema_version": 1, "edition": EDITION, "source": source_for("plan"),
                                  "opening_markdown": plan[:headings[0].start()].strip(), "sections": sections})
    dump_json(data / "registry.json", {"schema_version": 1, "edition": EDITION,
                                      "source": source_for("registry"), "sections": registry,
                                      "address_pilot": {"selection_date": "2026-03-30", "participants": participants}})
    structure_fence = (MANUSCRIPT / "diagrams/plan-structure.md").read_text()
    groups = structure_groups(json.loads("\n".join(structure_fence.splitlines()[1:-1]))["nodes"])
    actions = schedule_actions(next(policy for policy in policies if policy["id"] == "1-14"))
    schedule = render_visual(schedule_diagram(actions))
    write_office_markdown(plan, policies, registry, plan_mermaid(groups), schedule_mermaid(actions))
    cli = os.environ.get("SORANE_SITES_CLI", str(WORK / "toolchain/sites/packages/cli/src/main.ts"))
    command = ["node", "--conditions=sorane-source", cli] if cli.endswith(".ts") else [cli]
    subprocess.run([*command, "build", "--cwd", str(ROOT)], cwd=ROOT, check=True,
                   env={**os.environ, "SORANE_MARKUP_BIN": MARK})
    publication_routing()
    publish_reader_diagrams(ROOT / "dist", schedule)


if __name__ == "__main__":
    main()
