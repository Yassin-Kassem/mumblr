"""
strip_venv.py
-------------
Strips unused dependencies from the venv after pip install.
Run this after `pip install -r requirements.txt` and before building
the installer.

Idempotent: safe to run multiple times.

Usage
-----
    python scripts/strip_venv.py             # standard strip
    python scripts/strip_venv.py --installer # also strip dev tools (pip, setuptools, etc.)

What it removes (standard)
--------------------------
- nvidia-cudnn-cu12 (904 MB) -- ctranslate2 bundles its own cudnn64_9.dll
- cublasLt64_12.dll + nvblas64_12.dll (638 MB) -- not loaded by ctranslate2
- PySide6 / shiboken6 (85 MB) -- replaced by customtkinter + tkinter (stdlib)
- av package (77 MB) -- faster-whisper imports it but Mumblr passes numpy arrays
- pygments (8 MB) -- transitive dep, unused

What it removes (--installer, additional)
-----------------------------------------
- pip (4 MB)
- setuptools + _distutils_hack (8 MB)
- wheel (1 MB)
- pkg_resources (1 MB)

What it keeps
-------------
- cublas64_12.dll (98 MB) -- needed for GPU inference
- onnxruntime (39 MB) -- needed for Silero VAD
- customtkinter + tkinter -- the UI stack (tkinter is stdlib, zero MB)
"""

import os
import shutil
import subprocess
import site
import sys


def get_site_packages() -> str:
    """Return the site-packages directory for the current venv."""
    for sp in site.getsitepackages():
        if os.path.isdir(os.path.join(sp, "faster_whisper")):
            return sp
    return site.getsitepackages()[0]


def pip_uninstall(*packages: str) -> None:
    """Uninstall packages, ignoring errors if already removed."""
    for pkg in packages:
        subprocess.run(
            [sys.executable, "-m", "pip", "uninstall", pkg, "-y"],
            capture_output=True,
        )


def strip_nvidia(sp: str) -> int:
    """Remove unused NVIDIA CUDA libraries. Returns bytes freed."""
    freed = 0

    pip_uninstall("nvidia-cudnn-cu12")

    cudnn_dir = os.path.join(sp, "nvidia", "cudnn")
    if os.path.isdir(cudnn_dir):
        freed += _dir_size(cudnn_dir)
        shutil.rmtree(cudnn_dir)

    cublas_bin = os.path.join(sp, "nvidia", "cublas", "bin")
    if os.path.isdir(cublas_bin):
        for dll in ("cublasLt64_12.dll", "nvblas64_12.dll"):
            path = os.path.join(cublas_bin, dll)
            if os.path.exists(path):
                freed += os.path.getsize(path)
                os.remove(path)

    return freed


def uninstall_pyside6(sp: str) -> int:
    """Uninstall PySide6 and shiboken6 entirely (replaced by customtkinter)."""
    freed = 0
    for pkg in ("PySide6", "shiboken6"):
        pkg_dir = os.path.join(sp, pkg)
        if os.path.isdir(pkg_dir):
            freed += _dir_size(pkg_dir)
        pip_uninstall(pkg)
        # pip_uninstall may leave behind the directory in some venv configs
        if os.path.isdir(pkg_dir):
            freed += _dir_size(pkg_dir)
            shutil.rmtree(pkg_dir)
    return freed


def strip_av(sp: str) -> int:
    """Remove av and replace with stub so faster_whisper can still import."""
    freed = 0

    pip_uninstall("av")

    av_libs = os.path.join(sp, "av.libs")
    if os.path.isdir(av_libs):
        freed += _dir_size(av_libs)
        shutil.rmtree(av_libs)

    av_dir = os.path.join(sp, "av")
    if os.path.isdir(av_dir) and os.path.exists(os.path.join(av_dir, "__init__.py")):
        with open(os.path.join(av_dir, "__init__.py")) as f:
            if "Stub" in f.read():
                return freed
        freed += _dir_size(av_dir)
        shutil.rmtree(av_dir)

    os.makedirs(os.path.join(sp, "av"), exist_ok=True)
    with open(os.path.join(sp, "av", "__init__.py"), "w") as f:
        f.write("# Stub -- av is not installed. Mumblr uses numpy arrays directly.\n")
        f.write("class audio:\n")
        f.write("    class resampler:\n")
        f.write('        class AudioResampler:\n')
        f.write('            def __init__(self, *a, **kw): raise RuntimeError("av not installed")\n')
        f.write('def open(*a, **kw): raise RuntimeError("av not installed")\n')

    return freed


def strip_misc(sp: str) -> int:
    """Remove miscellaneous unused packages."""
    pip_uninstall("pygments")
    return 0


def strip_dev_tools(sp: str) -> int:
    """
    Remove Python packaging tools not needed at runtime.
    Only call with --installer flag, not during development.
    """
    freed = 0

    dev_packages = ["pip", "setuptools", "wheel", "pkg_resources"]
    pip_uninstall(*dev_packages)

    # Remove directories that pip_uninstall may leave behind
    dev_dirs = [
        "pip", "pip-*", "setuptools", "setuptools-*",
        "wheel", "wheel-*", "pkg_resources",
        "_distutils_hack",
    ]
    import fnmatch
    for item in os.listdir(sp):
        if any(fnmatch.fnmatch(item, pat) for pat in dev_dirs):
            path = os.path.join(sp, item)
            if os.path.isdir(path):
                freed += _dir_size(path)
                shutil.rmtree(path, ignore_errors=True)

    return freed


def _dir_size(path: str) -> int:
    return sum(
        os.path.getsize(os.path.join(r, f))
        for r, _, files in os.walk(path)
        for f in files
    )


def main() -> None:
    installer_mode = "--installer" in sys.argv

    sp = get_site_packages()
    print(f"Site-packages: {sp}")
    if installer_mode:
        print("Mode: --installer (dev tools will also be stripped)")

    before = _dir_size(sp)
    print(f"Before: {before / 1024 / 1024:.0f} MB\n")

    freed = 0

    f = strip_nvidia(sp)
    freed += f
    print(f"  NVIDIA stripped:   {f / 1024 / 1024:.1f} MB freed")

    f = uninstall_pyside6(sp)
    freed += f
    print(f"  PySide6 removed:   {f / 1024 / 1024:.1f} MB freed")

    f = strip_av(sp)
    freed += f
    print(f"  av stub:           {f / 1024 / 1024:.1f} MB freed")

    strip_misc(sp)

    if installer_mode:
        f = strip_dev_tools(sp)
        freed += f
        print(f"  Dev tools removed: {f / 1024 / 1024:.1f} MB freed")

    after = _dir_size(sp)
    print(f"\nAfter:  {after / 1024 / 1024:.0f} MB")
    print(f"Freed:  {(before - after) / 1024 / 1024:.0f} MB")


if __name__ == "__main__":
    main()
