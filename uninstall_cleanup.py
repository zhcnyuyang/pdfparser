"""Remove the current user's PDF Parser data at the uninstaller's request."""
from __future__ import annotations

import os
import shutil
import sqlite3
from contextlib import closing
from hashlib import sha256
from pathlib import Path


def remove_tree(path: Path) -> None:
    if path.is_junction():
        path.rmdir()
    elif path.is_symlink():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def database_paths(database: Path, clean_usage: bool) -> tuple[str | None, list[tuple], set[Path]]:
    roots = {database.parent.resolve()}
    if not database.is_file():
        return None, [], roots
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as connection:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(settings)")}
        mineru = None
        if "mineru_dir" in columns:
            row = connection.execute("SELECT mineru_dir FROM settings ORDER BY id DESC LIMIT 1").fetchone()
            mineru = row[0] if row else None
        if not clean_usage:
            return mineru, [], roots
        if "storage_dir" in columns:
            roots.update(Path(value).resolve() for value, in connection.execute(
                "SELECT DISTINCT storage_dir FROM settings WHERE storage_dir IS NOT NULL"
            ) if value and Path(value).is_absolute())
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        tasks = connection.execute("SELECT id, sourcefile, targfile FROM parsetasks").fetchall() if "parsetasks" in tables else []
        return mineru, tasks, roots


def remove_usage(database: Path, tasks: list[tuple], roots: set[Path]) -> None:
    for task_id, source, target in tasks:
        target = Path(target)
        stem = f"{Path(source).stem}_pdf"
        token = sha256(source.encode("utf-8")).hexdigest()[:16]
        if (not target.is_absolute() or target.parent.resolve() not in roots
                or target.name not in (f"{stem}.json", f"{stem}_{token}.json")):
            continue
        resource_parent = target.parent / f"{target.stem}_resources"
        if resource_parent.resolve() == target.parent.resolve() / resource_parent.name:
            remove_tree(resource_parent / str(task_id))
            if resource_parent.is_dir() and not any(resource_parent.iterdir()):
                resource_parent.rmdir()
        target.with_name(target.name + ".tmp").unlink(missing_ok=True)
        target.unlink(missing_ok=True)
    remove_tree(database.parent / "logs")
    for suffix in ("-wal", "-shm", "-journal", ""):
        database.with_name(database.name + suffix).unlink(missing_ok=True)


def remove_mineru(configured: str | None) -> None:
    from preconfig import _model_directory, _model_repos, _read_config

    root = Path(configured or os.environ.get("MINERU_HOME") or Path.home() / ".mineru").expanduser()
    if not root.is_absolute() or not root.is_dir():
        return
    root = root.resolve()
    models = _model_directory(root, _read_config(root))
    repositories = _model_repos()
    found = False
    for repo in repositories:
        directory = models / repo.local_name
        if (directory / ".mineru_complete").is_file() or any((directory / name).exists() for name in repo.paths.values()):
            remove_tree(directory)
            found = True
    if found:
        (root / "config.yaml").unlink(missing_ok=True)
        (root / ".preconfig.lock").unlink(missing_ok=True)
        for directory in (root / "models", root):
            if directory.is_dir() and not any(directory.iterdir()):
                directory.rmdir()


def run(arguments: list[str]) -> int:
    if len(arguments) != 2 or arguments[0] not in {"usage", "mineru", "both"}:
        return 2
    mode, error_log = arguments
    usage = mode in {"usage", "both"}
    database = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "PdfParser" / "data.db"
    try:
        mineru, tasks, roots = database_paths(database, usage)
        if mode in {"mineru", "both"}:
            remove_mineru(mineru)
        if usage:
            remove_usage(database, tasks, roots)
    except Exception as error:
        Path(error_log).write_text(str(error), encoding="utf-16-le")
        return 1
    return 0
