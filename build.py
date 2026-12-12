"""Build the Windows directory release: uv run --group build python build.py."""
from __future__ import annotations

import argparse
import ctypes
import importlib.util
import os
import shutil
import subprocess
import sys
import sysconfig
from collections.abc import Iterator
from ctypes import wintypes
from pathlib import Path
from time import sleep
from uuid import uuid4

from release import ReleaseMetadata, read_release_metadata

ROOT = Path(__file__).resolve().parent
BUILD_DIR = ROOT / "build"
DIST_DIR = ROOT / "PDFParser"
SETUP_DIR = ROOT / "setup"
NSIS_COMPILER = ROOT / "nsis" / "makensis.exe"
NSIS_SCRIPT = ROOT / "PDFParser.nsi"


class WindowsFileLocks:
    def __init__(self) -> None:
        import _winapi

        self.api = _winapi
        ntdll = ctypes.WinDLL("ntdll")
        self.query_file = ntdll.NtQueryInformationFile
        self.query_file.argtypes = (
            wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, wintypes.ULONG, ctypes.c_int,
        )
        self.query_file.restype = wintypes.ULONG
        self.status_to_error = ntdll.RtlNtStatusToDosError
        self.status_to_error.argtypes = (wintypes.ULONG,)
        self.status_to_error.restype = wintypes.ULONG
        self.is_critical = ctypes.WinDLL("kernel32", use_last_error=True).IsProcessCritical
        self.is_critical.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL))
        self.is_critical.restype = wintypes.BOOL

    def process_ids(self, path: Path) -> set[int]:
        file_read_attributes = 0x80
        share_read_write_delete = 0x7
        backup_semantics = 0x02000000  # Allow opening directories.
        open_reparse_point = 0x00200000
        file_process_ids_using_file_information = 47
        try:
            handle = self.api.CreateFile(
                str(path), file_read_attributes, share_read_write_delete, 0,
                self.api.OPEN_EXISTING, backup_semantics | open_reparse_point, 0,
            )
        except FileNotFoundError:
            return set()

        try:
            io_status = (ctypes.c_size_t * 2)()
            capacity = 32
            while True:
                # The ULONG count is followed by a pointer-aligned array of PIDs.
                buffer = (ctypes.c_size_t * (capacity + 1))()
                status = self.query_file(
                    handle, io_status, buffer, ctypes.sizeof(buffer),
                    file_process_ids_using_file_information,
                )
                if status in (0xC0000004, 0x80000005, 0xC0000023):
                    capacity *= 2
                    continue
                if status:
                    raise ctypes.WinError(self.status_to_error(status))
                count = wintypes.ULONG.from_buffer(buffer).value
                return set(buffer[1:count + 1])
        finally:
            self.api.CloseHandle(handle)

    @staticmethod
    def directory_paths(source: Path) -> Iterator[Path]:
        # Inspect a directory's own handle before attempting to list its contents.
        yield source
        for directory, subdirectories, files in source.walk():
            yield from (directory / name for name in subdirectories)
            subdirectories[:] = [name for name in subdirectories if not (directory / name).is_junction()]
            yield from (directory / name for name in files)

    def directory_owners(self, source: Path) -> Iterator[tuple[Path, int]]:
        seen = {0, 4, os.getpid()}  # Idle, System and this build process.
        for path in self.directory_paths(source):
            try:
                process_ids = self.process_ids(path)
            except OSError as error:
                print(f"Cannot inspect handles for {path}: {error}", file=sys.stderr)
                continue
            for pid in sorted(process_ids - seen):
                seen.add(pid)
                yield path, pid

    def terminate(self, path: Path, pid: int) -> bool:
        process_terminate = 0x0001
        process_query_limited_information = 0x1000
        try:
            handle = self.api.OpenProcess(
                process_terminate | process_query_limited_information | self.api.SYNCHRONIZE,
                False, pid,
            )
            try:
                if pid not in self.process_ids(path):
                    return False
                critical = wintypes.BOOL()
                if not self.is_critical(handle, ctypes.byref(critical)):
                    raise ctypes.WinError(ctypes.get_last_error())
                if critical.value:
                    print(f"PID {pid} is a critical Windows process. Handle: {path}", file=sys.stderr)
                    return False
                self.api.TerminateProcess(handle, 1)
                print(f"Terminating PID {pid} holding {path}", flush=True)
                if self.api.WaitForSingleObject(handle, 5000) == self.api.WAIT_OBJECT_0:
                    return True
                print(f"PID {pid} has yet to exit", file=sys.stderr)
            finally:
                self.api.CloseHandle(handle)
        except OSError as error:
            print(f"Cannot terminate PID {pid} holding {path}: {error}", file=sys.stderr)
        return False


def try_move_release(source: Path, destination: Path) -> bool:
    try:
        source.rename(destination)
    except OSError as error:
        if error.winerror not in (5, 32) or destination.exists():
            raise
        return False
    return True


