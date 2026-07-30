import json
from pathlib import Path

from robin_toolbox.backends import WindowsRegistryBackend, ScheduledTasksBackend
from robin_toolbox.runner import CommandResult, CommandRunner


class FakeWinreg:
    HKEY_CURRENT_USER = "HKCU"; KEY_READ = 1; KEY_WRITE = 2; REG_SZ = 1
    def __init__(self): self.data = {}; self.deleted = []
    class Key:
        def __init__(self, owner, path): self.owner=owner; self.path=path
        def __enter__(self): return self
        def __exit__(self, *args): pass
    def OpenKey(self, root, path, reserved=0, access=0):
        if path not in self.data: raise FileNotFoundError(path)
        return self.Key(self, path)
    def CreateKeyEx(self, root, path, reserved=0, access=0):
        self.data.setdefault(path, ""); return self.Key(self, path)
    def QueryValueEx(self, key, name): return self.data[key.path], self.REG_SZ
    def SetValueEx(self, key, name, reserved, kind, value): self.data[key.path] = value
    def DeleteKey(self, root, path): self.deleted.append(path); self.data.pop(path, None)
    def EnumKey(self, key, index): raise OSError()


def test_registry_backend_reads_writes_and_recursively_deletes_only_target():
    api = FakeWinreg(); backend = WindowsRegistryBackend(api)
    backend.set_default(r"Software\Classes\A", "label")
    backend.set_default(r"Software\Classes\A\command", "cmd")
    backend.set_default(r"Software\Classes\Other", "keep")
    assert backend.get_default(r"Software\Classes\A") == "label"
    assert backend.get_default(r"Software\Classes\Missing") is None
    backend.delete_tree(r"Software\Classes\A")
    assert backend.get_default(r"Software\Classes\Other") == "keep"
    assert backend.get_default(r"Software\Classes\A") is None


def test_task_backend_uses_schtasks_and_parses_json_status(tmp_path):
    seen = []
    payload = json.dumps({"State": "Ready", "NextRunTime": "2026-08-02T01:55:00", "Execute": "powershell.exe", "Arguments": "-File C:/x.ps1"})
    runner = CommandRunner(lambda args: seen.append(args) or CommandResult(0, payload, ""))
    backend = ScheduledTasksBackend(runner)
    info = backend.task_info(r"\Folder\Task")
    assert info == {"state": "Ready", "next_run": "2026-08-02T01:55:00", "action": "powershell.exe -File C:/x.ps1", "owner": ""}
    assert "if($i.NextRunTime)" in seen[0][-1]
    assert "-TaskPath" in seen[0][-1]
    assert "OutputEncoding" in seen[0][-1]
    xml = tmp_path / "任务.xml"; xml.write_text("x")
    backend.create_xml(r"\Folder\Task", xml)
    backend.delete(r"\Folder\Task")
    assert seen[1] == ["schtasks.exe", "/Create", "/TN", r"\Folder\Task", "/XML", str(xml), "/F"]
    assert seen[2] == ["schtasks.exe", "/Delete", "/TN", r"\Folder\Task", "/F"]


def test_missing_task_returns_none():
    runner = CommandRunner(lambda args: CommandResult(1, "", "not found"))
    assert ScheduledTasksBackend(runner).task_info("missing") is None
