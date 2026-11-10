"""Build the Windows directory release: uv run --group build python build.py."""
from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

ROOT = Path(__file__).resolve().parent
BUILD_DIR = ROOT / "build"
DIST_DIR = ROOT / "dist"


def exclude_runtime_files(directory: str, names: list[str]) -> list[str]:
    return [
        name for name in names
        if name.lower() == "data.db"
        or name.lower().startswith(("data.db-", "data.db."))
        or (Path(directory) == ROOT / "files" and name.lower() == "logs")
    ]


def main() -> None:
    if sys.platform != "win32":
        raise SystemExit("Build this Windows executable on Windows.")
    if importlib.util.find_spec("PyInstaller") is None:
        raise SystemExit("Install build dependencies: uv sync --group build")
    for relative in ("mainframe.py", "files/config.sql", "frontpage/index.html", "assets/icon.svg"):
        if not (ROOT / relative).is_file():
            raise SystemExit(f"Required build input is missing: {relative}")
    if not (ROOT / "frontend" / "node_modules").is_dir():
        raise SystemExit("Install frontend dependencies: cd frontend && npm ci")
    for directory in (BUILD_DIR, DIST_DIR):
        if directory.is_symlink() or directory.is_junction() or directory.resolve() != directory:
            raise SystemExit(f"Build output must be a regular project directory: {directory}")

    from app_icon import load_icon

    subprocess.run("npm.cmd run build", cwd=ROOT / "frontend", check=True)

    BUILD_DIR.mkdir(exist_ok=True)
    icon_path = BUILD_DIR / "PdfParser.ico"
    with load_icon() as icon:
        icon.save(icon_path, format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (256, 256)])

    with TemporaryDirectory(prefix="release-", dir=BUILD_DIR) as staging:
        release = Path(staging) / "PdfParser"
        build_environment = os.environ.copy()
        system32 = Path(build_environment.get("SystemRoot", r"C:\Windows")) / "System32"
        build_environment["PATH"] = f"{system32}{os.pathsep}{build_environment.get('PATH', '')}"
        subprocess.run(
            [
                sys.executable, "-m", "PyInstaller",
                "--noconfirm", "--clean", "--onedir", "--windowed",
                "--name", "PdfParser",
                "--distpath", str(release.parent),
                "--workpath", str(BUILD_DIR / "pyinstaller"),
                "--specpath", str(BUILD_DIR),
                "--icon", str(icon_path),
                "--add-data", f"{ROOT / 'assets' / 'icon.svg'};assets",
                "--add-data", f"{ROOT / 'frontpage'};frontpage",
                "--collect-data", "docvortex",
                "--collect-data", "mineru",
                "--collect-data", "latex2mathml",
                "--collect-data", "ziamath",
                "--collect-data", "ziafont",
                "--collect-data", "reportlab",
                "--collect-data", "magika",
                "--collect-binaries", "mineru_llama_cpp",
                "--hidden-import", "docvortex._native",
                "--hidden-import", "pystray._win32",
                "--hidden-import", "webview.platforms.winforms",
                "--hidden-import", "webview.platforms.edgechromium",
                "--copy-metadata", "sqlite-utils",
                "--copy-metadata", "latex2mathml",
                "--copy-metadata", "magika",
                str(ROOT / "mainframe.py"),
            ],
            cwd=ROOT,
            env=build_environment,
            check=True,
        )
        shutil.copytree(ROOT / "files", release / "files", ignore=exclude_runtime_files)
        # Keep any previous output, including files the user may have added.
        previous = None
        if DIST_DIR.exists():
            previous = BUILD_DIR / f"dist-previous-{uuid4().hex}"
            DIST_DIR.rename(previous)
        try:
            release.rename(DIST_DIR)
        except OSError:
            if previous is not None:
                previous.rename(DIST_DIR)
            raise
        if previous is not None:
            print(f"Previous output preserved: {previous}")
    print(f"Built: {DIST_DIR / 'PdfParser.exe'}")
    print("files/ is next to the EXE; bundled dependencies and resources are in _internal/. Distribute the entire dist/ directory.")


if __name__ == "__main__":
    main()
