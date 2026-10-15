"""Blocking, main-process storage and MinerU first-run configuration."""
from __future__ import annotations

import ctypes
import hashlib
import os
import shutil
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from threading import Event, RLock, Thread

import webview
import yaml

import parse_utilities
from app_icon import load_icon
from webviewpage import FRONTPAGE_DIR, serve_frontpage

MINIMUM_FREE_SPACE = 10 * 1024**3


def _directory(value: str) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("请选择目录。")
    path = Path(os.path.expandvars(value.strip())).expanduser()
    if not path.is_absolute():
        raise ValueError("请选择绝对路径。")
    path = path.resolve()
    if not path.is_dir():
        raise ValueError("目录不存在或无法访问。")
    return path


def _check_space(path: Path, required: int = MINIMUM_FREE_SPACE) -> int:
    free = shutil.disk_usage(path).free
    if free < required:
        raise ValueError(f"磁盘可用空间不足，需要至少 {required / 1024**3:.1f} GB。")
    return free


def _model_repos():
    from mineru.model.registry import (
        MINERU_2_5_PRO_2605_1_2B_GGUF,
        MINERU_4_MODELS_ONNX,
        MINERU_4_MODELS_TORCH,
    )
    return MINERU_4_MODELS_ONNX, MINERU_4_MODELS_TORCH, MINERU_2_5_PRO_2605_1_2B_GGUF


def _read_config(root: Path) -> dict:
    file = root / "config.yaml"
    data = yaml.safe_load(file.read_text(encoding="utf-8")) if file.is_file() else {}
    if data is None:
        data = {}
    if not isinstance(data, dict) or not isinstance(data.get("model", {}), dict):
        raise ValueError("MinerU 的 config.yaml 格式不正确。")
    return data


def _model_directory(root: Path, data: dict) -> Path:
    value = str(data.get("model", {}).get("base_dir") or root / "models")
    value = os.path.expandvars(value.replace("${MINERU_HOME}", str(root)))
    if "${" in value:
        raise ValueError("模型目录中有未配置的环境变量。")
    path = Path(value).expanduser()
    return (path if path.is_absolute() else root / path).resolve()


def _repo_ready(repo, base: Path) -> bool:
    root = base / repo.local_name
    for relative in repo.paths.values():
        path = root / relative
        if path.is_file() and path.stat().st_size > 0:
            continue
        if path.is_dir() and any(file.is_file() and file.name != ".mineru_complete" and file.stat().st_size > 0
                                 for file in path.rglob("*")):
            if any((parent / ".mineru_complete").is_file()
                   for parent in (path, *path.parents) if parent.is_relative_to(root)):
                continue
        return False
    return bool(repo.paths) or (root / ".mineru_complete").is_file()


def _inspect_installation(value: str) -> tuple[Path, dict]:
    root = _directory(value)
    data = _read_config(root)
    base = _model_directory(root, data)
    onnx, torch, gguf = _model_repos()
    model = dict(data.get("model", {}))
    backend = model.get("small_backend", "auto")
    candidates = {"onnx": (onnx,), "torch": (torch,), "auto": (onnx, torch)}.get(backend, ())
    if not any(_repo_ready(repo, base) for repo in candidates):
        raise ValueError("未找到完整的 MinerU 4 小模型，请选择安装根目录或全新安装。")
    # Pin auto to an installed backend, so GPU detection cannot select absent weights.
    if backend == "auto" and not all(_repo_ready(repo, base) for repo in candidates):
        model["small_backend"] = "onnx" if _repo_ready(onnx, base) else "torch"
    vlm = dict(model.get("vlm") or {})
    if not vlm.get("server_url"):
        engine = vlm.get("engine", "auto")
        if engine in ("auto", "llama-cpp") and _repo_ready(gguf, base):
            vlm["engine"] = "llama-cpp"
        else:
            from mineru.model.registry import MINERU_2_5_PRO_2605_1_2B
            if engine not in ("vllm", "lmdeploy", "mlx") or not _repo_ready(MINERU_2_5_PRO_2605_1_2B, base):
                raise ValueError("未找到完整的 MinerU VLM 模型，请先完成安装。")
    model.update(base_dir=str(base), source="local", vlm=vlm)
    return root, model


