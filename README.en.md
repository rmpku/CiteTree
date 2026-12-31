# 🌳 CiteTree · Paper Citation Analysis

🌐 [简体中文](README.md) · **English**

**Who cites your work, and what do they say?** CiteTree runs locally, retrieves citing papers from OpenAlex, and separates self-citations from independent citations. Explore researchers and institutions, then check the passage on the original PDF page.

[▶ **Try online**](https://rmpku.github.io/CiteTree/demo/?lang=en) · [⬇️ Download local edition](https://github.com/rmpku/CiteTree/releases/latest)　·　[🌐 Website](https://rmpku.github.io/CiteTree/en.html)　·　[📖 User guide](docs/guide.md)　·　[🚀 Quick start](#quick-start)

![Fictional report showing citation trends, research topics, and citing institutions](docs/report-preview.png)

*Sample dashboard with fictional data.*

## 🔎 From citation to evidence

The report pairs the **highlighted passage** with the **original PDF page**, so you can check the wording and see which references the authors cite together.

![ImageSentinel report showing the highlighted citation alongside the original passage on page 3](docs/citation-evidence.png)

> [!TIP]
> **Writing a grant proposal?** Use a verified excerpt and its page number to illustrate how other researchers discuss your work.

## Quick start

**[Online demo](https://rmpku.github.io/CiteTree/demo/?lang=en#report)** · Explore the fictional report, filter eight excerpts by scholar or topic, and export HTML or print to PDF. The demo accepts no papers and makes no model calls.

**Local edition** · Search for real papers, review sources, and manage projects using the Harness, researcher catalog, and cross-project PDF cache.

**Desktop preview** · Extract the bundle, open CiteTree, and keep the controller window open. The full workspace opens in your browser. Python is included.

[Windows x64](https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree-Windows-x86_64.zip) · [Mac · Apple silicon](https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree-macOS-arm64.zip) · [Mac · Intel](https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree-macOS-x86_64.zip) · [Linux x64](https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree-Linux-x86_64.tar.gz)

Desktop builds are not notarized by Apple or publisher-signed on Windows. Select **Check releases** to view updates, quit the previous version, then extract the new bundle.

**Source edition** · [Download CiteTree.zip](https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree.zip), extract, and run `start_windows.bat` or `start_mac.command`. [Setup guide](docs/guide.md#setup)

> [!IMPORTANT]
> **Windows protected your PC?** Extract the ZIP first. In a SmartScreen warning, select **More info** and check the filename and source. Choose **Run anyway** only if offered and you trust the file. Stop if Windows detects malware or an organization blocks the app. [Windows troubleshooting](docs/guide.md#windows-startup)

> [!IMPORTANT]
> **First launch blocked on Mac?** If macOS cannot verify the developer after you double-click CiteTree or `start_mac.command`, first confirm that you trust the download. Go to **System Settings → Privacy & Security → Security**, find the launcher, choose **Open Anyway**, and authenticate if prompted. If the option is missing, try opening the launcher again and return to Settings. [Apple Support](https://support.apple.com/en-us/guide/mac-help/mh40616/mac)

1. **🌐 Choose a language.** CiteTree opens in Chinese. Select **English** at the top right to switch.
2. **🔍 Find your papers.** Select **Start analysis** and enter a title, DOI, or Google Scholar profile.
3. **⚙️ Choose a model.** CiteTree checks **Codex CLI** and sign-in on first use. You can also configure a **compatible API** for this session. **Test connection** sends a request and may use credits. For a citation list only, skip setup and clear **External citation analysis**.
4. **📊 Review the results.** Open **Tasks & reports** to check quotations and export your report.

**Privacy** · Citation analysis sends relevant paper text to the selected model. A citation list requires no model.
