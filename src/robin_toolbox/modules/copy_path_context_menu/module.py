from __future__ import annotations

import shutil
from pathlib import Path

OWNED_KEYS = (
    r"Software\Classes\*\shell\ROBIN_CopyFilePath",
    r"Software\Classes\*\shell\ROBIN_CopyParentPath",
    r"Software\Classes\Directory\shell\ROBIN_CopyFolderPath",
    r"Software\Classes\lnkfile\shell\ROBIN_CopyShortcutTarget",
)

# Keys created by the original Hermes scripts. Keeping them separate makes
# legacy detection and safe migration explicit.
LEGACY_KEYS = (
    r"Software\Classes\*\shell\CopyFilePath",
    r"Software\Classes\*\shell\CopyFolderPath",
    r"Software\Classes\Directory\shell\CopyDirectoryPath",
    r"Software\Classes\lnkfile\shell\CopyShortcutTargetPath",
)

ACTIONS = (
    ("复制文件路径", "FilePath"),
    ("复制所在文件夹路径", "ParentPath"),
    ("复制文件夹路径", "FolderPath"),
    ("复制快捷方式目标路径", "ShortcutTarget"),
)


class CopyPathContextMenuModule:
    def __init__(self, context):
        self.context = context
        self.registry = context["registry"]
        self.local_appdata = Path(context["local_appdata"])
        self.runtime_dir = self.local_appdata / "ROBINToolbox" / "modules" / "copy_path_context_menu"
        self.assets_dir = Path(__file__).with_name("assets")

    def _commands(self):
        helper = self.runtime_dir / "CopyPath.vbs"
        return {
            key: f'wscript.exe "{helper}" {mode} "%1"'
            for key, (_, mode) in zip(OWNED_KEYS, ACTIONS)
        }

    def status(self):
        values = [self.registry.get_default(key + r"\command") or "" for key in OWNED_KEYS]
        present = [value for value in values if value]
        if len(present) == len(OWNED_KEYS):
            lower = " ".join(present).casefold()
            if str(self.runtime_dir).casefold() in lower:
                return {"state": "enabled", "label": "已启用", "detail": str(self.runtime_dir)}
        if present:
            return {"state": "partial", "label": "部分安装", "detail": f"检测到 {len(present)}/4 项"}

        legacy_values = [self.registry.get_default(key + r"\command") or "" for key in LEGACY_KEYS]
        legacy_present = [value for value in legacy_values if value]
        legacy_root = str(self.local_appdata / "hermes" / "scripts").casefold()
        if len(legacy_present) == len(LEGACY_KEYS) and legacy_root in " ".join(legacy_present).casefold():
            return {"state": "legacy", "label": "检测到旧版", "detail": "已识别 hermes\\scripts 中的 4 项旧注册；启用可安全迁移"}
        if legacy_present:
            return {"state": "partial", "label": "部分安装", "detail": f"检测到 {len(legacy_present)}/4 项旧版菜单"}
        return {"state": "disabled", "label": "未启用", "detail": "未发现 ROBIN 管理的菜单"}

    def enable(self):
        self.runtime_dir.mkdir(parents=True, exist_ok=True)
        for name in ("CopyPath.vbs", "CopyPath.ps1"):
            shutil.copy2(self.assets_dir / name, self.runtime_dir / name)
        for key, (label, _) in zip(OWNED_KEYS, ACTIONS):
            self.registry.set_default(key, label)
            self.registry.set_default(key + r"\command", self._commands()[key])
        # Remove only the exact known legacy implementation to prevent duplicate
        # visible verbs. A same-named key pointing to another tool is preserved.
        legacy_root = str(self.local_appdata / "hermes" / "scripts").casefold()
        for key in LEGACY_KEYS:
            command = self.registry.get_default(key + r"\command") or ""
            if legacy_root in command.casefold():
                self.registry.delete_tree(key)
        return {"ok": True, "message": "已部署资源并注册 4 个菜单", "status": self.status()}

    def disable(self):
        for key in OWNED_KEYS:
            self.registry.delete_tree(key)
        return {"ok": True, "message": "已删除 ROBIN 自有的 4 个注册表键", "status": self.status()}

    def get_config(self):
        return {}

    def set_config(self, config):
        return {"ok": True, "config": {}}

    def details(self):
        return {
            "summary": "使用 wscript.exe 静默启动 PowerShell，不需要管理员权限。",
            "runtime_dir": str(self.runtime_dir),
            "actions": [{"label": label, "mode": mode, "registry_key": key}
                        for key, (label, mode) in zip(OWNED_KEYS, ACTIONS)],
            "safety": "仅写入 HKCU\\Software\\Classes，停用只删除 ROBIN 自有键。",
        }
