"""
Unit tests for the Wordle solver.

The application modules live in `src` and import each other by bare name, so `src` is put on the
import path here.

Run from the repository root with:
    python -m unittest discover -s tests -t .
"""
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / 'src'
WORDS_DIR = ROOT_DIR / 'words'

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
