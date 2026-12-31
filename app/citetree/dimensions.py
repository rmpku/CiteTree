"""Project fields and independent, overlapping institutional and scholar statistics."""
from collections import Counter, defaultdict
from functools import lru_cache
from html import escape
import json
from pathlib import Path
import re
import unicodedata

ROOT = Path(__file__).resolve().parents[1] / "rules"
RULES = json.loads((ROOT / "dimension_rules.json").read_text(encoding="utf8"))
DEFAULTS = {"discipline": "计算机", "researchField": "计算机视觉"}
LABELS = {
    "scholars": ("知名学者", "Scholars"),
    "universities": ("知名高校", "Universities"),
    "institutes": ("知名研究机构", "Research institutes"),
    "companies": ("知名大厂", "Major companies"),
}


def settings(data):
    result = {}
    for key, default in DEFAULTS.items():
        value = data.get(key, default)
        if not isinstance(value, str) or len(value) > 120:
            raise ValueError("请检查专业或研究领域 / Invalid field of study")
        result[key] = " ".join(value.split())
    return result


def label(job):
    return " · ".join(job[k] for k in DEFAULTS if job.get(k))


def normalize(s):
    return " ".join(unicodedata.normalize("NFKC", s).casefold().split())


def terms(value):
    for word in re.split(r"[,，;；、\n]", value or ""):
        key = normalize(word)
        if not key:
            continue
        group = next((g for g in RULES["fields"] if key in {normalize(w) for w in g}), [word.strip()])
        yield from group
        for related in RULES["broaderTerms"].get(group[0], []):
            yield from next(g for g in RULES["fields"] if g[0] == related)


def matches(value, strings):
    texts = [normalize(s) for s in strings if isinstance(s, str)]
    for term in terms(value):
        word = normalize(term)
        pattern = (
            re.escape(word)
            if re.search("[一-鿿]", word)
            else r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])"
        )
        if any(re.search(pattern, s) for s in texts):
            return term
    return ""


def computer_science(job):
    return "Computer Science" in terms(job.get("discipline", DEFAULTS["discipline"]))


@lru_cache(maxsize=1)
def catalog():
    base = json.loads((ROOT / "priority_rules.json").read_text(encoding="utf8"))
    extra = json.loads((ROOT / "insight_rules.json").read_text(encoding="utf8"))
    base["profiles"].update(extra["profiles"])
    groups = {kind: dict(RULES[kind]) for kind in ("universities", "institutes", "companies")}
    entries = {
        normalize(name): (kind, canonical)
        for kind, group in groups.items()
        for canonical, aliases in group.items()
        for name in [canonical, *aliases]
    }
    # Preserve the original university list. The other two lists take precedence.
    for name in base["institutions"] + extra["institutions"]:
        entries.setdefault(normalize(name), ("universities", name))
    for name, canonical in extra["aliases"].items():
        entries[normalize(name)] = entries[normalize(canonical)]
    base["institutions"] = sorted({name for _, name in entries.values()})
    return base, entries


@lru_cache(maxsize=4096)
def identify(raw, indexed=False):
    # Match whole names. An isolated brand or acronym needs indexed corroboration.
    text = re.sub(r"\s*\((?:china|usa|united states|中国)\)$", "", normalize(raw)).rstrip(".")
    if text == "microsoft corp":
        text = "microsoft corporation"
    entry = catalog()[1].get(text)
    if not entry:
        return ()
    kind, name = entry
    if not indexed and (re.fullmatch("[a-z0-9]+", text) or (kind == "companies" and len(text) <= 3)):
        return ()
    result = {(kind, name)}
    parent = RULES["labCompanies"].get(name)
    if parent:
        result.add(("companies", parent))
    return tuple(sorted(result))


def classify(names, indexed=()):
    groups = defaultdict(set)
    for raw in names:
        for kind, name in identify(raw, raw in indexed):
            groups[kind].add(name)
    return dict(groups)


