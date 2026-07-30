from __future__ import annotations

import importlib.util
import json
import os
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class ManifestError(ValueError):
    pass


@dataclass(frozen=True)
class Manifest:
    id: str
    name: str
    category: str
    description: str
    version: str
    author: str
    danger_level: str
    entrypoint: str

    @classmethod
    def load(cls, path: Path) -> "Manifest":
        data = json.loads(path.read_text(encoding="utf-8"))
        required = cls.__dataclass_fields__.keys()
        missing = [key for key in required if not data.get(key)]
        if missing:
            raise ManifestError(f"缺少字段: {', '.join(missing)}")
        if data["id"] != path.parent.name:
            raise ManifestError("manifest id 必须与目录名相同")
        return cls(**{key: data[key] for key in required})


@dataclass
class LoadedModule:
    manifest: Manifest
    instance: Any
    path: Path


class ModuleRegistry:
    def __init__(self, modules_dir: Path | str, context: Any):
        self.modules_dir = Path(modules_dir)
        self.context = context
        self.modules: list[LoadedModule] = []
        self.errors: list[str] = []

    def discover(self) -> list[LoadedModule]:
        self.modules = []
        self.errors = []
        if not self.modules_dir.exists():
            return []
        for directory in sorted(p for p in self.modules_dir.iterdir() if p.is_dir()):
            if not (directory / "manifest.json").is_file():
                continue
            try:
                manifest = Manifest.load(directory / "manifest.json")
                filename, class_name = manifest.entrypoint.split(":", 1)
                source = directory / f"{filename}.py"
                spec = importlib.util.spec_from_file_location(f"robin_plugin_{manifest.id}", source)
                if not spec or not spec.loader:
                    raise ImportError(f"无法加载 {source}")
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                instance = getattr(module, class_name)(self.context)
                self.modules.append(LoadedModule(manifest, instance, directory))
            except Exception as exc:
                self.errors.append(f"{directory.name}: {exc}")
        return self.modules

    def filter(self, query: str = "", category: str = "全部") -> list[LoadedModule]:
        needle = query.strip().casefold()
        result = []
        for item in self.modules:
            m = item.manifest
            haystack = " ".join((m.id, m.name, m.category, m.description)).casefold()
            if (category == "全部" or m.category == category) and (not needle or needle in haystack):
                result.append(item)
        return result


class ConfigStore:
    def __init__(self, root: Path | str):
        self.root = Path(root)

    def load(self, module_id: str, defaults: dict | None = None) -> dict:
        path = self.root / "config" / f"{module_id}.json"
        if not path.exists():
            return dict(defaults or {})
        data = json.loads(path.read_text(encoding="utf-8"))
        return {**(defaults or {}), **data}

    def save(self, module_id: str, data: dict) -> None:
        directory = self.root / "config"
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / f"{module_id}.json"
        temp = target.with_suffix(".tmp")
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temp, target)


def export_module_zip(module_dir: Path | str, output: Path | str) -> Path:
    module = Path(module_dir).resolve()
    destination = Path(output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(module.rglob("*")):
            if path.is_symlink():
                raise ValueError(f"拒绝符号链接: {path}")
            if path.is_file():
                resolved = path.resolve()
                if module not in resolved.parents:
                    raise ValueError(f"路径越界: {path}")
                archive.write(path, f"{module.name}/{path.relative_to(module).as_posix()}")
    return destination
