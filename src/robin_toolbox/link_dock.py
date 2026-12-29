"""Compact, rounded icon dock. Browser launches are owned by the watcher."""
import tkinter as tk
from urllib.parse import urlsplit
from .browser_icons import executable_icon


def show(watcher, url, error=''):
    watcher._close_dialog()
    dialog = tk.Toplevel(watcher.root)
    watcher.active_dialog = dialog
    dialog.withdraw()
    dialog.title('ROBIN · 链接操作坞')
    dialog.overrideredirect(True)
    dialog.attributes('-topmost', True)
    key, bg = '#010203', '#151d27'
    dialog.configure(bg=key)
    try:
        dialog.attributes('-transparentcolor', key)
        dialog.attributes('-toolwindow', True)
    except tk.TclError:
        pass
    entries = [item for item in watcher.browser_entries if item.get('visible', True)]
    default = next((item for item in watcher.browser_entries if item['id'] == watcher.default_browser), None)
    # A hidden default remains accessible as the primary action, not as an alternate.
    if default:
        entries = [default] + [item for item in entries if item['id'] != default['id']]
    else:
        entries.insert(0, {'id': '', 'name': '系统浏览器', 'path': ''})
    width = min(max(390, 190 + 66 * len(entries)), max(320, dialog.winfo_screenwidth() - 40))
    columns = max(1, (width - 44) // 66)
    rows = (len(entries) + columns - 1) // columns
    height = 82 + rows * 72
    canvas = tk.Canvas(dialog, width=width, height=height, bg=key, highlightthickness=0)
    canvas.pack()
    def rounded(x0, y0, x1, y1, radius, **kwargs):
        return canvas.create_polygon(x0+radius,y0, x1-radius,y0, x1,y0, x1,y0+radius,
                                     x1,y1-radius, x1,y1, x1-radius,y1, x0+radius,y1,
                                     x0,y1, x0,y1-radius, x0,y0+radius, x0,y0,
                                     smooth=True, splinesteps=24, **kwargs)
    rounded(3, 5, width-3, height-1, 24, fill='#090e16')
    rounded(1, 1, width-5, height-5, 24, fill=bg, outline='#354356', width=1)
    canvas.create_oval(21, 23, 27, 29, fill='#78dab8', outline='')
    canvas.create_text(35, 26, text='ROBIN   /   LINK', anchor='w', fill='#a7b5c9', font=('Segoe UI', 9, 'bold'))
    try: host = urlsplit(url).hostname or '网页链接'
    except ValueError: host = '网页链接'
    subtitle = error or host
    label = canvas.create_text(22, 50, text=subtitle[:60], anchor='w', width=width-64,
                               fill='#f0f5fc' if not error else '#fda4af', font=('Microsoft YaHei UI', 10))
    close = tk.Button(dialog, text='×', command=watcher._close_dialog, bg=bg, fg='#91a1b8',
                      activebackground='#28384b', activeforeground='white', relief='flat', bd=0,
                      cursor='hand2', font=('Segoe UI', 16), takefocus=True)
    canvas.create_window(width-30, 26, window=close, width=26, height=28)
    watcher._icon_cache = getattr(watcher, '_icon_cache', {})
    for index, item in enumerate(entries):
        row, col = divmod(index, columns)
        items_in_row = min(columns, len(entries) - row * columns)
        x = (width - items_in_row * 66) // 2 + col * 66 + 33
        y = 85 + row * 72
        path = item['path']
        if path not in watcher._icon_cache:
            watcher._icon_cache[path] = executable_icon(watcher.root, path)
        icon = watcher._icon_cache[path]
        primary = item['id'] == watcher.default_browser and bool(watcher.default_browser)
        button = tk.Button(dialog, image=icon if icon else '', text='' if icon else '◎',
                           command=lambda p=path: watcher._open_with(p, url) if p else watcher._open_default(url),
                           bg=bg, fg='#87baff', activebackground='#293c52', activeforeground='#ffffff',
                           relief='flat', bd=0, cursor='hand2', font=('Segoe UI', 22), takefocus=True)
        canvas.create_window(x, y, window=button, width=48, height=44)
        caption = item['name'].replace('Microsoft ', '').replace('Google ', '').replace(' Browser', '')
        canvas.create_text(x, y+31, text=('★ ' if primary else '') + caption[:9],
                           fill='#87baff' if primary else '#9eafc4', font=('Segoe UI', 8))
        button.bind('<Enter>', lambda event, name=item['name']: canvas.itemconfigure(label, text=name))
        button.bind('<Leave>', lambda event: canvas.itemconfigure(label, text=subtitle[:60]))
    x = max(0, (dialog.winfo_screenwidth() - width) // 2)
    dialog.geometry(f'{width}x{height}+{x}+16')
    dialog.bind('<Escape>', lambda event: watcher._close_dialog())
    dialog.update_idletasks()
    dialog.deiconify(); dialog.lift()
    if watcher.popup_timeout_seconds:
        watcher._dismiss_job = dialog.after(watcher.popup_timeout_seconds * 1000, watcher._close_dialog)
