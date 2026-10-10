"""Build the Windows release: uv run --group build python build.py."""
from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

ROOT = Path(__file__).resolve().parent
BUILD_DIR = ROOT / "build"
DIST_DIR = ROOT / "dist"


def exclude_database(_directory: str, names: list[str]) -> list[str]:
    return [
        name for name in names
        if name.lower() == "data.db"
        or name.lower().startswith(("data.db-", "data.db."))
    ]


def main() -> None:
    if sys.platform != "win32":
        raise SystemExit("Build this Windows executable on Windows.")
    if importlib.util.find_spec("PyInstaller") is None:
        raise SystemExit("Install build dependencies: uv sync --group build")
    for relative in ("mainframe.py", "files/config.sql", "frontpage/index.html", "assets/icon.svg"):
        if not (ROOT / relative).is_file():
            raise SystemExit(f"Required build input is missing: {relative}")
    for directory in (BUILD_DIR, DIST_DIR):
        if directory.is_symlink() or directory.is_junction() or directory.resolve() != directory:
            raise SystemExit(f"Build output must be a regular project directory: {directory}")

    from app_icon import load_icon

    BUILD_DIR.mkdir(exist_ok=True)
    icon_path = BUILD_DIR / "PdfParser.ico"
    with load_icon() as icon:
        icon.save(icon_path, format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (256, 256)])

    with TemporaryDirectory(prefix="release-", dir=BUILD_DIR) as staging:
        release = Path(staging)
        subprocess.run(
            [
                sys.executable, "-m", "PyInstaller",
                "--noconfirm", "--clean", "--onefile", "--windowed",
                "--name", "PdfParser",
                "--distpath", str(release),
                "--workpath", str(BUILD_DIR / "pyinstaller"),
                "--specpath", str(BUILD_DIR),
                "--icon", str(icon_path),
                "--add-data", f"{ROOT / 'assets' / 'icon.svg'};assets",
                "--add-data", f"{ROOT / 'frontpage'};frontpage",
                "--hidden-import", "pystray._win32",
                "--hidden-import", "webview.platforms.winforms",
                "--hidden-import", "webview.platforms.edgechromium",
                "--copy-metadata", "sqlite-utils",
                str(ROOT / "mainframe.py"),
            ],
            cwd=ROOT,
            check=True,
        )
        shutil.copytree(ROOT / "files", release / "files", ignore=exclude_database)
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
    print("files/ is external; frontpage/ and assets/icon.svg are embedded in the EXE.")


if __name__ == "__main__":
    main()
