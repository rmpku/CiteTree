# 用本地 Agent 启动 CiteTree

可以把下面这段话连同解压目录交给能执行本机命令的 Agent。

> 请找到同时包含 server.py、citetree/VERSION 和 requirements.txt 的目录。优先复用已有依赖。缺包时说明所需下载，在项目虚拟环境中安装。用现有入口启动本机服务，核对版本和首页，打开工作台并告诉我地址和退出方式。不要改写源码、提交论文、调用模型或上传项目。

## 手动启动或检查

1. 在含有 `server.py` 的目录打开终端。从 GitHub 克隆或下载仓库后，先进入 `app/`。旧版源码包若已在根目录提供 `server.py`，直接在那里执行即可。路径有空格时加引号。使用 Python 3.10 或更高版本，推荐 Python 3.12。下文的 `python` 在 macOS/Linux 可替换为 `python3`，Windows 可用 `py -3.12`。
2. 运行 `python -c "import pypdfium2, PIL, docx"`。若缺依赖，先执行 `python -m venv .venv`。之后将 python 换成 Windows 的 `.venv\Scripts\python.exe` 或 macOS/Linux 的 `.venv/bin/python`，执行 `python -m pip install -r requirements.txt` 和 `python -m pip check`。离线时可用已备好的兼容 wheel 目录配合 `--no-index --find-links`，否则改用内置环境的桌面版。勿关闭安全防护。
3. 若 18763 端口已占用，先运行 `python scripts/agent.py check`。同版本直接打开 [工作台](http://127.0.0.1:18763/)。不同版本或未知服务应先确认所属和运行中的任务，不要强制结束进程。
4. 端口空闲时运行 `python server.py --open`，保留终端。另开终端用 `python scripts/agent.py check` 核对服务名和版本，再确认首页可打开。手动访问 [版本信息](http://127.0.0.1:18763/version) 也可。只监听本机。关闭所有工作台标签页，等任务完成约 5 秒后自动退出。无浏览器环境可运行 `python server.py`，工作结束后在终端按 Ctrl+C。
5. 在线示例不能提交任务。仅聊天的助手可提供这些步骤，不能替你启动服务。

## 可选的非交互操作

以下命令只在明确要求提交任务时使用。启动或检查服务不会提交论文。服务运行时执行，尖括号内容替换为实际值。

```sh
python scripts/agent.py submit "<DOI 或唯一题名>" --mode inventory
python scripts/agent.py status "<返回的 id>"
```

- 默认 inventory 仅联网检索书目。authors 增加作者资料查询，可加 `--field "方向=英文别名"` 开启方向检索。两者均不下载论文或调用模型。
- full 会下载可用全文，将相关材料发送给所选模型。仅经用户授权时使用，可加 `--provider Codex` 或 `--provider API`。模型不可用时查看 fullTextIssue 和署名结果。模糊题名请改用 DOI。
- 命令返回 JSON，命令失败退出码为 1。status 同时返回清单及报告进度和 relativeFolder。状态 partial、interrupted、stopped 或 failed 非零时请在任务页检查。默认结果根目录是用户文档下的 CiteTree，若指定 CITETREE_DATA 则以该目录为准。清单位于项目内，报告与署名 CSV 位于“分析报告”。
