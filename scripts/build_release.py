from __future__ import annotations

import shutil
import subprocess
import sys
import json
import os
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_NAME = "ROBIN工具箱"
VERSION = "1.1.0"


def run(args: list[str]) -> None:
    print("+", subprocess.list2cmdline(args), flush=True)
    subprocess.run(args, cwd=ROOT, check=True)


def smoke_test_packaged(exe: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="robin-toolbox-smoke-") as data_dir:
        env = os.environ.copy()
        env["LOCALAPPDATA"] = data_dir
        completed = subprocess.run(
            [str(exe), "--check"], cwd=ROOT, env=env, check=True,
            capture_output=True, encoding="utf-8", errors="strict",
        )
        modules = json.loads(completed.stdout)
        if len(modules) != 3 or {item["id"] for item in modules} != {
                "clipboard_link_opener", "copy_path_context_menu", "scheduled_restart_restore"}:
            raise RuntimeError(f"Packaged smoke test discovered unexpected modules: {modules!r}")
        print("Packaged smoke test: 3 modules loaded", flush=True)


def main() -> int:
    run([sys.executable, "-m", "pytest", "-q"])
    run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--onefile", "--windowed", "--name", APP_NAME,
        "--paths", "src",
        "--hidden-import", "robin_toolbox.modules.clipboard_link_opener.module",
        "--hidden-import", "robin_toolbox.modules.copy_path_context_menu.module",
        "--hidden-import", "robin_toolbox.modules.scheduled_restart_restore.module",
        "--hidden-import", "getpass", "--hidden-import", "xml.sax.saxutils",
        "--add-data",
        f"src{Path('/')}robin_toolbox{Path('/')}modules{';' if sys.platform == 'win32' else ':'}robin_toolbox/modules",
        "--add-data",
        f"src/robin_mockup/extension{';' if sys.platform == 'win32' else ':'}robin_mockup/extension",
        "run.py",
    ])

    exe = ROOT / "dist" / f"{APP_NAME}.exe"
    if not exe.exists():
        raise FileNotFoundError(exe)
    smoke_test_packaged(exe)
    if '--exe-only' in sys.argv:
        print(f'Built: {exe}')
        return 0
    release = ROOT / "release"
    release.mkdir(exist_ok=True)
    archive = release / f"{APP_NAME}-{VERSION}.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(exe, exe.name)
        zf.write(ROOT / "README.md", "README.md")
        zf.write(ROOT / "README_MOCKUP_STUDIO.md", "README_MOCKUP_STUDIO.md")
        zf.write(ROOT / "CHANGELOG.md", "CHANGELOG.md")
        modules = ROOT / "src" / "robin_toolbox" / "modules"
        for path in sorted(modules.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                zf.write(path, (Path("modules") / path.relative_to(modules)).as_posix())
        for folder_name in ("docs", "examples"):
            folder = ROOT / folder_name
            for path in sorted(folder.rglob("*")):
                if path.is_file() and "__pycache__" not in path.parts:
                    zf.write(path, path.relative_to(ROOT).as_posix())
        zf.write(ROOT / "requirements-dev.txt", "requirements-dev.txt")
    print(f"Built: {exe}")
    print(f"Release: {archive}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
