from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

from .backends import ScheduledTasksBackend, WindowsRegistryBackend
from .clipboard_watcher import run_clipboard_watcher
from .core import ConfigStore, ModuleRegistry, export_module_zip
from .runner import CommandRunner


def bundled_modules_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "robin_toolbox" / "modules"
    return Path(__file__).with_name("modules")


def app_data_dir() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "ROBINToolbox"


def prepare_modules_catalog(data_root: Path, bundled: Path) -> Path:
    """Create the persistent module catalog used by a packaged application.

    Built-ins are copied on first use and refreshed only when their manifest
    version changes. User-added directories are never removed or overwritten.
    """
    catalog = Path(data_root) / "modules"
    catalog.mkdir(parents=True, exist_ok=True)
    if not bundled.exists():
        return catalog
    for source in (path for path in bundled.iterdir() if path.is_dir()):
        source_manifest = source / "manifest.json"
        if not source_manifest.exists():
            continue
        target = catalog / source.name
        refresh = not target.exists()
        if target.exists() and (target / "manifest.json").exists():
            try:
                source_version = json.loads(source_manifest.read_text(encoding="utf-8")).get("version")
                target_version = json.loads((target / "manifest.json").read_text(encoding="utf-8")).get("version")
                refresh = source_version != target_version
            except (OSError, ValueError):
                refresh = False
        if refresh:
            if target.exists():
                shutil.rmtree(target)
            shutil.copytree(source, target)
    return catalog


class ToolboxService:
    def __init__(self, registry: ModuleRegistry):
        self.registry = registry
        self._status = {}

    def refresh(self):
        loaded = self.registry.discover()
        self._status = {item.manifest.id: item.instance.status() for item in loaded}
        return self.cards()

    def cards(self, query="", category="全部"):
        result = []
        for item in self.registry.filter(query, category):
            m = item.manifest
            result.append({"id": m.id, "name": m.name, "category": m.category,
                           "description": m.description, "version": m.version,
                           "author": m.author, "danger_level": m.danger_level,
                           "status": self._status.get(m.id, {"state": "unknown", "label": "未知"})})
        return result

    def _item(self, module_id):
        return next(item for item in self.registry.modules if item.manifest.id == module_id)

    def enable(self, module_id, **kwargs):
        result = self._item(module_id).instance.enable(**kwargs)
        self._status[module_id] = self._item(module_id).instance.status()
        return result

    def disable(self, module_id):
        result = self._item(module_id).instance.disable()
        self._status[module_id] = self._item(module_id).instance.status()
        return result

    def export(self, module_id, destination_dir):
        item = self._item(module_id)
        destination = Path(destination_dir) / f"{module_id}-{item.manifest.version}.zip"
        return export_module_zip(item.path, destination)


def create_context():
    root = app_data_dir()
    runner = CommandRunner()
    return {"local_appdata": root.parent, "config_store": ConfigStore(root),
            "registry": WindowsRegistryBackend(), "tasks": ScheduledTasksBackend(runner),
            "runner": runner}


def create_service(context=None):
    actual_context = context or create_context()
    modules = bundled_modules_dir()
    if getattr(sys, "frozen", False):
        modules = prepare_modules_catalog(app_data_dir(), modules)
    return ToolboxService(ModuleRegistry(modules, actual_context))


