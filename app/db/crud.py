"""
用户管理 CRUD 操作。
"""
from __future__ import annotations

import hashlib
import secrets
import string
from dataclasses import dataclass

from .models import get_conn, init_db

init_db()


# ── 密码 ──────────────────────────────────────────────────────────

def _hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


# ── 用户 ──────────────────────────────────────────────────────────

@dataclass
class User:
    id: int
    username: str
    is_admin: bool
    created_at: str


def register_user(username: str, password: str, invite_code: str) -> User | str:
    """
    注册新用户。
    返回 User 对象，失败时返回错误信息字符串。
    """
    with get_conn() as conn:
        # 验证邀请码
        code_row = conn.execute(
            "SELECT * FROM invite_codes WHERE code=? AND is_used=0", (invite_code,)
        ).fetchone()
        if not code_row:
            return "邀请码无效或已被使用"

        # 检查用户名唯一性
        if conn.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
            return "用户名已存在"

        pw_hash = _hash_password(password)
        conn.execute(
            "INSERT INTO users (username, password_hash, invite_code) VALUES (?,?,?)",
            (username, pw_hash, invite_code),
        )
        # 标记邀请码已使用
        conn.execute(
            "UPDATE invite_codes SET is_used=1, used_by=?, used_at=datetime('now','localtime') WHERE code=?",
            (username, invite_code),
        )
        conn.commit()

        row = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        return User(id=row["id"], username=row["username"],
                    is_admin=bool(row["is_admin"]), created_at=row["created_at"])


def login_user(username: str, password: str) -> User | str:
    """登录验证。返回 User 或错误信息。"""
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        if not row:
            return "用户名不存在"
        if row["password_hash"] != _hash_password(password):
            return "密码错误"
        return User(id=row["id"], username=row["username"],
                    is_admin=bool(row["is_admin"]), created_at=row["created_at"])


def get_all_users() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT u.id, u.username, u.is_admin, u.created_at,
                      COUNT(q.id) AS query_count,
                      COALESCE(SUM(q.tokens_in + q.tokens_out), 0) AS total_tokens
               FROM users u
               LEFT JOIN query_logs q ON q.user_id = u.id
               GROUP BY u.id ORDER BY u.created_at DESC"""
        ).fetchall()
        return [dict(r) for r in rows]


# ── 邀请码 ────────────────────────────────────────────────────────

def generate_invite_codes(created_by: str, count: int = 1) -> list[str]:
    """生成 N 个邀请码，返回码字符串列表。"""
    chars = string.ascii_uppercase + string.digits
    codes = ["".join(secrets.choice(chars) for _ in range(10)) for _ in range(count)]
    with get_conn() as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO invite_codes (code, created_by) VALUES (?,?)",
            [(c, created_by) for c in codes],
        )
        conn.commit()
    return codes


def get_invite_codes() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM invite_codes ORDER BY created_at DESC"
        ).fetchall()
        return [dict(r) for r in rows]


# ── 查询日志 ──────────────────────────────────────────────────────

def log_query(
    user_id: int,
    question: str,
    strategy: str,
    llm_provider: str,
    tokens_in: int,
    tokens_out: int,
    duration_ms: int,
    result_count: int,
):
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO query_logs
               (user_id, question, strategy, llm_provider,
                tokens_in, tokens_out, duration_ms, result_count)
               VALUES (?,?,?,?,?,?,?,?)""",
            (user_id, question, strategy, llm_provider,
             tokens_in, tokens_out, duration_ms, result_count),
        )
        conn.commit()


def get_user_logs(user_id: int, limit: int = 50) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT * FROM query_logs WHERE user_id=?
               ORDER BY created_at DESC LIMIT ?""",
            (user_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]


def get_all_logs(limit: int = 200) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT q.*, u.username FROM query_logs q
               JOIN users u ON u.id = q.user_id
               ORDER BY q.created_at DESC LIMIT ?""",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def get_token_stats() -> list[dict]:
    """各用户 token 消耗统计。"""
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT u.username,
                      COUNT(q.id) AS query_count,
                      COALESCE(SUM(q.tokens_in), 0) AS total_tokens_in,
                      COALESCE(SUM(q.tokens_out), 0) AS total_tokens_out,
                      COALESCE(SUM(q.tokens_in + q.tokens_out), 0) AS total_tokens
               FROM users u
               LEFT JOIN query_logs q ON q.user_id = u.id
               GROUP BY u.id ORDER BY total_tokens DESC"""
        ).fetchall()
        return [dict(r) for r in rows]


# ── 反馈 ─────────────────────────────────────────────────────────

def save_feedback(
    user_id: int | None,
    question: str,
    answer: str,
    strategy: str,
    rating: str,          # 'good' | 'bad'
    expected: str = "",
) -> None:
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO feedback
               (user_id, question, answer, strategy, rating, expected)
               VALUES (?,?,?,?,?,?)""",
            (user_id, question, answer[:300], strategy, rating, expected or None),
        )
        conn.commit()


def get_feedback(limit: int = 200) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT f.id, u.username, f.question, f.answer, f.strategy,
                      f.rating, f.expected, f.created_at
               FROM feedback f
               LEFT JOIN users u ON f.user_id = u.id
               ORDER BY f.created_at DESC
               LIMIT ?""",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


# ── 初始化管理员 ──────────────────────────────────────────────────

def ensure_admin(username: str = "admin", password: str = "admin123") -> None:
    """
    确保至少有一个管理员账号存在。
    首次启动时自动创建，已存在则跳过。
    """
    with get_conn() as conn:
        if conn.execute("SELECT 1 FROM users WHERE is_admin=1").fetchone():
            return
        pw_hash = _hash_password(password)
        conn.execute(
            "INSERT OR IGNORE INTO users (username, password_hash, is_admin) VALUES (?,?,1)",
            (username, pw_hash),
        )
        conn.commit()
