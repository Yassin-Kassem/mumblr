"""
strip_venv.py
-------------
Strips ~2 GB of unused dependencies from the venv after pip install.
Run this after `pip install -r requirements.txt` and before building
the installer.

Idempotent: safe to run multiple times.

What it removes
---------------
- nvidia-cudnn-cu12 (904 MB) -- ctranslate2 bundles its own cudnn64_9.dll
- cublasLt64_12.dll + nvblas64_12.dll (638 MB) -- not loaded by ctranslate2
- PySide6 unused modules (535 MB) -- WebEngine, 3D, QML, Designer, etc.
- av package (77 MB) -- faster-whisper imports it but Mumblr passes numpy arrays
- pygments (8 MB) -- transitive dep, unused

What it keeps
-------------
- cublas64_12.dll (98 MB) -- needed for GPU inference
- onnxruntime (39 MB) -- needed for Silero VAD
- PySide6 Core/Gui/Widgets + platforms plugin (~85 MB)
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
    # Fallback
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

    # Uninstall nvidia-cudnn-cu12 entirely
    pip_uninstall("nvidia-cudnn-cu12")

    # Remove leftover cudnn directory
    cudnn_dir = os.path.join(sp, "nvidia", "cudnn")
    if os.path.isdir(cudnn_dir):
        freed += _dir_size(cudnn_dir)
        shutil.rmtree(cudnn_dir)

    # Strip cublas to just cublas64_12.dll
    cublas_bin = os.path.join(sp, "nvidia", "cublas", "bin")
    if os.path.isdir(cublas_bin):
        for dll in ("cublasLt64_12.dll", "nvblas64_12.dll"):
            path = os.path.join(cublas_bin, dll)
            if os.path.exists(path):
                freed += os.path.getsize(path)
                os.remove(path)

    return freed


def strip_pyside6(sp: str) -> int:
    """Remove unused PySide6 modules. Returns bytes freed."""
    freed = 0
    pyside = os.path.join(sp, "PySide6")
    if not os.path.isdir(pyside):
        return 0

    # DLLs and executables to delete
    delete_patterns = [
        "Qt6WebEngine*", "Qt6WebChannel*", "opengl32sw.dll",
        "avcodec-*", "avformat-*", "avutil-*", "swresample-*", "swscale-*",
        "Qt63D*", "Qt6Quick*", "Qt6Qml*", "Qt6QmlCompiler*",
        "Qt6Designer*", "Qt6Pdf*", "Qt6Graphs*", "Qt6ShaderTools*",
        "Qt6Multimedia*", "Qt6Positioning*", "Qt6Bluetooth*", "Qt6Nfc*",
        "Qt6Sensors*", "Qt6SerialPort*", "Qt6SerialBus*", "Qt6RemoteObjects*",
        "Qt6Scxml*", "Qt6StateMachine*", "Qt6TextToSpeech*",
        "Qt6VirtualKeyboard*", "Qt6WebSockets*", "Qt6WebView*",
        "Qt6DataVisualization*", "Qt6Charts*", "Qt6SpatialAudio*",
        "Qt6Location*",
        "qmlls.exe", "qmlformat.exe", "qmltyperegistrar.exe",
        "qmlimportscanner.exe", "qmlcachegen.exe", "qsb.exe",
        "QtOpenGL.pyd", "QtQuick*.pyd", "QtQml*.pyd",
        "QtWebEngine*.pyd", "QtWebChannel*.pyd",
        "Qt3D*.pyd", "QtDesigner*.pyd", "QtMultimedia*.pyd",
        "QtPdf*.pyd", "QtCharts*.pyd", "QtDataVisualization*.pyd",
        "QtGraphs*.pyd", "QtBluetooth*.pyd", "QtNfc*.pyd",
        "QtPositioning*.pyd", "QtSensors*.pyd", "QtSerialPort*.pyd",
        "QtSerialBus*.pyd", "QtRemoteObjects*.pyd", "QtScxml*.pyd",
        "QtStateMachine*.pyd", "QtSpatialAudio*.pyd",
        "QtTextToSpeech*.pyd", "QtVirtualKeyboard*.pyd",
        "QtWebSockets*.pyd", "QtLocation*.pyd",
    ]

    import fnmatch

    for item in os.listdir(pyside):
        if any(fnmatch.fnmatch(item, pat) for pat in delete_patterns):
            path = os.path.join(pyside, item)
            if os.path.isfile(path):
                freed += os.path.getsize(path)
                os.remove(path)

    # Directories to delete entirely
    for dirname in ("resources", "translations", "qml", "metatypes", "typesystems"):
        path = os.path.join(pyside, dirname)
        if os.path.isdir(path):
            freed += _dir_size(path)
            shutil.rmtree(path)

    # Strip plugins -- keep only platforms, styles, imageformats, iconengines
    plugins_dir = os.path.join(pyside, "plugins")
    keep_plugins = {"platforms", "styles", "imageformats", "iconengines"}
    if os.path.isdir(plugins_dir):
        for item in os.listdir(plugins_dir):
            if item not in keep_plugins:
                path = os.path.join(plugins_dir, item)
                if os.path.isdir(path):
                    freed += _dir_size(path)
                    shutil.rmtree(path)

    return freed


def strip_av(sp: str) -> int:
    """Remove av and replace with stub so faster_whisper can still import."""
    freed = 0

    pip_uninstall("av")

    # Remove av.libs
    av_libs = os.path.join(sp, "av.libs")
    if os.path.isdir(av_libs):
        freed += _dir_size(av_libs)
        shutil.rmtree(av_libs)

    # Remove av directory if pip left it
    av_dir = os.path.join(sp, "av")
    if os.path.isdir(av_dir) and os.path.exists(os.path.join(av_dir, "__init__.py")):
        # Check if it's already our stub
        with open(os.path.join(av_dir, "__init__.py")) as f:
            if "Stub" in f.read():
                return freed
        freed += _dir_size(av_dir)
        shutil.rmtree(av_dir)

    # Create minimal stub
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
    freed = 0
    pip_uninstall("pygments")
    return freed


def _dir_size(path: str) -> int:
    return sum(
        os.path.getsize(os.path.join(r, f))
        for r, _, files in os.walk(path)
        for f in files
    )


def main() -> None:
    sp = get_site_packages()
    print(f"Site-packages: {sp}")

    before = _dir_size(sp)
    print(f"Before: {before / 1024 / 1024:.0f} MB")

    freed = 0
    freed += strip_nvidia(sp)
    print(f"  NVIDIA stripped: {freed / 1024 / 1024:.0f} MB freed")

    f = strip_pyside6(sp)
    freed += f
    print(f"  PySide6 stripped: {f / 1024 / 1024:.0f} MB freed")

    f = strip_av(sp)
    freed += f
    print(f"  av stripped: {f / 1024 / 1024:.0f} MB freed")

    f = strip_misc(sp)
    freed += f

    after = _dir_size(sp)
    print(f"\nAfter: {after / 1024 / 1024:.0f} MB")
    print(f"Total freed: {(before - after) / 1024 / 1024:.0f} MB")


if __name__ == "__main__":
    main()
