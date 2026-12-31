# 论文引用分析 · CiteTree

按论文题名、DOI 或 Google 学术主页检索引用，区分自引与他引，核对原文并导出报告。

## 启动

推荐 Python 3.12。在项目根目录运行以下命令。

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python server.py --open
```

macOS 配好环境后可双击 `启动.command`。Windows 可用 `py -3.12 -m venv .venv` 创建环境，在命令提示符执行 `.venv\Scripts\activate.bat` 后运行最后两条命令。

打开[新建分析](http://127.0.0.1:18763/#analysis)或[虚拟示例](http://127.0.0.1:18763/#report)。按 Control+C 停止服务。移动或重命名目录后请重启服务。

## 分析与隐私

- 只需引用清单时，取消勾选「他引分析」即可，无需模型。分析引文需登录 Codex CLI，或设置环境变量 `CITE_URL`、`CITE_MODEL`、`CITE_KEY` 后在界面选择 API。
- 联网检索会向学术服务发送查询信息。引文分析会将论文信息和相关文本发送给所选模型。请只使用有权处理的材料。
- 分析项目默认保存在 `~/Documents/CiteTree/分析项目/`。可用 `CITETREE_DATA` 指定仓库外的数据根目录。请勿提交个人材料、报告或密钥。

## 维护

运行 `python -m unittest discover` 执行测试。运行 `python scripts/bundle.py` 生成离线预览 `dist/CiteTree.html`。新增源码需在 `.gitignore` 中明确放行。

[使用指南](docs/guide.md) · [专家库说明](knowledge/README.md)