class Breakdown:
    def __init__(self):
        self.groups = {k: defaultdict(set) for k in LABELS}
        self.related = set()
        self.discipline = set()
        self.affiliations = set()
        self.ids = set()

    def add(self, source, groups, authors, field, discipline, aff, ids):
        if field:
            self.related.add(source)
        if discipline:
            self.discipline.add(source)
        if aff:
            self.affiliations.add(source)
        if ids:
            self.ids.add(source)
        for key, orgs in groups.items():
            for org in orgs:
                self.groups[key][org].add(source)
        for aid, name, _, bio in authors:
            if bio:
                self.groups["scholars"][aid].add(source)

    def render(self, job, refs, items, parts, word, block, links, tr):
        total = len(refs)
        labels = {k: tr(*v) for k, v in LABELS.items()}
        has_field = bool(job.get("researchField"))
        groups = {k: set().union(*v.values()) for k, v in self.groups.items()}

        def stats(sources):
            ns = sorted(n for s in sources for n in refs[s])
            scores = Counter(items[n - 1].get("sentiment") for n in ns)
            return dict(
                works=len(sources),
                share=len(sources) / total if total else 0,
                relevant=len(self.related & sources),
                edges=len(ns),
                positive=scores["positive"],
                critical=scores["critical"],
                neutral=scores["neutral"],
                other=scores["unclear"],
                refs=ns,
            )

        result = {}
        for k, sources in groups.items():
            result[k] = dict(
                stats(sources),
                entities=len(self.groups[k]),
                available=len(self.ids if k == "scholars" else self.affiliations),
            )
        joint = groups["universities"] & groups["companies"]
        result["joint"] = stats(joint)
        result["field"] = stats(self.related)
        result["discipline"] = stats(self.discipline)
        if not total:
            return result
        block(tr("他引来源分析", "Citing communities"), "", "ct-dimensions")
        context = []
        for key, hits, caption in (
            ("discipline", self.discipline, tr("专业", "Discipline")),
            ("researchField", self.related, tr("研究领域", "Field")),
        ):
            if job.get(key):
                context.append(f"{caption} · {job[key]}  {len(hits)}/{total}")
        if context:
            msg = "　".join(context)
            parts.append('<p class="ct-context">' + escape(msg) + "</p>")
            word.append(dict(body=msg))
            note = tr(
                "依据他引题名和索引主题匹配关键词。未匹配的论文仍纳入统计。",
                "Title and topic keyword matches. All citing papers are retained.",
            )
            parts.append("<small>" + note + "</small>")
            word.append(dict(body=note))
        headings = tr(
            ["来源", "人数 / 家数", "论文占比", "他引论文", "领域匹配", "引用关系", "正向", "中性", "批判性"],
            ["Group", "Entities", "Share", "Works", "Field", "Links", "Positive", "Neutral", "Critical"],
        )
        show_unknown = any(d["other"] for d in result.values())
        if show_unknown:
            headings.append(tr("不明", "Unclear"))
        if not has_field:
            headings.pop(4)
        parts.append(
            '<table class="ct-matrix"><thead><tr>'
            + "".join(f"<th>{h}</th>" for h in headings)
            + "</tr></thead><tbody>"
        )
        for k, d in result.items():
            if k not in labels:
                continue
            vals = [
                d["entities"],
                f'{d["share"]:.1%}',
                d["works"],
                d["relevant"],
                d["edges"],
                d["positive"],
                d["neutral"],
                d["critical"],
            ]
            if show_unknown:
                vals.append(d["other"])
            if not has_field:
                vals.pop(3)
            if not d["available"]:
                vals = ["—"] * len(vals)
            parts.append(
                "<tr><th>" + labels[k] + "</th>" + "".join(f"<td>{v}</td>" for v in vals) + "</tr>"
            )
            word.append(
                dict(body=labels[k] + "　" + " · ".join(f"{h} {v}" for h, v in zip(headings[1:], vals)))
            )
        parts.append("</tbody></table>")
        notes = []
        if self.affiliations:
            firms = len(groups["companies"])
            if firms:
                notes.append(
                    tr(
                        f"在有知名大厂署名的 {firms} 篇论文中，{len(joint)} 篇也有名单内高校署名（{len(joint)/firms:.1%}）。",
                        f"{len(joint)} of {firms} company papers also list a featured university ({len(joint)/firms:.1%}).",
                    )
                )
            union = set().union(*groups.values())
            notes.append(
                tr(
                    f"四类合计覆盖 {len(union)}/{total} 篇，{sum(sum(s in g for g in groups.values())>1 for s in union)} 篇同时命中多类。",
                    f"The four groups cover {len(union)} of {total} distinct works.",
                )
            )
        if self.ids and groups["scholars"]:
            common = groups["scholars"] & (groups["institutes"] | groups["companies"])
            notes.append(
                tr(
                    f"知名学者参与署名的论文中，{len(common)} 篇同时列有知名研究机构或大厂。",
                    f"{len(common)} scholar works also list a featured institute or company.",
                )
            )
        if has_field and self.related and len(self.related) < total:
            field = result["field"]
            notes.append(
                tr(
                    f'领域匹配的 {field["works"]} 篇论文涉及 {field["edges"]} 条引用关系，其中 {field["positive"]} 条正向、{field["critical"]} 条批判性。',
                    f'{field["works"]} field matches yield {field["edges"]} citation links, including {field["positive"]} positive and {field["critical"]} critical.',
                )
            )
        if notes:
            parts.append("<p>" + " ".join(notes) + "</p>")
            word.append(dict(body=" ".join(notes)))
        note = tr(
            "按预设名单统计，每类按论文去重。企业研究院可同时计入研究机构和母公司。评价按引用关系计，不能归于个人或机构。— 表示缺少可核对信息。",
            "Preset lists, unique works per group. Corporate labs can also count towards their parent. Sentiment belongs to the citation, not the signatories. — means unavailable.",
        )
        parts.append("<small>" + note + "</small>")
        for name, entry in (
            (tr("高校与大厂共同署名", "University and company"), result["joint"]),
            (tr("研究领域匹配", "Field matches"), result["field"]),
        ):
            if entry["works"]:
                parts.append(
                    f'<details><summary>{name} · {entry["works"]}</summary>{links(entry["refs"])}</details>'
                )
                word.append(dict(body=name + "　" + " ".join(f"#{n}" for n in entry["refs"])))
        parts.append("</section>")
        word.append(dict(body=note))
        return result

    def charts(self, refs, items, parts, word, links, tr):
        categories = ("universities", "institutes", "companies")
        peak = max((len(v) for k in categories for v in self.groups[k].values()), default=1)
        for k in categories:
            label = tr(*LABELS[k])
            entities = self.groups[k]
            parts.append(
                f'<div class="ct-category" id="ct-{k}"><h4>{label} · {len(entities) if self.affiliations else "—"}</h4>'
            )
            word.append(dict(heading=label, body=""))
            if not entities:
                note = tr(
                    "未匹配到名单内单位" if self.affiliations else "署名信息不足",
                    "No matches" if self.affiliations else "Affiliations unavailable",
                )
                parts.append(f"<small>{note}</small>")
                word.append(dict(body=note))
            ordered = sorted(entities, key=lambda name: (-len(entities[name]), name))
            fold_tail = k != "companies" and len(ordered) > 5
            for i, name in enumerate(ordered):
                sources = entities[name]
                ns = sorted(n for s in sources for n in refs[s])
                positive = sum(items[n - 1].get("sentiment") == "positive" for n in ns)
                hits = len(sources)
                size = hits / peak
                if fold_tail and i == 5:
                    parts.append(
                        "<details><summary>"
                        + tr("显示其余单位", "More institutions")
                        + f" · {len(ordered)-5}</summary>"
                    )
                parts.append(
                    f'<details class="ct-rank-details"><summary><span class="ct-rank"><span>{escape(name)}</span><span class="ct-track"><i style="width:{size*100:.2f}%"></i></span><b>{hits}</b></span></summary>'
                )
                caption = tr(
                    f"论文 {hits} · 引用关系 {len(ns)} · 正向 {positive}",
                    f"Works {hits} · Links {len(ns)} · Positive {positive}",
                )
                parts.append(f"<small>{caption}</small>{links(ns)}</details>")
                word.append(
                    dict(
                        body=f"{name}　"
                        + "▇" * max(1, round(size * 12))
                        + "　"
                        + caption
                        + "　"
                        + " ".join(f"#{n}" for n in ns)
                    )
                )
            if fold_tail:
                parts.append("</details>")
            parts.append("</div>")
