--
-- SQLiteStudio v3.4.19 生成的文件，周日 10月 4 11:55:26 2026
--
-- 所用的文本编码：UTF-8
--
PRAGMA foreign_keys = off;
BEGIN TRANSACTION;

-- 表：generatetasks
DROP TABLE IF EXISTS generatetasks;
CREATE TABLE IF NOT EXISTS generatetasks (id INTEGER PRIMARY KEY ASC AUTOINCREMENT NOT NULL, sourcefile TEXT NOT NULL, targfile TEXT NOT NULL UNIQUE, status TEXT NOT NULL DEFAULT waiting, starttime TEXT NOT NULL, finishtime TEXT, CHECK (status IN ('waiting', 'working', 'finish')));

-- 表：parsetasks
DROP TABLE IF EXISTS parsetasks;
CREATE TABLE IF NOT EXISTS parsetasks (id INTEGER PRIMARY KEY ASC AUTOINCREMENT UNIQUE NOT NULL, sourcefile TEXT NOT NULL UNIQUE, targfile TEXT NOT NULL UNIQUE, finish INTEGER DEFAULT (0) NOT NULL, finish_time TEXT, CHECK (finish IN (0, 1)));

-- 索引：iffinish
DROP INDEX IF EXISTS iffinish;
CREATE INDEX IF NOT EXISTS iffinish ON parsetasks (sourcefile, finish);

-- 索引：time
DROP INDEX IF EXISTS time;
CREATE INDEX IF NOT EXISTS time ON parsetasks (finish_time ASC, finish);

COMMIT TRANSACTION;
PRAGMA foreign_keys = on;
