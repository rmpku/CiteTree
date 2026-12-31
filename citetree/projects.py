"""One portable CiteTree workspace per submission, plus legacy task routing."""
import base64
import html
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import uuid
from contextlib import closing
from datetime import datetime
from pathlib import Path

from citetree.pdf_library import PdfLibrary
from citetree import priority
from citetree import insights
from citetree import reporting
from citetree.inventory import Inventory
from citetree.workspace import Queue, analysis_settings


def timestamp():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def write_file(dest, content):
    tmp = dest.with_name("." + uuid.uuid4().hex + ".tmp")
    try:
        tmp.write_bytes(content if isinstance(content, bytes) else content.encode("utf8"))
        tmp.replace(dest)
    finally:
        tmp.unlink(missing_ok=True)


class Project:
    def __init__(self, folder):
        self.folder = folder
        self.data = folder / "分析结果"
        self.log_lock = threading.Lock()
        self.warning = False

    @classmethod
    def create(cls, root, data):
        papers = data["papers"]
        if not papers or not papers[0]["title"].strip():
            raise ValueError("请先添加代表作 / Add a paper first")
        title = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", papers[0]["title"])
        title = " ".join(title.split())[:42].strip(" .") or "CiteTree"
        if len(papers) > 1:
            title += f" 等{len(papers)}篇"
        uid = uuid.uuid4().hex
        folder = root / f"{title}_{datetime.now():%Y%m%d_%H%M%S}_{uid[:8]}"
        folder.mkdir(mode=0o700)
        project = cls(folder)
        try:
            for name in ("论文全文", "引用证据", "分析结果", "分析报告", "运行日志"):
                (folder / name).mkdir(mode=0o700)
            config = dict(
                format="CiteTree/1",
                **reporting.settings(data),
                id=uid,
                created=timestamp(),
                papers=[{k: p.get(k, "") for k in ("title", "authors", "year", "doi")} for p in papers],
                auto=bool(data["auto"]),
                fullText=data.get("fullText") is True,
                authorStats=data.get("authorStats") is True or data.get("fullText") is True,
                minYear=data.get("minYear"),
                maxYear=data.get("maxYear"),
                model=data.get("model") if data.get("fullText") else None,
                modelId=data.get("modelId", "") if data.get("fullText") else None,
                effort=data.get("effort", "") if data.get("fullText") else None,
                en=bool(data.get("en")),
                exclude=bool(data.get("exclude", True)),
            )
            write_file(folder / "项目配置.json", json.dumps(config, ensure_ascii=False, indent=2))
            project.log("创建项目", papers=len(papers))
        except Exception:
            shutil.rmtree(folder)
            raise
        return project

    def log(self, event, **fields):
        try:
            with self.log_lock, (self.folder / "运行日志" / "运行记录.jsonl").open("a", encoding="utf8") as f:
                f.write(
                    json.dumps(dict(time=timestamp(), event=event, **fields), ensure_ascii=False) + "\n"
                )
        except OSError:
            self.warning = True

    def inventory_saved(self, j, csv):
        write_file(self.folder / "他引清单.csv", csv)
        self.log("导出清单", revision=j["rev"], state=j["state"], count=j["count"])

    def pdf(self, source, urls, read_pdf, errors=None, *, doi="", receipt=None):
        if not hasattr(self, "pdf_library"):
            self.pdf_library = PdfLibrary(self.folder.parent)
        return self.pdf_library.acquire(self, source, urls, read_pdf, write_file, errors, doi, receipt)

    def change_model(self, job, settings):
        path = self.folder / "项目配置.json"
        config = json.loads(path.read_text(encoding="utf8"))
        previous = {k: config.get(k) for k in settings}
        config.update(settings)
        write_file(path, json.dumps(config, ensure_ascii=False, indent=2))
        self.log("继续分析时调整模型", report=job["id"], done=job["done"], previous=previous, **settings)

    def record_runtime(self, job, scope, source):
        path = self.folder / "项目配置.json"
        config = json.loads(path.read_text(encoding="utf8"))
        settings = dict(
            modelId=job.get("modelId", ""), effort=job.get("effort", ""), runtime=job["runtime"]
        )
        if any(config.get(k) != v for k, v in settings.items()):
            config.update(settings)
            write_file(path, json.dumps(config, ensure_ascii=False, indent=2))
        self.log("模型调用", scope=scope, source=source, model=job["model"], **settings)

    def evidence(self, scope, source, item):
        stem = f"{scope+1}-{source}"
        if not re.fullmatch(r"[0-9]+-(?:W[0-9]+|[0-9a-f]{64})", stem):
            raise ValueError("Invalid evidence ID")
        image = item.get("image")
        data = {k: v for k, v in item.items() if k != "image"}
        if image:
            write_file(self.folder / "引用证据" / (stem + ".png"), base64.b64decode(image, validate=True))
            data["screenshot"] = stem + ".png"
        write_file(
            self.folder / "引用证据" / (stem + ".json"), json.dumps(data, ensure_ascii=False, indent=2)
        )

    def reading_list(self, queue, job, *, fetch=True, stop=None):
        if not job.get("unavailable") or not job.get("inventoryId"):
            return
        try:
            job["reading"] = priority.generate(queue, job, write_file, fetch=fetch, stop=stop)
        except Exception as exc:
            self.warning = True
            self.log("建议人工核查清单生成失败", reason=type(exc).__name__)

    def screen(self, queue, job, stop):
        try:
            snap = reporting.snapshot(queue, job)
            if snap and snap[0]["rev"] == job.get("inventoryRev"):
                insights.screen_authors(queue, job, snap, write_file, stop)
        except Exception as exc:
            self.log("初始作者筛查未完成", reason=type(exc).__name__)
            job["notices"].append("作者筛查未完成 / Author screening incomplete")

    def prepare_reports(self, queue, job, stop, *, profiles=True):
        try:
            insights.prepare(queue, job, write_file, stop, profiles=profiles)
        except Exception as exc:
            self.log("报告补充资料未取全", reason=type(exc).__name__)
            job["notices"].append("补充分析未完成，已保留逐篇证据和基础统计。")

    @staticmethod
    def review_link(job):
        review = job.get("reading")
        if not review:
            return ""
        return (
            f'<a href="{priority.REPORT}" title="共 {int(review["total"])} 篇未取得可读全文" '
            'style="display:inline-block;padding:5px 12px;margin:6px 10px;border:1px solid #cbe5d9;'
            'border-radius:9px;background:#f4faf7;color:#08795f;font-size:14px;font-weight:600;text-decoration:none">'
            f'建议人工核查清单 · {int(review["count"])} 篇 ↗</a>'
        )

    def report(self, queue, job, *, snap=None):
        snap = snap or reporting.snapshot(queue, job)
        key = job["id"]
        write_file(self.data / "处理明细.csv", queue.status_csv(key))
        self.log(
            "分析状态",
            state=job["state"],
            done=job["done"],
            total=job["total"],
            analyzed=job["analyzed"],
            failed=job["failed"],
            unavailable=job["unavailable"],
        )
        links = []
        for value, label in reporting.choices(job):
            dest = self.folder / "分析报告" / reporting.filename(job, value)
            result = reporting.view(queue, job, value, snap=snap)
            self.write_report(result, dest)
            write_file(
                dest.with_name(dest.stem + "-署名明细.csv"), "\ufeff" + result["insights"]["authorCSV"]
            )
            caption = "作者汇总 · " + label if value == "author" else label
            links.append(
                f'<li><a href="{dest.name}">{html.escape(caption)}</a> · 他引关系 {result["external"]}</li>'
            )
        if len(job.get("targets", [])) > 1:
            index = '<!doctype html><meta charset="utf-8"><title>报告目录</title><style>@font-face{font-family:CiteTreeHan;src:local("FangSong"),local("仿宋"),local("STFangsong"),local("华文仿宋"),local("FangSong_GB2312"),local("仿宋_GB2312");unicode-range:U+3000-303F,U+3400-4DBF,U+4E00-9FFF,U+F900-FAFF,U+FF01-FF60,U+20000-2FA1F}body{margin:5% auto;max-width:880px;font:17px/2 CiteTreeHan, system-ui}a{color:#06795d}li{margin:16px 0}</style><h1>报告目录</h1><ol>'
            write_file(
                self.folder / "分析报告" / "他引分析报告.html",
                index + "".join(links) + "</ol>" + self.review_link(job),
            )

    def write_report(self, job, dest):
        esc = lambda text: html.escape(str(text or ""))
        tmp = dest.with_suffix(".tmp")
        with tmp.open("w", encoding="utf8") as f:
            f.write(
                """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
            <meta name="viewport" content="width=device-width,initial-scale=1">
            <title>CiteTree · 他引分析报告</title>
            <style>@font-face{font-family:CiteTreeHan;src:local("FangSong"),local("仿宋"),local("STFangsong"),local("华文仿宋"),local("FangSong_GB2312"),local("仿宋_GB2312");unicode-range:U+3000-303F,U+3400-4DBF,U+4E00-9FFF,U+F900-FAFF,U+FF01-FF60,U+20000-2FA1F}body{max-width:900px;margin:48px auto;padding:0 24px;color:#163c32;font:16px/1.75 CiteTreeHan, system-ui;overflow-wrap:anywhere}
            h1,h2,a{color:#06795d}article{padding:20px 0;border-top:1px solid #d7e8de;break-inside:avoid}
            blockquote{background:#eff8f3;border-left:4px solid #08795f;margin:12px 0;padding:15px}
            img{max-width:100%}small{color:#607970}</style><body><small>CiteTree　/　他引分析报告</small>"""
            )
            f.write(
                f"<h1>{esc(job['target'])}</h1><p>{timestamp()}　{esc(job['model'])}　{esc(job['state'])}</p>"
            )
            runtime = job.get("runtime") or {}
            if not job.get("authorsOnly"):
                f.write(
                    f"<p>所选模型 {esc(job.get('modelId') or '默认')} · 推理强度 {esc(job.get('effort') or '默认')}<br>最近返回 {esc(runtime.get('modelId') or '未报告')} · 推理强度 {esc(runtime.get('effort') or '未报告')}</p>"
                )
            if job.get("incomplete"):
                f.write("<b>检索不完整，以下只包含当前已获取的记录。</b>")
            if not job.get("authorsOnly"):
                f.write(
                    f"<p>处理进度 {job['done']} / {job['total']}　已分析 {job['analyzed']}　他引关系 {job['external']}　正向他引 {job['positive']}　全文不可用 {job['unavailable']}　失败 {job['failed']}</p>"
                )
            if "reused" in job and not job.get("authorsOnly"):
                f.write(f'<p>PDF 新下载 {job["downloaded"]-job["reused"]} 次　复用已有文件 {job["reused"]} 次</p>')
            appendix = job.get("appendix")
            if len(job.get("targets", [])) > 1:
                f.write('<a href="他引分析报告.html">返回报告目录</a>　')
            if appendix:
                f.write(f'<a href="#inventory">他引清单</a>')
            f.write(self.review_link(job))
            f.write(job["insights"]["html"])
            f.write("<h2>原文证据</h2>")
            for n, item in enumerate(job["items"], 1):
                scope, source = item["scope"], item["source"]
                f.write(
                    f'<article id="paper-{n}"><h2>#{n}　{esc(item.get("title") or item["name"])}</h2>'
                )
                f.write(item["metaHtml"])
                if item.get("pdfSource") and item.get("url", "").startswith("https://"):
                    f.write(
                        f'<small><a href="{esc(item["url"])}" rel="noreferrer">公开全文 · {esc(item["pdfSource"])} ↗</a></small> '
                    )
                f.write(
                    f'<small>{esc(item["target"])} · {esc(item.get("authors"))} · {esc(item.get("relation"))} · {esc(item.get("sentiment"))} {esc(item.get("error"))}</small>'
                )
                if item.get("quote"):
                    before, selected, after = item.get("quoteParts", ["", item["quote"], ""])
                    highlight = f"<mark>{esc(selected)}</mark>" if selected else ""
                    f.write(f"<blockquote>{esc(before)}{highlight}{esc(after)}</blockquote>")
                f.write(f"<p>{esc(item.get('reason')).replace('施引','他引')}</p>")
                if item.get("textSource") and item.get("url", "").startswith("https://"):
                    f.write(f'<a href="{esc(item["url"])}">查看 {esc(item["textSource"])} 原文 ↗</a>')
                for x in item.get("extraExcerpts", []):
                    loc = item.get("textSource") or "p. " + str(x["page"])
                    label = {"critical": "批判性", "positive": "正向", "neutral": "中性", "unclear": "不明"}.get(
                        x["sentiment"], ""
                    )
                    before, selected, after = x["quoteParts"]
                    f.write(
                        f'<h4>同篇另引 · {label} · {esc(loc)}</h4><blockquote>{esc(before)}<mark>{esc(selected)}</mark>{esc(after)}</blockquote><p>{esc(x.get("reason"))}</p>'
                    )
                if item.get("image"):
                    f.write(f'<img alt="原文证据" src="../引用证据/{scope+1}-{esc(source)}.png">')
                if source.startswith("W") and (self.folder / "论文全文" / (source + ".pdf")).is_file():
                    f.write(
                        f'<p><a href="../论文全文/{esc(source)}.pdf">查看 PDF · 第 {esc(item.get("page")) or "—"} 页</a></p>'
                    )
                f.write("</article>")
            if appendix:
                f.write(f'<section id="inventory"><h2>他引清单</h2><p>{esc(appendix["summary"])}</p>')
                for entry in appendix["entries"]:
                    f.write(
                        f'<p style="break-inside:avoid"><b>{esc(entry["title"])}</b><br><small>{esc(entry["detail"])}</small></p>'
                    )
                f.write("</section>")
            f.write("</body></html>")
        tmp.replace(dest)


