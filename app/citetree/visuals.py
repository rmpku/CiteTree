"""Render offline report figures from the same evidence and revision as the report."""
from collections import Counter, defaultdict
from html import escape
from itertools import combinations
import math
import re

TONES = ("positive", "neutral", "critical", "unclear")
COLORS = ("#10866b", "#648bc7", "#e5845a", "#a1acb6", "#9576c2", "#3badb4")
# Other country codes remain visible as supplied by the index.
COUNTRIES = {
    "CN": "中国",
    "HK": "中国香港",
    "MO": "中国澳门",
    "TW": "中国台湾",
    "US": "美国",
    "AU": "澳大利亚",
    "SG": "新加坡",
    "GB": "英国",
    "FR": "法国",
    "KR": "韩国",
    "IN": "印度",
    "DE": "德国",
    "RU": "俄罗斯",
    "CH": "瑞士",
    "IT": "意大利",
    "GR": "希腊",
    "CO": "哥伦比亚",
    "CY": "塞浦路斯",
    "BD": "孟加拉国",
    "JP": "日本",
    "CA": "加拿大",
    "NL": "荷兰",
    "ES": "西班牙",
    "SE": "瑞典",
    "BR": "巴西",
    "IL": "以色列",
    "DK": "丹麦",
    "AT": "奥地利",
    "BE": "比利时",
    "PL": "波兰",
    "NZ": "新西兰",
    "FI": "芬兰",
    "IE": "爱尔兰",
}
ICONS = (
    "M5 3h10l4 4v14H5z M14 3v5h5 M9 12h6m-6 4h4",
    "M8 11H4V5h6v6q0 6-6 7 M18 11h-4V5h6v6q0 6-6 7",
    "M3 20v-2a6 5 0 0 1 12 0v2 M13 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M16 4q6 3 0 6 M17 14q5 1 4 6",
    "M2 9l10-6 10 6H2 M5 12v6m5-6v6m4-6v6m5-6v6M2 21h20",
    "M19 9a7 7 0 1 0-14 0 7 7 0 1 0 14 0 M8 15l-1 7 5-3 5 3-1-7",
)


def refs(numbers, label):
    if not numbers:
        return ""
    return f' data-cites="{" ".join(map(str,sorted(numbers)))}" data-caption="{escape(label)}"'


def panel(title, body, note="", css=""):
    caption = f"<small>{escape(note)}</small>" if note else ""
    return f'<figure class="cv-panel {css}"><figcaption>{escape(title)}</figcaption>{body}{caption}</figure>'


def donut(rows, unit):
    total = sum(row[1] for row in rows)
    offset = 0
    slices, legend = [], []
    for (label, n, numbers), color in zip(rows, COLORS):
        percent = 100 * n / total if total else 0
        if n:
            gap = min(0.65, percent / 4) if n < total else 0
            slices.append(
                f'<circle cx="60" cy="60" r="50" pathLength="100" fill="none" stroke="{color}" stroke-width="16" stroke-dasharray="{percent-gap:.4f} 100" stroke-dashoffset="{-offset:.4f}" transform="rotate(-90 60 60)"><title>{escape(label)} · {n}</title></circle>'
            )
            offset += percent
        legend.append(
            f'<div class="cv-key"{refs(numbers,label)}><i style="background:{color}"></i>{escape(label)}<b>{n}</b><span>{percent:.1f}%</span></div>'
        )
    return f'<div class="cv-mix"><div class="cv-donut"><svg viewBox="0 0 120 120" aria-hidden="true">{"".join(slices)}</svg><div><strong>{total}</strong>{unit}</div></div><div>{"".join(legend)}</div></div>'


def keywords(text):
    """Literal phrases only. No semantic labels are inferred from co-occurrence."""
    terms = set()
    for part in re.split(r"的|与|及其|以及|和|、|及|对比|结合|提升|利用|基于|用于|通过|方法|技术|机制|研究|[，。：；（）()·,;:/]", text):
        for term in re.findall(r"[一-鿿]{2,}|[a-zA-Z][A-Za-z0-9-]{2,}", part):
            if term.lower() not in {
                "with",
                "and",
                "the",
                "for",
                "from",
                "using",
                "via",
                "based",
                "this",
                "into",
                "method",
                "methods",
                "model",
            }:
                terms.add(term.lower())
    return terms


