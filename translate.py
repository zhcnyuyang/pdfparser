"""Queue and run one document per translation worker."""
from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Condition, Event

import parse_utilities
from parse_utilities import database

FORMATS = {".md", ".docx", ".epub"}
LANGUAGES = {"简体中文", "繁體中文", "English"}
STAGES = ("preread", "translate", "proof", "final")
WORKERS = 4
_condition = Condition()
logger = logging.getLogger("workthread.translate")


def model_ids(config: dict) -> set[int]:
    if not isinstance(config, dict) or not isinstance(config.get("model"), dict):
        raise ValueError("请选择翻译模型。")
    model = config["model"]
    if config.get("mode") == "standard":
        selections = [model]
    elif config.get("mode") == "advanced":
        selections = [model.get(key) for key in STAGES]
    else:
        raise ValueError("请选择标准或增强翻译模式。")
    ids = set()
    for choice in selections:
        if not isinstance(choice, dict) or type(choice.get("modelid")) is not int or choice["modelid"] < 1:
            raise ValueError("请为每个翻译环节选择模型。")
        if choice.get("effort") not in ("", "default", "none", "minimal", "low", "medium", "high", "xhigh"):
            raise ValueError("模型强度无效。")
        ids.add(choice["modelid"])
    return ids


def load_models(connection, ids: set[int]) -> dict[int, dict]:
    rows = connection.execute(
        "SELECT m.*, p.url, p.secretkey FROM models m JOIN AIProviders p ON p.id = m.providerid "
        f"WHERE m.id IN ({','.join('?' for _ in ids)})", tuple(ids),
    )
    models = {row["id"]: dict(row) for row in rows}
    if models.keys() != ids:
        raise ValueError("所选模型已被删除，请重新选择。")
    return models


def check_paths(source: Path, target: Path) -> None:
    if source.suffix.lower() not in FORMATS or source.suffix.lower() != target.suffix.lower():
        raise ValueError("翻译支持 Markdown、DOCX、EPUB，译文与原文格式须一致。")
    if source.resolve() == target.resolve():
        raise ValueError("翻译目标文件与原文路径相同。")


def check_output(connection, path: Path, *, parse_id: int | None = None) -> None:
    row = connection.execute(
        "SELECT 1 FROM translatetasks WHERE status != 'done' AND "
        "(targfile = ? COLLATE NOCASE OR (sourcefile = ? COLLATE NOCASE AND "
        "(? IS NULL OR relatedparsetaskid IS NOT ?))) LIMIT 1",
        (str(path), str(path), parse_id, parse_id),
    ).fetchone()
    if row:
        raise ValueError(f"未完成的翻译任务正在使用此路径 {path}")


def enqueue(connection, task: dict, new_parses: list[dict]) -> None:
    related = task.get("relatedparsetaskid")
    if task.get("parseIndex") is not None:
        index = task["parseIndex"]
        if related is not None or type(index) is not int or not 0 <= index < len(new_parses):
            raise ValueError("关联的解析任务无效。")
        related = new_parses[index]["id"]
    source = Path(task["sourcefile"])
    target = Path(task["targetfile"])
    status = "waiting"
    if related is not None:
        row = connection.execute("SELECT targfile, status FROM generatetasks WHERE id=?", (related,)).fetchone()
        if not row:
            raise ValueError("关联的解析任务已不存在。")
        source = Path(row["targfile"])
        if row["status"] != "finish":
            status = "unparsed"
    check_paths(source, target)
    if status == "waiting" and not source.is_file():
        raise ValueError(f"找不到翻译源文件 {source}")
    check_output(connection, target)
    if connection.execute(
        "SELECT 1 FROM generatetasks WHERE status != 'finish' AND id IS NOT ? "
        "AND targfile COLLATE NOCASE IN (?, ?) "
        "UNION ALL SELECT 1 FROM translatetasks WHERE status != 'done' AND targfile = ? COLLATE NOCASE",
        (related, str(target), str(source), str(source)),
    ).fetchone():
        raise ValueError(f"另一个任务正在使用此输出路径 {target}")
    language = task.get("targlanguage", "简体中文")
    if language not in LANGUAGES or task["option"] not in ("BOTH", "TRANSLATEONLY"):
        raise ValueError("目标语言或译文排版选项无效。")
    config = task["config"]
    load_models(connection, model_ids(config))
    connection.execute(
        "INSERT INTO translatetasks (sourcefile, targfile, status, option, relatedparsetaskid, targlanguage, config) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (str(source), str(target), status, task["option"], related, language, json.dumps(config)),
    )


