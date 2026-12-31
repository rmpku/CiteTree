# CiteTree user guide

[Back to CiteTree](../README.md)

## Choose an edition

The [online demo](https://rmpku.github.io/CiteTree/demo/?lang=en#report) runs in your browser with fictional data. Try a scholar card, filter by topic or year, enlarge a passage, and select evidence to export as HTML or print to PDF. No local tasks, uploads, remote searches, or model requests are available. Only your language preference is saved by the demo.

For real papers, use the local edition. Both editions use the same report components. Retrieval, model calls, the researcher catalog, evidence verification, Word export, and project caches require the local service.

## Setup

### Desktop preview

Choose a [release bundle](https://github.com/rmpku/CiteTree/releases/latest) matching your operating system and CPU. The runtime and dependencies are included. Extract the **entire** archive before opening it.

| Platform | File to open |
| --- | --- |
| Windows x64 | `CiteTree/CiteTree.exe` |
| macOS on Apple silicon (arm64) or Intel (x86_64) | `CiteTree.app` from the matching ZIP |
| Linux x86_64 with a graphical desktop | Extract the tar.gz and launch `CiteTree/CiteTree`. Built on Ubuntu 22.04. |

Open CiteTree to launch the workspace directly in your default browser. No separate control window is needed. Open CiteTree again to return to the workspace. Codex CLI and API credentials are separate and optional.

Close all CiteTree workspace tabs to quit. The local service waits about five seconds to allow refreshes. If a task is running, it waits for work to finish. Switching tabs or minimizing the browser does not request shutdown. The local service monitors the browser connection, so it can also exit if the browser crashes. If the browser never connects, a desktop launch times out after about three minutes. Session-only API settings are cleared when the service exits.

Use **Models → Check releases** to see new versions. Before updating, finish active tasks and close the workspace tabs. If you are upgrading from an earlier version with a controller window, click **Quit** there. Then extract and open the new copy. No automatic replacement or background update checks occur. Keep your projects outside the app folder. Desktop previews are not Apple-notarized or signed by a Windows publisher. Compare the SHA-256 digest with the release checksums before opening a download.

### Source bundle

[Download the project](https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree.zip), extract the entire archive, and open the folder containing `server.py`. For a GitHub checkout, enter `app/` first. Earlier release archives may already contain the launchers at the top level.

- **Windows** — Double-click **start_windows.bat**. The first launch creates a private environment in the project folder and downloads the required packages. If the launcher cannot find a runtime, install [Python for Windows](https://www.python.org/downloads/windows/) (3.12 recommended) and reopen **start_windows.bat**.
- **macOS** — Double-click **start_mac.command**. It reopens CiteTree if it is already running. On first use, it looks for a compatible runtime, including Anaconda, and uses an existing installation if all dependencies are available. Otherwise it creates a project-local environment and downloads the required packages. If prompted, install [Python for macOS](https://www.python.org/downloads/macos/) (3.12 recommended), then double-click the launcher again.

For a source launch, keep the terminal open while working. Closing the last workspace tab also stops the source service after tasks finish. If your browser does not open automatically, visit [CiteTree on this computer](http://127.0.0.1:18763/). Restart the service after moving the folder. Recreate the local environment if the launcher still points to the old location.

Chinese is the default. Select **English** in the top right. The browser remembers your choice. Try the [sample report](http://127.0.0.1:18763/#report) before submitting a paper. All names, papers, quotations, and counts in this example are fictional.

![Citation trends and sentiment in the sample report](overview.png)

## Win/Mac startup

完整解压后，按下载的版本选择启动文件。首次打开遇到提示时，点击下表中的系统名称查看说明。

| 系统 / System | 桌面版 / Desktop | 源码版 / Source |
| --- | --- | --- |
| [Windows 启动帮助](#windows-startup) | `CiteTree.exe` | `start_windows.bat` |
| [Mac 启动帮助](#if-macos-blocks-the-first-launch) | `CiteTree.app` | `start_mac.command` |

Mac 用户可在苹果菜单的「关于本机」中查看机型。芯片为 Apple M 系列时选 **Apple 芯片**，处理器为 Intel 时选 **Intel**。

On Mac, check **About This Mac**. Choose **Apple silicon** for an Apple M-series chip or **Intel** for an Intel processor.

### Windows startup

**Windows 首次打开被拦截？** 请先完整解压 ZIP。若 SmartScreen 提示「Windows 已保护你的电脑」，点击 **更多信息**，核对文件名和来源。仅在确认可信且系统提供选项时，点击 **仍要运行**。若提示恶意软件或被组织策略阻止，请停止操作。

1. Choose **Extract All** in File Explorer. Open **CiteTree.exe** for the desktop bundle or **start_windows.bat** for the source bundle. Keep the window open during setup.
2. If Microsoft Defender SmartScreen says **Windows protected your PC**, choose **More info**. Check that the file is `CiteTree.exe` or `start_windows.bat` from the [CiteTree repository](https://github.com/rmpku/CiteTree). Select **Run anyway** only if that option is available and you trust the download.
3. If Windows reports malware, Smart App Control blocks execution, or an administrator restricts the file, stop. Do not disable security protections. For a managed device, contact your administrator. See [Microsoft's SmartScreen guidance](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/publish-first-app) and [Smart App Control FAQ](https://support.microsoft.com/en-gb/windows/security/threat-malware-protection/smart-app-control-frequently-asked-questions).

| Symptom | What to do |
| --- | --- |
| No browser window | Wait for setup to finish, then open [the local homepage](http://127.0.0.1:18763/). Keep the first launcher window open. Double-clicking again reopens the running service. |
| No compatible runtime | The launcher checks the Python launcher, PATH, common user installations, and Anaconda or Miniconda. Install [Python 3.12](https://www.python.org/downloads/windows/) if needed and reopen the launcher. |
| Old or incomplete environment | If the Python executable in `.venv` is missing or incompatible, CiteTree keeps that folder and tries `.venv-citetree`. If both are unusable, extract a fresh copy into a new writable folder. |
| Installation failed | Check the network connection and folder permissions. Retry after correcting the reported error. The launcher can restore a missing package installer. |
| Port 18763 unavailable | Check which program is using the port. Close it only if you recognize it and can safely stop it, then try again. |

### If macOS blocks the first launch

**Mac 首次打开被拦截？** 如果双击 CiteTree 或 `start_mac.command` 后提示无法验证开发者，请先确认文件来源可信，再前往 **系统设置 → 隐私与安全 → 安全性**，找到该文件，按提示选择 **仍要打开** 并验证身份。若没有看到该选项，请再次双击启动文件后返回设置。[Apple 官方说明](https://support.apple.com/zh-cn/guide/mac-help/mh40616/mac)

If macOS cannot verify the developer, continue only if you trust the source of the download. If macOS reports malware or a damaged file, stop instead.

1. Double-click `CiteTree.app` or `start_mac.command` in the extracted folder and dismiss the verification alert.
2. Open **Apple menu → System Settings → Privacy & Security** and scroll to **Security**.
3. Find the message for CiteTree or `start_mac.command`. Click **Open** if shown, then **Open Anyway**. Confirm with your Mac login credentials if prompted.

This option appears for about an hour after a blocked attempt. If it disappears, double-click the launcher again and return to Settings. The exception applies to this launcher. [Apple Support](https://support.apple.com/en-us/guide/mac-help/mh40616/mac)

## Choose a model

The local homepage shows a setup check once per browser profile. **Set up later** skips it. Reopen **Models** and select **Check again** after installing or signing in to [Codex CLI](https://developers.openai.com/codex/cli/). If a new installation changes the search path, quit and reopen CiteTree. The local checks inspect CLI availability, version, required options and sign-in status without running an inference.

On macOS, CiteTree checks standalone installations first, then looks inside Codex.app and ChatGPT.app in Applications and checks the registered Codex app. **Bundled with app** identifies a detected client. Signing in to the desktop app may not sign in the CLI.

### If Codex is missing on Mac

1. Check the version in **Models**. If it differs from the download, close all workspace tabs and quit any older controller, then open the new copy.
2. Select **Choose Codex app…** and select **Codex.app** or **ChatGPT.app** in the Mac file picker. CiteTree verifies the OpenAI signature on the bundled CLI before running it. A failed selection leaves the previous configuration unchanged. The selection applies to this local service until you choose **Use automatic detection** or quit.
3. If the app has no supported CLI, update the app or install [Codex CLI](https://developers.openai.com/codex/cli/) separately. If verification fails, reinstall from the official source. For a sign-in warning, sign in to the CLI and choose **Check again**.
4. **Copy diagnostics** copies the app and CLI versions, platform, detection source and status codes. It omits personal paths, account details, credentials and papers. You decide whether to share the text.

### Optional connection test

**Test connection** sends a fixed JSON request through the selected model. It sends no papers and may use credits. Signing in alone does not guarantee model access. Changing any selection resets the test status.

To use an API without environment variables, select **Compatible API** and enter the full Chat Completions endpoint, model ID and API key. Use HTTPS or a loopback address for a local service. **Test connection** verifies the configuration and enables it for the running server, including its other browser tabs. The form never stores the key in project files or browser storage. Quit the local service to clear the session or change providers. Existing environment settings take precedence.

Open **Models** to set the default for new projects. You can change the model and reasoning effort for a single submission or when resuming an analysis. Existing results keep their original settings.

- **Codex CLI** uses the account signed in on this computer. If it appears unavailable, check that the CLI is installed, signed in, and accessible to the launcher, then restart CiteTree. The CLI must support ephemeral sessions, a read-only sandbox, and ignoring user configuration.
- **Compatible API** supports Chat Completions. Set the full endpoint in `CITE_URL`, the model or deployment ID in `CITE_MODEL`, and the credential in `CITE_KEY` before launching. Optional comma-separated lists in `CITE_MODELS` and `CITE_REASONING_EFFORTS` add choices. Only enable effort settings supported by your provider.
- **Inventory only** needs no model. Choose **Inventory only** on the confirmation page to skip full-text downloads and model calls.

## Find papers and build an inventory

Open [New analysis](http://127.0.0.1:18763/#analysis). Enter a DOI or title, or paste a Google Scholar profile URL and select papers. Check the title, authors, and year when several results look similar. Profile counts can differ from the records retrieved from OpenAlex.

Automatic retrieval follows the matched OpenAlex work. A complete scan means the last page was reached and the source total reconciled for that work. Other versions or databases may contain additional citations. The inventory includes records without a readable PDF. If a scan stops early, inspect the retrieval details and retry. Standard pagination covers up to 10,000 records. Set `OPENALEX_API_KEY` and restart before retrying a larger scan.

For manual review, upload PDFs or UTF-8 text files, or paste an excerpt. Allow up to 25 MB per file and 70 MB in total. Supply publication years when filtering by year. Identical manual files are deduplicated per target paper. Check for overlap between manual and automatically retrieved sources.

Review uncertain author matches and false positives before relying on the totals. Shared author identifiers can establish self-citation. Missing metadata, ambiguous names, or conflicting identifiers may require manual verification. A manual file alone cannot establish who cited whom.

## Analyze citations

CiteTree 通过 OpenAlex 检索施引论文，核对作者署名以区分自引和他引，并按学者、机构和企业整理结果。启用正文分析后，模型会结合上下文判断引用方式。取得可核验的 PDF 时，报告会标出引用原句和页码，方便你回到原文核对。

CiteTree retrieves citing papers from OpenAlex, compares bylines to identify self-citations, and groups results by researcher, institution, and company. Full-text analysis uses the surrounding passage to interpret each citation. When CiteTree can verify the passage in a PDF, the report highlights it and gives its page number.

Check the discipline and research fields on the confirmation page. Select **Start citation analysis**, then follow progress in **Tasks & reports**. Each readable source can trigger a separate model request. Time and cost depend on the number and length of papers. Stopping prevents further work after an active request finishes.

CiteTree checks this project, other projects, and archived projects for reusable PDFs before downloading. It compares work IDs, DOIs, or source URLs and checks file integrity. Conflicting DOIs prevent reuse. A title alone cannot identify a cached copy.

The [public search module](../app/citetree/public_search.py) checks publishers, academic repositories, search engines, and public GitHub repositories. A candidate PDF must pass source, size, readability, and first-page identity checks. Automatic PDFs are limited to 64 MiB and extracted text to 160,000 characters. [Open text retrieval](../app/citetree/open_text.py) can also use Europe PMC XML or supported publisher pages. A missing copy means the search found no verifiable full text within its limits.

The processing CSV distinguishes successful analyses, inaccessible full text, and failed attempts. Review the suggested reading list for papers that may merit manual retrieval. Venue, institution, and citation indicators are prioritization aids. They do not establish the quality of a paper.

## Read and export reports

Open **Tasks & reports** and select **View full report**. For a multi-paper project, switch between individual reports and the author summary. A single citing paper can reference multiple target papers. Check whether a chart counts unique papers or citation relationships.

![Institutions and researcher profiles in the fictional report](scholars.png)

Select a scholar or research topic to find corresponding passages. Check each quote in its original context before using it. The assessment describes the citation in the paper and cannot establish the personal views of every author.

The [shared catalog](../app/knowledge/README.md) supplies researcher identifiers, recognition leads, and sourced credentials. Name matches and high h-indices alone do not establish identity. Conflicting ORCIDs suspend credential matching. A current title may postdate the citation. See the [classification rules](../app/rules/dimension_rules.json), [profiles](../app/rules/insight_rules.json), and [review criteria](../app/rules/priority_rules.json).

Filter by target paper, keyword, topic, self-citation, or sentiment. With no selection, exports use the visible evidence. With a selection, they use the selected items. Summary statistics retain their overall scope. HTML, Word, and print-to-PDF reports include the full inventory and processing status. Review that appendix before sharing.

## Storage and privacy

Each submission creates a project under **Documents/CiteTree** by default. Choose a separate location with `CITETREE_DATA` before launch. Older installations may use `CITELENS_DATA`, `~/.citetree/reports/`, or `~/.citelens/reports/`. Keep the existing project folder structure intact.

Use the task card to open the project folder. Archiving moves the complete folder to the adjacent archive. To restore it, stop the service, move the complete folder back into the active project directory, and restart. Keep only one active copy of each project ID.

Searches may send titles, DOIs, author identifiers, and search terms to Crossref, Google Scholar, OpenAlex, and other sources. Optional integrations use `BRAVE_SEARCH_API_KEY`, `UNPAYWALL_EMAIL`, `S2_API_KEY`, and `CITETREE_GITHUB_TOKEN`. Keep credentials outside the repository.

Analysis sends relevant text and bibliographic details to the chosen model provider, even when the client runs locally. Only submit material you have permission to share. Downloaded papers, extracted evidence, and reports can contain private information. Keep them outside source control.


## Author screening

**Inventory + authors** works without a model or full text. The online option looks up public author IDs and registries. Field discovery can send search terms, aliases, indexed topics and target titles to Wikidata and OpenAlex. Disable it to avoid those searches. Separate fields with commas, add a confirmed alias with `=` and exclusions with `!`. A limited result is a sample. Only an actual inventory byline contributes to author counts. A publication does not prove an honor or personal endorsement.

Use **Screen authors** on a saved inventory to refresh metadata without reanalyzing text. Pending relationships appear separately. Export the current bylines as CSV or Word. **Screening summary** previews aggregate diagnostics locally. Hide counts before copying if needed. No data is sent by this action.

For source launches see [the agent instructions](AGENT-START.md). The local artifact `dist/CiteTree-source.zip` is distributed as `CiteTree.zip`. Before release, verify the version, identical SHA-256 values, and matching desktop assets and release links. Do not mix desktop and source versions.
