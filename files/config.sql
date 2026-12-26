--
-- SQLiteStudio v3.4.19 生成的文件，周五 12月 25 23:38:28 2026
--
-- 所用的文本编码：UTF-8
--
PRAGMA foreign_keys = off;
BEGIN TRANSACTION;

-- 表：AIProviders
DROP TABLE IF EXISTS AIProviders;
CREATE TABLE IF NOT EXISTS AIProviders (id INTEGER PRIMARY KEY ASC AUTOINCREMENT NOT NULL UNIQUE, name TEXT, url TEXT NOT NULL, secretkey TEXT NOT NULL);

-- 表：generatetasks
DROP TABLE IF EXISTS generatetasks;
CREATE TABLE IF NOT EXISTS generatetasks (id INTEGER PRIMARY KEY ASC AUTOINCREMENT NOT NULL, sourcefile TEXT NOT NULL, targfile TEXT NOT NULL, status TEXT NOT NULL DEFAULT waiting, starttime TEXT, finishtime TEXT, option TEXT NOT NULL DEFAULT standard, CHECK (status IN ('waiting', 'working', 'finish')), CHECK (option IN ("standard", "advanced")));

-- 表：images
DROP TABLE IF EXISTS images;
CREATE TABLE IF NOT EXISTS images (id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL UNIQUE, path TEXT NOT NULL UNIQUE, time TEXT NOT NULL, task INTEGER REFERENCES parsetasks (id));

-- 表：models
DROP TABLE IF EXISTS models;
CREATE TABLE IF NOT EXISTS models (id INTEGER PRIMARY KEY ASC AUTOINCREMENT UNIQUE NOT NULL, name TEXT NOT NULL, providerid INTEGER REFERENCES AIProviders (id) NOT NULL, interface TEXT DEFAULT OpenAI NOT NULL, CHECK (interface IN ('OpenAI', 'Anthropic', 'Gemini')));

-- 表：parsetasks
DROP TABLE IF EXISTS parsetasks;
CREATE TABLE IF NOT EXISTS parsetasks (id INTEGER PRIMARY KEY ASC AUTOINCREMENT UNIQUE NOT NULL, sourcefile TEXT NOT NULL UNIQUE, targfile TEXT NOT NULL, finish INTEGER DEFAULT (0) NOT NULL, finish_time TEXT, option TEXT NOT NULL DEFAULT standard, last_use_time TEXT, CHECK (finish IN (0, 1)), CHECK (option IN ("standard", "advanced")));

-- 表：settings
DROP TABLE IF EXISTS settings;
CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY ASC AUTOINCREMENT NOT NULL, storage_dir TEXT, confirmed_time TEXT NOT NULL, option TEXT NOT NULL DEFAULT standard, mineru_dir TEXT, auto_clean_day INTEGER DEFAULT (15), CHECK (option IN ("standard", "advanced")));
INSERT INTO settings (id, storage_dir, confirmed_time, option, mineru_dir, auto_clean_day) VALUES (1, 'H:\pdfparser\devdatas', '2026-12-24T15:05:07', 'standard', 'C:\Users\k7805\.mineru', 15);

-- 表：translatetasks
DROP TABLE IF EXISTS translatetasks;
CREATE TABLE IF NOT EXISTS translatetasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
    sourcefile TEXT NOT NULL,
    targfile TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'unparsed' CHECK (status IN ('unparsed', 'waiting', 'doing', 'done')),
    starttime TEXT NOT NULL DEFAULT '',
    finishtime TEXT NOT NULL DEFAULT '',
    option TEXT DEFAULT 'BOTH' CHECK (option IN ('BOTH', 'TRANSLATEONLY')),
    relatedparsetaskid INTEGER REFERENCES generatetasks (id) ON DELETE SET NULL,
    targlanguage TEXT NOT NULL DEFAULT '简体中文',
    config TEXT NOT NULL DEFAULT '{}',
    progress REAL NOT NULL DEFAULT 0,
    stage TEXT NOT NULL DEFAULT '',
    error TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS translation_queue ON translatetasks (status, id);
CREATE INDEX IF NOT EXISTS translation_source ON translatetasks (relatedparsetaskid);

-- 索引：createtime
DROP INDEX IF EXISTS createtime;
CREATE INDEX IF NOT EXISTS createtime ON images (time ASC);

-- 索引：findold
DROP INDEX IF EXISTS findold;
CREATE INDEX IF NOT EXISTS findold ON parsetasks (last_use_time ASC);

-- 索引：finishlist
DROP INDEX IF EXISTS finishlist;
CREATE INDEX IF NOT EXISTS finishlist ON generatetasks (status, id DESC) WHERE status = 'finish';

-- 索引：iffinish
DROP INDEX IF EXISTS iffinish;
CREATE INDEX IF NOT EXISTS iffinish ON parsetasks (sourcefile, finish);

-- 索引：imgpath
DROP INDEX IF EXISTS imgpath;
CREATE INDEX IF NOT EXISTS imgpath ON images (path);

-- 索引：latest_config
DROP INDEX IF EXISTS latest_config;
CREATE INDEX IF NOT EXISTS latest_config ON settings (id DESC);

-- 索引：parsetasks_targfile
DROP INDEX IF EXISTS parsetasks_targfile;
CREATE INDEX IF NOT EXISTS parsetasks_targfile ON parsetasks (targfile);

-- 索引：refertask
DROP INDEX IF EXISTS refertask;
CREATE INDEX IF NOT EXISTS refertask ON images (task ASC);

-- 索引：taskleft
DROP INDEX IF EXISTS taskleft;
CREATE INDEX IF NOT EXISTS taskleft ON generatetasks (id ASC) WHERE status = 'waiting';

-- 索引：time
DROP INDEX IF EXISTS time;
CREATE INDEX IF NOT EXISTS time ON parsetasks (finish_time DESC, finish);

COMMIT TRANSACTION;
PRAGMA foreign_keys = on;
