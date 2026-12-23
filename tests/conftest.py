"""Shared setup. config.py reads config.yaml from the current folder, so tests always run from the project root.
No test needs Ollama, the real index or the internet."""
import os
from pathlib import Path

os.chdir(Path(__file__).resolve().parent.parent)
