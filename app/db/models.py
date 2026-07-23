"""
用户管理数据库：SQLite 表结构定义与初始化。

表：
  users        — 用户账号
  invite_codes — 邀请码
  query_logs   — 查询日志（含 token 消耗）
  feedback     — 用户反馈（👍/👎 + 期待描述）
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "data" / "pharma_users.db"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    invite_code   TEXT,
    is_admin      INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS invite_codes (
    code          TEXT PRIMARY KEY,
    created_by    TEXT NOT NULL,        -- 管理员用户名
    used_by       TEXT,                 -- 使用者用户名
    used_at       TEXT,
    is_used       INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS query_logs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER NOT NULL REFERENCES users(id),
    question      TEXT NOT NULL,
    strategy      TEXT NOT NULL,
    llm_provider  TEXT NOT NULL,
    tokens_in     INTEGER NOT NULL DEFAULT 0,
    tokens_out    INTEGER NOT NULL DEFAULT 0,
    duration_ms   INTEGER NOT NULL DEFAULT 0,
    result_count  INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE INDEX IF NOT EXISTS idx_query_logs_user ON query_logs(user_id);
CREATE INDEX IF NOT EXISTS idx_query_logs_time ON query_logs(created_at);

CREATE TABLE IF NOT EXISTS feedback (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER REFERENCES users(id),
    question      TEXT NOT NULL,        -- 用户的原始问题
    answer        TEXT NOT NULL,        -- 系统实际回答（前300字）
    strategy      TEXT NOT NULL,        -- 使用的策略
    rating        TEXT NOT NULL,        -- 'good' 或 'bad'
    expected      TEXT,                 -- 用户填写的期待答案（可为空）
    created_at    TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE INDEX IF NOT EXISTS idx_feedback_rating ON feedback(rating);
CREATE INDEX IF NOT EXISTS idx_feedback_time   ON feedback(created_at);
"""


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    """建表（幂等）。"""
    with get_conn() as conn:
        conn.executescript(_SCHEMA)