class Projects:
    def __init__(self, legacy, root=None):
        self.legacy = legacy
        self.root = root or (
            (
                legacy.root.parent
                if os.getenv("CITETREE_DATA") or os.getenv("CITELENS_DATA")
                else Path.home() / "Documents" / "CiteTree"
            )
            / "分析项目"
        )
        self.root = self.root.expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.lock = threading.RLock()
        self.pdf_library = PdfLibrary(self.root)
        self.routes = {}
        self.groups = {None: legacy}
        for folder in self.root.iterdir():
            if folder.is_symlink() or not (folder / "项目配置.json").is_file():
                continue
            try:
                project = Project(folder)
                if not (project.data / "inventory.sqlite3").is_file():
                    continue
                config = json.loads((folder / "项目配置.json").read_text(encoding="utf8"))
                if config.get("format") != "CiteTree/1":
                    continue
                queue = self.connect(project)
                self.register(queue)
            except Exception as exc:
                print("项目读取失败", folder, type(exc).__name__, file=sys.stderr)

    def connect(self, project):
        project.pdf_library = self.pdf_library
        q = Queue(self.legacy.analyze, self.legacy.read_pdf, project=project, pool=self.legacy.pool)
        q.synthesize = getattr(self.legacy, "synthesize", None)
        q.inventory = Inventory(project.data, project=project, pool=self.legacy.inventory.pool)
        for job in q.index.values():
            if job.get("streamed") and job.get("inventoryId") and job.get("evidenceRules") != 3:
                # Refresh legacy counters in memory only. Opening a project never runs a model.
                reporting.sync_counts(q, job, reporting.snapshot(q, job))
            if (
                job.get("reading")
                and job.get("state") == "done"
                and not (project.folder / "分析报告" / priority.REPORT).exists()
            ):
                # Renaming a report must not change which papers were recommended.
                try:
                    if not priority.upgrade_checklist(project.folder / "分析报告", write_file):
                        project.reading_list(q, job, fetch=False)
                        q.store(job)
                except (OSError, UnicodeError):
                    project.warning = True
        return q

    def register(self, q):
        ids = [*q.index, *(j["id"] for j in q.inventory.tasks())]
        with self.lock:
            if any(k in self.routes or not re.fullmatch("[a-f0-9]{32}", k) for k in ids):
                raise ValueError("Duplicate or invalid project ID")
            self.groups[q.project.folder] = q
            self.routes.update(dict.fromkeys(ids, q))

    def submit(self, data, submit_analysis):
        if data.get("fullText") is True:
            data = dict(data, **analysis_settings(data))
        project = Project.create(self.root, data)
        try:
            q = self.connect(project)
            result = submit_analysis(data, q.inventory, q)
        except Exception:
            if not (project.data / "inventory.sqlite3").exists() or (
                "q" in locals() and not q.inventory.tasks()
            ):
                shutil.rmtree(project.folder)
            raise
        self.register(q)
        project.log("提交任务", **result)
        return result

    def tasks(self):
        with self.lock:
            groups = list(self.groups.values())
        tasks = []
        for q in groups:
            rows = q.access("/tasks", {}) + q.inventory.tasks()
            if q.project:
                rows = [
                    dict(r, folder=q.project.folder.name, saveWarning=q.project.warning) for r in rows
                ]
            tasks.extend(rows)
        return sorted(tasks, key=lambda j: -j["created"])

    def lookup(self, key):
        with self.lock:
            return self.routes.get(key, self.legacy)

    def open(self, key):
        project = self.lookup(key).project
        if not project or not project.folder.is_dir() or project.folder.is_symlink():
            raise ValueError("找不到项目文件夹 / Project folder unavailable")
        if sys.platform == "win32":
            os.startfile(project.folder)
        else:
            subprocess.run(
                ["open" if sys.platform == "darwin" else "xdg-open", str(project.folder)], check=True
            )
        return {}

    def archive(self, key):
        with self.lock:
            q = self.routes[key]
            if q.active or q.inventory.active:
                raise ValueError("请先停止当前任务 / Stop active tasks first")
            dest = self.root.parent / "已归档项目"
            dest.mkdir(mode=0o700, exist_ok=True)
            folder = q.project.folder
            if (dest / folder.name).exists():
                raise ValueError("同名归档已存在 / Archive already exists")
            with self.pdf_library.lock:
                folder.rename(dest / folder.name)
                self.pdf_library.index = None
            self.groups.pop(folder)
            self.routes = {k: v for k, v in self.routes.items() if v is not q}
        return {}