def _activate(root: Path, model: dict | None = None) -> None:
    if model is None:
        root, model = _inspect_installation(str(root))
    os.environ["MINERU_HOME"] = str(root)
    config_file = root / "config.yaml"
    if config_file.is_file():
        os.environ["MINERU_CONFIG"] = str(config_file)
    else:
        os.environ.pop("MINERU_CONFIG", None)
    os.environ["MINERU_MODEL_BASE_DIR"] = str(model["base_dir"])
    os.environ["MINERU_MODEL_SOURCE"] = "local"
    os.environ["MINERU_MODEL_SMALL_BACKEND"] = model.get("small_backend", "auto")
    os.environ["MINERU_MODEL_VLM_ENGINE"] = model.get("vlm", {}).get("engine", "auto")
    # Validation may already have imported MinerU's shared configuration object.
    if "mineru.config" in sys.modules:
        from mineru.config import ModelConfig, config
        config.model = ModelConfig(**{**model, "source": "local"})


def _configured_paths(database: Path) -> tuple[str | None, str | None]:
    with closing(sqlite3.connect(database)) as conn:
        row = conn.execute("SELECT mineru_dir, storage_dir FROM settings ORDER BY id DESC LIMIT 1").fetchone()
        if row is None:
            return None, None
        return tuple(value.strip() or None if value else None for value in row)


def _storage_directory(value: str) -> Path:
    try:
        root = _directory(value)
        with TemporaryDirectory(prefix=".write-check-", dir=root):
            pass
        return root
    except (OSError, ValueError) as error:
        raise ValueError(f"解析中间文件存储目录不可用：{error}") from error


def _save_settings(database: Path, path: Path, storage: Path) -> None:
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.row_factory = sqlite3.Row
        conn.execute("BEGIN IMMEDIATE")
        latest = conn.execute("SELECT * FROM settings ORDER BY id DESC LIMIT 1").fetchone()
        values = dict(latest) if latest else {"option": "standard"}
        values.pop("id", None)
        values.update(mineru_dir=str(path), storage_dir=str(storage),
                      confirmed_time=datetime.now().isoformat(timespec="seconds"))
        columns = ", ".join('"' + name.replace('"', '""') + '"' for name in values)
        placeholders = ", ".join("?" for _ in values)
        conn.execute(f"INSERT INTO settings ({columns}) VALUES ({placeholders})", tuple(values.values()))


class _DownloadCancelled(BaseException):
    """Bypass SDK network retries when the user cancels a download."""