class RobinToolboxApp:
    def __init__(self, root, service: ToolboxService):
        import tkinter as tk
        from tkinter import ttk
        self.tk, self.ttk, self.root, self.service = tk, ttk, root, service
        root.title("ROBIN 工具箱")
        root.geometry("1180x760")
        root.minsize(980, 640)
        root.configure(bg="#f4f7fb")
        self.query = tk.StringVar(); self.category = tk.StringVar(value="全部")
        self.status_text = tk.StringVar(value="就绪 · 主程序不会自动修改系统")
        self.module_count = tk.StringVar(value="正在读取模块…")
        self._style(); self._layout(); self.refresh()

    def _style(self):
        s = self.ttk.Style()
        if "clam" in s.theme_names(): s.theme_use("clam")
        s.configure("App.TFrame", background="#f4f7fb")
        s.configure("Sidebar.TFrame", background="#101a2b")
        s.configure("Main.TFrame", background="#f4f7fb")
        s.configure("Title.TLabel", background="#f4f7fb", font=("Microsoft YaHei UI", 24, "bold"), foreground="#172033")
        s.configure("Subtitle.TLabel", background="#f4f7fb", font=("Microsoft YaHei UI", 10), foreground="#64748b")
        s.configure("SidebarBrand.TLabel", background="#101a2b", foreground="#ffffff", font=("Segoe UI", 21, "bold"))
        s.configure("SidebarSub.TLabel", background="#101a2b", foreground="#94a3b8", font=("Microsoft YaHei UI", 9))
        s.configure("SideSection.TLabel", background="#101a2b", foreground="#64748b", font=("Microsoft YaHei UI", 9, "bold"))
        s.configure("Nav.TButton", background="#101a2b", foreground="#cbd5e1", borderwidth=0, relief="flat", font=("Microsoft YaHei UI", 10), anchor="w", padding=(14, 10))
        s.map("Nav.TButton", background=[("active", "#1e293b")], foreground=[("active", "#ffffff")])
        s.configure("NavActive.TButton", background="#2563eb", foreground="#ffffff", borderwidth=0, font=("Microsoft YaHei UI", 10, "bold"), anchor="w", padding=(14, 10))
        s.map("NavActive.TButton", background=[("active", "#1d4ed8")])
        s.configure("Card.TFrame", background="#ffffff", relief="flat", borderwidth=0)
        s.configure("CardTitle.TLabel", background="#ffffff", foreground="#172033", font=("Microsoft YaHei UI", 14, "bold"))
        s.configure("CardText.TLabel", background="#ffffff", foreground="#64748b", font=("Microsoft YaHei UI", 9))
        s.configure("CardMeta.TLabel", background="#ffffff", foreground="#94a3b8", font=("Microsoft YaHei UI", 9))
        s.configure("Badge.TLabel", background="#e0f2fe", foreground="#0369a1", font=("Microsoft YaHei UI", 9, "bold"), padding=(9, 4))
        s.configure("Primary.TButton", background="#2563eb", foreground="#ffffff", borderwidth=0, font=("Microsoft YaHei UI", 10, "bold"), padding=(14, 8))
        s.map("Primary.TButton", background=[("active", "#1d4ed8")])
        s.configure("Secondary.TButton", background="#eef2f7", foreground="#334155", borderwidth=0, font=("Microsoft YaHei UI", 9), padding=(10, 7))
        s.map("Secondary.TButton", background=[("active", "#e2e8f0")])
        s.configure("Ghost.TButton", background="#ffffff", foreground="#64748b", borderwidth=0, font=("Microsoft YaHei UI", 10, "bold"), padding=(8, 6))
        s.map("Ghost.TButton", background=[("active", "#f1f5f9")])
        s.configure("Status.TLabel", background="#e8f5ee", foreground="#15803d", font=("Microsoft YaHei UI", 9, "bold"), padding=(8, 4))
        s.configure("Search.TEntry", fieldbackground="#ffffff", bordercolor="#dbe3ee", lightcolor="#dbe3ee", darkcolor="#dbe3ee", padding=(12, 9), font=("Microsoft YaHei UI", 10))

    def _layout(self):
        ttk = self.ttk
        main = ttk.Frame(self.root, style="App.TFrame"); main.pack(fill="both", expand=True)
        sidebar = ttk.Frame(main, style="Sidebar.TFrame", padding=(18, 22), width=236); sidebar.pack(side="left", fill="y"); sidebar.pack_propagate(False)
        ttk.Label(sidebar, text="ROBIN", style="SidebarBrand.TLabel").pack(anchor="w")
        ttk.Label(sidebar, text="PERSONAL SYSTEM TOOLBOX", style="SidebarSub.TLabel").pack(anchor="w", pady=(0, 30))
        ttk.Label(sidebar, text="模块导航", style="SideSection.TLabel").pack(anchor="w", pady=(0, 8))
        self.nav_buttons = {}
        for category, icon in (("全部", "◈"), ("资源管理器", "▣"), ("系统自动化", "◌")):
            button = ttk.Button(sidebar, text=f"{icon}   {category}", style="Nav.TButton", command=lambda c=category: self.set_category(c))
            button.pack(fill="x", pady=3); self.nav_buttons[category] = button
        ttk.Label(sidebar, text="工作区", style="SideSection.TLabel").pack(anchor="w", pady=(28, 8))
        ttk.Button(sidebar, text="↻   刷新模块", style="Nav.TButton", command=self.refresh).pack(fill="x", pady=3)
        ttk.Button(sidebar, text="▧   样机批量生成", style="Nav.TButton", command=self.open_mockup_studio).pack(fill="x", pady=3)
        ttk.Button(sidebar, text="＋   开发新模块", style="Nav.TButton", command=self.development_help).pack(fill="x", pady=3)
        ttk.Button(sidebar, text="i   关于工具箱", style="Nav.TButton", command=self.about).pack(fill="x", pady=3)
        ttk.Label(sidebar, text="本地运行 · 不收集凭据", style="SidebarSub.TLabel").pack(side="bottom", anchor="w")

        content = ttk.Frame(main, style="Main.TFrame", padding=(30, 26)); content.pack(side="left", fill="both", expand=True)
        header = ttk.Frame(content, style="Main.TFrame"); header.pack(fill="x")
        titlebox = ttk.Frame(header, style="Main.TFrame"); titlebox.pack(side="left", fill="x", expand=True)
        ttk.Label(titlebox, text="ROBIN 工具箱", style="Title.TLabel").pack(anchor="w")
        ttk.Label(titlebox, text="集中管理本机功能，让每个小工具都有清晰的开关与边界。", style="Subtitle.TLabel").pack(anchor="w", pady=(2, 0))
        search = ttk.Entry(header, textvariable=self.query, width=30, style="Search.TEntry"); search.pack(side="right", padx=(12,0), pady=8)
        search.bind("<KeyRelease>", lambda e: self.render())
        overview = ttk.Frame(content, style="Main.TFrame"); overview.pack(fill="x", pady=(28, 12))
        ttk.Label(overview, textvariable=self.module_count, style="Subtitle.TLabel").pack(side="left")
        ttk.Label(overview, text="✓ 刷新只读 · 操作需明确确认", style="Status.TLabel").pack(side="right")
        self.cards_frame = ttk.Frame(content, style="Main.TFrame"); self.cards_frame.pack(fill="both", expand=True, pady=(0, 14))
        log_frame = ttk.Frame(content, style="Card.TFrame", padding=12); log_frame.pack(fill="x")
        log_header = ttk.Frame(log_frame, style="Card.TFrame"); log_header.pack(fill="x")
        ttk.Label(log_header, text="活动记录", style="CardTitle.TLabel").pack(side="left")
        ttk.Label(log_header, textvariable=self.status_text, style="CardMeta.TLabel").pack(side="right")
        self.log = self.tk.Text(log_frame, height=4, relief="flat", bg="#ffffff", fg="#64748b", state="disabled", font=("Consolas", 9), highlightthickness=0)
        self.log.pack(fill="x")

    def write_log(self, text):
        self.log.configure(state="normal"); self.log.insert("end", text + "\n"); self.log.see("end"); self.log.configure(state="disabled")
        self.status_text.set(text)

    def set_category(self, category): self.category.set(category); self.render()

    def refresh(self):
        try:
            cards = self.service.refresh()
            self.module_count.set(f"已发现 {len(cards)} 个模块 · 当前分类：{self.category.get()}")
            self.write_log(f"只读检测完成：发现 {len(cards)} 个模块")
            for error in self.service.registry.errors: self.write_log("模块错误：" + error)
            self.render()
        except Exception as exc:
            self.write_log("刷新失败：" + str(exc))

    def render(self):
        for child in self.cards_frame.winfo_children(): child.destroy()
        cards = self.service.cards(self.query.get(), self.category.get())
        self.module_count.set(f"显示 {len(cards)} 个模块 · {self.category.get()}")
        for category, button in self.nav_buttons.items():
            button.configure(style="NavActive.TButton" if category == self.category.get() else "Nav.TButton")
        for index, card in enumerate(cards):
            frame = self.ttk.Frame(self.cards_frame, style="Card.TFrame", padding=18)
            frame.grid(row=index // 2, column=index % 2, sticky="nsew", padx=7, pady=7)
            self.cards_frame.columnconfigure(index % 2, weight=1)
            top = self.ttk.Frame(frame, style="Card.TFrame"); top.pack(fill="x")
            self.ttk.Label(top, text=card["name"], style="CardTitle.TLabel").pack(side="left")
            self.ttk.Label(top, text=card["status"].get("label", "未知"), style="Badge.TLabel").pack(side="right")
            self.ttk.Label(frame, text=card["category"] + "   /   v" + card["version"], style="CardMeta.TLabel").pack(anchor="w", pady=(9,4))
            self.ttk.Label(frame, text=card["description"], style="CardText.TLabel", wraplength=380).pack(anchor="w", pady=(0,16))
            buttons = self.ttk.Frame(frame, style="Card.TFrame"); buttons.pack(fill="x")
            enabled = card["status"].get("state") == "enabled"
            self.ttk.Button(buttons, text="停用" if enabled else "启用", style="Primary.TButton", command=lambda c=card, e=enabled: self.toggle(c, e)).pack(side="left")
            self.ttk.Button(buttons, text="配置", style="Secondary.TButton", command=lambda mid=card["id"]: self.configure_module(mid)).pack(side="left", padx=6)
            self.ttk.Button(buttons, text="详情", style="Ghost.TButton", command=lambda mid=card["id"]: self.details(mid)).pack(side="left")
            self.ttk.Button(buttons, text="···", style="Ghost.TButton", width=3, command=lambda mid=card["id"]: self.more(mid)).pack(side="right")
        if not cards: self.ttk.Label(self.cards_frame, text="没有匹配的模块", style="Subtitle.TLabel").pack(pady=60)

    def toggle(self, card, enabled):
        from tkinter import messagebox
        action = "停用" if enabled else "启用"
        migrate_legacy = False
        if not enabled and card["id"] == "scheduled_restart_restore" and card["status"].get("state") == "legacy":
            migrate_legacy = messagebox.askyesno(
                "迁移旧版计划任务",
                "检测到旧版 HermesAutomation 计划任务。\n\n"
                "继续会用当前 ROBIN 配置替换这两个旧任务，但不会立即重启电脑。\n"
                "是否明确确认迁移？",
            )
            if not migrate_legacy:
                return
        elif card["danger_level"] == "high" and not messagebox.askyesno(
                "高风险操作确认", f"{action}“{card['name']}”？\n此操作会更改计划任务，但不会立即重启。"):
            return
        try:
            if enabled:
                result = self.service.disable(card["id"])
            elif migrate_legacy:
                result = self.service.enable(card["id"], migrate_legacy=True)
            else:
                result = self.service.enable(card["id"])
            self.write_log(result.get("message", action + "完成")); self.refresh()
        except Exception as exc: messagebox.showerror("操作失败", str(exc))

    def details(self, module_id):
        from tkinter import messagebox
        item = self.service._item(module_id); details = item.instance.details()
        messagebox.showinfo(item.manifest.name + " · 详情", json.dumps(details, ensure_ascii=False, indent=2))

    def configure_module(self, module_id):
        from tkinter import messagebox
        item = self.service._item(module_id); module = item.instance
        if module_id == 'clipboard_link_opener':
            from .browser_settings import BrowserSettings
            BrowserSettings(self.root, module, self.write_log)
            return
        config = module.get_config()
        if not config:
            messagebox.showinfo("配置", "此模块无需额外配置。"); return
        win = self.tk.Toplevel(self.root); win.title(item.manifest.name + " · 配置"); win.transient(self.root); win.grab_set()
        labels = {"interval_days":"间隔天数", "restart_time":"重启时间", "warning_minutes":"提醒分钟",
                  "hermes_exe":"Hermes exe", "wechat_exe":"微信 exe", "wechat_instances":"微信实例数",
                  "click_login_button":"点击明确登录按钮", "poll_interval_ms":"剪贴板检查间隔（毫秒）",
                  "popup_timeout_seconds":"操作坞停留时间（秒，0 为不自动关闭）"}
        variables = {}
        for row, (key, value) in enumerate(config.items()):
            self.ttk.Label(win, text=labels.get(key, key)).grid(row=row, column=0, sticky="w", padx=12, pady=7)
            if isinstance(value, bool):
                var = self.tk.BooleanVar(value=value); self.ttk.Checkbutton(win, variable=var).grid(row=row, column=1, sticky="w")
            else:
                var = self.tk.StringVar(value=str(value)); self.ttk.Entry(win, textvariable=var, width=48).grid(row=row, column=1, padx=12, pady=7)
            variables[key] = var
        def save():
            try:
                values = {}
                for key, var in variables.items():
                    value = var.get()
                    values[key] = int(value) if key in ("interval_days", "warning_minutes", "wechat_instances", "poll_interval_ms", "popup_timeout_seconds") else value
                module.set_config(values); self.write_log("配置已保存（不会自动启用）"); win.destroy()
            except Exception as exc: messagebox.showerror("配置无效", str(exc), parent=win)
        row = len(config); actions = self.ttk.Frame(win); actions.grid(row=row, column=0, columnspan=2, pady=14)
        self.ttk.Button(actions, text="保存", command=save).pack(side="left", padx=4)
        if hasattr(module, "preview"):
            self.ttk.Button(actions, text="测试/预览（dry-run）", command=lambda: messagebox.showinfo("安全预览", module.preview()["message"], parent=win)).pack(side="left", padx=4)
            def cancel():
                if messagebox.askyesno("确认", "执行 shutdown /a 取消当前待重启？", parent=win):
                    messagebox.showinfo("结果", module.cancel_pending_restart(confirmed=True)["message"] or "命令已执行", parent=win)
            self.ttk.Button(actions, text="取消待重启", command=cancel).pack(side="left", padx=4)

    def more(self, module_id):
        from tkinter import filedialog, messagebox
        item = self.service._item(module_id)
        choice = messagebox.askyesno("模块操作", "选择“是”打开模块目录；选择“否”导出模块 zip。")
        if choice:
            os.startfile(item.path)
        else:
            folder = filedialog.askdirectory(title="选择导出目录")
            if folder: self.write_log("已导出：" + str(self.service.export(module_id, folder)))

    def open_mockup_studio(self):
        from tkinter import messagebox
        try:
            from robin_mockup.gui import MockupApp
            window = self.tk.Toplevel(self.root)
            try:
                MockupApp(window)
            except Exception:
                window.destroy()
                raise
        except Exception as exc:
            messagebox.showerror("样机批量生成", f"无法打开：{exc}\n请检查是否已打开，或使用独立版 ROBIN样机批量生成.exe。", parent=self.root)

    def about(self):
        from tkinter import messagebox
        messagebox.showinfo("关于 ROBIN 工具箱", "ROBIN 工具箱 1.1.0\nWindows 10 · Python + Tkinter\n本地运行，不收集密码或 PIN。")

    def development_help(self):
        from tkinter import messagebox
        path = Path(__file__).parents[2] / "docs" / "DEVELOPING_MODULES.md"
        if path.exists(): os.startfile(path)
        else: messagebox.showinfo("开发新模块", "复制 examples/module_template 到 modules 目录，填写 manifest.json 后刷新。")


def main(argv=None):
    parser = argparse.ArgumentParser(description="ROBIN 工具箱")
    parser.add_argument("--check", action="store_true", help="只读发现模块并输出状态")
    parser.add_argument("--clipboard-link-watcher", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--clipboard-link-state", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.clipboard_link_watcher:
        config = ConfigStore(app_data_dir()).load(
            "clipboard_link_opener", {"poll_interval_ms": 500, "popup_timeout_seconds": 15}
        )
        return run_clipboard_watcher(
            int(config["poll_interval_ms"]), args.clipboard_link_state,
            int(config["popup_timeout_seconds"]),
        )
    service = create_service()
    if args.check:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        print(json.dumps(service.refresh(), ensure_ascii=False, indent=2))
        return 0
    import tkinter as tk
    root = tk.Tk(); RobinToolboxApp(root, service); root.mainloop(); return 0
