# 🌳 CiteTree · 论文引用分析

🌐 **简体中文** · [English](README.en.md)

**谁引用了你的论文？他们怎么评价你的工作？** CiteTree 是一款在本机运行的论文引用分析工具。它用 OpenAlex 检索施引论文，区分自引与他引，按学者、机构和企业整理引用，并定位 PDF 中的原句与页码。

[▶ **在线体验**](https://rmpku.github.io/CiteTree/demo/)　·　[⬇️ 下载本地版](https://github.com/rmpku/CiteTree/releases/latest)　·　[🌐 项目官网](https://rmpku.github.io/CiteTree/)　·　[📖 使用指南（英文）](docs/guide.md)　·　[🚀 快速开始](#快速开始)

![示例报告展示他引趋势、评价倾向、研究主题和机构分布](docs/report-preview.png)

*上图使用虚拟数据。*

## 🔎 论文他引分析与原文核验

报告将**高亮引文**与 **PDF 原文**放在一起，并标明页码，方便你核对措辞，看看作者在同一句话里还引用了哪些研究。

![ImageSentinel 报告展示高亮引文及其在论文第 3 页的位置](docs/citation-evidence.png)

> [!TIP]
> **撰写基金申请书时**，可用核实过的引文和页码说明同行如何使用或评价你的研究成果。

## 快速开始

**[在线体验版](https://rmpku.github.io/CiteTree/demo/#report)**　无需安装。查看虚拟报告，按学者或主题筛选 8 条引文，导出 HTML 或打印为 PDF。在线版不接收论文，不调用模型。

**本地完整版**　分析自己的论文。支持 Harness 调度、跨站全文检索、专家库增补、原文核验与跨项目缓存。

**桌面预览版**　解压后打开 CiteTree，保留控制窗口，完整工作台会在浏览器中打开。已内置运行环境，无需安装 Python。

[Windows x64](https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree-Windows-x86_64.zip) · [Mac · Apple 芯片](https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree-macOS-arm64.zip) · [Mac · Intel](https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree-macOS-x86_64.zip) · [Linux x64](https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree-Linux-x86_64.tar.gz)

桌面包暂未经过 Apple 公证或 Windows 发布者签名。通过 **Check releases** 查看更新，退出旧版后解压新包。

**源码版**　[下载 CiteTree.zip](https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree.zip)，解压后双击 Windows 的 `start_windows.bat` 或 macOS 的 `start_mac.command`。[安装说明（英文）](docs/guide.md#setup)

> [!IMPORTANT]
> **Windows 首次打开被拦截？** 请先完整解压 ZIP。若 SmartScreen 提示「Windows 已保护你的电脑」，点击 **更多信息**，核对文件名和来源。仅在确认可信且系统提供选项时，点击 **仍要运行**。若提示恶意软件或被组织策略阻止，请停止操作。[详细说明（英文）](docs/guide.md#windows-startup)

> [!IMPORTANT]
> **Mac 首次打开被拦截？** 如果双击 CiteTree 或 `start_mac.command` 后提示无法验证开发者，请先确认文件来源可信，再前往 **系统设置 → 隐私与安全 → 安全性**，找到该文件，按提示选择 **仍要打开** 并验证身份。若没有看到该选项，请再次双击启动文件后返回设置。[Apple 官方说明](https://support.apple.com/zh-cn/guide/mac-help/mh40616/mac)

1. **🌐 选择语言**　界面默认中文，点击右上角的 **English** 可切换到英文。
2. **🔍 查找论文**　点击「开始引用分析」，输入论文题名、DOI 或 Google 学术个人主页链接。
3. **⚙️ 选择模型**　首次启动自动检查 **Codex CLI** 和登录状态，也可临时配置**兼容 API**。在「模型设置」点击「测试连接」才会发送测试请求，可能消耗额度。只需引用清单时可跳过设置，取消勾选「他引分析」。
4. **📊 查看结果**　在「任务与报告」中打开完整报告，核对引文并导出。

**隐私提示**　开启他引分析会将相关论文文本发送给所选模型。仅生成引用清单无需调用模型。
