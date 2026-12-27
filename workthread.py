from __future__ import annotations

import json
import logging
import multiprocessing
import os
import sqlite3
import subprocess
import traceback
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from queue import Empty
from threading import Condition, Event, current_thread, local
from time import monotonic
from urllib.parse import quote

import parse_utilities
import cleanthread
import translate
from document_export import EXPORT_FORMATS, asset_references, prepare_tex, rewrite_assets
from inference_runtime import configure_inference_runtime, configure_onnx_runtime, ensure_output_streams
from parse_utilities import PENDING_TASKS_SQL, ShutdownAfterTasks, database as _database


logger = logging.getLogger(__name__)
taskleft = False
_condition = Condition()
_stopping = Event()
_context = local()


def _now(milliseconds=False):
    return datetime.now().isoformat(sep=" ", timespec="milliseconds" if milliseconds else "seconds")


class TaskCancelled(Exception):
    pass


class InferenceProcessExited(RuntimeError):
    pass


def _check_stopping():
    cancel_event = getattr(_context, "cancel_event", None)
    if _stopping.is_set() or (cancel_event is not None and cancel_event.is_set()):
        raise TaskCancelled()


def _send(out_type, **content):
    if parse_utilities.queueOut is not None:
        parse_utilities.queueOut.put(json.dumps({"OutType": out_type, "Content": content}))


def _progress(value, stage=None):
    task_id = getattr(_context, "task_id", None)
    if task_id is None:
        return
    previous = getattr(_context, "progress", None)
    previous_stage = getattr(_context, "progress_stage", None)
    value = min(1.0, max(previous or 0.0, round(float(value), 3)))
    if value == previous and (stage is None or stage == previous_stage):
        return
    _context.progress = value
    if stage is not None:
        _context.progress_stage = stage
    progress_pipe = getattr(_context, "progress_pipe", None)
    if progress_pipe is not None:
        progress_pipe.send(("progress", (value, stage)))
        return
    parse_utilities.current_parse_tasks.update_progress(task_id, value, stage)
    fields = {"Stage": stage} if stage is not None else {}
    _send("ParseTaskProgress", ParseTaskId=task_id, Progress=value, **fields)


def _render_progress(value):
    base = getattr(_context, "render_base", 0.0)
    _progress(base + (1.0 - base) * value)


def _asset_path(directory, name):
    root = Path(directory).resolve()
    path = (root / name).resolve()
    if not path.is_relative_to(root) or path == root:
        raise ValueError(f"Invalid asset path: {name}")
    return path


def _absolute_path(path):
    return str(Path(path).resolve())


