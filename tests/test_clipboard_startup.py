import subprocess
from unittest.mock import MagicMock

from robin_toolbox.clipboard_startup import RUN_KEY, VALUE_NAME, set_login_startup


def test_register_quotes_paths_and_only_changes_its_own_run_value(monkeypatch):
    import sys
    registry = MagicMock()
    monkeypatch.setitem(sys.modules, 'winreg', registry)
    command = [r'D:\folder with spaces\工具箱.exe', '--clipboard-link-watcher',
               '--clipboard-link-state', r'C:\user data\runtime.json']
    set_login_startup(command)
    registry.CreateKeyEx.assert_called_once_with(registry.HKEY_CURRENT_USER, RUN_KEY, 0, registry.KEY_SET_VALUE)
    registry.SetValueEx.assert_called_once_with(
        registry.CreateKeyEx.return_value.__enter__.return_value,
        VALUE_NAME, 0, registry.REG_SZ, subprocess.list2cmdline(command))
    set_login_startup(None)
    registry.DeleteValue.assert_called_once_with(registry.OpenKey.return_value.__enter__.return_value, VALUE_NAME)
    registry.DeleteKey.assert_not_called()


def test_removing_missing_startup_is_idempotent(monkeypatch):
    import sys
    registry = MagicMock()
    registry.OpenKey.side_effect = FileNotFoundError
    monkeypatch.setitem(sys.modules, 'winreg', registry)
    set_login_startup(None)
