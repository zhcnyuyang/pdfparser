"""Build the Windows directory release: uv run --group build python build.py."""
from __future__ import annotations

import argparse
import errno
import importlib.util
import os
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path
from uuid import uuid4

from release import RELEASES_DIR, ReleaseMetadata, read_release_metadata, record_release

ROOT = Path(__file__).resolve().parent
BUILD_DIR = ROOT / "build"
SETUP_DIR = ROOT / "setup"
NSIS_COMPILER = ROOT / "nsis" / "makensis.exe"
NSIS_SCRIPT = ROOT / "PDFParser.nsi"


def exclude_runtime_files(directory: str, names: list[str]) -> list[str]:
    return [
        name for name in names
        if name.lower() == "data.db"
        or name.lower().startswith(("data.db-", "data.db."))
        or (Path(directory) == ROOT / "files" and name.lower() == "logs")
    ]


def write_executable_version(path: Path, metadata: ReleaseMetadata) -> None:
    windows_version = metadata.windows_version
    path.write_text(
        f"""VSVersionInfo(
    ffi=FixedFileInfo(filevers={windows_version}, prodvers={windows_version},
                      mask=0x3f, flags=0, OS=0x40004, fileType=1, subtype=0, date=(0, 0)),
    kids=[StringFileInfo([StringTable('040904b0', [
        StringStruct('CompanyName', {metadata.publisher!r}),
        StringStruct('FileDescription', 'PDF Parser'),
        StringStruct('FileVersion', {metadata.version!r}),
        StringStruct('OriginalFilename', 'PdfParser.exe'),
        StringStruct('ProductName', 'PDF Parser'),
        StringStruct('ProductVersion', {metadata.version!r}),
    ])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])],
)
""",
        encoding="utf-8",
    )