def _write_atomic(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    try:
        temporary.write_bytes(payload)
        _check_stopping()
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def _track_batches(tqdm_class, report, phases):
    class ParseProgress(tqdm_class):
        def __init__(self, *args, **kwargs):
            self.phase = phases.get(kwargs.get("desc"))
            self.completed = 0
            super().__init__(*args, **kwargs)
            if self.phase is not None:
                report(*self.phase, 0)

        def update(self, n=1):
            result = super().update(n)
            if self.phase is not None and self.total:
                self.completed += n
                report(*self.phase, min(1, self.completed / self.total))
            return result

    return ParseProgress


def _parse_with_progress(sourcepath, option):
    _progress(0.07, "prepare")
    if option == "basic":
        configure_onnx_runtime(force_cpu=True)
    else:
        configure_inference_runtime()
    from mineru.backend.analysis.pdf import window
    from mineru.model.layout import pp_doclayout_v2_onnx as layout
    from mineru.parser import parse
    from mineru_vl_utils.vlm_client import llama_cpp_engine_client, utils as vlm_utils

    # MinerU 4.0.10 exposes the counters through its local tqdm imports.
    # Observe them while keeping its document-wide processing and caching intact.
    original = window._process_pdf_window
    span = None

    def report(stage, start, end, fraction):
        if span is None:
            return
        _check_stopping()
        first, size, total = span
        _progress(0.10 + 0.75 * (first + size * (start + (end - start) * fraction)) / total, stage)

    def process_window(file_bytes, document, processing_window, **kwargs):
        nonlocal span
        first = processing_window.start
        span = first, processing_window.end + 1 - first, kwargs["page_count"]
        report("rasterize", 0, 0.08, 0)
        try:
            result = original(file_bytes, document, processing_window, **kwargs)
            report("postprocess", 1, 1, 1)
            return result
        finally:
            span = None

    timer = window.stage_timer

    @contextmanager
    def stage_timer(name):
        with timer(name):
            if name in {"pdf.table_orientation", "pdf.native_tables"}:
                report("layout", 0.32, 0.32, 0)
            elif name in {"pdf.formulas", "pdf.table_recognition", "pdf.ocr_detection",
                          "pdf.ocr_recognition", "pdf.text_fill", "pdf.image_assets"}:
                report("postprocess", 0.92, 0.92, 0)
            yield
        if name == "pdf.render":
            report("layout", 0.08, 0.08, 1)

    extraction_phases = {
        "Two Step Extraction": ("extract", 0.34, 0.92),
        vlm_utils.VLM_PREDICT_DESC: ("extract", 0.34, 0.92),
    }
    with ExitStack() as hooks:
        for module, name, replacement in (
            (window, "_process_pdf_window", process_window),
            (window, "stage_timer", stage_timer),
            (layout, "tqdm", _track_batches(layout.tqdm, report, {"Layout Predict": ("layout", 0.08, 0.32)})),
            (vlm_utils, "tqdm", _track_batches(vlm_utils.tqdm, report, extraction_phases)),
            (llama_cpp_engine_client, "tqdm",
             _track_batches(llama_cpp_engine_client.tqdm, report, extraction_phases)),
        ):
            hooks.callback(setattr, module, name, getattr(module, name))
            setattr(module, name, replacement)
        result = parse(Path(sourcepath), tier=option)
    _progress(0.86, "postprocess")
    return result


def do_parse_pdf(sourcepath: str, option: str) -> None:
    """Persist a MinerU document and its assets for the matching parse task."""
    _check_stopping()
    with _database() as connection:
        row = connection.execute(
            "SELECT * FROM parsetasks WHERE sourcefile = ? AND option = ?",
            (str(sourcepath), option),
        ).fetchone()
    if row is None:
        raise ValueError("No matching parse task")
    target = Path(_absolute_path(row["targfile"]))
    if row["targfile"] != str(target):
        with _database() as connection:
            connection.execute(
                "UPDATE parsetasks SET targfile = ? WHERE id = ?",
                (str(target), row["id"]),
            )
    if row["finish"] == 1:
        return
    if option not in ("standard", "advanced"):
        raise ValueError(f"Unsupported parse option: {option}")
    target.parent.mkdir(parents=True, exist_ok=True)
    cpu_recovery = getattr(_context, "cpu_recovery", False)
    result = _parse_with_progress(sourcepath, "basic" if cpu_recovery else option)
    _check_stopping()

    from docvortex.export import materialize_middle, validate_materialized_assets
    from mineru.parser import ParseResult

    middle, assets = materialize_middle(result.middle_json)
    validate_materialized_assets(middle, assets)
    data = ParseResult(middle).to_dict()
    # MinerU names images by page/block, so separate documents need a namespace.
    prefix = f"{target.stem}_resources/{row['id']}"
    replacements = {name: f"{prefix}/{name}" for name in assets}
    rewrite_assets(data, replacements)
    with _database() as connection:
        connection.execute("DELETE FROM images WHERE task = ?", (row["id"],))
    for name, payload in assets.items():
        _check_stopping()
        path = _asset_path(target.parent, replacements[name])
        _write_atomic(path, payload)
        with _database() as connection:
            connection.execute(
                "INSERT INTO images(path, time, task) VALUES (?, ?, ?) "
                "ON CONFLICT(path) DO UPDATE SET time=excluded.time, task=excluded.task",
                (_absolute_path(path), _now(True), row["id"]),
            )
    _write_atomic(target, json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"))
    with _database() as connection:
        finished_at = _now(True)
        connection.execute(
            "UPDATE parsetasks SET finish = ?, finish_time = ?, last_use_time = ? WHERE id = ?",
            (not cpu_recovery, None if cpu_recovery else finished_at, finished_at, row["id"]),
        )
    _progress(0.9)


def _load_middle(sourcepath):
    from mineru.parser import ParseResult
    return ParseResult.from_json(Path(sourcepath).read_text(encoding="utf-8")).middle_json


def render_epub(sourcepath: str, targfile: str, pdf_path: str | None = None):
    from mineru.render import RenderFormat, render
    from mineru.render.contracts import EpubRenderOptions
    from epub_navigation import repair_epub_navigation

    _check_stopping()
    middle = _load_middle(sourcepath)
    _render_progress(0.1)

    def resolve(name):
        _check_stopping()
        return _asset_path(Path(sourcepath).parent, name).read_bytes()

    output = render(middle, RenderFormat.EPUB, options=EpubRenderOptions(asset_resolver=resolve))
    _check_stopping()
    output, bookmark_count = repair_epub_navigation(output, Path(pdf_path) if pdf_path else None)
    logger.info("EPUB navigation ready: %s", "PDF bookmarks" if bookmark_count else "generated navigation")
    _render_progress(0.9)
    _write_atomic(Path(targfile), output)
    _render_progress(1.0)


def render_docx(sourcepath: str, targfile: str):
    from mineru.render import DocxRenderOptions, RenderFormat, render

    _check_stopping()
    middle = _load_middle(sourcepath)
    _render_progress(0.1)
    cache_dir = Path(sourcepath).parent

    def resolve(name):
        _check_stopping()
        return _asset_path(cache_dir, name).read_bytes()

    output = render(middle, RenderFormat.DOCX, options=DocxRenderOptions(asset_resolver=resolve))
    _render_progress(0.9)
    _write_atomic(Path(targfile), output)
    _render_progress(1.0)


def render_tex(sourcepath: str, targfile: str):
    _check_stopping()
    middle = _load_middle(sourcepath)
    _render_progress(0.1)
    cache_dir = Path(sourcepath).parent

    def resolve(name):
        _check_stopping()
        return _asset_path(cache_dir, name).read_bytes()

    artifact = prepare_tex(middle, asset_resolver=resolve)
    _render_progress(0.7)
    target = Path(targfile)
    for name, payload in artifact.assets.items():
        _check_stopping()
        _write_atomic(_asset_path(target.parent, name), payload)
    _render_progress(0.9)
    _write_atomic(target, artifact.content)
    _render_progress(1.0)


def render_md(sourcepath: str, targfile: str):
    from mineru.parser import ParseResult
    from mineru.render import RenderFormat, render

    _check_stopping()
    middle = _load_middle(sourcepath)
    data = ParseResult(middle).to_dict()
    target = Path(targfile)
    references = asset_references(data)
    replacements = {}
    for index, name in enumerate(references):
        _check_stopping()
        source = _asset_path(Path(sourcepath).parent, name)
        relative = f"{target.stem}_resource/{name}"
        destination = _asset_path(target.parent, relative)
        _write_atomic(destination, source.read_bytes())
        replacements[name] = quote(relative, safe="/")
        _render_progress(0.1 + 0.6 * (index + 1) / len(references))
    rewrite_assets(data, replacements)
    _render_progress(0.7)
    output = render(ParseResult.from_dict(data).middle_json, RenderFormat.MARKDOWN)
    _render_progress(0.9)
    _write_atomic(target, output.encode("utf-8"))
    _render_progress(1.0)


def _prepare_parse_task(sourcepath, option):
    with _database() as connection:
        row = connection.execute("SELECT * FROM parsetasks WHERE sourcefile = ?", (sourcepath,)).fetchone()
        if row is not None and row["option"] == option:
            target = _absolute_path(row["targfile"])
            if row["targfile"] != target:
                connection.execute("UPDATE parsetasks SET targfile=? WHERE id=?", (target, row["id"]))
            if row["finish"] and not Path(target).is_file():
                connection.execute("UPDATE parsetasks SET finish=0, finish_time=NULL WHERE id=?", (row["id"],))
                return target, False
            return target, bool(row["finish"])
        target = _absolute_path(
            Path(parse_utilities.STORAGE_DIR) / f"{Path(sourcepath).stem}_pdf.json"
        )
        collision = connection.execute("SELECT sourcefile FROM parsetasks WHERE targfile = ?", (str(target),)).fetchone()
        if collision is not None and collision["sourcefile"] != sourcepath:
            token = sha256(sourcepath.encode("utf-8")).hexdigest()[:16]
            target = str(Path(target).with_name(f"{Path(target).stem}_{token}.json"))
        if row is None:
            connection.execute(
                "INSERT INTO parsetasks(sourcefile, targfile, option, finish) VALUES (?, ?, ?, 0)",
                (sourcepath, str(target), option),
            )
        else:
            # The supplied schema permits one cache per source, regardless of tier.
            connection.execute(
                "UPDATE parsetasks SET option=?, targfile=?, finish=0, finish_time=NULL WHERE id=?",
                (option, str(target), row["id"]),
            )
        return str(target), False


def do_task(sourcepath: str, targfile: str, option: str):
    _check_stopping()
    if option not in ("standard", "advanced"):
        raise ValueError(f"Unsupported parse option: {option}")
    suffix = Path(targfile).suffix.lower()
    if suffix not in EXPORT_FORMATS:
        raise ValueError(f"Unsupported output format: {suffix}")
    middle_path, cached = _prepare_parse_task(str(sourcepath), option)
    logger.info("PDF cache %s for %s", "hit" if cached else "miss", sourcepath)
    _context.render_base = 0.0 if cached else 0.9
    do_parse_pdf(str(sourcepath), option)
    _check_stopping()
    _progress(_context.render_base, "export")
    with _database() as connection:
        connection.execute(
            "UPDATE parsetasks SET last_use_time = ? WHERE sourcefile = ? AND option = ?",
            (_now(True), str(sourcepath), option),
        )
    if suffix == ".epub":
        logger.info("Rendering EPUB: %s", targfile)
        render_epub(middle_path, targfile, sourcepath)
    elif suffix == ".docx":
        logger.info("Rendering DOCX: %s", targfile)
        render_docx(middle_path, targfile)
    elif suffix == ".tex":
        logger.info("Rendering LaTeX: %s", targfile)
        render_tex(middle_path, targfile)
    else:
        logger.info("Rendering Markdown: %s", targfile)
        render_md(middle_path, targfile)


def _task_process_loop(connection, task_function):
    try:
        ensure_output_streams()
        while True:
            task_id, sourcepath, targfile, option, database_file, storage_dir, cpu_recovery = connection.recv()
            parse_utilities.DATABASE_FILE = database_file
            parse_utilities.STORAGE_DIR = storage_dir
            parse_utilities.configure_logging()
            _context.task_id = task_id
            _context.progress = 0.0
            _context.progress_stage = None
            _context.progress_pipe = connection
            _context.cpu_recovery = cpu_recovery
            try:
                logger.info("Parse task %s started: %s -> %s (%s)", task_id, sourcepath, targfile, option)
                task_function(sourcepath, targfile, option)
            except Exception:
                logger.exception("Parse task %s failed", task_id)
                connection.send(("error", traceback.format_exc()))
            else:
                logger.info("Parse task %s completed", task_id)
                connection.send(("complete", None))
    except (EOFError, BrokenPipeError):
        return
    finally:
        parse_utilities.close_logging()
        connection.close()


class _TaskProcess:
    def __init__(self, task_function=None):
        context = multiprocessing.get_context("spawn")
        self.connection, child_connection = context.Pipe()
        self.process = context.Process(
            target=_task_process_loop,
            args=(child_connection, task_function or do_task),
            name="PDFParserTask",
        )
        try:
            self.process.start()
            logger.info("Parse process started: pid=%s", self.process.pid)
        except BaseException:
            self.connection.close()
            self.process.close()
            raise
        finally:
            child_connection.close()

    def run(self, task_id, sourcepath, targfile, option, *, cpu_recovery=False):
        self.connection.send((task_id, sourcepath, targfile, option,
                              parse_utilities.DATABASE_FILE, parse_utilities.STORAGE_DIR, cpu_recovery))
        stage = None
        recovery_start = (getattr(_context, "progress", None) or 0.0) if cpu_recovery else 0.0
        while True:
            _check_stopping()
            if self.connection.poll(0.05):
                try:
                    kind, value = self.connection.recv()
                except EOFError as error:
                    raise self._exit_error(stage) from error
                if kind == "progress":
                    percentage, phase = value
                    stage = phase or stage
                    if cpu_recovery:
                        _progress(recovery_start + (1 - recovery_start) * percentage, "cpu_recovery")
                    else:
                        _progress(percentage, phase)
                elif kind == "complete":
                    return
                elif kind == "error":
                    raise RuntimeError(f"Parse process failed:\n{value}")
            elif not self.process.is_alive():
                raise self._exit_error(stage)

    def _exit_error(self, stage):
        self.process.join(timeout=0.2)
        code = self.process.exitcode
        details = f" with code {code}" if code is not None else " before completing the task"
        error = InferenceProcessExited if stage in {"prepare", "layout", "extract"} else RuntimeError
        return error(f"Parse process exited{details}")

    def close(self):
        try:
            if self.process.is_alive():
                logger.info("Terminating parse process: pid=%s", self.process.pid)
                self.process.terminate()
            self.process.join(timeout=5)
            if self.process.is_alive():
                self.process.kill()
                self.process.join()
        finally:
            self.connection.close()
            self.process.close()


def _run_task_process(sourcepath, targfile, option):
    _check_stopping()
    worker = getattr(_context, "parse_process", None)
    if worker is None:
        worker = _TaskProcess()
        _context.parse_process = worker
    try:
        worker.run(_context.task_id, sourcepath, targfile, option)
    except BaseException as error:
        # Only the child owns parser/model state; terminate it before touching its files.
        _context.parse_process = None
        worker.close()
        _check_stopping()
        if not isinstance(error, InferenceProcessExited):
            raise
        logger.warning("Inference process exited, retrying task %s with ONNX on CPU: %s",
                       _context.task_id, error)
        _progress(getattr(_context, "progress", None) or 0.0, "cpu_recovery")
        recovery = _TaskProcess()
        try:
            recovery.run(_context.task_id, sourcepath, targfile, option, cpu_recovery=True)
        finally:
            recovery.close()


def new_parse_task(content=None):
    global taskleft
    with _condition:
        taskleft = True
        _condition.notify_all()


def request_stop():
    _stopping.set()
    translate.wake()
    cleanthread.request_stop()
    with _condition:
        _condition.notify_all()


def _task_loop(restart_event=None):
    try:
        return _task_loop_with_process(restart_event)
    finally:
        worker = getattr(_context, "parse_process", None)
        _context.parse_process = None
        if worker is not None:
            worker.close()


def _task_loop_with_process(restart_event=None):
    global taskleft
    logger.info("Parse task worker started")
    failed = set()
    with _database() as connection:
        connection.execute("UPDATE generatetasks SET status='waiting' WHERE status='working'")
    while not _stopping.is_set() and not (restart_event and restart_event.is_set()):
        if not cleanthread.wait_until_idle():
            break
        with _condition:
            with _database() as connection:
                rows = connection.execute("SELECT * FROM generatetasks WHERE status != 'finish' ORDER BY id").fetchall()
            row = next((item for item in rows if item["id"] not in failed), None)
            if row is None:
                taskleft = False
                _condition.wait_for(lambda: taskleft or _stopping.is_set() or
                                    (restart_event is not None and restart_event.is_set()))
                failed.clear()
                continue
        if not cleanthread.wait_until_idle() or _stopping.is_set() or (restart_event and restart_event.is_set()):
            break
        task_id = row["id"]
        logger.info("Starting generate task %s: %s -> %s (%s)",
                    task_id, row["sourcefile"], row["targfile"], row["option"])
        _context.task_id = task_id
        _context.progress = None
        _context.progress_stage = None
        active_task = None
        try:
            with _database() as connection:
                row = connection.execute(
                    "UPDATE generatetasks SET status='working', starttime=?, finishtime=NULL "
                    "WHERE id=? AND status='waiting' RETURNING *",
                    (_now(), task_id),
                ).fetchone()
            if row is None:
                continue
            active_task = parse_utilities.current_parse_tasks.add(task_id, current_thread())
            _context.cancel_event = active_task.stop
            _send(
                "ParseTaskStart",
                ParseTaskId=task_id,
                ParseTaskSourceFile=row["sourcefile"],
                ParseTaskTargFile=row["targfile"],
                ParseTaskOption=row["option"],
            )
            _progress(0.05)
            _run_task_process(row["sourcefile"], row["targfile"], row["option"])
            if active_task.stop.is_set():
                raise TaskCancelled()
            with _database() as connection:
                connection.execute(
                    "UPDATE generatetasks SET status='finish', finishtime=? WHERE id=?", (_now(), task_id),
                )
                ready = connection.execute(
                    "UPDATE translatetasks SET status='waiting', sourcefile=? "
                    "WHERE relatedparsetaskid=? AND status='unparsed'", (row["targfile"], task_id),
                ).rowcount
            _send("ParseTaskFinish", ParseTaskId=task_id)
            if ready:
                _send("TranslateTaskUpdate")
                translate.wake()
            logger.info("Generate task %s finished", task_id)
        except TaskCancelled:
            logger.info("Generate task %s cancelled", task_id)
            if active_task is not None and active_task.stop.is_set() and not _stopping.is_set():
                with _database() as connection:
                    removed = connection.execute(
                        "DELETE FROM translatetasks WHERE relatedparsetaskid=? AND status='unparsed'", (task_id,),
                    ).rowcount
                    connection.execute("DELETE FROM generatetasks WHERE id=?", (task_id,))
                if removed:
                    _send("TranslateTaskUpdate")
                return task_id, row["sourcefile"], row["option"]
            with _database() as connection:
                connection.execute("UPDATE generatetasks SET status='waiting', finishtime=NULL WHERE id=?", (task_id,))
            return None
        except Exception as error:
            with _database() as connection:
                connection.execute("UPDATE generatetasks SET status='waiting', finishtime=NULL WHERE id=?", (task_id,))
            failed.add(task_id)
            logger.exception("Generate task %s failed; retained for retry", task_id)
            _send("ParseTaskFailed", ParseTaskId=task_id, Error=str(error))
        finally:
            if active_task is not None:
                parse_utilities.current_parse_tasks.remove(task_id)
            _context.task_id = None
            _context.cancel_event = None
    logger.info("Parse task worker stopped")


def handle_message(message, on_close, on_parse_task_stop=None):
    data = json.loads(message)
    if not isinstance(data, dict):
        raise ValueError("Queue message must be a JSON object")
    kind = data.get("InType")
    if kind == "Close":
        request_stop()
        on_close()
    elif kind == "ApplyConfig":
        parse_utilities.apply_config()
    elif kind == "NewParseTask":
        new_parse_task(data.get("Content"))
    elif kind == "NewTranslateTask":
        translate.wake()
    elif kind == "ParseTaskStop":
        task_id = data.get("Content", {}).get("ParseTaskId")
        if type(task_id) is not int or task_id < 1:
            raise ValueError("ParseTaskId must be a positive integer")
        if on_parse_task_stop is not None:
            on_parse_task_stop(task_id)
    elif kind == "CleanTaskCommit":
        cleanthread.commit_clean_task(data.get("Content"))
    else:
        logger.warning("Unknown queueIn message type: %r", kind)


def _shutdown_computer():
    executable = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "shutdown.exe"
    subprocess.run([executable, "/s", "/t", "0"], check=True, timeout=5,
                   creationflags=subprocess.CREATE_NO_WINDOW)


def _check_shutdown_after_tasks():
    setting = parse_utilities.shutdown_after_tasks
    with setting.get_lock():
        if setting.value not in (ShutdownAfterTasks.WAITING, ShutdownAfterTasks.ARMED) or _stopping.is_set():
            return
        try:
            with _database() as connection:
                if connection.execute(PENDING_TASKS_SQL).fetchone()["pending"]:
                    setting.value = ShutdownAfterTasks.ARMED
                    return
                if (setting.value == ShutdownAfterTasks.WAITING or parse_utilities.clean_status.cleaning
                        or parse_utilities.current_parse_tasks.snapshot()):
                    return
                # Exclude concurrent task inserts until the shutdown request has been submitted.
                connection.execute("BEGIN IMMEDIATE")
                if connection.execute(PENDING_TASKS_SQL).fetchone()["pending"] or _stopping.is_set():
                    return
                _shutdown_computer()
        except (sqlite3.Error, OSError, subprocess.SubprocessError):
            logger.exception("Could not complete automatic shutdown")
            setting.value = ShutdownAfterTasks.FAILED
        else:
            setting.value = ShutdownAfterTasks.OFF
    _send("ShutdownAfterTasksResult")


def _message_loop(on_close, on_parse_task_stop=None):
    next_shutdown_check = 0.0
    while not _stopping.is_set():
        try:
            message = parse_utilities.queueIn.get(timeout=0.2)
        except Empty:
            pass
        except (EOFError, OSError, ValueError):
            request_stop()
            on_close()
            return
        else:
            try:
                handle_message(message, on_close, on_parse_task_stop)
            except Exception:
                logger.exception("Failed to handle queueIn message")
        now = monotonic()
        if now >= next_shutdown_check:
            next_shutdown_check = now + 1.0
            _check_shutdown_after_tasks()


class WorkThreads:
    """Own the independent parsing, translation, cleanup and message executors."""

    def __init__(self, on_close):
        self.on_close = on_close
        self.tasks = None
        self.translations = None
        self.messages = None
        self.cleaning = None
        self.futures = []
        self._restart_worker = Event()

    def start(self):
        global taskleft
        if self.tasks is not None:
            raise RuntimeError("Workers already started")
        parse_utilities.configure_logging()
        logger.info("Starting work threads")
        _stopping.clear()
        self._restart_worker.clear()
        cleanthread.reset()
        taskleft = True
        translate.recover()
        self.translations = ThreadPoolExecutor(max_workers=translate.WORKERS, thread_name_prefix="translate")
        self.tasks = ThreadPoolExecutor(max_workers=1, thread_name_prefix="parse-task")
        self.messages = ThreadPoolExecutor(max_workers=1, thread_name_prefix="queue-in")
        self.cleaning = ThreadPoolExecutor(max_workers=1, thread_name_prefix="clean-task")
        self.futures = [self.tasks.submit(_task_loop, self._restart_worker), self.messages.submit(_message_loop, self.on_close, self.stop_parse_task),
                        self.cleaning.submit(cleanthread.clean_loop)]
        self.futures.extend(
            self.translations.submit(translate.worker_loop, _stopping, _send) for _ in range(translate.WORKERS)
        )

    def stop_parse_task(self, task_id: int):
        active_task = parse_utilities.current_parse_tasks.get(task_id)
        if active_task is None:
            logger.info("Stop requested for inactive task %s", task_id)
            return
        logger.info("Stopping generate task %s", task_id)
        self._restart_worker.set()
        active_task.stop.set()
        with _condition:
            _condition.notify_all()
        try:
            try:
                result = self.futures[0].result()
            finally:
                self.tasks.shutdown(wait=True)
            if result is not None:
                _, sourcefile, option = result
                with _database() as connection:
                    cached = connection.execute(
                        "SELECT id, finish FROM parsetasks WHERE sourcefile=? AND option=?",
                        (sourcefile, option),
                    ).fetchone()
                if cached is not None and not cached["finish"]:
                    if not cleanthread.clean_a_task(cached["id"], include_unfinished=True):
                        logger.error("Could not clean stopped parse task %s", task_id)
                _send("ParseTaskStopped", ParseTaskId=task_id)
        finally:
            if not _stopping.is_set():
                self._restart_worker.clear()
                self.tasks = ThreadPoolExecutor(max_workers=1, thread_name_prefix="parse-task")
                self.futures[0] = self.tasks.submit(_task_loop, self._restart_worker)

    def stop(self):
        logger.info("Stopping work threads")
        request_stop()
        try:
            for executor in (self.messages, self.tasks, self.translations, self.cleaning):
                if executor is not None:
                    executor.shutdown(wait=True, cancel_futures=True)
            for future in self.futures:
                future.result()
        finally:
            parse_utilities.close_logging()


def run_renderer(commands, queue_in, queue_out, clean_status=None, current_parse_tasks=None,
                 shutdown_after_tasks=None):
    """Pass IPC handles through Windows spawn without editing the renderer."""
    parse_utilities.queueIn = queue_in
    parse_utilities.queueOut = queue_out
    if clean_status is not None:
        parse_utilities.clean_status = clean_status
    if current_parse_tasks is not None:
        parse_utilities.current_parse_tasks = current_parse_tasks
    if shutdown_after_tasks is not None:
        parse_utilities.shutdown_after_tasks = shutdown_after_tasks
    from webviewpage import generate_window
    generate_window(commands)
