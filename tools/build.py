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
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zipfile import ZipFile

from dads import copy_fonts, style_html
from import_plan import OFFICIAL, ROOT, SOURCES, TITLE, escape

WORK = ROOT / ".work"
MANUSCRIPT = ROOT / "manuscript"
PAGES = MANUSCRIPT / "pages"
MEDIA = ROOT / "media"
MARK = os.environ.get("SORANE_MARKUP_BIN", str(WORK / "toolchain/mark/target/release/sorane-render"))
CJK_FONT = b"BIZ UDGothic"
ATTRIBUTION = f"2026年7月21日閣議決定。出典は[デジタル庁「{TITLE}」]({OFFICIAL})。Sorane が公開PDFを抽出・整形。"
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


def emit_page(entry):
    file = entry["file"]
    path = PAGES / (file + ".md")
    web = resolve_page("web", path, keep=True)
    web = web.replace("](figures/", "](media/figures/")
    web = re.sub(r"(?m)^### ", "## ", web)
    if entry["toc"] or (entry["kind"] == "plan" and entry["page"] >= 5):
        # Printed indexes and mirrored source pages remain readable. Retrieval
        # uses the corresponding section of the continuous reader.
        web = web.replace("---\n", "---\nwebmcp_passages: false\n", 1)
    (WORK / "content" / (file + ".md")).write_text(web)
    chunks = mark(["--target", "rag", "--chunks-json", "--max-chunk-chars", "620",
                   "--chunk-overlap", "55", "--max-heading-level", "3", "--attach-footnotes",
                   "--repeat-table-headers", "--expand-fences", str(path)])
    passage = json.loads(chunks)
    # Even image-only source pages have searchable alt text.
    if not passage["chunks"] and not entry["toc"]:
        raise ValueError(f"No RAG passages in {file}")
    if passage["chunks"]:
        if entry["kind"] == "policies":
            for chunk in passage["chunks"]:
                headings = chunk["heading_path"]
                policy_id = re.match(r"^([1-8]-\d+)\s", headings[-1]) if headings else None
                if policy_id:
                    chunk.setdefault("metadata", {})["policy_ids"] = [policy_id[1]]
        (WORK / "passages" / (file + ".chunks.json")).write_text(json.dumps(passage, ensure_ascii=False))
    return resolve_page("doc", path)


def write_indexes(index):
    for kind, name, relative, _, count in SOURCES:
        if kind == "plan":
            continue
        lines = [f'---\ntype: reference\ntitle: {json.dumps(name, ensure_ascii=False)}\n---',
                 f"[原典PDF](https://www.digital.go.jp/assets/contents/node/basic_page/field_ref_resources/5ecac8cc-50f1-4168-b989-2bcaabffe870/{relative}) · {count}ページ"]
        entries = [entry for entry in index if entry["kind"] == kind]
        if kind == "policies":
            for pillar, label in enumerate(PILLARS, 1):
                lines += [f"## {label}", "\n".join(
                    f'- [{escape(heading)}]({entry["file"]}.md#{heading_slug(heading)})'
                    for entry in entries
                    for heading in entry["headings"]
                    if heading.startswith(f"{pillar}-")
                )]
        else:
            lines += ["## データベース別",
                      "- [法人](registry-003.md) · [不動産](registry-012.md) · [住所・所在地](registry-017.md)",
                      "- [政策効果](registry-024.md) · [切替予定](registry-026.md) · [実証参加団体](registry-027.md)"]
        lines.append("## 原典ページ順")
        for entry in entries:
            headings = entry["headings"]
            detail = " — " + escape(" ／ ".join(headings[:2])) if headings else ""
            remaining = f" ほか{len(headings)-2}件" if len(headings) > 2 else ""
            lines.append(f'- [{entry["page"]}ページ]({entry["file"]}.md){detail}{remaining}')
        (WORK / "content" / (kind + ".md")).write_text("\n\n".join(lines) + "\n")


