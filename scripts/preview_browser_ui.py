"""Local visual smoke test: no clipboard reads, browser launches or settings writes."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import tkinter as tk
from robin_toolbox.browsers import defaults
from robin_toolbox.browser_settings import BrowserSettings
from robin_toolbox.clipboard_watcher import ClipboardLinkWatcher

root = tk.Tk(); root.title('ROBIN 预览宿主'); root.geometry('1x1+0+0')
config = defaults()
class PreviewModule:
    def get_config(self): return config
    def set_config(self, value): pass

if '--settings' in sys.argv:
    BrowserSettings(root, PreviewModule(), lambda message: None)
else:
    root.withdraw()
    watcher = object.__new__(ClipboardLinkWatcher)
    watcher.root = root; watcher.active_dialog = None; watcher._dismiss_job = None
    watcher.browser_entries = config['browsers']; watcher.default_browser = ''
    watcher.popup_timeout_seconds = 0
    watcher._open_with = lambda *args: None
    watcher._open_default = lambda *args: None
    watcher._show_dialog('https://www.example.com/preview')
    # Make the preview discoverable to window-capture tools that omit tool windows.
    watcher.active_dialog.overrideredirect(False)
    watcher.active_dialog.attributes('-toolwindow', False)
root.after(120000, root.destroy)
root.mainloop()
