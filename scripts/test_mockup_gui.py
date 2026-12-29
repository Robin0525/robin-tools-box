"""Short Tk widget/layout smoke test in an isolated data directory."""
from pathlib import Path
import sys
import tempfile
import tkinter as tk

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from robin_mockup.gui import MockupApp


with tempfile.TemporaryDirectory(prefix="robin-mockup-gui-") as folder:
    root = tk.Tk()
    app = MockupApp(root, storage=Path(folder), port=0)
    root.update_idletasks()
    root.update()
    assert app.prompt.get("1.0", "end-1c")
    assert app.tree.winfo_height() >= 100, f"Task list is clipped: {app.tree.winfo_height()}"
    assert app.log.winfo_ismapped(), "Log widget is clipped"
    assert app.log.winfo_rooty() + app.log.winfo_height() <= root.winfo_rooty() + root.winfo_height(), "Log extends below window"
    assert (app.extension_dir() / "manifest.json").is_file()
    print(f"PASS: GUI initialized, task list {app.tree.winfo_height()} px, log {app.log.winfo_height()} px, extension files available")
    app.close()