def heading_slug(heading):
    # Sites' default heading anchor, with a unique policy number in the title.
    base = re.sub(r"[*_`~]", "", heading.strip().lower())
    base = re.sub(r"\s+", "-", base)
    base = re.sub(r"[^A-Za-z0-9_぀-ヿ㐀-鿿豈-﫿ｦ-ﾟ-]", "", base)
    return re.sub(r"-+", "-", base).strip("-")


def write_plan_reader(index):
    chapter_pages = dict(zip([11, 15, 18, 29, 36, 40, 42, 45], "１２３４５６７８"))
    chapters = []
    blocks = []
    sources = {}
    chunks = []
    slugs = {}
    policies = {
        heading.split(" ", 1)[0]: f'{entry["file"]}.md#{heading_slug(heading)}'
        for entry in index if entry["kind"] == "policies"
        for heading in entry["headings"] if heading.split(" ", 1)[0] in entry["policies"]
    }

    def link_policy(match):
        id_ = unicodedata.normalize("NFKC", match[2] + "-" + match[3])
        href = policies.get(id_)
        return f"- [{match[1]}]({href})" if href else match[0]

    for entry in index:
        if entry["kind"] != "plan":
            continue
        number = entry["page"]
        if number < 5:
            continue
        marker = f"原典位置 {number:02}"
        source = {"title": f"デジタル庁「本文」 PDF {number}ページ", "resource": entry["reference"]}
        sources[heading_slug(marker)] = [source]
        blocks.append(f'## {marker}\n\n[デジタル庁 PDF {number}ページ]({source["resource"]})')
        page_markdown = resolve_page("web", PAGES / (entry["file"] + ".md"))
        _, _, text = page_markdown.split("\n\n", 2)

        def choose_heading(match):
            heading = match[1]
            key = heading_slug(heading)
            slugs[key] = slugs.get(key, 0) + 1
            slug = key if slugs[key] == 1 else f"{key}-{slugs[key]}"
            sources[slug] = [source]
            major = re.match(r"^[１-４]．", heading)
            pillar = chapter_pages.get(number)
            major = major or (pillar and heading.startswith(f"（{pillar}）"))
            if major:
                title = re.sub(r"^(?:[１-４]．|（[１-８]）)\s*", "", heading)
                chapters.append((title, slug))
            return ("### " if major else "#### ") + heading

        text = re.sub(r"(?m)^### (.+)$", choose_heading, text)
        blocks.append(re.sub(r"(?m)^[・][ \t]*(([１-８])[－-]([０-９0-9]+)[ \t]+.+)$", link_policy, text))
        chunk_path = WORK / "passages" / (entry["file"] + ".chunks.json")
        for chunk in json.loads(chunk_path.read_text())["chunks"]:
            # Preserve Mark's passages. Use the reader's source marker as a
            # fallback when a passage starts before a printed heading.
            leaf = (chunk["heading_path"] or [None])[-1]
            label = leaf if leaf and sources.get(heading_slug(leaf)) == [source] else marker
            chunks.append({**chunk, "id": f'{entry["file"]}/{chunk["id"]}',
                           "heading_id": heading_slug(label),
                           "heading_path": [*(chunk["heading_path"][:-1]), label]})
        chunk_path.unlink()
    if len(chapters) != 12:
        raise ValueError(f"Expected 12 reading sections, found {len(chapters)}")
    jump_list = "\n".join(f"- [{title}](#{slug})" for title, slug in chapters)
    front = "---\ntype: reference\ntitle: 本文\ndescription: 目指す社会と重点的な取組を章ごとに読む\n"
    front += "section_sources: " + json.dumps(sources, ensure_ascii=False) + "\n---"
    intro = "2026年7月21日閣議決定。[重点政策一覧](policies.md) · [整備改善計画](registry.md) · [AIに質問する](assistant.md)"
    back = "## 原典の表紙・目次\n\n"
    back += "[表紙](plan-001.md) · [計画の法的位置付け](plan-002.md) · [目次](plan-003.md) · [目次の続き](plan-004.md)"
    (WORK / "content/plan.md").write_text("\n\n".join([front, intro, "## 章を選ぶ", jump_list, *blocks, back]) + "\n")
    (WORK / "passages/plan.chunks.json").write_text(json.dumps({"chunks": chunks}, ensure_ascii=False))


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


