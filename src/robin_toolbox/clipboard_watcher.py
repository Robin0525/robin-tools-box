from __future__ import annotations

import json
import os
import subprocess
import tkinter as tk
import time
import webbrowser
import ctypes
from ctypes import wintypes
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlparse

from .clipboard_links import extract_first_url
from .browsers import defaults
from .core import ConfigStore
from .link_dock import show as show_dock

_BROWSER_LOCATIONS = (
    ("Microsoft Edge", "C:/Program Files/Microsoft/Edge/Application/msedge.exe"),
    ("Microsoft Edge", "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"),
    ("Google Chrome", "C:/Program Files/Google/Chrome/Application/chrome.exe"),
    ("Google Chrome", "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe"),
    ("Firefox", "C:/Program Files/Mozilla Firefox/firefox.exe"),
)


def discover_browsers(exists: Callable[[str], bool] = os.path.isfile) -> list[tuple[str, str]]:
    """Return installed supported browsers, preserving the preferred install path."""
    found: list[tuple[str, str]] = []
    names: set[str] = set()
    for name, executable in _BROWSER_LOCATIONS:
        if name not in names and exists(executable):
            found.append((name, executable))
            names.add(name)
    return found


def top_dock_geometry(screen_width: int, screen_height: int, *, width: int = 720,
                      height: int = 92, top: int = 18) -> str:
    """Return an unobtrusive, top-centred desktop dock geometry."""
    x = max(0, (screen_width - width) // 2)
    return f"{width}x{height}+{x}+{max(0, top)}"


class WatcherState:
    def __init__(self, path: Path | None):
        self.path = path

    def heartbeat(self) -> None:
        if not self.path:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.path.with_suffix(".tmp")
            temp.write_text(json.dumps({"pid": os.getpid(), "heartbeat": time.time()}), encoding="utf-8")
            os.replace(temp, self.path)
        except OSError:
            pass


class ClipboardLinkWatcher:
    def __init__(self, root, poll_interval_ms: int = 500, state_path: Path | None = None,
                 popup_timeout_seconds: int = 15):
        self.root = root
        self.poll_interval_ms = poll_interval_ms
        self.state = WatcherState(state_path)
        self.last_text = self._clipboard_text()
        self.last_sequence = self._clipboard_sequence()
        self.active_dialog = None
        self.browsers = discover_browsers()
        self.popup_timeout_seconds = popup_timeout_seconds
        self._dismiss_job = None
        self.config_store = ConfigStore(Path(os.environ.get('LOCALAPPDATA', Path.home() / 'AppData' / 'Local')) / 'ROBINToolbox')
        self.preferences = defaults()
        self.preferences.update(poll_interval_ms=poll_interval_ms, popup_timeout_seconds=popup_timeout_seconds)
        self._config_checked_at = 0
        self._reload_preferences()

    def _reload_preferences(self):
        if time.monotonic() - self._config_checked_at < 1:
            return
        self._config_checked_at = time.monotonic()
        try:
            saved = self.config_store.load('clipboard_link_opener')
            self.preferences.update(saved)
            self.poll_interval_ms = max(200, min(5000, int(self.preferences['poll_interval_ms'])))
            self.popup_timeout_seconds = max(0, min(60, int(self.preferences['popup_timeout_seconds'])))
            self.browser_entries = self.preferences['browsers']
            self.default_browser = self.preferences['default_browser']
            self.auto_open = self.preferences['auto_open']
        except (OSError, ValueError, TypeError, KeyError):
            # Retain the last usable preferences during an interrupted external edit.
            self.browser_entries = getattr(self, 'browser_entries', [])
            self.default_browser = getattr(self, 'default_browser', '')
            self.auto_open = getattr(self, 'auto_open', False)

    def _clipboard_text(self) -> str:
        try:
            return self.root.clipboard_get()
        except tk.TclError:
            return ""

    @staticmethod
    def _clipboard_sequence() -> int:
        try:
            return int(ctypes.windll.user32.GetClipboardSequenceNumber())
        except AttributeError:
            return 0

    def start(self) -> None:
        self.state.heartbeat()
        self.root.after(self.poll_interval_ms, self._poll)

    def _poll(self) -> None:
        self.state.heartbeat()
        if hasattr(self, 'config_store'):
            self._reload_preferences()
        text = self._clipboard_text()
        sequence = self._clipboard_sequence()
        changed = text != self.last_text or (sequence != 0 and sequence != self.last_sequence)
        if changed:
            self.last_text = text
            self.last_sequence = sequence
            url = extract_first_url(text)
            if url:
                self._handle_url(url)
        self.root.after(self.poll_interval_ms, self._poll)

    def _handle_url(self, url):
        default = next((item for item in getattr(self, 'browser_entries', [])
                        if item['id'] == getattr(self, 'default_browser', '')), None)
        if getattr(self, 'auto_open', False) and default:
            self._open_with(default['path'], url)
        else:
            self._show_dialog(url)

    def _show_dialog(self, url: str) -> None:
        show_dock(self, url)

    def _open_default(self, url: str) -> None:
        try:
            if not webbrowser.open(url):
                raise OSError('系统浏览器未响应')
        except (OSError, webbrowser.Error):
            show_dock(self, url, '打开失败，请选择其他浏览器')
        else:
            self._close_dialog()

    def _open_with(self, executable: str, url: str) -> None:
        try:
            subprocess.Popen([executable, url], close_fds=True)
        except OSError:
            show_dock(self, url, '浏览器启动失败，请检查路径或换一个')
        else:
            self._close_dialog()

    def _close_dialog(self) -> None:
        if self.active_dialog:
            if self._dismiss_job:
                try:
                    self.active_dialog.after_cancel(self._dismiss_job)
                except tk.TclError:
                    pass
                self._dismiss_job = None
            self.active_dialog.destroy()
            self.active_dialog = None


def run_clipboard_watcher(poll_interval_ms: int = 500, state_path: Path | None = None,
                          popup_timeout_seconds: int = 15) -> int:
    if state_path is None:
        state_path = ConfigStore(Path(os.environ.get('LOCALAPPDATA', Path.home() / 'AppData' / 'Local'))
                                 / 'ROBINToolbox').root / 'runtime' / 'clipboard_link_opener.json'
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    handle = kernel.CreateMutexW(None, False, r'Local\ROBINClipboardLinkOpener')
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        kernel.CloseHandle(handle)
        return 0
    root = None
    try:
        root = tk.Tk()
        root.withdraw()
        watcher = ClipboardLinkWatcher(root, poll_interval_ms, state_path, popup_timeout_seconds)
        watcher.start()
        root.mainloop()
        return 0
    except Exception:
        import traceback
        state_path.parent.mkdir(parents=True, exist_ok=True)
        with state_path.with_suffix('.log').open('a', encoding='utf-8') as log:
            traceback.print_exc(file=log)
        raise
    finally:
        if root is not None:
            root.destroy()
        kernel.CloseHandle(handle)
