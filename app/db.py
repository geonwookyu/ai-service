"""SQLite 저장소 (RDB). (C7 / 예시 작성: 백엔드)

별도 DB 서버 없이 app.db 파일 하나로 동작합니다.
  plans        구매 계획(보고서 포함)과 상태: pending → approved / rejected
  approvals    누가 언제 승인·반려했는지
  llm_log      LLM 호출마다 토큰·비용·시간 (요청 1건당 비용, A3)
  model_events 재학습 결과 (S6)
  api_log      모든 API 호출 기록 (기획서 12쪽 "모든 호출과 승인 이력 기록")
시세 데이터는 MVP에서 CSV 파일(data/processed)로 둡니다.
"""
import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime

from app.config import DB_PATH


@contextmanager
def _conn():
    new = not DB_PATH.exists()
    # sqlite3의 with 블록은 트랜잭션만 마치므로 연결도 명시적으로 닫는다.
    with closing(sqlite3.connect(DB_PATH)) as conn, conn:
        conn.row_factory = sqlite3.Row
        if new:
            _create(conn)
        yield conn


def init_db():
    with _conn() as c:
        _create(c)


def _create(c):
    if True:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS plans (
                id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT, base_week TEXT,
                payload TEXT, status TEXT);
            CREATE TABLE IF NOT EXISTS approvals (
                id INTEGER PRIMARY KEY AUTOINCREMENT, plan_id INTEGER, decision TEXT,
                approver TEXT, comment TEXT, decided_at TEXT);
            CREATE TABLE IF NOT EXISTS llm_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, purpose TEXT, provider TEXT, model TEXT,
                input_tokens INTEGER, output_tokens INTEGER, cost_won REAL, latency_ms INTEGER, ok INTEGER);
            CREATE TABLE IF NOT EXISTS model_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, base_week TEXT, old_version TEXT, old_wape REAL,
                new_version TEXT, new_wape REAL, adopted INTEGER);
            CREATE TABLE IF NOT EXISTS api_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, method TEXT, path TEXT, status INTEGER, ms INTEGER);
            """
        )


def now():
    return datetime.now().isoformat(timespec="seconds")


def save_plan(base_week: str, payload: dict) -> int:
    with _conn() as c:
        cur = c.execute("INSERT INTO plans (created_at, base_week, payload, status) VALUES (?, ?, ?, 'pending')",
                        (now(), base_week, json.dumps(payload, ensure_ascii=False)))
        return cur.lastrowid


def get_plan(pid: int):
    with _conn() as c:
        row = c.execute("SELECT * FROM plans WHERE id = ?", (pid,)).fetchone()
        return dict(row) if row else None


def saved_report(pid: int):
    with _conn() as c:
        row = c.execute(
            "SELECT p.payload, p.status, p.created_at, a.approver, a.decided_at "
            "FROM plans p LEFT JOIN approvals a ON a.plan_id=p.id WHERE p.id=?", (pid,)
        ).fetchone()
    if not row:
        return None
    data = dict(row)
    return {**json.loads(data.pop("payload")), **data, "plan_id": pid}


def decide(pid: int, decision: str, approver: str, comment: str):
    with _conn() as c:
        updated = c.execute("UPDATE plans SET status = ? WHERE id = ? AND status = 'pending'", (decision, pid))
        if not updated.rowcount:
            return False
        c.execute("INSERT INTO approvals (plan_id, decision, approver, comment, decided_at) VALUES (?, ?, ?, ?, ?)",
                  (pid, decision, approver, comment, now()))
        return True


def history(limit: int = 20):
    with _conn() as c:
        rows = c.execute(
            "SELECT p.id plan_id, p.created_at, p.base_week, p.status, a.approver, a.comment, a.decided_at "
            "FROM plans p LEFT JOIN approvals a ON a.plan_id = p.id ORDER BY p.id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]


def log_llm(**kw):
    with _conn() as c:
        c.execute("INSERT INTO llm_log (ts, purpose, provider, model, input_tokens, output_tokens, cost_won, latency_ms, ok) "
                  "VALUES (:ts, :purpose, :provider, :model, :input_tokens, :output_tokens, :cost_won, :latency_ms, :ok)",
                  {"ts": now(), **kw})


def cost_summary():
    """요청 1건당 평균 비용 (A3 평가용)."""
    with _conn() as c:
        row = c.execute("SELECT COUNT(*) n, AVG(cost_won) avg_cost, AVG(input_tokens) avg_in, AVG(output_tokens) avg_out, "
                        "AVG(latency_ms) avg_ms FROM llm_log WHERE ok = 1").fetchone()
        return dict(row)


def log_model_event(r: dict):
    with _conn() as c:
        c.execute("INSERT INTO model_events (ts, base_week, old_version, old_wape, new_version, new_wape, adopted) "
                  "VALUES (?, ?, ?, ?, ?, ?, ?)", (now(), r["base_week"], r["old_version"], r["old_wape"],
                                                   r["new_version"], r["new_wape"], int(r["adopted"])))


def model_events(limit: int = 10):
    with _conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM model_events ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]


def log_api(method: str, path: str, status: int, ms: int):
    with _conn() as c:
        c.execute("INSERT INTO api_log (ts, method, path, status, ms) VALUES (?, ?, ?, ?, ?)", (now(), method, path, status, ms))
