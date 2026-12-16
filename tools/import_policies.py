#!/usr/bin/env python3
"""Import the two columns separately before assigning text to policies."""
import hashlib
import json
import re
import subprocess
import unicodedata

from import_plan import POLICY, ROOT, SOURCES, join_lines

ORG_NAMES = """
内閣官房 内閣法制局 人事院 内閣府 宮内庁 公正取引委員会 警察庁 個人情報保護委員会
カジノ管理委員会 金融庁 消費者庁 こども家庭庁 復興庁 総務省 法務省 外務省 財務省
文部科学省 厚生労働省 農林水産省 経済産業省 国土交通省 環境省 防衛省 デジタル庁
""".split()
ORG = re.compile("|".join(sorted(ORG_NAMES, key=len, reverse=True)))
FIELDS = re.compile(r"【(取組概要|目標と取組期限|主担当府省庁|関係府省庁|備考)】")


def read_columns(path):
    columns = []
    for x, width in ((0, 398), (398, 445)):
        result = subprocess.check_output([
            "pdftotext", "-f", "6", "-l", "114", "-x", str(x), "-W", str(width),
            "-H", "568", "-layout", str(path), "-",
        ], text=True)
        pages = result.rstrip("\f").split("\f")
        assert len(pages) == 109
        columns.append(pages)
    lines = []
    for pair in zip(*columns):
        for column in pair:
            segment = [line.strip() for line in column.splitlines() if line.strip()]
            if segment and segment[-1].isdigit():
                segment.pop()
            lines.extend(segment)
    return "\n".join(lines)


def blocks(source):
    return [text for chunk in re.split(r"(?m)^(?:[○〇]\s*)", source)
            if (text := join_lines(chunk.splitlines()))]


def organization_list(source):
    text = re.sub(r"\s+", "", re.sub(r"(?m)^\d+$", "", source))
    matches = ORG.findall(text)
    if text not in {"―", "－", "-"} and "".join(matches) != text:
        raise ValueError(f"Unrecognized organization field: {source!r}")
    return matches


def parse(text):
    # Legal citations printed as footnotes may follow the organizations.
    records = []
    matches = list(POLICY.finditer(text))
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        split = FIELDS.split(text[match.end():end])
        title = join_lines([match[3], *split[0].splitlines()])
        fields = dict(zip(split[1::2], split[2::2]))
        if len(fields) != len(split[1::2]):
            raise ValueError(f"Repeated field: {title}")
        id_ = unicodedata.normalize("NFKC", f"{match[1]}-{match[2]}")
        related = fields["関係府省庁"].strip()
        related, *footnotes = re.split(r"(?=\n(?:[0-9]+\n)?[「号])", related, maxsplit=1)
        footnote = "".join(footnotes)
        # The first legal citation wraps from one column onto the next.
        if id_ == "1-23":
            footnote = footnote.rstrip() + " 号）。"
        if id_ == "1-24" and footnote.strip() == "号）。":
            footnote = ""
        record = {
            "id": id_, "title": title, "pillar": int(id_.split("-")[0]),
            "lead_agencies": organization_list(fields["主担当府省庁"]),
            "related_agencies": organization_list(related),
            "overview": blocks(fields["取組概要"]),
            "goals": blocks(fields["目標と取組期限"]),
            "notes": blocks(fields.get("備考", "")) + blocks(footnote),
        }
        assert record["lead_agencies"] and record["overview"] and record["goals"], id_
        records.append(record)
    assert len(records) == len({row["id"] for row in records}) == 381
    return sorted(records, key=lambda row: tuple(map(int, row["id"].split("-"))))


def main():
    path = ROOT / ".work/original/policies.pdf"
    digest = next(row[3] for row in SOURCES if row[0] == "policies")
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError("Unexpected edition of the policy PDF")
    output = ROOT / "manuscript/policies.json"
    output.write_text(json.dumps(parse(read_columns(path)), ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
