"""Compatibility command: launch the complete Music Practice Coach preview.

The focused coaching renderer is a developer test fixture only. Musical review
uses the actual application's normal Creative page.
"""
from pathlib import Path
import runpy

if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).resolve().with_name("start_full_music_coach_preview.py")), run_name="__main__")
