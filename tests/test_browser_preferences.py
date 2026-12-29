import json
import pytest
from robin_toolbox.browsers import validate
from robin_toolbox.clipboard_watcher import ClipboardLinkWatcher
from robin_toolbox.core import ConfigStore
from robin_toolbox.modules.clipboard_link_opener.module import ClipboardLinkOpenerModule


def entry(tmp_path):
    path = tmp_path / 'Cent browser.exe'; path.touch()
    return {'id': 'cent', 'name': 'Cent Browser', 'path': str(path), 'visible': False}


def test_custom_hidden_default_and_auto_open_are_persisted(tmp_path):
    module = ClipboardLinkOpenerModule({'config_store': ConfigStore(tmp_path)})
    module.set_config({'browsers': [entry(tmp_path)], 'default_browser': 'cent', 'auto_open': True})
    saved = module.get_config()
    assert saved['browsers'][0]['visible'] is False
    assert saved['default_browser'] == 'cent' and saved['auto_open'] is True


def test_invalid_browser_preferences_are_rejected(tmp_path):
    browser = entry(tmp_path)
    with pytest.raises(ValueError): validate({'browsers': [browser], 'auto_open': True})
    with pytest.raises(ValueError): validate({'browsers': [browser], 'default_browser': 'missing'})
    with pytest.raises(ValueError): validate({'browsers': [browser, {**browser, 'id': 'duplicate'}]})
    with pytest.raises(ValueError): validate({'browsers': [{**browser, 'path': str(tmp_path / 'missing.exe')}]})


def test_auto_opens_in_selected_browser_instead_of_system_browser(tmp_path):
    watcher = object.__new__(ClipboardLinkWatcher)
    browser = entry(tmp_path)
    watcher.browser_entries = [browser]; watcher.default_browser = 'cent'; watcher.auto_open = True
    opened = []
    watcher._open_with = lambda path, url: opened.append((path, url))
    watcher._show_dialog = lambda url: pytest.fail('Auto mode must skip dock')
    watcher._handle_url('https://example.com/a')
    assert opened == [(browser['path'], 'https://example.com/a')]


def test_manual_mode_and_missing_default_display_dock():
    watcher = object.__new__(ClipboardLinkWatcher)
    watcher.browser_entries = []; watcher.default_browser = 'missing'; watcher.auto_open = True
    shown = []; watcher._show_dialog = shown.append
    watcher._handle_url('https://example.com')
    watcher.auto_open = False
    watcher._handle_url('https://example.com/2')
    assert len(shown) == 2


def test_running_watcher_reloads_saved_configuration(tmp_path):
    watcher = object.__new__(ClipboardLinkWatcher)
    watcher.config_store = ConfigStore(tmp_path)
    watcher.preferences = {}; watcher._config_checked_at = 0
    watcher.config_store.save('clipboard_link_opener', {'browsers': [entry(tmp_path)],
        'default_browser': 'cent', 'auto_open': True, 'poll_interval_ms': 800, 'popup_timeout_seconds': 9})
    watcher._reload_preferences()
    assert watcher.auto_open and watcher.default_browser == 'cent'
    assert watcher.poll_interval_ms == 800 and watcher.popup_timeout_seconds == 9


def test_launch_failure_falls_back_to_dock(monkeypatch):
    watcher = object.__new__(ClipboardLinkWatcher)
    shown = []
    monkeypatch.setattr('robin_toolbox.clipboard_watcher.subprocess.Popen', lambda *a, **k: (_ for _ in ()).throw(OSError('missing')))
    monkeypatch.setattr('robin_toolbox.clipboard_watcher.show_dock', lambda *args: shown.append(args))
    watcher._open_with('missing.exe', 'https://example.com')
    assert shown[0][1] == 'https://example.com'


def test_real_tk_dock_hides_alternates_and_default_button_uses_custom_exe(tmp_path):
    import tkinter as tk
    root = tk.Tk(); root.withdraw()
    try:
        watcher = object.__new__(ClipboardLinkWatcher)
        watcher.root = root; watcher.active_dialog = None; watcher._dismiss_job = None
        watcher.popup_timeout_seconds = 0; watcher.default_browser = 'cent'
        browser = entry(tmp_path)
        watcher.browser_entries = [browser, {**browser, 'id': 'hidden', 'name': 'Hidden browser'}]
        opened = []; watcher._open_with = lambda path, url: opened.append((path, url))
        watcher._show_dialog('https://example.com')
        root.update_idletasks()
        buttons = [child for child in watcher.active_dialog.winfo_children() if isinstance(child, tk.Button)]
        assert len(buttons) == 2  # close + primary; hidden alternate is absent
        buttons[1].invoke()
        assert opened == [(browser['path'], 'https://example.com')]
        for button in buttons:
            assert button.winfo_x() >= 0
            assert button.winfo_x() + button.winfo_width() <= watcher.active_dialog.winfo_width()
        watcher._close_dialog()
    finally:
        root.destroy()