class Board:
    def __init__(self, job, records, source_refs, years, authors, scholars, tr):
        self.tr, self.job, self.records, self.sources = tr, job, records, source_refs
        self.word = []
        self.rows = {n: job["items"][n - 1] for ns in source_refs.values() for n in ns}
        self.labels = tr(["正向", "中性", "批判性", "不明"], ["Positive", "Neutral", "Critical", "Unclear"])
        self.tones = {tone: set() for tone in TONES}
        self.orgs = defaultdict(set)
        self.names = {}
        self.types = defaultdict(set)
        self.regions = defaultdict(set)
        self.authors, self.scholars = authors, scholars
        self.years = {key: years[key] for key in sorted(years)}
        for n, r in self.rows.items():
            tone = r.get("sentiment")
            self.tones[tone if tone in TONES else "unclear"].add(n)
            people = records.get((r["scope"], r["source"]), {}).get("people", {})
            metadata = people.get("institutionMeta", {})
            for name, raw_id in r["indexedAffiliations"].items():
                key = raw_id.rsplit("/", 1)[-1]
                self.orgs[key].add(r["source"])
                self.names.setdefault(key, name)
                kind, region = metadata.get(raw_id, ("", ""))
                if kind:
                    self.types[key].add(kind)
                if re.fullmatch("[A-Z]{2}", region or ""):
                    self.regions[key].add(region)
        self.ordered = sorted(self.orgs, key=lambda k: (-len(self.orgs[k]), self.names[k].casefold(), k))
        self.year_rows = {y: self.numbers(s) for y, s in self.years.items()}
        self.positives = {r["source"] for n, r in self.rows.items() if n in self.tones["positive"]}

    def numbers(self, sources):
        return {n for source in sources for n in self.sources[source]}

    def save(self, title, lines):
        self.word.append(dict(heading=title, body="\n".join(lines)))

    def matrix(self, title, headers, rows):
        self.word.append(dict(heading=title, body="", matrix=dict(headers=headers, rows=rows)))

    def trend(self, compact):
        tr = self.tr
        title = tr("他引增长趋势", "Citation trend")
        label, other = tr(("他引论文", "含正向评价"), ("Citing works", "With praise"))
        if not self.years:
            return panel(title, self.empty(tr("没有可确定的年份", "No confirmed years")))
        keys = list(self.years)
        total = [len(s) for s in self.years.values()]
        pos = [len(self.positives & s) for s in self.years.values()]
        unit = max(1, 10 ** math.floor(math.log10(max(total) / 4)) // 2)
        step = max(1, math.ceil(max(total) / (5 * unit)) * unit)
        peak = step * 5
        legend = f'<div class="cv-series"><span>{label}</span><span>{other}</span></div>'
        span = int(keys[-1]) - int(keys[0])
        x = lambda k: 34 + 322 * (int(k) - int(keys[0])) / span if span else 195
        y = lambda v: 144 - v / peak * 122
        chart = []
        for tick in range(6):
            h = y(tick * step)
            chart.append(
                f'<path d="M32 {h}H360" stroke="#dbe8e6" stroke-dasharray="3 4"/><text x="23" y="{h+4}" text-anchor="end">{tick*step}</text>'
            )
        last = -100
        for i, key in enumerate(keys):
            if (x(key) - last >= 51 and x(key) <= 305) or i == len(keys) - 1:
                chart.append(f'<text x="{x(key)}" y="164" text-anchor="middle">{key}</text>')
                last = x(key)
        uid = "cv" + re.sub("[^A-Za-z0-9]", "", str(self.job.get("id", ""))) + ("t" if compact else "r")
        room = len(keys) <= 8 and all(x(k2) - x(k1) > 34 for k1, k2 in zip(keys, keys[1:]))
        for j, (vals, label_) in enumerate(((total, label), (pos, other))):
            color = ("#087e65", "#d79427")[j]
            points = " ".join(f"{x(k):.2f},{y(v):.2f}" for k, v in zip(keys, vals))
            if not j:
                chart.append(
                    f'<defs><linearGradient id="{uid}" x1="0" x2="0" y1="0" y2="1"><stop stop-color="#41b798" stop-opacity=".33"/><stop offset="1" stop-color="#41b798" stop-opacity=".015"/></linearGradient></defs><polygon fill="url(#{uid})" points="{x(keys[0])},144 {points} {x(keys[-1])},144"/>'
                )
            chart.append(
                f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="2.8" stroke-linejoin="round"/>'
            )
            for i, (k, v) in enumerate(zip(keys, vals)):
                cx, cy = x(k), y(v)
                if len(keys) > 25 and i not in (0, len(keys) - 1):
                    continue
                chart.append(
                    f'<circle cx="{cx}" cy="{cy}" r="4" stroke="{color}" fill="white" stroke-width="2.5"><title>{k} · {label_} {v}</title></circle>'
                )
                if room and (not j or (total[i] != v and cy - y(total[i]) > 17)):
                    chart.append(
                        f'<text x="{cx}" y="{cy-10}" style="fill:{color};font-weight:700" text-anchor="middle">{v}</text>'
                    )
        body = (
            legend
            + '<svg class="cv-trend" viewBox="0 0 385 173" role="img" aria-label="'
            + escape(title + " " + " · ".join(f"{k} {a}/{b}" for k, a, b in zip(keys, total, pos)))
            + '">'
            + "".join(chart)
            + "</svg>"
        )
        self.matrix(
            title, [tr("年份", "Year"), label, other], [[k, a, b] for k, a, b in zip(keys, total, pos)]
        )
        return panel(
            title,
            body,
            tr(
                f"按论文去重 · {sum(total)} / {len(self.sources)} 篇年份已确定",
                f"Confirmed year · {sum(total)} / {len(self.sources)} works",
            ),
            "cv-line",
        )

    def empty(self, msg):
        return f'<div class="cv-empty">{escape(msg)}</div>'

    def funnel(self):
        tr = self.tr
        title = tr("证据筛选过程", "Evidence funnel")
        vals = [
            (tr("清单候选", "Candidates"), len(self.records)),
            (tr("已分析", "Analyzed"), sum(r.get("status") == "ok" for r in self.records.values())),
            (tr("有效他引", "Verified links"), len(self.rows)),
            (tr("正向评价", "Positive"), len(self.tones["positive"])),
        ]
        if not self.records or vals[1][1] < len(self.rows):
            vals = vals[2:]
        stages = []
        for i, (label, n) in enumerate(vals):
            pct = 100 * n / vals[0][1]
            stages.append(
                f'<div><span>{label}</span><div><i style="width:{pct:.3f}%"></i></div><b>{n}</b></div>'
            )
        self.matrix(title, [tr("阶段", "Stage"), tr("数量", "Count")], vals)
        return panel(
            title,
            '<div class="cv-funnel">' + "".join(stages) + "</div>",
            tr("按引用关系计 · 同一来源可引用多篇代表作", "By link · one work may cite several targets"),
        )

    def core(self, compact=False):
        tr = self.tr
        pos = len(self.tones["positive"])
        metrics = [
            (len(self.sources), tr("他引论文", "Citing works")),
            (pos, tr("正向评价", "Positive links")),
            (self.authors or "—", tr("他引作者", "Citing authors")),
            (len(self.orgs) or "—", tr("署名机构", "Institutions")),
            (self.scholars or "—", tr("已核他引专家", "Verified experts")),
        ]
        metrics_html = "".join(
            f'<div><svg viewBox="0 0 24 24"><path d="{icon}"/></svg><span>{label}</span><b>{value}</b></div>'
            for icon, (value, label) in zip(ICONS, metrics)
        )
        self.save(tr("分析概览", "Overview"), [f"{label}  {value}" for value, label in metrics])
        pie = donut(
            [(label, len(ns), ns) for label, ns in zip(self.labels, self.tones.values())],
            tr("引用关系", "Links"),
        )
        ring = panel(
            tr("评价倾向分布", "Sentiment"),
            pie,
            tr(
                f"正向评价占有效他引关系的 {pos/len(self.rows):.1%}",
                f"{pos/len(self.rows):.1%} of verified links are positive",
            ),
        )
        panels = [self.trend(compact), ring, self.funnel()]
        if compact:
            panels = [
                f'<button type="button" data-section="{a}" class="cv-more">{p}</button>'
                for a, p in zip(("ct-years", "ct-sentiment", "ct-coverage"), panels)
            ]
        else:
            panels[1] = panels[1].replace("<figure ", '<figure id="ct-sentiment" ', 1)
            panels[2] = panels[2].replace("<figure ", '<figure id="ct-coverage" ', 1)
        root = "" if compact else ' id="ct-overview"'
        return (
            '<div class="cv-board"'
            + root
            + '><div class="cv-metrics">'
            + metrics_html
            + '</div><div class="cv-core">'
            + "".join(panels)
            + "</div></div>"
        )

    def heatmap(self):
        tr = self.tr
        title = tr("年度评价热力图", "Sentiment by year")
        if not self.years:
            return panel(title, self.empty(tr("缺少年份", "Year unavailable")))
        body = (
            "<table><thead><tr><th>"
            + tr("评价", "Tone")
            + "</th>"
            + "".join(f"<th>{y}</th>" for y in self.years)
            + "</tr></thead><tbody>"
        )
        maximum = max(
            1, max(len(ns & tone) for ns in self.year_rows.values() for tone in self.tones.values())
        )
        for label, tone, col in zip(self.labels, self.tones.values(), COLORS):
            cells = []
            for year, ns in self.year_rows.items():
                matches = tone & ns
                n = len(matches)
                strength = math.sqrt(n / maximum)
                bg = col + f"{round(25+225*strength):02x}" if n else "#f3f7f6"
                ink = "#fff" if strength > 0.82 and col in COLORS[:2] else "#183e3a"
                cells.append(
                    f'<td style="background:{bg};color:{ink}"{refs(matches,year+" · "+label)}>{n}</td>'
                )
            body += f'<tr><th>{label}</th>{"".join(cells)}</tr>'
        self.matrix(
            title,
            [tr("年份", "Year"), *self.labels],
            [
                [key, *[len(ns & group) for group in self.tones.values()]]
                for key, ns in self.year_rows.items()
            ],
        )
        return panel(
            title,
            '<div class="cv-heat">' + body + "</tbody></table></div>",
            tr("颜色越深，引用关系越多。未确定年份的记录不计入。", "Darker cells indicate more links. Undated links excluded."),
        )

    def locations(self):
        tr = self.tr
        title = tr("他引机构地域分布", "Geographic reach")
        groups = defaultdict(set)
        for key, codes in self.regions.items():
            if len(codes) == 1:
                groups[next(iter(codes))].add(key)
        n = sum(map(len, groups.values()))
        if not n:
            return panel(title, self.empty(tr("没有可核实的机构地区代码", "No verified institution locations")))
        rows = sorted(groups.items(), key=lambda a: (-len(a[1]), a[0]))
        names = [(tr(COUNTRIES.get(c, c), c), len(keys)) for c, keys in rows]
        self.matrix(title, [tr("地区", "Region"), tr("机构数", "Institutions")], names)
        shown = names[:5]
        if len(names) > 5:
            shown.append((tr("其他", "Other"), sum(v for _, v in names[5:])))
        segments, keys = [], []
        for (label, count), color in zip(shown, COLORS):
            segments.append(f'<i style="flex:{count};background:{color}"></i>')
            keys.append(
                f'<div><i style="background:{color}"></i>{label}<b>{count}</b><span>{count/n:.1%}</span></div>'
            )
        return panel(
            title,
            '<div class="cv-geo"><div>' + "".join(segments) + "</div>" + "".join(keys) + "</div>",
            tr(
                f"{len(groups)} 个国家和地区 · {n}/{len(self.orgs)} 家机构有地区信息",
                f"{len(groups)} countries and regions · {n}/{len(self.orgs)} institutions located",
            ),
        )

    def types_ring(self):
        tr = self.tr
        title = tr("机构类型", "Institution types")
        counts = Counter()
        for key in self.orgs:
            kinds = self.types[key]
            kind = next(iter(kinds)) if len(kinds) == 1 else "unknown"
            counts[
                kind
                if kind in ("education", "company", "facility", "government", "unknown")
                else "other"
            ] += 1
        names = tr(
            ("教育", "企业", "科研设施", "政府", "其他", "未知"),
            ("Education", "Industry", "Facilities", "Government", "Other", "Unknown"),
        )
        rows = [
            (label, counts[k], [])
            for label, k in zip(
                names, ("education", "company", "facility", "government", "other", "unknown")
            )
            if counts[k]
        ]
        if not rows:
            return panel(title, self.empty(tr("缺少机构标识", "No institution IDs")))
        self.matrix(
            title, [tr("类型", "Type"), tr("机构数", "Institutions")], [(label, n) for label, n, _ in rows]
        )
        return panel(
            title,
            donut(rows, tr("家机构", "Institutions")),
            tr("按 OpenAlex 机构 ID 去重，类型取自索引。", "Unique OpenAlex IDs, using indexed type."),
        )

    def topics(self):
        tr = self.tr
        title = tr("主题与评价倾向", "Topics and sentiment")
        tags = defaultdict(set)
        fallback = defaultdict(set)
        for n, r in self.rows.items():
            value = r.get("theme")
            if not isinstance(value, str) or not value.strip():
                continue
            fallback[value.strip()].add(n)
            for term in keywords(value):
                tags[term].add(n)
        repeated = {term: ns for term, ns in tags.items() if len(ns) > 1}
        groups = repeated or fallback
        if not groups:
            return panel(title, self.empty(tr("没有可用的引文主题", "No topic annotations")))
        rows, lines = [], []
        for label, ns in sorted(groups.items(), key=lambda item: (-len(item[1]), item[0]))[:7]:
            values = [len(tone & ns) for tone in self.tones.values()]
            text = " · ".join(f"{k} {v}" for k, v in zip(self.labels, values) if v)
            bars = "".join(
                f'<i style="background:{col};flex:{n}"></i>' for n, col in zip(values, COLORS) if n
            )
            lines.append([label, *values])
            rows.append(
                f'<div class="cv-topic"{refs(ns,label)}><b>{escape(label)}</b><div><div>{bars}</div><span>{text}</span></div><strong>{len(ns)}</strong></div>'
            )
        self.matrix(title, [tr("主题", "Topic"), *self.labels], lines)
        return panel(
            title,
            "".join(rows),
            tr("按主题字段中的重复词组计，同一关系可命中多组。", "Recurring phrases in topic annotations. Groups can overlap.")
            if repeated
            else tr("按原始主题统计，最多显示七项。", "Up to seven original topic labels."),
        )

    def positions(self):
        tr = self.tr
        title = tr("引文所在页", "Excerpt positions")
        buckets = [set() for _ in range(6)]
        for n, row in self.rows.items():
            page = row.get("page")
            if not row.get("textSource") and type(page) is int and page > 0:
                buckets[sum(page > end for end in (1, 3, 5, 8, 12))].add(n)
        peak = max(map(len, buckets))
        if not peak:
            return panel(title, self.empty(tr("缺少页码", "No page numbers")))
        rows, lines = [], []
        for label, ns in zip(("1", "2–3", "4–5", "6–8", "9–12", "13+"), buckets):
            detail = tr("第 " + label + " 页", "p. " + label)
            lines.append([detail, len(ns)])
            rows.append(
                f'<div{refs(ns,detail)}><div><i style="height:{100*len(ns)/peak:.2f}%"><b>{len(ns)}</b></i></div>{label}</div>'
            )
        self.matrix(title, [tr("页码", "Page"), tr("引用关系", "Links")], lines)
        return panel(
            title,
            '<div class="cv-stems">' + "".join(rows) + "</div>",
            tr("按材料页码分组，每条关系取一处有效引文。", "Page ranges in the supplied files. One excerpt per link."),
        )

    def network(self):
        tr = self.tr
        title = tr("机构合作关系", "Institutional collaboration")
        if not self.orgs:
            return ""
        # Cap graph complexity before computing intersections, even for very large consortia.
        ids = self.ordered[:10]
        links = [
            (i, j, self.orgs[ids[i]] & self.orgs[ids[j]]) for i, j in combinations(range(len(ids)), 2)
        ]
        links = sorted((link for link in links if link[2]), key=lambda a: -len(a[2]))
        pts = [
            (
                160 + 127 * math.sin(2 * math.pi * i / len(ids)),
                160 - 127 * math.cos(2 * math.pi * i / len(ids)),
            )
            for i in range(len(ids))
        ]
        peak = len(self.orgs[ids[0]])
        edges, nodes, ranks, lines = [], [], [], []
        for i, j, papers in links:
            x1, y1 = pts[i]
            x2, y2 = pts[j]
            label = f"{self.names[ids[i]]} × {self.names[ids[j]]} · {len(papers)}"
            lines.append(label)
            edges.append(
                f'<path data-pair="{i} {j}" d="M{x1:.1f} {y1:.1f} Q160 160 {x2:.1f} {y2:.1f}" stroke="{COLORS[i%6]}" stroke-width="{1+6*len(papers)/len(links[0][2]):.2f}"><title>{escape(label)}</title></path>'
            )
        for i, key in enumerate(ids):
            x, y = pts[i]
            value = len(self.orgs[key])
            color = COLORS[i % 6]
            name = self.names[key]
            nodes.append(
                f'<g data-node="{i}" transform="translate({x:.1f} {y:.1f})"><title>{escape(name)} · {value}</title><circle r="{12+9*math.sqrt(value/peak):.1f}" fill="{color}" stroke="white" stroke-width="3"/><text text-anchor="middle" y="5" fill="white" font-size="14" font-weight="700">{i+1}</text></g>'
            )
            ranks.append(
                f'<div data-node="{i}"{refs(self.numbers(self.orgs[key]),name)}><b style="background:{color}">{i+1}</b><span>{escape(name)}</span><i><i style="width:{value/peak*100:.2f}%;background:{color}"></i></i><strong>{value}</strong></div>'
            )
        self.matrix(
            tr("主要署名机构", "Leading affiliations"),
            [tr("机构", "Institution"), tr("论文", "Works")],
            [[self.names[k], len(self.orgs[k])] for k in ids],
        )
        graph = ""
        if links:
            self.save(title, lines)
            graph = f'<svg class="cv-network" viewBox="0 0 320 320" role="img" aria-label="{title}"><circle cx="160" cy="160" r="127" stroke="#c7ded7" fill="#f3faf8" stroke-dasharray="3 4"/><g fill="none" opacity=".68">{"".join(edges)}</g>{"".join(nodes)}</svg>'
        caption = (
            tr(
                "按机构 ID 统计论文数，最多展示前十家。同篇共同署名越多，连线越粗。",
                "Top ten institutions by works. Thicker lines indicate more jointly signed works.",
            )
            if links
            else tr("按机构 ID 统计论文数，最多展示前十家。", "Up to ten institutions by paper count.")
        )
        pairs = ""
        if links:
            pairs = (
                "<details><summary>"
                + tr("共同署名论文", "Coauthored works")
                + f" · {len(links)} "
                + tr("组", "pairs")
                + "</summary>"
                + "".join(
                    f'<div class="cv-pair"{refs(self.numbers(papers),label)}>{escape(label)}</div>'
                    for (_, _, papers), label in zip(links, lines)
                )
                + "</details>"
            )
        return panel(
            title if graph else tr("主要署名机构", "Leading affiliations"),
            f'<div class="cv-map">{graph}<div class="cv-rank">{"".join(ranks)}</div></div>' + pairs,
            caption,
            "cv-wide",
        )

    def excerpts(self):
        tr = self.tr
        picks = []
        seen = set()
        labels = [tr("正向", "Positive"), tr("批判性", "Critical"), tr("中性", "Neutral")]
        for label, key in zip(labels, ("positive", "critical", "neutral")):
            for n in sorted(self.tones[key], key=lambda i: (not self.rows[i].get("featuredAuthors"), i)):
                row = self.rows[n]
                text = row.get("displayQuote") or row.get("quote")
                if not text or row["source"] in seen:
                    continue
                seen.add(row["source"])
                names = row.get("featuredAuthors", [])
                byline = (
                    tr("署名学者 · ", "Coauthors · ") + ", ".join(names)
                    if names
                    else row.get("title") or row.get("name", "")
                )
                picks.append(
                    f'<div data-excerpt="{n}"><b>{label}</b><a href="#paper-{n}" title="{escape(str(row.get("title") or ""))}">#{n} · {escape(row.get("textSource") or "p."+str(row.get("page") or "—"))} ↗</a><blockquote>{escape(str(text))}</blockquote><span>{escape(byline)}</span></div>'
                )
                break
            if len(picks) == 2:
                break
        if not picks:
            return ""
        return panel(
            tr("精选原文对照", "Selected excerpts"),
            '<div class="cv-quotes">' + "".join(picks) + "</div>",
            tr(
                "优先展示不同论文和评价倾向。共同署名不代表个人立场。",
                "Contrasting excerpts where available. Coauthorship does not imply personal endorsement.",
            ),
            "cv-wide",
        )

    def details(self):
        return (
            '<div class="cv-board cv-deep"><div class="cv-pairgrid" id="ct-years">'
            + self.heatmap()
            + self.positions()
            + '</div><div id="ct-topics">'
            + self.topics()
            + '</div><div class="cv-pairgrid" id="ct-reach">'
            + self.types_ring()
            + self.locations()
            + self.network()
            + "</div></div>"
        )