def build_windows_installer(metadata: ReleaseMetadata, release: Path) -> Path:
    SETUP_DIR.mkdir(exist_ok=True)
    installer = SETUP_DIR / f"{metadata.windows_basename}.exe"
    staged_installer = SETUP_DIR / f".nsis-{uuid4().hex}.exe"
    staged_metadata = staged_installer.with_suffix(".nsh")
    try:
        metadata.write_nsis_include(staged_metadata)
        subprocess.run(
            [
                str(NSIS_COMPILER),
                f"/DRELEASE_DIR={release}",
                f"/DRELEASE_METADATA={staged_metadata}",
                f"/DSETUP_FILE={staged_installer}",
                str(NSIS_SCRIPT),
            ],
            cwd=ROOT,
            check=True,
        )
        staged_installer.replace(installer)
    finally:
        staged_installer.unlink(missing_ok=True)
        staged_metadata.unlink(missing_ok=True)
    return installer


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the Windows PdfParser release.")
    parser.add_argument(
        "--windows", "--build", action="store_true",
        help="Also build an NSIS installer in the setup directory.",
    )
    parser.add_argument(
        "--skipbuildfront", action="store_true",
        help="Package the existing frontpage directory without running npm.",
    )
    parser.add_argument("--kill-lockers", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if sys.platform != "win32":
        raise SystemExit("Build this Windows executable on Windows.")
    output_directories = (BUILD_DIR, RELEASES_DIR, SETUP_DIR) if args.windows else (BUILD_DIR, RELEASES_DIR)
    for directory in output_directories:
        if directory.is_symlink() or directory.is_junction() or directory.resolve() != directory:
            raise SystemExit(f"Build output must be a regular project directory: {directory}")

    import msvcrt

    RELEASES_DIR.mkdir(exist_ok=True)
    with (RELEASES_DIR / ".build.lock").open("a+b") as lock:
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            if error.errno == errno.EACCES:
                raise SystemExit("A Windows build is already running in this project.") from None
            raise
        build_release(args.windows, skip_frontend=args.skipbuildfront)


def build_release(windows: bool, *, skip_frontend: bool = False) -> None:
    if windows:
        for path in (NSIS_COMPILER, NSIS_SCRIPT):
            if not path.is_file():
                raise SystemExit(f"Required installer build input is missing: {path}")
    sync_build = "Run uv sync --locked --group build before packaging."
    if importlib.util.find_spec("PyInstaller") is None:
        raise SystemExit(sync_build)
    if importlib.util.find_spec("torch") is not None:
        raise SystemExit(f"The build environment still contains PyTorch. {sync_build}")
    optional_gpu_libraries = []
    if sysconfig.get_platform() == "win-amd64":
        if importlib.util.find_spec("onnxruntime") is None:
            raise SystemExit(sync_build)
        import onnxruntime
        cuda_provider = Path(onnxruntime.__file__).parent / "capi" / "onnxruntime_providers_cuda.dll"
        if "CUDAExecutionProvider" not in onnxruntime.get_available_providers() or not cuda_provider.is_file():
            raise SystemExit(f"The build environment needs ONNX Runtime CUDA. {sync_build}")
        optional_gpu_libraries.append((cuda_provider, Path("onnxruntime/capi")))
    import mineru_llama_cpp
    llama_bin = Path(mineru_llama_cpp.__file__).parent / "bin"
    optional_gpu_libraries.extend(
        (library, Path("mineru_llama_cpp/bin"))
        for library in llama_bin.glob("ggml-vulkan*.dll")
    )
    for relative in ("mainframe.py", "files/config.sql", "assets/icon.svg"):
        if not (ROOT / relative).is_file():
            raise SystemExit(f"Required build input is missing: {relative}")
    from app_icon import load_icon

    metadata = read_release_metadata(ROOT)
    if not skip_frontend:
        if not (ROOT / "frontend" / "node_modules").is_dir():
            raise SystemExit("Install frontend dependencies: cd frontend && npm ci")
        subprocess.run("npm.cmd run build", cwd=ROOT / "frontend", check=True)
    if not (ROOT / "frontpage" / "index.html").is_file():
        raise SystemExit("Missing frontpage/index.html. Run npm run build in the frontend directory first.")

    BUILD_DIR.mkdir(exist_ok=True)
    version_path = BUILD_DIR / "PdfParser.version.txt"
    write_executable_version(version_path, metadata)
    icon_path = BUILD_DIR / "PdfParser.ico"
    with load_icon() as icon:
        icon.save(icon_path, format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (256, 256)])

    # Build into its final directory so open files in any release cannot block publishing.
    release_folder = RELEASES_DIR / f"{metadata.windows_basename}-{uuid4().hex[:12]}"
    release_folder.mkdir()
    release = release_folder / "PdfParser"
    try:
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
                "--additional-hooks-dir", str(ROOT / "pyinstaller_hooks"),
                "--icon", str(icon_path),
                "--version-file", str(version_path),
                "--add-data", f"{ROOT / 'assets' / 'icon.svg'};assets",
                "--add-data", f"{ROOT / 'frontpage'};frontpage",
                "--collect-data", "docvortex",
                "--collect-data", "mineru",
                "--collect-data", "latex2mathml",
                "--collect-data", "ziamath",
                "--collect-data", "ziafont",
                "--collect-data", "reportlab",
                "--collect-data", "magika",
                "--collect-data", "chromadb",
                "--collect-submodules", "langchain_core",
                "--hidden-import", "chromadb.api.rust",
                "--hidden-import", "chromadb.telemetry.product.posthog",
                "--hidden-import", "tokenizers",
                "--hidden-import", "docvortex._native",
                "--hidden-import", "pystray._win32",
                "--hidden-import", "webview.platforms.winforms",
                "--hidden-import", "webview.platforms.edgechromium",
                "--copy-metadata", "sqlite-utils",
                "--copy-metadata", "latex2mathml",
                "--copy-metadata", "magika",
                "--copy-metadata", "mineru-llama-cpp",
                "--copy-metadata", "langchain-core",
                "--copy-metadata", "langchain-chroma",
                "--copy-metadata", "chromadb",
                str(ROOT / "mainframe.py"),
            ],
            cwd=ROOT,
            env=build_environment,
            check=True,
        )
        for library, destination in optional_gpu_libraries:
            # Load optional GPU plugins at runtime without collecting their system dependencies.
            shutil.copy2(library, release / "_internal" / destination / library.name)
        shutil.copytree(ROOT / "files", release / "files", ignore=exclude_runtime_files)
    except BaseException:
        shutil.rmtree(release_folder, ignore_errors=True)
        raise

    record_release(release, metadata)
    metadata.write_nsis_include(BUILD_DIR / "PdfParser.release.nsh", release.relative_to(ROOT))
    print(f"Built: {release / 'PdfParser.exe'}", flush=True)
    if windows:
        installer = build_windows_installer(metadata, release)
        print(f"Built installer: {installer}")
    else:
        print(f"Distribute the entire {release} directory, including files/ and _internal/.")


if __name__ == "__main__":
    main()
