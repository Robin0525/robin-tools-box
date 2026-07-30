from pathlib import Path

from robin_toolbox.modules.copy_path_context_menu.module import (
    CopyPathContextMenuModule,
    LEGACY_KEYS,
    OWNED_KEYS,
)


class FakeRegistry:
    def __init__(self, values=None):
        self.values = dict(values or {})
        self.deleted = []

    def get_default(self, key): return self.values.get(key)
    def set_default(self, key, value): self.values[key] = value
    def delete_tree(self, key):
        self.deleted.append(key)
        for existing in list(self.values):
            if existing == key or existing.startswith(key + "\\"):
                del self.values[existing]


def context(tmp_path, registry):
    return {"local_appdata": tmp_path, "registry": registry}


def test_status_recognizes_legacy_and_toolbox_installations(tmp_path):
    old = tmp_path / "hermes" / "scripts" / "CopyPath.vbs"
    registry = FakeRegistry({key + "\\command": f'wscript.exe "{old}" FilePath "%1"' for key in LEGACY_KEYS})
    module = CopyPathContextMenuModule(context(tmp_path, registry))
    status = module.status()
    assert status["state"] == "legacy"
    assert "hermes" in status["detail"].lower()

    runtime = tmp_path / "ROBINToolbox" / "modules" / "copy_path_context_menu" / "CopyPath.vbs"
    registry.values = {key + "\\command": f'wscript.exe "{runtime}" FilePath "%1"' for key in OWNED_KEYS}
    assert module.status()["state"] == "enabled"


def test_enable_migrates_only_known_legacy_keys_owned_by_hermes_scripts(tmp_path):
    old = tmp_path / "hermes" / "scripts" / "copy-selected-path.vbs"
    unrelated_command = r'wscript.exe "C:\OtherTool\copy.vbs" File "%1"'
    values = {key + "\\command": f'wscript.exe "{old}" File "%1"' for key in LEGACY_KEYS}
    values[LEGACY_KEYS[0] + "\\command"] = unrelated_command
    registry = FakeRegistry(values)
    module = CopyPathContextMenuModule(context(tmp_path, registry))

    module.enable()

    assert LEGACY_KEYS[0] not in registry.deleted
    assert all(key in registry.deleted for key in LEGACY_KEYS[1:])
    assert registry.values[LEGACY_KEYS[0] + "\\command"] == unrelated_command


def test_enable_deploys_assets_and_registers_exactly_four_idempotent_verbs(tmp_path):
    registry = FakeRegistry()
    module = CopyPathContextMenuModule(context(tmp_path, registry))
    first = module.enable(); second = module.enable()
    assert first["ok"] and second["ok"]
    assert (module.runtime_dir / "CopyPath.vbs").exists()
    assert (module.runtime_dir / "CopyPath.ps1").exists()
    commands = [registry.values[key + "\\command"] for key in OWNED_KEYS]
    assert len(commands) == 4
    assert all('wscript.exe "' in command and '"%1"' in command for command in commands)
    assert any("ShortcutTarget" in command for command in commands)


def test_disable_deletes_only_owned_keys(tmp_path):
    unrelated = r"Software\Classes\*\shell\OtherTool"
    registry = FakeRegistry({unrelated + "\\command": "other"})
    module = CopyPathContextMenuModule(context(tmp_path, registry)); module.enable(); module.disable()
    assert registry.deleted == list(OWNED_KEYS)
    assert registry.values[unrelated + "\\command"] == "other"


def test_shell_command_preserves_unicode_spaces_and_apostrophe_in_runtime_path(tmp_path):
    local = tmp_path / "中文 Robin's Data"
    registry = FakeRegistry()
    module = CopyPathContextMenuModule(context(local, registry)); module.enable()
    command = registry.values[OWNED_KEYS[0] + "\\command"]
    assert str(module.runtime_dir) in command
    assert "Robin's" in command
    assert command.endswith('FilePath "%1"')


def test_details_lists_four_supported_actions(tmp_path):
    module = CopyPathContextMenuModule(context(tmp_path, FakeRegistry()))
    details = module.details()
    assert [item["mode"] for item in details["actions"]] == [
        "FilePath", "ParentPath", "FolderPath", "ShortcutTarget"
    ]
