#!/usr/bin/env python3
"""Import the pinned Cabinet decision PDFs into editable soraneMark."""
import hashlib
import re
import shutil
import subprocess
import unicodedata
from urllib.request import Request, urlopen

from structured import ROOT, document, dump_json, escape

BASE = "https://www.digital.go.jp/assets/contents/node/basic_page/field_ref_resources/5ecac8cc-50f1-4168-b989-2bcaabffe870/"
OFFICIAL = "https://www.digital.go.jp/policies/priority-policy-program"
SOURCES = [
    ("plan", "本文", "208168e8/20260721_policies_priority_outline_03.pdf",
     "089e02e814b5c68f4a5e48a5d9d4a951f2687c368f6435910187a0906d18b844", 47),
    ("policies", "重点政策一覧", "a9e38e03/20260721_policies_priority_outline_04.pdf",
     "67b8a273f3dd171e8c5737b8ccfcb63e84af31d73eb7112c4303d7d7b3cb2628", 114),
    ("registry", "公的基礎情報データベース整備改善計画", "3ef4012a/20260721_policies_priority_outline_05.pdf",
     "06ed994e2572c789160817acbb4dbdc7a58b6a1fee7959860c26b056301eabd3", 28),
]
TITLE = "デジタル社会の実現に向けた重点計画"
POLICY = re.compile(r"^([１-８1-8])[－-]([０-９0-9]+)\s+(.+)$", re.M)
HEADING = re.compile(r"^(?:第[１２３123][ 　]+|[１-９1-9]．|[（(][１-９1-9][）)]|[①-⑳]\s+|[ア-ン]\s+|別紙[１-９1-9]\s+|参考$)")
FOOTER = re.compile(r"^ +[0-9０-９]+ *$")
TABULAR_REGISTRY_PAGES = {20, 21, 22, 23, 26}
REGISTRY_FIGURES = {
    10: ["法人ベース・レジストリのシステム構成（現状）", "法人ベース・レジストリのシステム構成（今後のイメージ）"],
    11: ["商業・法人登記関係データベースの実施時期"],
    16: ["不動産ベース・レジストリの実施時期"],
    19: ["住所・所在地関係データベースの実施時期"],
}
FIGURE_TEXT = {
    (10, 0): "図の記載をテキスト化。システム整備後、法務省の登記情報システムから法人DBへ連携する。住所と郵便番号も法人DBに連携する。デジタル庁の情報交換システムは、法人DBとAPI・GUIによる情報連携を通じて行政機関等に提供する。",
    (10, 1): "図の記載をテキスト化。行政機関等保有データをAPI・GUIで提供する。データ種別は、誰でも利用可能なオープンデータ、民間事業者のうち特定の者に提供する民間限定提供データ、行政内部のみに提供する行政内部提供データ。",
    (11, 0): """図の記載をテキスト化。対象は令和7〜11年度。

| ユースケース | 図中の工程 |
| --- | --- |
| 添付書面の省略（GUI） | 令和7年度にデータベース整備等。令和8年度に既存利用者の接続切替と順次提供。令和9年度に利用促進。 |
| 添付書面の省略（API） | 令和7年度にデータベース整備等。令和8〜11年度に既存利用者の順次切替と利用促進。 |
| データベースを利用した登記情報の確認 | 令和7年度にデータベース整備等。令和8年度に順次提供し、令和9〜11年度に利用促進。 |
| 申請項目の自動入力 | 令和7年度にデータベース整備等。令和8年度に接続先開発、令和9〜11年度に利用促進。 |
| 変更届出の省略 | 令和7年度にデータベース整備等。令和8年度に接続先開発（厚労省・経産省）、令和9〜11年度に利用促進。 |
| 登記データセットの利用 | 令和7〜8年度に既存利用者の切替時期調整。令和8年度にシステム整備等。令和9〜11年度に既存利用者の順次切替。 |""",
    (16, 0): """図の記載をテキスト化。対象は令和7〜11年度。

| ユースケース | 図中の工程 |
| --- | --- |
| 添付書面の省略・データベースを利用した登記情報の確認 | データベース整備等（登記・地図）を進め、令和9年度と令和10年度の境付近に第1弾リリース予定（地図）、令和10年度に第2弾リリース予定（登記）。既存利用者の接続切替と順次提供を経て利用促進。 |
| 登記データセットの利用 | データベース整備等を進め、令和10〜11年度に利用促進・既存利用者の順次切替。 |
| 土地所有等情報の把握等 | 年次データ等を活用した分析を経てデータ整備。 |""",
    (19, 0): """図の記載をテキスト化。対象は令和7〜11年度。

| ユースケース | 図中の工程 |
| --- | --- |
| 町字データ | 令和7年度に町字整備。令和8〜11年度に提供。 |
| 申請項目の入力の省略 | 令和7年度に郵便番号との紐付け。令和8〜11年度に利用促進。 |
| 町字より下位のデータ整備（文字情報・地図情報） | 不動産ベース・レジストリを整備。令和8年度にパイロット開発と連携要件の策定、令和9年度に実証を始め、方針を検討。 |""",
}