def move_release(source: Path, destination: Path, kill_lockers: bool) -> None:
    if not kill_lockers:
        source.rename(destination)
        return

    locks = None
    while not try_move_release(source, destination):
        if locks is None:
            locks = WindowsFileLocks()
        for path, pid in locks.directory_owners(source):
            if try_move_release(source, destination):
                return
            if locks.terminate(path, pid):
                break
        else:
            sleep(0.25)
            source.rename(destination)
            return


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
    try:
        subprocess.run(
            [
                str(NSIS_COMPILER),
                f"/DRELEASE_DIR={release}",
                f"/DSETUP_FILE={staged_installer}",
                str(NSIS_SCRIPT),
            ],
            cwd=ROOT,
            check=True,
        )
        staged_installer.replace(installer)
    finally:
        staged_installer.unlink(missing_ok=True)
    return installer


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the Windows PdfParser release.")
    parser.add_argument(
        "--windows", action="store_true",
        help="Also build an NSIS installer in the setup directory.",
    )
    parser.add_argument(
        "--kill-lockers", action="store_true",
        help="Force-terminate processes holding the release directory or its contents when a move fails.",
    )
    args = parser.parse_args()
    if sys.platform != "win32":
        raise SystemExit("Build this Windows executable on Windows.")
    if args.windows:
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
    for relative in ("mainframe.py", "files/config.sql", "frontpage/index.html", "assets/icon.svg"):
        if not (ROOT / relative).is_file():
            raise SystemExit(f"Required build input is missing: {relative}")
    if not (ROOT / "frontend" / "node_modules").is_dir():
        raise SystemExit("Install frontend dependencies: cd frontend && npm ci")
    output_directories = (BUILD_DIR, DIST_DIR, SETUP_DIR) if args.windows else (BUILD_DIR, DIST_DIR)
    for directory in output_directories:
        if directory.is_symlink() or directory.is_junction() or directory.resolve() != directory:
            raise SystemExit(f"Build output must be a regular project directory: {directory}")

    from app_icon import load_icon

    metadata = read_release_metadata(ROOT)
    subprocess.run("npm.cmd run build", cwd=ROOT / "frontend", check=True)

    BUILD_DIR.mkdir(exist_ok=True)
    version_path = BUILD_DIR / "PdfParser.version.txt"
    write_executable_version(version_path, metadata)
    icon_path = BUILD_DIR / "PdfParser.ico"
    with load_icon() as icon:
        icon.save(icon_path, format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (256, 256)])

    # Inherit the build directory's Windows ACL, which follows the release when renamed.
    staging = BUILD_DIR / f"release-{uuid4().hex}"
    staging.mkdir()
    release = staging / "PdfParser"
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
                "--hidden-import", "docvortex._native",
                "--hidden-import", "pystray._win32",
                "--hidden-import", "webview.platforms.winforms",
                "--hidden-import", "webview.platforms.edgechromium",
                "--copy-metadata", "sqlite-utils",
                "--copy-metadata", "latex2mathml",
                "--copy-metadata", "magika",
                "--copy-metadata", "mineru-llama-cpp",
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
        shutil.rmtree(staging, ignore_errors=True)
        raise

    # Keep any previous output, including files the user may have added.
    previous = None
    try:
        if DIST_DIR.exists():
            previous = BUILD_DIR / f"dist-previous-{uuid4().hex}"
            move_release(DIST_DIR, previous, args.kill_lockers)
        move_release(release, DIST_DIR, args.kill_lockers)
    except (OSError, KeyboardInterrupt) as error:
        print(f"New release preserved: {release}", file=sys.stderr)
        if previous is not None and previous.exists():
            try:
                move_release(previous, DIST_DIR, args.kill_lockers)
            except OSError as restore_error:
                print(f"Previous output preserved at {previous}. Restore failed: {restore_error}", file=sys.stderr)
        if isinstance(error, PermissionError) and error.filename == str(DIST_DIR):
            raise SystemExit(
                f"Cannot move the existing release at {DIST_DIR}. Close PDF Parser and check folder access. "
                "If the folder still requires administrator access, move it aside once as an administrator."
            ) from None
        raise
    if previous is not None:
        print(f"Previous output preserved: {previous}")
    try:
        staging.rmdir()
    except OSError as error:
        print(f"Cannot remove staging directory {staging}: {error}", file=sys.stderr)
    metadata.write_nsis_include(BUILD_DIR / "PdfParser.release.nsh")
    print(f"Built: {DIST_DIR / 'PdfParser.exe'}")
    if args.windows:
        installer = build_windows_installer(metadata, DIST_DIR)
        print(f"Built installer: {installer}")
    else:
        print(f"Distribute the entire {DIST_DIR.name}/ directory, including files/ and _internal/.")


if __name__ == "__main__":
    main()
