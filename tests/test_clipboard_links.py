import json
import tkinter as tk

from robin_toolbox.clipboard_links import extract_first_url
from robin_toolbox.clipboard_watcher import ClipboardLinkWatcher, WatcherState, discover_browsers


def test_extracts_douyin_url_embedded_in_wechat_share_text():
    text = (
        "6.64 复制打开抖音，看看【♾️K.的作品】# 日本综艺整蛊奇葩搞笑 "
        "@url:`https://v.douyin.com/3Aykufg87_4/` XMW:/ V@l.pd :0pm 01/27"
    )

    assert extract_first_url(text) == "https://v.douyin.com/3Aykufg87_4/"


def test_extract_url_removes_share_text_punctuation_after_link():
    assert extract_first_url("打开 https://example.com/a?x=1，马上查看") == "https://example.com/a?x=1"


def test_discover_browsers_lists_only_installed_browsers():
    installed = {"C:/Program Files/Google/Chrome/Application/chrome.exe"}

    assert discover_browsers(lambda path: str(path) in installed) == [
        ("Google Chrome", "C:/Program Files/Google/Chrome/Application/chrome.exe")
    ]


def test_clipboard_watcher_ignores_empty_or_non_text_clipboard():
    class ClipboardUnavailable:
        def clipboard_get(self):
            raise tk.TclError("CLIPBOARD selection doesn't exist")

    watcher = object.__new__(ClipboardLinkWatcher)
    watcher.root = ClipboardUnavailable()

    assert watcher._clipboard_text() == ""


def test_watcher_state_persists_a_heartbeat_and_real_worker_pid(tmp_path, monkeypatch):
    state = WatcherState(tmp_path / "watcher.json")
    monkeypatch.setattr("robin_toolbox.clipboard_watcher.os.getpid", lambda: 24064)

    state.heartbeat()

    assert json.loads((tmp_path / "watcher.json").read_text(encoding="utf-8"))["pid"] == 24064


def test_watcher_reacts_when_same_link_text_is_copied_again():
    class Root:
        def after(self, *_):
            pass

    class State:
        def heartbeat(self):
            pass

    watcher = object.__new__(ClipboardLinkWatcher)
    watcher.root = Root()
    watcher.state = State()
    watcher.poll_interval_ms = 500
    watcher.last_text = "https://v.douyin.com/3Aykufg87_4/"
    watcher.last_sequence = 10
    watcher.active_dialog = None
    watcher._clipboard_text = lambda: "https://v.douyin.com/3Aykufg87_4/"
    watcher._clipboard_sequence = lambda: 11
    shown = []
    watcher._show_dialog = shown.append

    watcher._poll()

    assert shown == ["https://v.douyin.com/3Aykufg87_4/"]


def test_dock_position_is_centered_at_the_top_of_the_screen():
    from robin_toolbox.clipboard_watcher import top_dock_geometry

    assert top_dock_geometry(1920, 1080, width=720, height=92, top=18) == "720x92+600+18"
