from pathlib import Path
import sys

SOURCE = Path(__file__).resolve().parent / "src"
if SOURCE.exists():
    sys.path.insert(0, str(SOURCE))

from robin_toolbox.app import main

if __name__ == "__main__":
    raise SystemExit(main())