def office(index, editions):
    downloads = MEDIA / "downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    front = f'---\ntitle: "{TITLE}"\nsubtitle: "2026年7月21日閣議決定・全文閲覧版"\nlang: ja-JP\n---\n\n'
    contents = "\n".join(f"- [{label}](#{part})" for part, label, *_ in SOURCES)
    doc = [front, ATTRIBUTION, "## 目次\n\n" + contents]
    deck = [resolve_page("slides", MANUSCRIPT / "overview.md", keep=True)]
    kind = None
    for entry, body in zip(index, editions):
        if kind != entry["kind"]:
            kind = entry["kind"]
            label = next(label for part, label, *_ in SOURCES if part == kind)
            doc.append(f"# {label} {{#{kind}}}")
        title = entry["title"]
        doc.extend([f"## {title}", body])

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
    reader = plan.read_text().replace("</head>", '<script type="module" src="media/plan-reader.mjs"></script>\n</head>', 1)
    # Sites sanitizes authored HTML. Wrap the already escaped provenance links
    # in native disclosure widgets after markdown rendering.
    reader, markers = re.subn(
        r'(<h2 id="原典位置-\d+">[^\n]+</h2>)\n(<p>[^\n]+</p>)',
        r'\1\n<details><summary>原典を確認</summary>\2</details>',
        reader,
    )
    if markers != 43:
        raise ValueError(f"Missing provenance links in reader: found {markers}")
    plan.write_text(reader)

    path = dist / "_headers"
    headers = path.read_text()
    # Sites emits these assets at stable URLs. Browsers should revalidate them
    # as new editions of the site are uploaded.
    headers = headers.replace("public, max-age=31536000, immutable", "public, max-age=0, must-revalidate")
    scripts = set()
    for page in dist.glob("*.html"):
        html = style_html(page.read_text())
        page.write_text(html)
        for script in re.findall(r'<script type="module">(if\("serviceWorker".*?)</script>', html, re.S):
            digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
            scripts.add(f"'sha256-{digest}'")
    if scripts:
        hashes = " ".join(sorted(scripts))
        headers = re.sub(r"script-src ([^;]+);", rf"script-src \1 {hashes};", headers)
    path.write_text(headers)


def publish_reader_diagrams(dist):
    """Add editorial figures to the reading view after Sites builds retrieval data."""
    diagrams = (
        ("mcp-schedule", "plan.html",
         "○AI エージェントがセキュリティの確保を前提としつつ",
         "行政システムのMCP等対応の工程",
         "policies-011.html#" + heading_slug(
             "1-14 AI エージェントによる政府・デジタル庁システムへのアクセス環境（MCP 等）の整備"
         ), "根拠となる施策 1-14 の目標と取組期限", (430, 140)),
        ("registry-prefill", "registry-005.html", "(b) 申請項目の入力の省略",
         "電子申請で登記情報を使う流れ", "#registry-prefill-text",
         "根拠となる「申請項目の入力の省略」", (208, 362)),
    )
    assets = dist / "media/diagrams"
    assets.mkdir(parents=True, exist_ok=True)
    for name, page, start, caption, href, link, (width, height) in diagrams:
        rendered = mark(["--theme", "light", str(MANUSCRIPT / "diagrams" / f"{name}.md")])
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
    with ThreadPoolExecutor(max_workers=6) as pool:
        editions = list(pool.map(emit_page, index))
    write_indexes(index)
    write_plan_reader(index)
    office(index, editions)
    cli = os.environ.get("SORANE_SITES_CLI", str(WORK / "toolchain/sites/packages/cli/src/main.ts"))
    command = ["node", cli] if cli.endswith(".ts") else [cli]
    subprocess.run([*command, "build", "--cwd", str(ROOT)], cwd=ROOT, check=True)
    publication_routing()
    publish_reader_diagrams(ROOT / "dist")


if __name__ == "__main__":
    main()