class PreconfigApi:
    def __init__(self, database: Path):
        self._database = database
        self._window = None
        self._lock = RLock()
        self._cancel = Event()
        self._worker = None
        self._confirmed = False
        self._exit_requested = False
        self._state = {"phase": "idle", "message": "", "percent": 0, "downloaded": 0,
                       "total": 0, "path": "", "error": ""}

    def _update(self, **values):
        with self._lock:
            self._state.update(values)

    def get_status(self):
        with self._lock:
            return dict(self._state)

    def get_initial_state(self):
        configured, storage = _configured_paths(self._database)
        default = Path(configured or os.environ.get("MINERU_HOME") or Path.home() / ".mineru").expanduser().resolve()
        existing = ""
        try:
            root, _ = _inspect_installation(str(default))
            existing = str(root)
        except (OSError, ValueError, yaml.YAMLError):
            pass
        return {"existing": existing, "suggested": str(default), "home": str(Path.home()),
                "storage_dir": storage or str(parse_utilities.STORAGE_DIR.resolve()), "drives": self.get_drives()}

    def get_drives(self):
        if sys.platform == "win32":
            mask = ctypes.windll.kernel32.GetLogicalDrives()
            roots = [Path(f"{chr(65 + i)}:/") for i in range(26) if mask & (1 << i)]
        else:
            roots = [Path("/")]
        result = []
        for root in roots:
            try:
                usage = shutil.disk_usage(root)
                result.append({"path": str(root), "free": usage.free, "total": usage.total,
                               "available": usage.free >= MINIMUM_FREE_SPACE})
            except OSError:
                result.append({"path": str(root), "free": 0, "total": 0, "available": False})
        return result

    def list_directory(self, value: str, installing: bool = False):
        root = _directory(value)
        free = _check_space(root) if installing else shutil.disk_usage(root).free
        folders = []
        for child in root.iterdir():
            try:
                if child.is_dir():
                    folders.append({"name": child.name, "path": str(child)})
            except OSError:
                continue
        return {"path": str(root), "parent": str(root.parent), "free": free,
                "folders": sorted(folders, key=lambda item: item["name"].casefold())}

    def create_directory(self, parent: str, name: str, installing: bool = False):
        root = _directory(parent)
        if (not name or name != name.strip() or name.endswith(".")
                or any(c in name for c in '<>:"/\\|?*') or any(ord(c) < 32 for c in name)):
            raise ValueError("文件夹名称不合法。")
        if installing:
            _check_space(root)
        target = root / name
        target.mkdir()
        return self.list_directory(str(target), installing)

    def start(self, mode: str, value: str, storage_value: str):
        with self._lock:
            if self._state["phase"] not in ("idle", "error", "cancelled"):
                raise ValueError("当前操作尚未结束。")
            if mode not in ("existing", "install"):
                raise ValueError("未知的安装方式。")
            root = _directory(value)
            storage = _storage_directory(storage_value)
            if mode == "install":
                _check_space(root)
                if (root / "config.yaml").exists():
                    raise ValueError("该目录已有 MinerU 配置，请使用已安装选项或选择一个新目录。")
                with TemporaryDirectory(prefix=".write-check-", dir=root):
                    pass
            self._cancel.clear()
            self._update(phase="checking", message="正在检查安装目录", path=str(root),
                         error="", percent=0, downloaded=0, total=0)
            self._worker = Thread(target=self._prepare, args=(mode, root, storage), name="mineru-setup")
            self._worker.start()
            return self.get_status()

    def _check_cancelled(self):
        if self._cancel.is_set():
            raise _DownloadCancelled()

    def _prepare(self, mode: str, root: Path, storage: Path):
        try:
            if mode == "install":
                self._download(root)
            self._check_cancelled()
            root, model = _inspect_installation(str(root))
            storage = _storage_directory(str(storage))
            with self._lock:
                self._check_cancelled()
                _activate(root, model)
                _save_settings(self._database, root, storage)
                self._update(phase="ready", percent=100, message="配置已保存", error="")
        except _DownloadCancelled:
            self._update(phase="cancelled", message="下载已取消，已下载的文件已保留。", error="")
        except Exception as exc:
            self._update(phase="error", message="配置未完成", error=str(exc))
        finally:
            if self._exit_requested and self._window is not None:
                self._window.destroy()

    def _download(self, root: Path):
        from filelock import FileLock
        from modelscope.hub.api import HubApi
        from modelscope.hub.callback import ProgressCallback
        from modelscope.hub.snapshot_download import snapshot_download

        with FileLock(str(root / ".preconfig.lock"), timeout=0):
            self._update(message="正在读取 ModelScope 模型清单")
            api = HubApi()
            plans = []
            for repo in _model_repos():
                self._check_cancelled()
                entries = api.get_model_files(repo.repos["modelscope"], recursive=True)
                entries = [item for item in entries if item.get("Type") != "tree"
                           and (repo.download_mode == "full" or any(
                               item["Path"] == path or item["Path"].startswith(path + "/")
                               for path in repo.paths.values()))]
                if not entries:
                    raise ValueError(f"ModelScope 未返回模型文件：{repo.name}")
                target = root / "models" / repo.local_name
                for item in entries:
                    if not (target / item["Path"]).resolve().is_relative_to(target.resolve()):
                        raise ValueError("模型文件路径不合法。")
                plans.append((repo, target, entries))
            total = sum(int(item["Size"]) for _, _, entries in plans for item in entries)
            progress = {}
            sizes = {}
            for repo, target, entries in plans:
                for item in entries:
                    key = (repo.name, item["Path"])
                    sizes[key] = int(item["Size"])
                    file = target / item["Path"]
                    progress[key] = sizes[key] if file.is_file() and file.stat().st_size == sizes[key] else 0
            _check_space(root, max(MINIMUM_FREE_SPACE, total - sum(progress.values()) + 512 * 1024**2))
            self._update(phase="downloading", total=total)
            owner = self

            def callback_for(repo_name):
                class DownloadProgress(ProgressCallback):
                    def __init__(self, filename, file_size):
                        super().__init__(filename, file_size)
                        self.key = (repo_name, str(filename).replace("\\", "/"))
                        self.received = 0

                    def update(self, size):
                        owner._check_cancelled()
                        with owner._lock:
                            self.received += size
                            if self.key in sizes:
                                progress[self.key] = min(sizes[self.key], self.received)
                            downloaded = sum(progress.values())
                            owner._update(downloaded=downloaded, percent=min(99, int(downloaded * 100 / max(total, 1))))

                    def end(self):
                        owner._check_cancelled()
                return DownloadProgress

            for repo, target, entries in plans:
                self._check_cancelled()
                self._update(message=f"正在下载 {repo.name}")
                snapshot_download(repo.repos["modelscope"], local_dir=str(target),
                                  cache_dir=str(root / ".modelscope"),
                                  allow_patterns=[item["Path"] for item in entries],
                                  progress_callbacks=[callback_for(repo.name)], max_workers=4)
                self._update(message=f"正在校验 {repo.name}")
                # Some SDK versions return even when a file download failed.
                for item in entries:
                    self._check_cancelled()
                    file = target / item["Path"]
                    if not file.is_file() or file.stat().st_size != int(item["Size"]):
                        raise ValueError(f"模型文件下载不完整，请重试：{item['Path']}")
                    if item.get("Sha256"):
                        with file.open("rb") as stream:
                            digest = hashlib.file_digest(stream, "sha256").hexdigest()
                        if digest.lower() != item["Sha256"].lower():
                            raise ValueError(f"模型文件校验失败：{item['Path']}")
                    progress[(repo.name, item["Path"])] = int(item["Size"])
                (target / ".mineru_complete").touch()
                self._update(downloaded=sum(progress.values()), percent=min(99, int(sum(progress.values()) * 100 / max(total, 1))))
            self._check_cancelled()
            data = {"model": {"base_dir": str(root / "models"), "source": "local",
                              "small_backend": "auto", "vlm": {"engine": "llama-cpp"}}}
            with NamedTemporaryFile(mode="w", encoding="utf-8", dir=root, suffix=".yaml", delete=False) as stream:
                temporary = Path(stream.name)
                yaml.safe_dump(data, stream, allow_unicode=True)
            try:
                temporary.replace(root / "config.yaml")
            finally:
                temporary.unlink(missing_ok=True)

    def cancel(self):
        with self._lock:
            if self._state["phase"] in ("checking", "downloading", "cancelling"):
                self._cancel.set()
                self._update(phase="cancelling", message="正在停止下载")
        return self.get_status()

    def confirm(self):
        with self._lock:
            if self._state["phase"] != "ready":
                raise ValueError("请先完成存储目录和 MinerU 配置。")
            self._confirmed = True
        if self._window is not None:
            self._window.destroy()
        return True

    def _on_closing(self):
        with self._lock:
            if self._state["phase"] in ("checking", "downloading", "cancelling"):
                self._exit_requested = True
                self.cancel()
                return False
        return True


