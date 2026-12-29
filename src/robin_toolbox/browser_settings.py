import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import uuid

from .browsers import discover


class BrowserSettings:
    def __init__(self, parent, module, on_save):
        self.module, self.on_save = module, on_save
        self.config = module.get_config()
        self.entries = [dict(item) for item in self.config['browsers']]
        self.window = win = tk.Toplevel(parent)
        win.title('链接操作坞 · 浏览器偏好')
        win.geometry('780x640'); win.minsize(700, 590)
        win.transient(parent); win.grab_set()
        panel = ttk.Frame(win, padding=24); panel.pack(fill='both', expand=True)
        ttk.Label(panel, text='浏览器，由你选择', font=('Microsoft YaHei UI', 19, 'bold')).pack(anchor='w')
        ttk.Label(panel, text='添加浏览器，选择顶端操作坞中的图标，并设置独立的打开偏好。').pack(anchor='w', pady=(6, 20))
        self.tree = ttk.Treeview(panel, columns=('visible', 'name', 'path'), show='headings', height=7, selectmode='browse')
        for key, label, width in (('visible', '操作坞显示', 95), ('name', '浏览器', 145), ('path', '程序路径', 390)):
            self.tree.heading(key, text=label); self.tree.column(key, width=width, stretch=key == 'path')
        self.tree.pack(fill='both', expand=True)
        self.tree.bind('<Double-1>', lambda event: self.edit())
        actions = ttk.Frame(panel); actions.pack(fill='x', pady=10)
        for label, command in (('＋ 添加浏览器', self.add), ('编辑', self.edit), ('显示 / 隐藏', self.toggle), ('移除', self.remove), ('自动发现', self.detect)):
            ttk.Button(actions, text=label, command=command).pack(side='left', padx=(0, 6))
        settings = ttk.LabelFrame(panel, text='打开方式', padding=14); settings.pack(fill='x', pady=10)
        ttk.Label(settings, text='工具箱默认浏览器').grid(row=0, column=0, sticky='w', padx=(0, 16))
        self.default = ttk.Combobox(settings, state='readonly', width=44)
        self.default.grid(row=0, column=1, sticky='ew')
        self.default_id = self.config.get('default_browser', '')
        self.default.bind('<<ComboboxSelected>>', lambda e: self._remember_default())
        self.auto = tk.BooleanVar(value=self.config.get('auto_open', False))
        ttk.Checkbutton(settings, text='复制链接后自动用上述浏览器打开', variable=self.auto).grid(row=1, column=0, columnspan=2, sticky='w', pady=(12, 6))
        ttk.Label(settings, text='自动打开时跳过操作坞；关闭此项后，每次复制都由你点击选择。').grid(row=2, column=0, columnspan=2, sticky='w')
        timing = ttk.Frame(panel); timing.pack(fill='x', pady=10)
        self.interval = tk.StringVar(value=self.config['poll_interval_ms'])
        self.timeout = tk.StringVar(value=self.config['popup_timeout_seconds'])
        ttk.Label(timing, text='检查间隔（毫秒）').pack(side='left')
        ttk.Spinbox(timing, from_=200, to=5000, increment=100, textvariable=self.interval, width=7).pack(side='left', padx=(8, 20))
        ttk.Label(timing, text='停留秒数（0 为常驻）').pack(side='left')
        ttk.Spinbox(timing, from_=0, to=60, textvariable=self.timeout, width=7).pack(side='left', padx=8)
        footer = ttk.Frame(panel); footer.pack(fill='x', pady=(12, 0))
        ttk.Label(footer, text='保存后运行中的监听器会自动读取新偏好。').pack(side='left')
        ttk.Button(footer, text='保存偏好', command=self.save).pack(side='right')
        self.refresh()

    def _remember_default(self):
        index = self.default.current()
        self.default_id = self.entries[index - 1]['id'] if index > 0 else ''

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for item in self.entries:
            self.tree.insert('', 'end', iid=item['id'], values=('✓ 显示' if item['visible'] else '— 隐藏', item['name'], item['path']))
        self.default['values'] = ['未指定（手动选择时提供系统浏览器）'] + [f"{item['name']}  ·  {i + 1}" for i, item in enumerate(self.entries)]
        index = next((i + 1 for i, item in enumerate(self.entries) if item['id'] == self.default_id), 0)
        self.default.current(index)
        if not index: self.default_id = ''

    def selected(self):
        selection = self.tree.selection()
        return next((item for item in self.entries if selection and item['id'] == selection[0]), None)

    def add(self):
        self.editor(None)

    def edit(self):
        item = self.selected()
        if item: self.editor(item)

    def editor(self, item):
        win = tk.Toplevel(self.window); win.title('编辑浏览器' if item else '添加浏览器')
        win.transient(self.window); win.grab_set()
        frame = ttk.Frame(win, padding=20); frame.pack(fill='both', expand=True)
        name = tk.StringVar(value=item['name'] if item else '')
        path = tk.StringVar(value=item['path'] if item else '')
        visible = tk.BooleanVar(value=item['visible'] if item else True)
        ttk.Label(frame, text='名称').grid(row=0, column=0, sticky='w')
        ttk.Entry(frame, textvariable=name, width=58).grid(row=0, column=1, pady=8)
        ttk.Label(frame, text='浏览器 EXE').grid(row=1, column=0, sticky='w', padx=(0, 10))
        ttk.Entry(frame, textvariable=path, width=58).grid(row=1, column=1, pady=8)
        def browse():
            chosen = filedialog.askopenfilename(parent=win, title='选择浏览器可执行文件', filetypes=[('Windows 程序', '*.exe')])
            if chosen:
                path.set(chosen)
                if not name.get():
                    from pathlib import Path
                    name.set(Path(chosen).stem)
        ttk.Button(frame, text='浏览…', command=browse).grid(row=1, column=2, padx=8)
        ttk.Checkbutton(frame, text='在操作坞显示图标', variable=visible).grid(row=2, column=1, sticky='w', pady=8)
        def accept():
            if not name.get().strip() or not path.get().strip():
                messagebox.showerror('信息不完整', '请填写名称并选择 EXE 文件。', parent=win); return
            value = {'id': item['id'] if item else uuid.uuid4().hex, 'name': name.get().strip(), 'path': path.get().strip(), 'visible': visible.get()}
            if item: item.update(value)
            else: self.entries.append(value)
            self.refresh(); win.destroy(); self.window.grab_set()
        ttk.Button(frame, text='确定', command=accept).grid(row=3, column=1, sticky='e', pady=10)

    def toggle(self):
        item = self.selected()
        if item: item['visible'] = not item['visible']; self.refresh()

    def remove(self):
        item = self.selected()
        if item: self.entries.remove(item); self.refresh()

    def detect(self):
        import os
        paths = {os.path.normcase(os.path.abspath(item['path'])) for item in self.entries}
        self.entries.extend(item for item in discover() if os.path.normcase(os.path.abspath(item['path'])) not in paths)
        self.refresh()

    def save(self):
        try:
            self.module.set_config({**self.config, 'browsers': self.entries, 'default_browser': self.default_id,
                                    'auto_open': self.auto.get(), 'poll_interval_ms': self.interval.get(),
                                    'popup_timeout_seconds': self.timeout.get()})
        except (ValueError, OSError, TypeError) as exc:
            messagebox.showerror('无法保存', str(exc), parent=self.window); return
        self.on_save('浏览器偏好已保存'); self.window.destroy()
