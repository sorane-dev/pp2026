#!/usr/bin/env python3
"""Build the website and editable office documents from the same manuscript."""
import base64
import hashlib
from io import BytesIO
import json
import os
import re
import shutil
import subprocess
import unicodedata
from pathlib import Path
from zipfile import ZipFile

from dads import copy_fonts, style_html
from import_plan import OFFICIAL, ROOT, SOURCES, TITLE, escape
from structured import document, dump_json, load_policies, policy_body

WORK = ROOT / ".work"
MANUSCRIPT = ROOT / "manuscript"
PAGES = MANUSCRIPT / "pages"
MEDIA = ROOT / "media"
MARK = os.environ.get("SORANE_MARKUP_BIN", str(WORK / "toolchain/mark/target/release/sorane-render"))
CJK_FONT = b"BIZ UDGothic"
ATTRIBUTION = f"2026年7月21日閣議決定。出典は[デジタル庁「{TITLE}」]({OFFICIAL})。2026年版の内容を使った機械可読な公開デモ。"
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


def resolve_page(target, path, keep=False):
    return mark(["--target", target, "--resolved-markdown", *(["--keep-front-matter"] if keep else []), str(path)])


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
    return {"title": f"デジタル庁「{label}」", "resource":
            "https://www.digital.go.jp/assets/contents/node/basic_page/field_ref_resources/"
            "5ecac8cc-50f1-4168-b989-2bcaabffe870/" + name}


def write_retrievable(stem, title, body, kind):
    path = WORK / "content" / (stem + ".md")
    path.write_text(document(title, body, source_for(kind)))
    data = mark(["--target", "rag", "--chunks-json", "--max-chunk-chars", "620",
                 "--chunk-overlap", "55", "--max-heading-level", "4", "--attach-footnotes",
                 "--repeat-table-headers", str(path)])
    (WORK / "passages" / (stem + ".chunks.json")).write_text(data)


def write_plan_reader(index, policies):
    chapter_pages = dict(zip([11, 15, 18, 29, 36, 40, 42, 45], "１２３４５６７８"))
    chapters, blocks = [], []
    ids = {item["id"] for item in policies}

    def link_policy(match):
        id_ = unicodedata.normalize("NFKC", match[2] + "-" + match[3])
        return f"- [{match[1]}](policy-{id_}.md)" if id_ in ids else match[0]

    for entry in index:
        if entry["kind"] != "plan" or entry["page"] < 5:
            continue
        pillar = chapter_pages.get(entry["page"])

        def choose_heading(match):
            heading = match[1]
            major = re.match(r"^[１-４]．", heading) or (pillar and heading.startswith(f"（{pillar}）"))
            if major:
                title = re.sub(r"^(?:[１-４]．|（[１-８]）)\s*", "", heading)
                chapters.append((title, heading_slug(heading)))
            return ("### " if major else "#### ") + heading

        text = re.sub(r"(?m)^### (.+)$", choose_heading, resolved_body(entry))
        blocks.append(re.sub(r"(?m)^[・][ \t]*(([１-８])[－-]([０-９0-9]+)[ \t]+.+)$", link_policy, text))
    if len(chapters) != 12:
        raise ValueError(f"Expected 12 reading sections, found {len(chapters)}")
    jump_list = "\n".join(f"- [{title}](#{slug})" for title, slug in chapters)
    legal = next(entry for entry in index if entry["file"] == "plan-002")
    full_text = "\n\n".join(["### 計画の法的位置付け", resolved_body(legal), *blocks])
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


def write_registry(index):
    pages = {entry["page"]: resolved_body(entry) for entry in index
             if entry["kind"] == "registry" and not entry["toc"]}
    pages[3], marker, corporation_start = pages[3].partition("### （１）法人ベース・レジストリ")
    if not marker:
        raise ValueError("Missing opening subsection of the corporation registry")
    pages[4] = marker + corporation_start + "\n\n" + pages[4]
    pages[19], marker, other_start = pages[19].partition("### （４）その他整備を行うデータベース")
    if not marker:
        raise ValueError("Missing opening subsection of the other registries")
    pages[20] = marker + other_start + "\n\n" + pages[20]
    sections, links = [], []
    for id_, title, start, stop in REGISTRY_PARTS:
        body = "\n\n".join(pages[number] for number in range(start, stop + 1))
        stem = f"registry-{id_}"
        write_retrievable(stem, title, body, "registry")
        links.append(f"- [{title}]({stem}.md)")
        sections.append({"id": id_, "title": title, "url": stem + ".html", "markdown": body})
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


