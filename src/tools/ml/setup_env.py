"""Create a private environment using only Python's standard library."""
import hashlib
import io
import platform
from pathlib import Path
import subprocess
import sys
import tarfile
import urllib.request
import venv

HERE = Path(__file__).resolve().parent
ENV = HERE / ".venv"
PYTHON = ENV / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
OMP = {
    "arm64": ("osx-arm64/llvm-openmp-15.0.5-h7cfbb63_0.tar.bz2",
              "df8d545338b3a895d5d010aa1d672d484006b4f3f406ff5146b18f51f3acd0ea"),
    "x86_64": ("osx-64/llvm-openmp-15.0.5-h61d9ccf_0.tar.bz2",
               "63550d85200d78c1db5ab44f32ff5ead273e373b9634a3d9fe82085d03ace3e5"),
}


def install_openmp():
    archive, digest = OMP[platform.machine()]
    with urllib.request.urlopen("https://conda.anaconda.org/conda-forge/"+archive,
                                timeout=60) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit("Unexpected llvm-openmp archive checksum")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:bz2") as package:
        for name in ("lib/libomp.dylib", "info/licenses/openmp/LICENSE.TXT"):
            target = ENV/name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(package.extractfile(name).read())


if __name__ == "__main__":
    if sys.version_info < (3, 11):
        raise SystemExit("Python 3.11+ required")
    venv.create(ENV, with_pip=True)
    if sys.platform == "darwin":
        install_openmp()
    subprocess.run([PYTHON, "-m", "pip", "install", "--only-binary=:all:",
                    "-r", HERE/"requirements.txt"], check=True)
