# 🌳 CiteTree · 论文引用分析　<sub><sup>简体中文 · [English](README.en.md)</sup></sub>

![谁引用了你的论文？ 他们如何评价你的工作？ 论文被引 100 次，哪些研究沿用了你的方法，又有哪些指出了它的局限？ CiteTree 检索 OpenAlex，区分自引与他引，按学者、机构和企业梳理引用。 借助大模型分析引用语境，从本地报告回查 PDF 中的高亮原句与页码。](docs/intro-zh.svg)

<table>
<tr>
<td width="155" align="center" valign="middle">

### 快速开始

</td>
<td width="885" valign="middle">
<ol>
<li><p><strong>在线体验</strong>　<a href="https://rmpku.github.io/CiteTree/demo/#report">打开示例报告</a>，用虚拟数据了解报告内容。</p></li>
<li><p><strong>桌面版</strong>　<a href="https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree-Windows-x86_64.zip">Windows x64</a> · Mac (<a href="https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree-macOS-arm64.zip">Apple 芯片</a> / <a href="https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree-macOS-x86_64.zip">Intel</a>) · <a href="https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree-Linux-x86_64.tar.gz">Linux x64</a><br>
解压后，Windows 打开 <code>CiteTree.exe</code>，Mac 打开 <code>CiteTree.app</code>，Linux 运行 <code>CiteTree</code>。 <a href="docs/guide.md#winmac-startup">Win/Mac 启动帮助</a></p></li>
<li><p><strong>源码版</strong>　<a href="https://github.com/rmpku/CiteTree/releases/latest/download/CiteTree.zip">下载 CiteTree.zip</a>（<a href="AGENT-START.md">让你的大模型解析并打开</a>）</p></li>
</ol>
</td>
</tr>
</table>

![示例报告展示他引趋势、评价倾向、研究主题和机构分布](docs/report-preview.png)

*上图使用虚拟数据。*

## 🔎 论文他引分析与原文核验

报告将**高亮引文**与 **PDF 原文**放在一起，并标明页码，方便你核对措辞，看看作者在同一句话里还引用了哪些研究。

![ImageSentinel 报告展示高亮引文及其在论文第 3 页的位置](docs/citation-evidence.png)

> [!TIP]
> **撰写基金申请书时**，可用核实过的引文和页码说明同行如何使用或评价你的研究成果。

## 如何分析自己的论文

1. **选择语言**　界面默认中文，点击右上角的 **English** 可切换到英文。
2. **查找论文**　点击「开始引用分析」，输入论文题名、DOI 或 Google 学术个人主页链接，选择要分析的论文。
3. **选择分析范围**　可以仅生成清单、同时统计作者，或进一步分析正文。只有正文分析需要模型。
4. **查看结果**　在「任务与报告」中核对引文、导出报告，也可以单独补查专家或预览筛查摘要。
5. **隐私提示**　自动检索会查询公开学术数据源。启用正文分析后，相关论文文本会发送给所选模型。[数据存储与隐私](docs/guide.md#storage-and-privacy)
