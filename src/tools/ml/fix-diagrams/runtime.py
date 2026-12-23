"""Launch CLI tools with the exporter's private Python and OpenMP runtime."""
import os
from pathlib import Path
import sys


def activate():
    env = Path(__file__).resolve().parents[1]/".venv"
    python = env/("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    if not python.is_file():
        raise SystemExit("Run python3 setup_env.py in ml first.")
    settings = dict(os.environ)
    if sys.platform == "darwin":
        settings["DYLD_LIBRARY_PATH"] = str(env/"lib")
    if Path(sys.prefix).resolve() != env.resolve() or settings != os.environ:
        os.execve(python, [str(python), "-B", *sys.argv], settings)
