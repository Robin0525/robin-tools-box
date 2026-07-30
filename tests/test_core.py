import json
import zipfile
from pathlib import Path
import pytest

from robin_toolbox.core import ModuleRegistry, ManifestError, ConfigStore, export_module_zip
from robin_toolbox.runner import CommandRunner, CommandResult


def make_module(root: Path, module_id="demo", name="演示", category="资源管理器"):
    d = root / module_id
    d.mkdir()
    (d / "manifest.json").write_text(json.dumps({
        "id": module_id, "name": name, "category": category,
        "description": "测试模块", "version": "1.0.0", "author": "ROBIN",
        "danger_level": "low", "entrypoint": "module:DemoModule"
    }, ensure_ascii=False), encoding="utf-8")
    (d / "module.py").write_text("class DemoModule:\n    def __init__(self, context): self.context=context\n", encoding="utf-8")
    return d


def test_discovery_validates_and_loads_modules(tmp_path):
    make_module(tmp_path)
    registry = ModuleRegistry(tmp_path, context={})
    modules = registry.discover()
    assert [m.manifest.id for m in modules] == ["demo"]
    assert modules[0].instance.context == {}


def test_invalid_manifest_is_reported_without_stopping_discovery(tmp_path):
    make_module(tmp_path, "good")
    bad = tmp_path / "bad"; bad.mkdir()
    (bad / "manifest.json").write_text('{"id":"wrong"}', encoding="utf-8")
    registry = ModuleRegistry(tmp_path, context={})
    assert [m.manifest.id for m in registry.discover()] == ["good"]
    assert registry.errors and "bad" in registry.errors[0]


def test_discovery_ignores_non_module_directories(tmp_path):
    make_module(tmp_path, "good")
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "notes").mkdir()
    registry = ModuleRegistry(tmp_path, context={})
    assert [m.manifest.id for m in registry.discover()] == ["good"]
    assert registry.errors == []


def test_search_and_category_filter_are_case_insensitive(tmp_path):
    make_module(tmp_path, "a", "复制路径", "资源管理器")
    make_module(tmp_path, "b", "Restart Helper", "系统自动化")
    registry = ModuleRegistry(tmp_path, context={}); registry.discover()
    assert [m.manifest.id for m in registry.filter("复制路径", "资源管理器")] == ["a"]
    assert [m.manifest.id for m in registry.filter("restart", "全部")] == ["b"]


def test_config_store_round_trips_unicode_and_defaults(tmp_path):
    store = ConfigStore(tmp_path)
    assert store.load("demo", {"名称": "默认"}) == {"名称": "默认"}
    store.save("demo", {"路径": "C:/中文 空格"})
    assert store.load("demo") == {"路径": "C:/中文 空格"}


def test_export_zip_rejects_traversal_and_contains_relative_files(tmp_path, monkeypatch):
    module = make_module(tmp_path)
    (module / "assets").mkdir(); (module / "assets" / "x.txt").write_text("x")
    output = tmp_path / "out" / "demo.zip"
    export_module_zip(module, output)
    with zipfile.ZipFile(output) as z:
        assert sorted(z.namelist()) == ["demo/assets/x.txt", "demo/manifest.json", "demo/module.py"]
    evil = module / "escape.txt"
    evil.write_text("link placeholder")
    original = Path.is_symlink
    monkeypatch.setattr(Path, "is_symlink", lambda self: self == evil or original(self))
    with pytest.raises(ValueError): export_module_zip(module, tmp_path / "evil.zip")


def test_command_runner_supports_dry_run_and_injected_executor():
    seen = []
    runner = CommandRunner(lambda args: seen.append(args) or CommandResult(0, "ok", ""))
    assert runner.run(["safe", "参数"], dry_run=True).dry_run
    assert seen == []
    assert runner.run(["safe", "参数"]).stdout == "ok"
    assert seen == [["safe", "参数"]]