def download(url, path):
    req = Request(url, headers={"User-Agent": "sorane-pp2026-importer/1.0"})
    tmp = path.with_suffix(path.suffix + ".tmp")
    with urlopen(req, timeout=30) as response, tmp.open("wb") as out:
        shutil.copyfileobj(response, out)
    tmp.replace(path)


def join_lines(lines):
    text = ""
    for line in lines:
        line = line.strip()
        if not line:
            continue
        # Poppler keeps inter-word Western spaces within a line. Supply one
        # when a PDF line wraps between two Latin words.
        if re.search(r"[a-zA-Z0-9.,;:]$", text) and re.match(r"[a-zA-Z0-9]", line):
            text += " "
        text += line
    return text


def source_link(url, label, page):
    return f"[デジタル庁「{label}」 PDF {page}ページ]({url}#page={page})"


def source_pages(path, is_policy):
    options = [] if is_policy else ["-layout"]
    data = subprocess.check_output(["pdftotext", *options, "-enc", "UTF-8", str(path), "-"], text=True)
    return data.rstrip("\f").split("\f")


def fixed_width(text):
    return "```text\n" + text.strip("\n").rstrip() + "\n```"


def prose(text, page, kind):
    lines = text.splitlines()
    # Only discard the standalone printed page number at the end.
    while lines and not lines[-1].strip():
        lines.pop()
    if lines and (FOOTER.fullmatch(lines[-1]) or (len(lines) == 1 and lines[-1].strip().isdigit())):
        lines.pop()
    if kind == "registry" and page in (27, 28):
        header = next(i for i, line in enumerate(lines) if line.startswith("No."))
        rows = [re.split(r"\s{2,}", line.strip()) for line in lines[header:] if line.strip()]
        if len(rows) != (26 if page == 27 else 8) or any(len(row) != 4 for row in rows):
            raise ValueError(f"Unexpected municipality table layout on page {page}")
        title = join_lines(lines[:header])
        table = ["| " + " | ".join(map(escape, rows[0])) + " |", "| --- | --- | --- | --- |"]
        table += ["| " + " | ".join(map(escape, row)) + " |" for row in rows[1:]]
        return "### " + escape(title) + "\n\n" + "\n".join(table), [title]
    if kind == "registry" and page in TABULAR_REGISTRY_PAGES:
        return fixed_width("\n".join(lines)), []
    blocks, headings, paragraph = [], [], []
    for line in lines:
        stripped = line.strip()
        if not stripped or HEADING.match(stripped) or stripped.startswith(("○", "〇", "", "・")):
            if paragraph:
                blocks.append(escape(join_lines(paragraph)))
                paragraph = []
        if not stripped:
            continue
        if HEADING.match(stripped):
            headings.append(stripped)
            blocks.append("### " + escape(stripped))
        else:
            if paragraph and (re.match(r"^\s*[0-9]{1,2} +\S", line)
                              or (line.startswith("  ") and paragraph[-1].endswith("。"))):
                blocks.append(escape(join_lines(paragraph)))
                paragraph = []
            paragraph.append(stripped)
    if paragraph:
        blocks.append(escape(join_lines(paragraph)))
    return "\n\n".join(blocks), headings


def policies(text):
    lines = text.rstrip().splitlines()
    if lines and re.fullmatch(r"[0-9０-９]+", lines[-1].strip()):
        lines.pop()
    text = "\n".join(lines)
    matches = list(POLICY.finditer(text))
    blocks, entries = [], []
    prefix = text[:matches[0].start()].strip() if matches else text.strip()
    if prefix:
        blocks.append(policy_paragraphs(prefix))
    for i, match in enumerate(matches):
        tail = text[match.end(): matches[i+1].start() if i+1 < len(matches) else len(text)]
        continuation, divider, body = tail.partition("【取組概要】")
        if not divider:
            raise ValueError(f"Unrecognized policy boundary after {match.group(0)}")
        title = join_lines([match[3], *continuation.splitlines()])
        id_ = unicodedata.normalize("NFKC", match[1] + "-" + match[2])
        entries.append((id_, title))
        # Preserve the section labels, bullet content and ministry text verbatim.
        blocks.append(f"### {id_} {escape(title)}\n\n" + policy_paragraphs(divider + body))
    return "\n\n".join(blocks), entries


