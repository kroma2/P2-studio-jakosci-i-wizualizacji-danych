"""Uruchomienie okna studia danych."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.gui.app import StudioApp


def main() -> None:
    StudioApp().run()


if __name__ == "__main__":
    main()
