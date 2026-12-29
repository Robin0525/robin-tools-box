from __future__ import annotations

import json
import os
import queue
import shutil
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import __version__
from .engine import DEFAULT_PROJECT, DEFAULT_PROMPT, QueueEngine, atomic_json, project_url
from .server import start_server


def data_dir():
    return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "ROBINToolbox" / "mockup"


class MockupApp:
    def __init__(self, root, storage=None, port=18791):
        self.root = root
        self.engine = QueueEngine(storage or data_dir())
        self.server = start_server(self.engine, port)
        self.events = queue.Queue()
        self.scanning = False
        root.title(f"ROBIN 样机批量生成 · {__version__}")
        root.geometry("1140x900")
        root.minsize(960, 850)
        root.configure(bg="#eff3f8")
        self.config_path = self.engine.root / "settings.json"
        defaults = dict(design_dir="", mockup_dir="", output_dir="", project=DEFAULT_PROJECT,
                        prompt=DEFAULT_PROMPT, timeout=1200, delay=15, expected=0, numbered=True)
        if self.config_path.exists():
            try:
                defaults.update(json.loads(self.config_path.read_text(encoding="utf-8")))
            except (ValueError, OSError):
                messagebox.showwarning("配置读取失败", "已使用默认配置，原文件保留。", parent=root)
        self.values = {k: tk.StringVar(value=str(defaults[k])) for k in ("design_dir", "mockup_dir", "output_dir", "project", "timeout", "delay", "expected")}
        self.status = tk.StringVar(value="未连接 Edge · 首次使用请安装连接器")
        self.summary = tk.StringVar(value="选择文件夹后，点击“扫描并创建队列”")
        self._style()
        outer = ttk.Frame(root, padding=18, style="Studio.TFrame"); outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1); outer.rowconfigure(5, weight=1)
        top = ttk.Frame(outer, style="Studio.TFrame"); top.grid(row=0, column=0, sticky="ew")
        ttk.Label(top, text="ROBIN  /  MOCKUP STUDIO", style="Eyebrow.TLabel").pack(anchor="w")
        ttk.Label(top, text="样机批量生成", style="Heading.TLabel").pack(anchor="w", pady=(5, 4))
        ttk.Label(top, text="设计图逐张处理 · 全部样机按序上传 · 结果自动归档", style="Muted.TLabel").pack(anchor="w")
        connection = ttk.Frame(outer, padding=10, style="Card.TFrame"); connection.grid(row=1, column=0, sticky="ew", pady=(12, 10))
        ttk.Label(connection, textvariable=self.status, style="CardText.TLabel").pack(side="left", expand=True, fill="x")
        ttk.Button(connection, text="首次连接指南", command=self.guide).pack(side="right", padx=5)
        ttk.Button(connection, text="复制连接码", command=self.copy_token).pack(side="right", padx=5)
        config = ttk.Frame(outer, padding=12, style="Card.TFrame"); config.grid(row=2, column=0, sticky="ew")
        config.columnconfigure(1, weight=1)
        for row, (key, title) in enumerate((("design_dir", "A · 设计图"), ("mockup_dir", "B · 空白样机"), ("output_dir", "保存到"), ("project", "ChatGPT 对话链接"))):
            ttk.Label(config, text=title, style="CardText.TLabel").grid(row=row, column=0, sticky="w", padx=(0, 14), pady=5)
            ttk.Entry(config, textvariable=self.values[key]).grid(row=row, column=1, sticky="ew", pady=5)
            if key != "project":
                ttk.Button(config, text="选择文件夹", command=lambda k=key: self.browse(k)).grid(row=row, column=2, padx=(12, 0), pady=5)
        ttk.Label(config, text="批量任务在此会话中逐条发送，只保存各自新回复；结果写入 下载图01、02…", style="CardMuted.TLabel").grid(row=4, column=1, sticky="w", pady=(1, 8))
        ttk.Label(config, text="提示词", style="CardText.TLabel").grid(row=5, column=0, sticky="nw", pady=5)
        self.prompt = tk.Text(config, height=4, wrap="word", font=("Microsoft YaHei UI", 10), relief="flat", bg="#f2f5f9", padx=10, pady=6, undo=True)
        self.prompt.grid(row=5, column=1, columnspan=2, sticky="ew")
        self.prompt.insert("1.0", defaults["prompt"])
        options = ttk.Frame(config, style="Card.TFrame"); options.grid(row=6, column=1, columnspan=2, sticky="ew", pady=(12, 0))
        for key, label, width in (("timeout", "生成超时 / 秒", 6), ("delay", "任务间隔 / 秒", 5), ("expected", "预期图片数（0 = 不限）", 4)):
            ttk.Label(options, text=label, style="CardMuted.TLabel").pack(side="left", padx=(0, 6))
            ttk.Entry(options, textvariable=self.values[key], width=width).pack(side="left", padx=(0, 20))
        controls = ttk.Frame(outer, style="Studio.TFrame"); controls.grid(row=3, column=0, sticky="ew", pady=10)
        self.scan_button = ttk.Button(controls, text="① 扫描并创建队列", command=self.prepare); self.scan_button.pack(side="left", padx=(0, 10))
        ttk.Button(controls, text="② 开始 / 继续", style="Accent.TButton", command=self.start).pack(side="left", padx=(0, 10))
        ttk.Button(controls, text="暂停", command=self.engine.pause).pack(side="left")
        ttk.Button(controls, text="打开结果目录", command=self.open_output).pack(side="right")
        ttk.Button(controls, text="重新生成选中项", command=self.reset).pack(side="right", padx=8)
        ttk.Label(outer, textvariable=self.summary, style="Muted.TLabel").grid(row=4, column=0, sticky="w", pady=(0, 8))
        tree_frame = ttk.Frame(outer); tree_frame.grid(row=5, column=0, sticky="nsew")
        self.tree = ttk.Treeview(tree_frame, columns=("name", "state", "files", "message"), show="headings", height=7, selectmode="browse")
        for name, title, width in (("name", "设计图", 310), ("state", "状态", 90), ("files", "已保存", 60), ("message", "进度 / 提示", 410)):
            self.tree.heading(name, text=title); self.tree.column(name, width=width, minwidth=50)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview); scroll.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=scroll.set)
        self.log = tk.Text(outer, height=3, wrap="word", state="disabled", relief="flat", bg="#e7edf4", fg="#52677b", font=("Microsoft YaHei UI", 9), padx=10, pady=8)
        self.log.grid(row=6, column=0, sticky="ew", pady=(10, 0))
        self.last_logs = None
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(300, self.refresh)

    def _style(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("Studio.TFrame", background="#eff3f8")
        style.configure("Card.TFrame", background="white")
        style.configure("Eyebrow.TLabel", background="#eff3f8", foreground="#187e72", font=("Segoe UI", 10, "bold"))
        style.configure("Heading.TLabel", background="#eff3f8", foreground="#172538", font=("Microsoft YaHei UI", 25, "bold"))
        style.configure("Muted.TLabel", background="#eff3f8", foreground="#66788e", font=("Microsoft YaHei UI", 10))
        style.configure("CardText.TLabel", background="white", foreground="#23384d", font=("Microsoft YaHei UI", 10))
        style.configure("CardMuted.TLabel", background="white", foreground="#66788e", font=("Microsoft YaHei UI", 9))
        style.configure("TButton", padding=(12, 6), font=("Microsoft YaHei UI", 9))
        style.configure("TEntry", padding=5, font=("Microsoft YaHei UI", 10))
        style.configure("Accent.TButton", background="#187e72", foreground="white")
        style.map("Accent.TButton", background=[("active", "#11675e")])
        style.configure("Treeview", rowheight=32, font=("Microsoft YaHei UI", 9))
        style.configure("Treeview.Heading", font=("Microsoft YaHei UI", 9, "bold"), padding=7)

    def config(self):
        result = {k: v.get().strip() for k, v in self.values.items()}
        result.update(prompt=self.prompt.get("1.0", "end-1c"), numbered=True)
        result["project"] = project_url(result["project"])
        expected = int(result["expected"])
        if not 0 <= expected <= 99:
            raise ValueError("预期图片数为 0–99")
        return result

    def browse(self, key):
        path = filedialog.askdirectory(parent=self.root, title="选择" + {"design_dir": "设计图文件夹 A", "mockup_dir": "样机图文件夹 B", "output_dir": "结果保存位置"}[key])
        if path:
            self.values[key].set(path)

    def prepare(self, start_after=False):
        if self.scanning:
            return
        try:
            config = self.config()
        except Exception as exc:
            return messagebox.showerror("检查配置", str(exc), parent=self.root)
        self.scanning = True
        self.scan_button.state(["disabled"])
        self.summary.set("正在检查图片和文件夹…")
        def work():
            try:
                self.engine.prepare(config)
                atomic_json(self.config_path, config)
                self.events.put(("ready_start" if start_after else "ready", None))
            except Exception as exc:
                self.events.put(("error", str(exc)))
        threading.Thread(target=work, daemon=True).start()

    def start(self):
        if self.scanning:
            return
        try:
            target = project_url(self.values["project"].get())
            if not self.engine.jobs or any(j["project"] != target for j in self.engine.jobs):
                self.prepare(start_after=True)
                return
            self.engine.start()
        except ValueError as exc:
            messagebox.showinfo("开始任务", str(exc), parent=self.root)

    def copy_token(self):
        self.root.clipboard_clear(); self.root.clipboard_append(self.engine.token)
        self.engine.log("连接码已复制；到 Edge 的 ROBIN 连接控制页粘贴并连接")

    def extension_dir(self):
        source = Path(__file__).with_name("extension")
        target = self.engine.root / "edge-extension"
        if target.resolve() != source.resolve():
            shutil.copytree(source, target, dirs_exist_ok=True)
        return target

    def guide(self):
        folder = self.extension_dir()
        win = tk.Toplevel(self.root); win.title("首次连接 Edge"); win.geometry("720x460")
        text = ("只需首次设置一次，后续直接打开工具和连接器。\n\n"
                "1. 在已登录 ChatGPT Plus 的 Edge 中打开 edge://extensions\n"
                "2. 打开“开发人员模式”，点击“加载解压缩的扩展”。\n"
                "3. 选择下方扩展文件夹（包含 manifest.json）。\n"
                "4. 点击 Edge 扩展菜单里的“ROBIN 样机批量生成”。\n"
                "5. 在桌面窗口复制连接码，粘贴到连接控制页，点击连接。\n"
                "6. 回到桌面：扫描并创建队列 → 开始 / 继续。\n\n"
                "运行时保持两个窗口开启；不要编辑自动化创建的任务页。\n"
                "扩展只连接本机服务、ChatGPT 和图片下载域名。\n\n" + str(folder))
        tk.Label(win, text=text, justify="left", wraplength=670, padx=22, pady=20, font=("Microsoft YaHei UI", 10)).pack(fill="both", expand=True)
        bar = ttk.Frame(win, padding=12); bar.pack(fill="x")
        ttk.Button(bar, text="打开扩展文件夹", command=lambda: os.startfile(folder)).pack(side="left")
        ttk.Button(bar, text="复制扩展目录", command=lambda: (self.root.clipboard_clear(), self.root.clipboard_append(str(folder)))).pack(side="left", padx=10)
        ttk.Button(bar, text="复制连接码", command=self.copy_token).pack(side="right")

    def open_output(self):
        selected = self.tree.selection()
        job = next((j for j in self.engine.snapshot()["jobs"] if selected and j["id"] == selected[0]), None)
        target = Path(job.get("result_dir", job["output"])) if job else Path(self.values["output_dir"].get() or ".")
        if target.is_dir():
            os.startfile(target)
        else:
            messagebox.showinfo("结果目录", "目录尚未创建，先扫描文件夹。", parent=self.root)

    def reset(self):
        selection = self.tree.selection()
        if not selection:
            return messagebox.showinfo("重新生成", "请先选择一条任务。", parent=self.root)
        if messagebox.askyesno("重新生成", "将在指定会话中再次发送此设计图。原结果保留，可能再次消耗生成额度。确定重新生成？", parent=self.root):
            try:
                self.engine.reset_selected(selection[0])
            except ValueError as exc:
                messagebox.showinfo("重新生成", str(exc), parent=self.root)

    def refresh(self):
        self.engine.watchdog()
        while not self.events.empty():
            kind, value = self.events.get_nowait()
            self.scanning = False; self.scan_button.state(["!disabled"])
            if kind == "error":
                messagebox.showerror("检查文件夹", value, parent=self.root)
            elif kind == "ready_start":
                self.engine.start()
        snap = self.engine.snapshot()
        if snap["connected"]:
            self.status.set(f"Edge 已连接（{snap['extension_version']}） · " + ("队列运行中" if snap["running"] else "就绪 / 已暂停"))
        else:
            self.status.set(snap["connection_hint"])
        names = {"queued": "等待", "running": "运行中", "done": "完成", "attention": "需处理"}
        known = set(self.tree.get_children())
        for job in snap["jobs"]:
            values = (job["design"]["name"], names[job["status"]], len(job["results"]), job["message"])
            if job["id"] in known:
                if self.tree.item(job["id"], "values") != tuple(str(x) for x in values):
                    self.tree.item(job["id"], values=values)
                known.remove(job["id"])
            else:
                self.tree.insert("", "end", iid=job["id"], values=values)
        for key in known:
            self.tree.delete(key)
        if not self.scanning:
            jobs = snap["jobs"]
            self.summary.set(f"共 {len(jobs)} 项  ·  已完成 {sum(j['status'] == 'done' for j in jobs)} 项  ·  待处理异常 {sum(j['status'] == 'attention' for j in jobs)} 项")
        if snap["logs"] != self.last_logs:
            self.log.configure(state="normal"); self.log.delete("1.0", "end")
            self.log.insert("end", "\n".join(snap["logs"][-30:])); self.log.see("end"); self.log.configure(state="disabled")
            self.last_logs = snap["logs"]
        self.root.after(700, self.refresh)

    def close(self):
        self.engine.pause()
        self.engine.save()
        self.server.shutdown(); self.server.server_close()
        self.root.destroy()


def main():
    if sys.platform == "win32":
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    root = tk.Tk()
    try:
        MockupApp(root)
    except Exception as exc:
        root.withdraw()
        messagebox.showerror("ROBIN 样机批量生成", f"启动失败：{exc}\n\n如果端口 18791 被占用，请检查工具是否已经打开。")
        root.destroy()
        return 1
    root.mainloop()
    return 0
