"""SQLite 저장소: 구매 제안, 승인 이력, LLM 사용 로그. (담당: 백엔드 / 직접 작성)

별도 DB 서버 없이 app.db 파일 하나로 동작합니다.
"""
import json
import sqlite3
from datetime import datetime

from app.config import DB_PATH


def _conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with _conn() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS proposals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT,
                payload TEXT,          -- 제안 내용 전체(JSON)
                status TEXT            -- pending | approved | rejected
            );
            CREATE TABLE IF NOT EXISTS approvals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                proposal_id INTEGER,
                decision TEXT,         -- approved | rejected
                approver TEXT,
                comment TEXT,
                decided_at TEXT
            );
            CREATE TABLE IF NOT EXISTS llm_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts TEXT,
                purpose TEXT,          -- 어떤 기능에서 불렀는지 (F2 보고서, F3 답변 등)
                provider TEXT,
                model TEXT,
                input_tokens INTEGER,
                output_tokens INTEGER,
                cost_won REAL,
                latency_ms INTEGER,
                ok INTEGER
            );
            """
        )


def now():
    return datetime.now().isoformat(timespec="seconds")


def save_proposal(payload: dict) -> int:
    with _conn() as c:
        cur = c.execute(
            "INSERT INTO proposals (created_at, payload, status) VALUES (?, ?, 'pending')",
            (now(), json.dumps(payload, ensure_ascii=False)),
        )
        return cur.lastrowid


def get_proposal(pid: int):
    with _conn() as c:
        row = c.execute("SELECT * FROM proposals WHERE id = ?", (pid,)).fetchone()
        return dict(row) if row else None


def decide(pid: int, decision: str, approver: str, comment: str):
    with _conn() as c:
        c.execute("UPDATE proposals SET status = ? WHERE id = ?", (decision, pid))
        c.execute(
            "INSERT INTO approvals (proposal_id, decision, approver, comment, decided_at) VALUES (?, ?, ?, ?, ?)",
            (pid, decision, approver, comment, now()),
        )


def history(limit: int = 20):
    with _conn() as c:
        rows = c.execute(
            "SELECT p.id, p.created_at, p.status, a.approver, a.decided_at "
            "FROM proposals p LEFT JOIN approvals a ON a.proposal_id = p.id "
            "ORDER BY p.id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def log_llm(**kw):
    with _conn() as c:
        c.execute(
            "INSERT INTO llm_log (ts, purpose, provider, model, input_tokens, output_tokens, cost_won, latency_ms, ok) "
            "VALUES (:ts, :purpose, :provider, :model, :input_tokens, :output_tokens, :cost_won, :latency_ms, :ok)",
            {"ts": now(), **kw},
        )


def cost_summary():
    """요청 1건당 평균 비용 (A3 평가용)."""
    with _conn() as c:
        row = c.execute(
            "SELECT COUNT(*) n, AVG(cost_won) avg_cost, AVG(input_tokens) avg_in, AVG(output_tokens) avg_out, "
            "AVG(latency_ms) avg_ms FROM llm_log WHERE ok = 1"
        ).fetchone()
        return dict(row)