def policy_paragraphs(text):
    chunks = re.split(r"(?m)^\s*(?=[○〇]|【取組概要】|【目標と取組期限】|【主担当府省庁】|【備考】)", text)
    blocks = []
    for chunk in chunks:
        s = join_lines(chunk.splitlines())
        if not s:
            continue
        label = re.match(r"^【[^】]+】", s)
        if label and label[0] in {"【取組概要】", "【目標と取組期限】", "【備考】"}:
            blocks.append("**" + label[0] + "**")
            s = s[label.end():].strip()
        if s:
            blocks.append("- " + escape(s[1:].strip()) if s.startswith("") else escape(s))
    return "\n\n".join(blocks)


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def main():
    cache = ROOT / ".work" / "original"
    cache.mkdir(parents=True, exist_ok=True)
    index = []
    all_policies = []
    for kind, label, relative, digest, count in SOURCES:
        url = BASE + relative
        path = cache / f"{kind}.pdf"
        if not path.exists():
            download(url, path)
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Digest mismatch for {path}; verify the official edition before importing")
        pages = source_pages(path, kind == "policies")
        if len(pages) != count:
            raise ValueError(f"Expected {count} pages in {path}, found {len(pages)}")
        for number, text in enumerate(pages, 1):
            slug = f"{kind}-{number:03}"
            title = f"{label} · PDF {number}ページ"
            entries = []
            toc = ((kind == "plan" and number in (3, 4)) or (kind == "policies" and number <= 5)
                   or (kind == "registry" and number <= 2))
            if toc:
                # These are printed source TOCs. Use the layout extraction to
                # preserve both columns and keep the printed page numbers.
                if kind == "policies":
                    text = subprocess.check_output(["pdftotext", "-f", str(number), "-l", str(number),
                                                    "-layout", str(path), "-"], text=True).rstrip("\f")
                body, headings = fixed_width(text), ["目次"]
            elif kind == "policies":
                body, entries = policies(text)
                headings = [f"{id_} {name}" for id_, name in sorted(entries, key=lambda item: tuple(map(int, item[0].split("-"))))]
                all_policies.extend(id_ for id_, _ in entries)
            else:
                body, headings = prose(text, number, kind)
            link = source_link(url, label, number)
            figures = REGISTRY_FIGURES.get(number, []) if kind == "registry" else []
            if figures:
                figure_dir = ROOT / "manuscript" / "figures"
                figure_dir.mkdir(parents=True, exist_ok=True)
                stem = f"{slug}-figure"
                subprocess.run(["pdfimages", "-f", str(number), "-l", str(number), "-png",
                                str(path), str(figure_dir / stem)], check=True)
                for i, caption in enumerate(figures):
                    name = f"{stem}-{i:03}.png"
                    if not (figure_dir / name).is_file():
                        raise ValueError(f"Missing figure {name}")
                    body += f"\n\n### {caption}\n\n![{caption}](figures/{name})\n\n{FIGURE_TEXT[number, i]}"
                if not headings:
                    headings = figures
            if kind == "policies" and number == 114:
                body = "### 8-6 政府情報システムの一元的なプロジェクト監理の実施等（続き）\n\n" + body
                headings = ["8-6 政府情報システムの一元的なプロジェクト監理の実施等（続き）"]

            source_meta = {
                "title": f"デジタル庁「{label}」 PDF {number}ページ",
                "resource": f"{url}#page={number}",
            }
            nav = ["[資料の目次](" + kind + ".md)"]
            if number > 1:
                nav.append(f"[前ページ]({kind}-{number-1:03}.md)")
            if number < count:
                nav.append(f"[次ページ]({kind}-{number+1:03}.md)")
            focus = headings[:3] or [label]
            selector = ":::only[web,doc]" if toc else ":::exclude[slides]"
            page_body = "\n\n".join([
                f":::only[web]\n{'　|　'.join(nav)}\n:::",
                f":::only[web,doc]\n出典 {link}。Sorane が原典を抽出・整形。\n:::",
                # Every slide has this source page's full reading text in its notes.
                ":::slide-only\n" + "\n".join("- " + escape(item) for item in focus[:3]) + f"\n\n{link}\n:::",
                selector + "\n" + body.strip() + "\n:::",
            ])
            source = document(
                title, page_body, source_meta,
                doc_part=label, source_page=number, fiscal_year="R8",
            )
            write(ROOT / "manuscript" / "pages" / f"{slug}.md", source)
            index.append({"file": slug, "kind": kind, "page": number, "title": title, "headings": headings,
                          "policies": [id_ for id_, _ in entries], "reference": f"{url}#page={number}", "toc": toc})
    counts = [31, 21, 207, 52, 25, 14, 25, 6]
    expected = {f"{group}-{i}" for group, count in enumerate(counts, 1) for i in range(1, count+1)}
    if len(all_policies) != len(expected) or set(all_policies) != expected:
        raise ValueError("Policy IDs are missing or duplicated")
    dump_json(ROOT / "manuscript" / "index.json", index)
    print(f"{len(index)} source pages and {len(all_policies)} policies")


if __name__ == "__main__":
    main()
