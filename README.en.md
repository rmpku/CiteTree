# 🌳 CiteTree · Paper Citation Analysis　<sub><sup>[简体中文](README.md) · English</sup></sub>

![Who cites your paper? What do they say about it? Of 100 citations, which papers used your method? Which found its limits? CiteTree separates self-citations from independent citations using OpenAlex. Use AI to analyze citation context and check the highlighted passages in the PDF.](docs/intro-en.svg)

<table>
<tr>
<td width="155" align="center" valign="middle">

### Quick start

</td>
<td width="885" valign="middle">
<ol>
<li><p><strong>Online demo</strong>　<a href="https://rmpku.github.io/CiteTree/demo/?lang=en#report">Explore the sample report</a> with fictional data.</p></li>
<li><p><strong>Desktop app</strong>　<a href="https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree-Windows-x86_64.zip">Windows x64</a> · Mac (<a href="https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree-macOS-arm64.zip">Apple silicon</a> / <a href="https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree-macOS-x86_64.zip">Intel</a>) · <a href="https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree-Linux-x86_64.tar.gz">Linux x64</a><br>
Extract the archive. Open <code>CiteTree.exe</code> on Windows or <code>CiteTree.app</code> on Mac. Run <code>CiteTree</code> on Linux. <a href="docs/guide.md#winmac-startup">Win/Mac startup help</a></p></li>
<li><p><strong>Source edition</strong>　<a href="https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree.zip">Download CiteTree.zip</a> (<a href="AGENT-START.md">let your AI assistant inspect and launch it</a>)</p></li>
</ol>
</td>
</tr>
</table>

![Fictional report showing citation trends, research topics, and citing institutions](docs/report-preview.png)

*Sample dashboard with fictional data.*

## 🔎 From citation to evidence

The report pairs the **highlighted passage** with the **original PDF page**, so you can check the wording and see which references the authors cite together.

![ImageSentinel report showing the highlighted citation alongside the original passage on page 3](docs/citation-evidence.png)

> [!TIP]
> **Writing a grant proposal?** Use a verified excerpt and its page number to illustrate how other researchers discuss your work.

## How to analyze your papers

1. **Choose a language.** CiteTree opens in Chinese. Select **English** at the top right to switch.
2. **Find your papers.** Select **Start analysis**, enter a title, DOI, or Google Scholar profile, and choose your papers.
3. **Choose the scope.** Build an inventory, add author statistics, or include full-text analysis. Only full-text analysis requires a model.
4. **Review the results.** Open **Tasks & reports** to check quotations, export a report, refresh author records, or preview screening diagnostics.
5. **Privacy.** Automatic searches query public scholarly sources. Full-text analysis sends relevant passages to the selected model. [Storage and privacy](docs/guide.md#storage-and-privacy)
