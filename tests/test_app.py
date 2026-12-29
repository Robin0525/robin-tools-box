import json
import sys
from pathlib import Path

from robin_toolbox.app import bundled_modules_dir, prepare_modules_catalog, ToolboxService
from robin_toolbox.core import ModuleRegistry


def test_bundled_modules_dir_supports_source_and_frozen(monkeypatch, tmp_path):
    source = bundled_modules_dir()
    assert source.name == "modules" and (source / "copy_path_context_menu" / "manifest.json").exists()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert bundled_modules_dir() == tmp_path / "robin_toolbox" / "modules"


def test_watcher_mode_runs_without_loading_the_toolbox_ui(monkeypatch):
    import robin_toolbox.app as app

    seen = []
    monkeypatch.setattr(app, "run_clipboard_watcher", lambda interval, state_path=None, timeout=15: seen.append((interval, timeout)) or 0, raising=False)

    assert app.main(["--clipboard-link-watcher"]) == 0
    assert seen == [(500, 15)]


def test_watcher_mode_passes_state_file_to_the_background_process(monkeypatch, tmp_path):
    import robin_toolbox.app as app

    seen = []
    monkeypatch.setattr(app, "run_clipboard_watcher", lambda interval, state_path, timeout: seen.append((interval, state_path, timeout)) or 0, raising=False)

    assert app.main(["--clipboard-link-watcher", "--clipboard-link-state", str(tmp_path / "watcher.json")]) == 0
    assert seen == [(500, tmp_path / "watcher.json", 15)]


def test_clipboard_module_manifest_version_rolls_out_the_top_dock():
    manifest = json.loads((bundled_modules_dir() / "clipboard_link_opener" / "manifest.json").read_text(encoding="utf-8"))

    assert manifest["version"] == "1.1.1"


def test_prepare_modules_catalog_creates_persistent_editable_copy(tmp_path):
    catalog = prepare_modules_catalog(tmp_path, bundled_modules_dir())
    assert (catalog / "copy_path_context_menu" / "manifest.json").exists()
    custom = catalog / "my_tool"; custom.mkdir(); (custom / "note.txt").write_text("keep", encoding="utf-8")
    prepare_modules_catalog(tmp_path, bundled_modules_dir())
    assert (custom / "note.txt").read_text(encoding="utf-8") == "keep"


def test_service_refresh_is_read_only_and_actions_are_explicit(tmp_path):
    module_dir = tmp_path / "safe"; module_dir.mkdir()
    manifest = {"id":"safe","name":"安全模块","category":"资源管理器","description":"只读",
                "version":"1","author":"test","danger_level":"low","entrypoint":"module:Safe"}
    (module_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    (module_dir / "module.py").write_text(
        "class Safe:\n"
        " def __init__(self,c): self.c=c\n"
        " def status(self): self.c['status']+=1; return {'state':'disabled','label':'未启用'}\n"
        " def enable(self): self.c['enable']+=1; return {'ok':True}\n"
        " def disable(self): return {'ok':True}\n", encoding="utf-8")
    counters = {"status": 0, "enable": 0}
    service = ToolboxService(ModuleRegistry(tmp_path, counters))
    cards = service.refresh()
    assert counters == {"status": 1, "enable": 0}
    assert cards[0]["name"] == "安全模块"
    service.enable("safe")
    assert counters["enable"] == 1


def test_service_filter_and_export(tmp_path):
    service = ToolboxService(ModuleRegistry(bundled_modules_dir(), {
        "local_appdata": tmp_path, "registry": NullRegistry(), "tasks": NullTasks(),
        "config_store": __import__('robin_toolbox.core', fromlist=['ConfigStore']).ConfigStore(tmp_path),
        "runner": __import__('robin_toolbox.runner', fromlist=['CommandRunner']).CommandRunner(),
    }))
    service.refresh()
    assert [x["id"] for x in service.cards("路径", "资源管理器")] == ["copy_path_context_menu"]
    output = service.export("copy_path_context_menu", tmp_path / "exports")
    assert output.name == "copy_path_context_menu-1.0.1.zip" and output.exists()


class NullRegistry:
    def get_default(self, key): return None
    def set_default(self, key, value): raise AssertionError("readonly")
    def delete_tree(self, key): raise AssertionError("readonly")

class NullTasks:
    def task_info(self, name): return None
    def create_xml(self, name, path): raise AssertionError("readonly")
    def delete(self, name): raise AssertionError("readonly")