def _serve_preconfig(environ, start_response):
    if environ.get("PATH_INFO", "/") == "/":
        environ = {**environ, "PATH_INFO": "/preconfig.html"}
    return serve_frontpage(environ, start_response)


def ensure_configured() -> None:
    database = parse_utilities.DATABASE_FILE
    configured, storage = _configured_paths(database)
    if configured is not None and storage is not None:
        _storage_directory(storage)
        _activate(Path(configured))
        parse_utilities.apply_config()
        return
    page = FRONTPAGE_DIR / "preconfig.html"
    if not page.is_file():
        raise FileNotFoundError(f"Frontend page not found: {page}. Run npm run build in frontend/.")
    api = PreconfigApi(database)
    api._window = webview.create_window("PDF Parser - 首次配置", _serve_preconfig, js_api=api,
                                       width=860, height=680, min_size=(560, 560))
    api._window.events.closing += api._on_closing
    with TemporaryDirectory(prefix="pdfparser-preconfig-") as directory:
        icon = Path(directory) / ("icon.ico" if sys.platform == "win32" else "icon.png")
        with load_icon() as bitmap:
            bitmap.save(icon)
        webview.start(icon=str(icon))
    if api._worker is not None:
        api._worker.join()
    if not api._confirmed:
        raise SystemExit(0)
    parse_utilities.apply_config()
