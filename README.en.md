# 🌳 CiteTree · Paper Citation Analysis

🌐 [简体中文](README.md) · **English**

**Who cites your work, and what do they say?** CiteTree runs locally, retrieves citing papers from OpenAlex, and separates self-citations from independent citations. Explore researchers and institutions, then check the passage on the original PDF page.

[▶ **Try online**](https://rmpku.github.io/CiteTree/demo/?lang=en) · [⬇️ Download local edition](https://github.com/rmpku/CiteTree/releases/latest)　·　[🌐 Website](https://rmpku.github.io/CiteTree/en.html)　·　[📖 User guide](docs/guide.md)　·　[🚀 Quick start](#quick-start) · [Harness design (中文)](HARNESS.md)

![Fictional report showing citation trends, research topics, and citing institutions](docs/report-preview.png)

*Sample dashboard with fictional data.*

## 🔎 From citation to evidence

The report pairs the **highlighted passage** with the **original PDF page**, so you can check the wording and see which references the authors cite together.

![ImageSentinel report showing the highlighted citation alongside the original passage on page 3](docs/citation-evidence.png)

> [!TIP]
> **Writing a grant proposal?** Use a verified excerpt and its page number to illustrate how other researchers discuss your work.

## Quick start

1. **Online demo**　[Explore a sample report](https://rmpku.github.io/CiteTree/demo/?lang=en#report) with fictional data.

2. **Desktop app**　Download the version for your system, extract the entire archive, and open CiteTree to analyze your own papers.

   [Windows x64](https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree-Windows-x86_64.zip) · [Mac · Apple silicon](https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree-macOS-arm64.zip) · [Mac · Intel](https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree-macOS-x86_64.zip) · [Linux x64](https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree-Linux-x86_64.tar.gz)

   [Windows startup help](docs/guide.md#windows-startup) · [Mac startup help](docs/guide.md#if-macos-blocks-the-first-launch)

3. **Source edition**　[Download CiteTree.zip](https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree.zip) ([let your local AI assistant inspect and launch it](AGENT-START.md)). Use an assistant with local file and command access, such as Codex. To launch manually, extract the archive and run `start_windows.bat` on Windows or `start_mac.command` on macOS.

   [Setup guide](docs/guide.md#setup) · [Windows startup help](docs/guide.md#windows-startup) · [Mac startup help](docs/guide.md#if-macos-blocks-the-first-launch)

## How to analyze your papers

1. **Choose a language.** CiteTree opens in Chinese. Select **English** at the top right to switch.
2. **Find your papers.** Select **Start analysis**, enter a title, DOI, or Google Scholar profile, and choose your papers.
3. **Choose the scope.** Build an inventory, add author statistics, or include full-text analysis. Only full-text analysis requires a model.
4. **Review the results.** Open **Tasks & reports** to check quotations, export a report, refresh author records, or preview screening diagnostics.
5. **Privacy.** Automatic searches query public scholarly sources. Full-text analysis sends relevant passages to the selected model. [Storage and privacy](docs/guide.md#storage-and-privacy)
