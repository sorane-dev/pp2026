"""Publish the policy records as data and as soraneMark documents."""
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def escape(text):
    return re.sub(r"([\\`*_[\]<>|])", r"\\\1", text)

REIWA = re.compile(
    r"令和\s*(元|[0-9０-９]{1,2})\s*(年度|年)"
    r"(?:\s*([0-9０-９]{1,2})\s*月(?:\s*([0-9０-９]{1,2})\s*日)?)?"
    r"(末までに|末まで|以降|までに|まで|を目途に|中|末)?"
)
QUANTITY = re.compile(
    r"(?<![0-9０-９.,，．])(?P<approx>約\s*)?"
    r"(?P<value>[0-9０-９]+(?:[,，][0-9０-９]{3})*(?:[.．][0-9０-９]+)?)"
    r"\s*(?P<scale>[億万千])?\s*(?P<unit>か所|箇所|拠点|自治体|団体|施設|時間|週間|％|%|人|件|円|割)"
    r"(?P<comparison>以上|以下|未満|超|程度)?"
)
COMPARISONS = {"以上": "gte", "以下": "lte", "未満": "lt", "超": "gt", "程度": "approximate"}
SCALES = {"億": 100_000_000, "万": 10_000, "千": 1_000}
RELATIONS = {"以降": "from", "までに": "by", "まで": "through",
             "末までに": "by_end", "末まで": "through_end", "末": "end",
             "中": "during", "を目途に": "approximate"}


def periods(text):
    result = []
    for match in REIWA.finditer(text):
        year, calendar, month, day, qualifier = match.groups()
        # A statute's enactment year is not an implementation period.
        if re.match(r"\s*(法律|政令|内閣府令|省令)第?", text[match.end():]):
            continue
        result.append({
            "label": match[0], "year": 2018 + (1 if year == "元" else int(year)),
            "calendar": "fiscal" if calendar == "年度" else "calendar",
            "month": int(month) if month else None, "day": int(day) if day else None,
            "relation": RELATIONS.get(qualifier, "reference"),
        })
    return result


def quantities(text):
    result = []
    for match in QUANTITY.finditer(text):
        number = unicodedata.normalize("NFKC", match["value"]).replace(",", "")
        value = float(number) if "." in number else int(number)
        comparison = COMPARISONS.get(match["comparison"])
        result.append({
            "label": match[0], "value": value * SCALES.get(match["scale"], 1),
            "unit": unicodedata.normalize("NFKC", match["unit"]),
            "comparison": comparison or ("approximate" if match["approx"] else "reference"),
        })
    return result


def load_policies():
    source = json.loads((ROOT / "manuscript/policies.json").read_text())
    ids = [item["id"] for item in source]
    if len(ids) != 381 or len(ids) != len(set(ids)):
        raise ValueError("Expected 381 unique policies")
    result = []
    for item in source:
        id_ = item["id"]
        if not re.fullmatch(r"[1-8]-[1-9]\d*", id_) or int(id_[0]) != item["pillar"]:
            raise ValueError(f"Invalid policy ID or pillar: {id_}")
        goals = []
        for i, text in enumerate(item["goals"], 1):
            time_expressions = periods(text)
            goal = {"id": f"goal-{i}", "text": text, "time_expressions": time_expressions,
                    "quantity_expressions": quantities(text)}
            label, sep, action = text.partition("：")
            if sep and time_expressions and label.strip() == time_expressions[0]["label"]:
                goal["scheduled_action"] = {"period": time_expressions[0], "action": action.strip()}
            goals.append(goal)
        result.append({**item, "goals": goals, "url": f"policy-{id_}.html"})
    return result


def dump_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def document(title, body, source, **extra):
    metadata = {"type": "reference", "title": title, "lang": "ja", **extra,
                "sources": [source]}
    return "---\n" + "".join(f"{k}: {json.dumps(v, ensure_ascii=False)}\n" for k, v in metadata.items()) + "---\n\n" + body.strip() + "\n"


def policy_body(item):
    lines = ["## 担当", "", "- 主担当府省庁　" + "、".join(item["lead_agencies"]),
             "- 関係府省庁　" + ("、".join(item["related_agencies"]) or "―"),
             "", "## 取組概要", "",
             *("- " + escape(text) for text in item["overview"]),
             "", "## 目標と取組期限", "",
             *("- " + escape(goal["text"]) for goal in item["goals"])]
    if item["notes"]:
        lines.extend(["", "## 備考", "", *("- " + escape(text) for text in item["notes"])])
    return "\n".join(lines)
