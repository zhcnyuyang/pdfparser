"""Read Windows release metadata and archive a built PDF Parser directory."""
from __future__ import annotations

import argparse
import json
import tomllib
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent
RELEASES_DIR = ROOT / "dist"


@dataclass(frozen=True)
class ReleaseMetadata:
    version: str
    publisher: str
    windows_version: tuple[int, ...]

    @property
    def windows_basename(self) -> str:
        return f"PDFParser_{self.version.replace('.', '_')}win64"

    def write_nsis_include(self, path: Path, release_dir: Path | None = None) -> None:
        publisher = self.publisher.replace("$", "$$").replace('"', '$\\"')
        file_version = ".".join(map(str, self.windows_version))
        definitions = (
            f'!define APP_VERSION "{self.version}"\n'
            f'!define FILE_VERSION "{file_version}"\n'
            f'!define APP_PUBLISHER "{publisher}"\n'
            f'!define RELEASE_BASENAME "{self.windows_basename}"\n'
        )
        if release_dir is not None:
            directory = str(release_dir).replace("$", "$$").replace('"', '$\\"')
            definitions += f'!ifndef RELEASE_DIR\n  !define RELEASE_DIR "{directory}"\n!endif\n'
        path.write_text(definitions, encoding="utf-8-sig")


def read_release_metadata(root: Path = ROOT) -> ReleaseMetadata:
    with (root / "pyproject.toml").open("rb") as project:
        config = tomllib.load(project)
    version = config["project"]["version"]
    if not isinstance(version, str):
        raise ValueError("Set the version string under [project] in pyproject.toml.")
    parts = version.split(".")
    if len(parts) > 4 or any(not part.isascii() or not part.isdecimal() for part in parts):
        raise ValueError("The Windows product version requires one to four numeric components.")
    numbers = tuple(map(int, parts))
    if any(number > 65535 for number in numbers):
        raise ValueError("Windows product version components must be in the range 0–65535.")
    windows_version = numbers + (0,) * (4 - len(numbers))
    publisher = config["tool"]["pdfparser"]["publisher"]
    if not isinstance(publisher, str) or not publisher.strip() or any(char in publisher for char in "\r\n"):
        raise ValueError("Set a single-line publisher under [tool.pdfparser] in pyproject.toml.")
    return ReleaseMetadata(version, publisher, windows_version)


def record_release(source: Path, metadata: ReleaseMetadata) -> None:
    releases = source.parent.parent
    record = {
        "directory": source.parent.name,
        "version": metadata.version,
        "publisher": metadata.publisher,
        "windows_version": metadata.windows_version,
    }
    with NamedTemporaryFile(prefix="current-", suffix=".tmp", dir=releases, delete=False) as staging:
        staged = Path(staging.name)
    try:
        staged.write_text(json.dumps(record, ensure_ascii=False) + "\n", encoding="utf-8")
        staged.replace(releases / "current-release.json")
    finally:
        staged.unlink(missing_ok=True)


def current_release(root: Path = ROOT) -> tuple[Path, ReleaseMetadata]:
    releases = root / RELEASES_DIR.name
    try:
        record = json.loads((releases / "current-release.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return root / "PDFParser", read_release_metadata(root)
    directory = record["directory"]
    if Path(directory).name != directory or directory in {"", ".", ".."}:
        raise ValueError("Invalid directory in the current release record.")
    metadata = ReleaseMetadata(record["version"], record["publisher"], tuple(record["windows_version"]))
    return releases / directory / "PdfParser", metadata


def archive_release(source: Path, destination: Path, metadata: ReleaseMetadata) -> Path:
    if not (source / "PdfParser.exe").is_file():
        raise FileNotFoundError(f"Build PDF Parser first. Missing executable in {source}")
    destination.mkdir(parents=True, exist_ok=True)
    archive = destination / (metadata.windows_basename + ".zip")
    with NamedTemporaryFile(prefix="pdfparser-zip-", suffix=".partial", dir=destination, delete=False) as staging:
        staged = Path(staging.name)
    try:
        with ZipFile(staged, "w", ZIP_DEFLATED, compresslevel=3) as package:
            bundle_name = "PDFParser" if source.name == "PdfParser" else source.name
            package.write(source, bundle_name)
            for path in sorted(source.rglob("*")):
                package.write(path, Path(bundle_name) / path.relative_to(source))
        with ZipFile(staged) as package:
            if invalid := package.testzip():
                raise OSError(f"ZIP verification failed for {invalid}")
        staged.replace(archive)
    finally:
        staged.unlink(missing_ok=True)
    return archive


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a Windows ZIP from the built PDFParser directory.")
    parser.add_argument("destination", nargs="?", type=Path, default=ROOT / "build", help="ZIP output directory")
    args = parser.parse_args()
    source, metadata = current_release()
    print(archive_release(source, args.destination, metadata))


if __name__ == "__main__":
    main()