def write_policies(policies):
    parts = []
    for number, label in enumerate(PILLARS, 1):
        rows = [item for item in policies if item["pillar"] == number]
        parts.extend([f"## {label}", "", *(
            f'- [{item["id"]} {escape(item["title"])}](policy-{item["id"]}.md)' for item in rows), ""])
    for item in policies:
        id_ = item["id"]
        write_retrievable(f"policy-{id_}", f'{id_} {item["title"]}', policy_body(item), "policies")
    intro = ("[施策データ（JSON）](media/data/policies.json) · "
             "[データの項目と利用方法](data.md)\n\n")
    (WORK / "content/policies.md").write_text(document(
        "重点政策一覧", intro + "\n".join(parts), source_for("policies")))


def word_reference():
    """Use the bundled Pandoc styles with A4 paper and a Japanese body font."""
    template = subprocess.check_output(["pandoc", "--print-default-data-file", "reference.docx"])
    target = WORK / "reference.docx"
    with ZipFile(BytesIO(template)) as original, ZipFile(target, "w") as output:
        for entry in original.infolist():
            data = original.read(entry)
            if entry.filename == "word/document.xml":
                page_size = b'<w:pgSz w:w="11906" w:h="16838"/>'
                data, changed = re.subn(rb'<w:pgSz [^>]*/>', page_size, data)
                if not changed:
                    data = data.replace(b"</w:sectPr>", page_size + b"</w:sectPr>")
            elif entry.filename == "word/styles.xml":
                def east_asian_font(match):
                    attributes = re.sub(rb' w:(?:asciiTheme|hAnsiTheme|eastAsia(?:Theme)?)="[^"]*"', b"", match[1])
                    if b"w:ascii=" not in attributes:
                        attributes += b' w:ascii="' + CJK_FONT + b'"'
                    if b"w:hAnsi=" not in attributes:
                        attributes += b' w:hAnsi="' + CJK_FONT + b'"'
                    return b'<w:rFonts' + attributes.rstrip() + b' w:eastAsia="' + CJK_FONT + b'"/>'

                data = re.sub(rb'<w:rFonts( [^>]*?)/>', east_asian_font, data)
                data = re.sub(rb'<w:lang([^>]*)/>', rb'<w:lang w:val="ja-JP" w:eastAsia="ja-JP"/>', data)
                data = re.sub(rb'<w:wordWrap w:val="off"\s*/>', b"", data)
                data = re.sub(rb'(<w:style [^>]*w:styleId="Title".*?</w:style>)',
                              lambda match: match[1].replace(b'w:val="56"', b'w:val="46"'), data, flags=re.S)
            output.writestr(entry, data)
    return target


def slides_reference():
    """Use an explicit Japanese typeface in the bundled 16:9 PowerPoint theme."""
    template = subprocess.check_output(["pandoc", "--print-default-data-file", "reference.pptx"])
    target = WORK / "reference.pptx"
    with ZipFile(BytesIO(template)) as original, ZipFile(target, "w") as output:
        for entry in original.infolist():
            data = original.read(entry)
            if re.fullmatch(r"ppt/theme/theme\d+\.xml", entry.filename):
                data = re.sub(rb'(<a:ea typeface=")[^"]*', rb'\1' + CJK_FONT, data)
                data = re.sub(rb'(<a:font script="Jpan" typeface=")[^"]*', rb'\1' + CJK_FONT, data)
            output.writestr(entry, data)
    return target


def office(plan, policies, registry):
    downloads = MEDIA / "downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    front = f'---\ntitle: "{TITLE}"\nsubtitle: "機械可読な重点計画の公開デモ"\nlang: ja-JP\n---\n\n'
    word_plan = re.sub(
        r"\(policy-([1-8]-\d+)\.md\)", r"(https://pp2026.sorane.dev/policy-\1.html)", plan)
    doc = [front, ATTRIBUTION, "# 本文", word_plan]
    doc.extend(["# 重点政策一覧", *(
        f'## {item["id"]} {item["title"]}\n\n'
        + re.sub(r"(?m)^## ", "### ", policy_body(item)) for item in policies)])
    doc.append("# 公的基礎情報データベース整備改善計画")
    for section in registry:
        doc.extend(["## " + section["title"], section["markdown"].replace("](media/figures/", "](figures/")])
    deck = [resolve_page("slides", MANUSCRIPT / "overview.md", keep=True)]

    outputs = [
        (doc, "docx", ["--reference-doc=" + str(word_reference())]),
        (deck, "pptx", ["--slide-level=2", "--reference-doc=" + str(slides_reference())]),
    ]
    for parts, ext, flags in outputs:
        text = "\n\n".join(parts) + "\n"
        (WORK / f"{ext}.md").write_text(text)
        subprocess.run(["pandoc", "-f", "markdown", "--resource-path=" + str(MANUSCRIPT), *flags, "-o", str(downloads / f"pp2026.{ext}")],
                       input=text, text=True, cwd=ROOT, check=True)


