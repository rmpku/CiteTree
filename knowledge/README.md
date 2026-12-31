# CiteTree 共享专家库 1.0.0

[清单](manifest.json)记录生成时间、行数及 SHA-256。文件每行一条 JSON 记录。同一作者可对应多种证据，行数不可相加成人数。

| 数据 | 来源与范围 | 用途 |
|---|---|---|
| [计算机](computer-science.jsonl) | [OpenAlex](https://openalex.org/transparency) 依总引用数降序取前 80 页，每页 100 条，保留首个主题属于计算机的 5,274 个作者 ID。另有 22 条来自项目既有规则的履历 | 索引是高被引样本，偏向资深作者，不衡量近期活跃度 |
| [跨方向荣誉](global.jsonl) | [Wikidata](https://www.wikidata.org/wiki/Wikidata:For_developers/en) 的图灵奖 81 条、ACM Fellow 1,495 条线索。另有 3 条依据 [ACM 公告](https://awards.acm.org/binaries/content/assets/press-releases/2019/march/turing-award-2018.pdf) 整理的履历 | lead 只能提示核查，可能同名或重复 |
| [光学](optics.jsonl) | 4 条公开资料，逐条附工程院、高校或 Optica 名录链接 | 小规模起始库，另可在线补查 |

OpenAlex 和 Wikidata 的结构化数据按 CC0 提供。履历只保留事实字段与出处，原网页不随包发布。共享包不收录用户任务、论文原文、本地核查记录或 API 密钥。

## 维护

运行 `python -m citetree.knowledge` 校验清单。以下为 1.0.0 的原始查询，数据源会更新，重新查询的结果可能不同。

将 OpenAlex 返回的各页保存为 p1.json 至 p80.json，N 为页号。

```
https://api.openalex.org/authors?filter=topics.field.id:17&sort=cited_by_count:desc&per_page=100&select=id,display_name,orcid,affiliations,topics,summary_stats&page=N
```

将 [Wikidata 查询](https://query.wikidata.org/) 的 SPARQL JSON 结果保存为 awards.json。

```sparql
SELECT ?person ?personLabel ?award ?year ?orcid ?oa ?dblp WHERE {
  VALUES ?award { wd:Q185667 wd:Q18748039 }
  ?person p:P166 ?st . ?st ps:P166 ?award .
  OPTIONAL {?st pq:P585 ?year}
  OPTIONAL {?person wdt:P496 ?orcid}
  OPTIONAL {?person wdt:P10283 ?oa}
  OPTIONAL {?person wdt:P2456 ?dblp}
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en". }
}
```

在独立工作副本中执行 `python knowledge/build.py 原始数据目录 新版本号`。此命令会重写三个包及清单。仅使用新获取的数据，30 天指标有效期按生成时间起算。核对作者 ID、同名冲突、证据来源、增删数量与历史回放结果，运行 `python -m unittest discover`，归档旧版后发布。重启服务后首次筛查重建本地公共索引。更正和撤销按来源链接定位并更新生成规则。不要从用户数据库直接导出共享包。
