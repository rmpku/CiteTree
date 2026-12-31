# 🌳 CiteTree · 论文引用分析

🌐 **简体中文** · [English](README.en.md)

**谁引用了你的论文？他们怎么评价你的工作？** CiteTree 是一款在本机运行的论文引用分析工具。它用 OpenAlex 检索施引论文，区分自引与他引，按学者、机构和企业整理引用，并定位 PDF 中的原句与页码。

[▶ **在线体验**](https://rmpku.github.io/CiteTree/demo/)　·　[⬇️ 下载本地版](https://github.com/rmpku/CiteTree/releases/latest)　·　[🌐 项目官网](https://rmpku.github.io/CiteTree/)　·　[📖 使用指南](docs/guide.md)　·　[🚀 快速开始](#快速开始) · [Harness 设计](HARNESS.md)

![示例报告展示他引趋势、评价倾向、研究主题和机构分布](docs/report-preview.png)

*上图使用虚拟数据。*

## 🔎 论文他引分析与原文核验

报告将**高亮引文**与 **PDF 原文**放在一起，并标明页码，方便你核对措辞，看看作者在同一句话里还引用了哪些研究。

![ImageSentinel 报告展示高亮引文及其在论文第 3 页的位置](docs/citation-evidence.png)

> [!TIP]
> **撰写基金申请书时**，可用核实过的引文和页码说明同行如何使用或评价你的研究成果。

## 快速开始

1. **在线体验**　[打开示例报告](https://rmpku.github.io/CiteTree/demo/#report)，用虚拟数据了解报告内容。

2. **桌面版**　下载适合你系统的版本，完整解压后打开 CiteTree，即可分析自己的论文。

   [Windows x64](https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree-Windows-x86_64.zip) · [Mac · Apple 芯片](https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree-macOS-arm64.zip) · [Mac · Intel](https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree-macOS-x86_64.zip) · [Linux x64](https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree-Linux-x86_64.tar.gz)

   [Windows 启动帮助](docs/guide.md#windows-startup) · [Mac 启动帮助](docs/guide.md#if-macos-blocks-the-first-launch)

3. **源码版**　[下载 CiteTree.zip](https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree.zip)（[让你的大模型解析并打开](AGENT-START.md)）。请使用能读取本机文件并执行命令的助手，如 Codex。也可手动解压，Windows 双击 `start_windows.bat`，macOS 双击 `start_mac.command`。

   [安装说明](docs/guide.md#setup) · [Windows 启动帮助](docs/guide.md#windows-startup) · [Mac 启动帮助](docs/guide.md#if-macos-blocks-the-first-launch)

## 如何分析自己的论文

1. **选择语言**　界面默认中文，点击右上角的 **English** 可切换到英文。
2. **查找论文**　点击「开始引用分析」，输入论文题名、DOI 或 Google 学术个人主页链接，选择要分析的论文。
3. **选择分析范围**　可以仅生成清单、同时统计作者，或进一步分析正文。只有正文分析需要模型。
4. **查看结果**　在「任务与报告」中核对引文、导出报告，也可以单独补查专家或预览筛查摘要。
5. **隐私提示**　自动检索会查询公开学术数据源。启用正文分析后，相关论文文本会发送给所选模型。[数据存储与隐私](docs/guide.md#storage-and-privacy)