def publication_routing():
    dist = ROOT / "dist"
    # Serve the home page at / while keeping the cited .html paths stable.
    redirects = dist / "_redirects"
    other_rules = redirects.read_text() if redirects.exists() else ""
    redirects.write_text("/ /index.html 200\n" + other_rules)

    plan = dist / "plan.html"
    plan.write_text(plan.read_text().replace(
        "</head>", '<script type="module" src="media/plan-reader.mjs"></script>\n</head>', 1))

    path = dist / "_headers"
    headers = path.read_text()
    # Sites emits these assets at stable URLs. Browsers should revalidate them
    # as new editions of the site are uploaded.
    headers = headers.replace("public, max-age=31536000, immutable", "public, max-age=0, must-revalidate")
    scripts = set()
    for page in dist.glob("*.html"):
        html = style_html(page.read_text()).replace(
            "</head>", '<script type="module" src="media/policy-tools.mjs"></script>\n</head>', 1)
        page.write_text(html)
        for script in re.findall(r'<script type="module">(if\("serviceWorker".*?)</script>', html, re.S):
            digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
            scripts.add(f"'sha256-{digest}'")
    if scripts:
        hashes = " ".join(sorted(scripts))
        headers = re.sub(r"script-src ([^;]+);", rf"script-src \1 {hashes};", headers)
    path.write_text(headers)


def schedule_diagram(policy):
    actions = [goal["scheduled_action"] for goal in policy["goals"] if "scheduled_action" in goal]
    if not actions:
        raise ValueError(f'No explicit schedule for {policy["id"]}')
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


def publish_reader_diagrams(dist, policies):
    """Add editorial figures to the reading view after Sites builds retrieval data."""
    diagrams = (
        ("mcp-schedule", "plan.html",
         "○AI エージェントがセキュリティの確保を前提としつつ",
         "行政システムのMCP等対応の工程",
         "policy-1-14.html#目標と取組期限", "根拠となる施策 1-14 の目標と取組期限", (430, 140)),
        ("registry-prefill", "registry-corporations.html", "(b) 申請項目の入力の省略",
         "電子申請で登記情報を使う流れ", "#registry-prefill-text",
         "根拠となる「申請項目の入力の省略」", (208, 362)),
    )
    assets = dist / "media/diagrams"
    assets.mkdir(parents=True, exist_ok=True)
    schedule = schedule_diagram(next(policy for policy in policies if policy["id"] == "1-14"))
    for name, page, start, caption, href, link, (width, height) in diagrams:
        markup = schedule if name == "mcp-schedule" else (MANUSCRIPT / "diagrams" / f"{name}.md").read_text()
        rendered = mark(["--theme", "light", "-"], data=markup)
        images = re.findall(
            r'<img src="data:image/svg\+xml;base64,([A-Za-z0-9+/=]+)" alt="([^"]+)"',
            rendered,
        )
        if len(images) != 1:
            raise ValueError(f"{name}: expected one SVG with alternative text")
        svg, alt = images[0]
        (assets / f"{name}.svg").write_bytes(base64.b64decode(svg, validate=True))
        path = dist / page
        figure = (
            f'<figure class="pp-reader-diagram" id="{name}">\n'
            f'<img src="media/diagrams/{name}.svg" width="{width}" height="{height}" '
            f'alt="{alt}" loading="lazy" decoding="async">\n'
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
    write_policies(policies)
    plan = write_plan_reader(index, policies)
    registry, participants = write_registry(index)
    data = MEDIA / "data"
    dump_json(data / "policies.json", {"schema_version": 1, "edition": "2026-07-21",
                                     "source": source_for("policies"), "policies": policies})
    headings = list(re.finditer(r"(?m)^(#{3,4}) (.+)$", plan))
    sections = [{
        "title": heading[2], "level": len(heading[1]),
        "markdown": plan[heading.end():headings[i + 1].start() if i + 1 < len(headings) else len(plan)].strip(),
    } for i, heading in enumerate(headings)]
    for section in sections:
        section["policy_ids"] = list(dict.fromkeys(re.findall(r"\(policy-([1-8]-\d+)\.md\)", section["markdown"])))
    dump_json(data / "plan.json", {"schema_version": 1, "edition": "2026-07-21", "source": source_for("plan"),
                                  "opening_markdown": plan[:headings[0].start()].strip(), "sections": sections})
    dump_json(data / "registry.json", {"schema_version": 1, "edition": "2026-07-21",
                                      "source": source_for("registry"), "sections": registry,
                                      "address_pilot": {"selection_date": "2026-03-30", "participants": participants}})
    office(plan, policies, registry)
    cli = os.environ.get("SORANE_SITES_CLI", str(WORK / "toolchain/sites/packages/cli/src/main.ts"))
    command = ["node", cli] if cli.endswith(".ts") else [cli]
    subprocess.run([*command, "build", "--cwd", str(ROOT)], cwd=ROOT, check=True)
    publication_routing()
    publish_reader_diagrams(ROOT / "dist", policies)


if __name__ == "__main__":
    main()
