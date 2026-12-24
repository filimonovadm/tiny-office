#!/usr/bin/env python3
"""Start the game: python3 game.py. The code is in office/, everything it writes down is in data/."""
import os
import sys
from pathlib import Path

if sys.version_info < (3, 11):
    sys.exit("Нужен Python 3.11 или новее, а этот " + sys.version.split()[0] + ". На Mac: brew install python")

sys.path.insert(0, str(Path(__file__).resolve().parent / "office"))
import system  # noqa: E402

if __name__ == "__main__" and system.WINDOWS and not os.environ.get("TINY_OFFICE_CHILD"):
    system.watch_over(__file__)

import server  # noqa: E402

if __name__ == "__main__":
    server.main()
