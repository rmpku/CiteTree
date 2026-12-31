# CiteTree researcher catalog 1.0.0

The [manifest](manifest.json) records the build time, row counts, and SHA-256 checksums. Each JSON line represents one item of evidence. A person may appear in multiple records.

| Pack | Sources and coverage |
| --- | --- |
| [Computer science](computer-science.jsonl) | The first 80 pages of 100 [OpenAlex](https://openalex.org/transparency) authors sorted by citation count yielded 5,274 IDs whose first topic was in computer science. The pack also includes 22 sourced profiles from project rules. This sample favors established researchers. |
| [Global awards](global.jsonl) | [Wikidata](https://www.wikidata.org/wiki/Wikidata:For_developers/en) supplied 81 Turing Award and 1,495 ACM Fellow leads. Three credentials come from the [ACM announcement](https://awards.acm.org/binaries/content/assets/press-releases/2019/march/turing-award-2018.pdf). Verify leads independently because names can overlap. |
| [Optics](optics.jsonl) | Four profiles with links to academy, university, or Optica records. Coverage is limited. |

OpenAlex and Wikidata publish structured data under CC0. Profiles retain factual fields and source links. The catalog excludes personal projects, full texts, local review notes, and credentials for accessing services.

## Maintenance

Run `python -m citetree.knowledge` from the directory containing `server.py` (`app/` in a Git checkout) to verify the manifest. The original queries follow. Results can change over time.

Save OpenAlex pages as `p1.json` through `p80.json`, replacing N with each page number.

```
https://api.openalex.org/authors?filter=topics.field.id:17&sort=cited_by_count:desc&per_page=100&select=id,display_name,orcid,affiliations,topics,summary_stats&page=N
```

Save the [Wikidata query](https://query.wikidata.org/) results as SPARQL JSON in `awards.json`.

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

Run `python knowledge/build.py SOURCE_DIRECTORY VERSION` in a separate working copy. This replaces all three packs and the manifest. Use fresh source data because the 30-day metrics window starts at build time. Verify IDs, name collisions, provenance, additions, removals, and historical results. Run `python -m unittest discover` and archive the previous version before release.

The first screening after restart rebuilds the local public index. Match corrections and withdrawals to their source URLs. Never build a public pack by exporting a private project database.