def wake() -> None:
    with _condition:
        _condition.notify_all()


def recover() -> None:
    with database() as connection:
        connection.execute("UPDATE translatetasks SET status='waiting', progress=0, stage='' WHERE status='doing'")
        connection.execute("""
            UPDATE translatetasks AS t SET sourcefile=g.targfile,
                status=CASE WHEN g.status='finish' THEN 'waiting' ELSE 'unparsed' END
            FROM generatetasks AS g WHERE g.id=t.relatedparsetaskid AND t.status IN ('unparsed','waiting')
        """)
        connection.execute("""
            UPDATE translatetasks SET status='waiting', error='关联的解析任务不存在，请重新创建翻译任务。'
            WHERE status='unparsed' AND relatedparsetaskid IS NULL
        """)
        connection.execute("""
            UPDATE translatetasks SET error='旧任务缺少翻译配置，请重新创建翻译任务。'
            WHERE status='waiting' AND config='{}'
        """)


def _now():
    return datetime.now().isoformat(sep=" ", timespec="seconds")


def _claim():
    with database() as connection:
        return connection.execute("""
            UPDATE translatetasks SET status='doing', starttime=?, progress=0, stage='提取文档'
            WHERE id=(SELECT id FROM translatetasks WHERE status='waiting' AND error='' ORDER BY id LIMIT 1)
            RETURNING *
        """, (_now(),)).fetchone()


class _Stopping(Exception):
    pass


def _checkpoint_path(task_id: int) -> Path:
    return parse_utilities.DATABASE_FILE.parent / "translations" / f"{task_id}.sqlite3"


def clear_checkpoint(task_id: int) -> None:
    try:
        _checkpoint_path(task_id).unlink(missing_ok=True)
    except OSError:
        logger.warning("Cannot remove checkpoint for translation %s", task_id)


def _run(task, stop: Event, send) -> None:
    from parsers import parser_for
    from langchain import translate_segments

    task_id = task["id"]
    source, target = Path(task["sourcefile"]), Path(task["targfile"])
    check_paths(source, target)
    config = json.loads(task["config"])
    with database() as connection:
        models = load_models(connection, model_ids(config))
    previous = None

    def progress(done: int, total: int, stage: str) -> None:
        nonlocal previous
        if stop.is_set():
            raise _Stopping()
        fraction = min(0.99, round(done / max(total, 1), 2))
        if previous == (fraction, stage):
            return
        previous = (fraction, stage)
        with database() as connection:
            connection.execute("UPDATE translatetasks SET progress=?, stage=? WHERE id=?", (fraction, stage, task_id))
        send("TranslateTaskProgress", id=task_id, progress=fraction, stage=stage)

    parser = parser_for(source)
    segments = parser.extract()
    language = task["targlanguage"]
    if language in ("Chinese", "繁体中文"):
        language = "简体中文" if language == "Chinese" else "繁體中文"
    translations = translate_segments(
        segments, language, config, models, progress, checkpoint=_checkpoint_path(task_id),
    )
    if len(translations) != len(segments):
        raise ValueError("译文段落数与原文不匹配。")
    progress(1, 1, "生成译文")
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=target.parent, suffix=target.suffix, delete=False) as output:
        temporary = Path(output.name)
    try:
        parser.write(temporary, translations, task["option"] == "BOTH")
        if stop.is_set():
            raise _Stopping()
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


def worker_loop(stop: Event, send) -> None:
    while not stop.is_set():
        with _condition:
            if stop.is_set():
                return
            task = _claim()
            if task is None:
                _condition.wait()
                continue
        task_id = task["id"]
        send("TranslateTaskUpdate", id=task_id)
        try:
            _run(task, stop, send)
        except Exception as error:
            message = "" if isinstance(error, _Stopping) else str(error) or "翻译失败"
            if message:
                logger.error("Translation task %s failed: %s", task_id, message)
            with database() as connection:
                connection.execute(
                    "UPDATE translatetasks SET status='waiting', error=?, stage='', progress=0 WHERE id=?",
                    (message, task_id),
                )
            send("TranslateTaskUpdate", id=task_id)
        else:
            with database() as connection:
                connection.execute(
                    "UPDATE translatetasks SET status='done', finishtime=?, progress=1, stage='' WHERE id=?",
                    (_now(), task_id),
                )
            clear_checkpoint(task_id)
            send("TranslateTaskFinish", id=task_id)
