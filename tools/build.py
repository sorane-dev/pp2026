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
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zipfile import ZipFile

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
    return resolve_page("slides", path), resolve_page("doc", path)


def write_indexes(index):
    for kind, name, relative, _, count in SOURCES:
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
        elif kind == "plan":
            lines.append("## 重点的な取組")
            topical_pages = [11, 15, 18, 29, 36, 40, 42, 45]
            lines.append("\n".join(f"- [{label}](plan-{page:03}.md)"
                                   for label, page in zip(PILLARS, topical_pages)))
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
    deck = [front, f"## この資料について\n\n{ATTRIBUTION}\n\n各スライドの発表者ノートにページ全文を収録。"]
    kind = None
    for entry, (slides, body) in zip(index, editions):
        if kind != entry["kind"]:
            kind = entry["kind"]
            label = next(label for part, label, *_ in SOURCES if part == kind)
            doc.append(f"# {label} {{#{kind}}}")
        title = entry["title"]
        doc.extend([f"## {title}", body])
        # Use a fenced notes div. Headings become strong text within the notes.
        notes = re.sub(r"(?m)^### (.+)$", r"**\1**", body.rstrip())
        notes = re.sub(r"!\[([^\]]+)\]\(figures/[^)]+\)", r"図版「\1」（原典PDF参照）", notes)
        deck.append(f"## {title}\n\n{slides.strip()}\n\n::: notes\n\n{notes}\n\n:::")
        for caption, file in re.findall(r"!\[([^\]]+)\]\((figures/[^)]+)\)", body):
            deck.append(f"## {caption}\n\n[![]({file}){{height=3.0in}}]({entry['reference']})")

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

    path = dist / "_headers"
    headers = path.read_text()
    # Sites emits these assets at stable URLs. Browsers should revalidate them
    # as new editions of the site are uploaded.
    headers = headers.replace("public, max-age=31536000, immutable", "public, max-age=0, must-revalidate")
    scripts = set()
    for page in dist.glob("*.html"):
        for script in re.findall(r'<script type="module">(if\("serviceWorker".*?)</script>', page.read_text(), re.S):
            digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
            scripts.add(f"'sha256-{digest}'")
    if scripts:
        hashes = " ".join(sorted(scripts))
        headers = re.sub(r"script-src ([^;]+);", rf"script-src \1 {hashes};", headers)
    path.write_text(headers)


def main():
    for directory in ["content", "passages"]:
        shutil.rmtree(WORK / directory, ignore_errors=True)
        (WORK / directory).mkdir(parents=True)
    shutil.copytree(ROOT / "content", WORK / "content", dirs_exist_ok=True)
    shutil.rmtree(MEDIA / "figures", ignore_errors=True)
    shutil.copytree(MANUSCRIPT / "figures", MEDIA / "figures")
    index = json.loads((MANUSCRIPT / "index.json").read_text())
    with ThreadPoolExecutor(max_workers=6) as pool:
        editions = list(pool.map(emit_page, index))
    write_indexes(index)
    office(index, editions)
    cli = os.environ.get("SORANE_SITES_CLI", str(WORK / "toolchain/sites/packages/cli/src/main.ts"))
    command = ["node", cli] if cli.endswith(".ts") else [cli]
    subprocess.run([*command, "build", "--cwd", str(ROOT)], cwd=ROOT, check=True)
    publication_routing()


if __name__ == "__main__":
    main()
