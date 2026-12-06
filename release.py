"""Read Windows release metadata and archive a built PDF Parser directory."""
from __future__ import annotations

import argparse
import tomllib
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent


@dataclass(frozen=True)
class ReleaseMetadata:
    version: str
    publisher: str
    windows_version: tuple[int, ...]

    @property
    def windows_basename(self) -> str:
        return f"PDFParser_{self.version.replace('.', '_')}win64"

    def write_nsis_include(self, path: Path) -> None:
        publisher = self.publisher.replace("$", "$$").replace('"', '$\\"')
        file_version = ".".join(map(str, self.windows_version))
        path.write_text(
            f'!define APP_VERSION "{self.version}"\n'
            f'!define FILE_VERSION "{file_version}"\n'
            f'!define APP_PUBLISHER "{publisher}"\n'
            f'!define RELEASE_BASENAME "{self.windows_basename}"\n',
            encoding="utf-8-sig",
        )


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


def archive_release(source: Path, destination: Path, metadata: ReleaseMetadata) -> Path:
    if not (source / "PdfParser.exe").is_file():
        raise FileNotFoundError(f"Build PDF Parser first. Missing executable in {source}")
    destination.mkdir(parents=True, exist_ok=True)
    archive = destination / (metadata.windows_basename + ".zip")
    with NamedTemporaryFile(prefix="pdfparser-zip-", suffix=".partial", dir=destination, delete=False) as staging:
        staged = Path(staging.name)
    try:
        with ZipFile(staged, "w", ZIP_DEFLATED, compresslevel=3) as package:
            package.write(source, source.name)
            for path in sorted(source.rglob("*")):
                package.write(path, path.relative_to(source.parent))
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
    print(archive_release(ROOT / "PDFParser", args.destination, read_release_metadata()))


if __name__ == "__main__":
    main()
