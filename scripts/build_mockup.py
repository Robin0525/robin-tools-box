"""Build the standalone Windows application and its matching Edge extension."""
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    subprocess.run([sys.executable, "-m", "pytest", "tests/test_mockup.py", "-q"], cwd=ROOT, check=True)
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed",
        "--name", "ROBIN样机批量生成", "--paths", "src",
        "--add-data", "src/robin_mockup/extension;robin_mockup/extension", "run_mockup.py",
    ], cwd=ROOT, check=True)
    dest = ROOT / "release" / "ROBIN样机批量生成"
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "dist" / "ROBIN样机批量生成.exe", dest)
    shutil.copytree(ROOT / "src/robin_mockup/extension", dest / "Edge连接器", dirs_exist_ok=True)
    shutil.copy2(ROOT / "docs/MOCKUP_STUDIO.md", dest / "使用说明.md")
    shutil.copy2(ROOT / "README_MOCKUP_STUDIO.md", dest / "开发交接.md")
    shutil.copy2(ROOT / "CHANGELOG.md", dest / "CHANGELOG.md")
    archive = ROOT / "release/ROBIN样机批量生成-0.1.7.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in dest.rglob("*"):
            if p.is_file():
                zf.write(p, p.relative_to(dest.parent))
    print(f"Built: {dest}")


if __name__ == "__main__":
    main()
