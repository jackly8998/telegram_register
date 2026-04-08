# account_pool.py
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional


@dataclass
class PooledSession:
    id: int
    telephone: str
    username: Optional[str]
    login_ip: Optional[str]
    runtime_status: str
    health_score: int
    cooldown_until: Optional[datetime]
    current_task_id: Optional[int]
    status: Optional[int]
    is_login: int
    error_count: int


class AccountPoolService:
    def __init__(self, db):
        self.db = db

    def get_idle_session(self) -> Optional[PooledSession]:
        sql = """
        SELECT
            id, telephone, username, login_ip, runtime_status,
            health_score, cooldown_until, current_task_id,
            status, is_login, error_count
        FROM telegram_sessions
        WHERE is_login = 1
          AND (status IS NULL OR status IN (1, 2))
          AND runtime_status = 'idle'
          AND (cooldown_until IS NULL OR cooldown_until < NOW())
        ORDER BY health_score DESC, error_count ASC, last_used ASC
        LIMIT 1
        """
        row = self.db.fetch_one(sql)
        if not row:
            return None
        return PooledSession(**row)

    def allocate_session(self, task_id: int) -> Optional[PooledSession]:
        session = self.get_idle_session()
        if not session:
            return None

        sql = """
        UPDATE telegram_sessions
        SET runtime_status = 'busy',
            current_task_id = %s,
            last_used = %s
        WHERE id = %s
          AND runtime_status = 'idle'
        """
        affected = self.db.execute(
            sql,
            (task_id, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), session.id),
        )
        if affected != 1:
            return None

        session.runtime_status = "busy"
        session.current_task_id = task_id
        return session

    def release_session(self, session_id: int, success: bool = True):
        sql = """
        UPDATE telegram_sessions
        SET runtime_status = 'idle',
            current_task_id = NULL,
            success_count = success_count + %s,
            fail_count = fail_count + %s
        WHERE id = %s
        """
        self.db.execute(sql, (1 if success else 0, 0 if success else 1, session_id))

    def cooldown_session(self, session_id: int, until_dt: datetime, detail: str = ""):
        old = self.db.fetch_one(
            "SELECT runtime_status, health_score, telephone FROM telegram_sessions WHERE id = %s",
            (session_id,),
        )
        self.db.execute(
            """
            UPDATE telegram_sessions
            SET runtime_status = 'cooldown',
                cooldown_until = %s,
                current_task_id = NULL,
                health_score = GREATEST(0, health_score - 10),
                fail_count = fail_count + 1,
                last_health_check = NOW()
            WHERE id = %s
            """,
            (until_dt.strftime("%Y-%m-%d %H:%M:%S"), session_id),
        )
        self.db.execute(
            """
            INSERT INTO session_health_log
            (session_id, telephone, old_runtime_status, new_runtime_status, old_health_score, new_health_score, detail)
            VALUES (%s, %s, %s, 'cooldown', %s,
                    GREATEST(0, %s - 10), %s)
            """,
            (
                session_id,
                old["telephone"],
                old["runtime_status"],
                old["health_score"],
                old["health_score"],
                detail,
            ),
        )

    def mark_dead(self, session_id: int, detail: str = ""):
        old = self.db.fetch_one(
            "SELECT runtime_status, health_score, telephone FROM telegram_sessions WHERE id = %s",
            (session_id,),
        )
        self.db.execute(
            """
            UPDATE telegram_sessions
            SET runtime_status = 'dead',
                current_task_id = NULL,
                health_score = 0,
                last_health_check = NOW()
            WHERE id = %s
            """,
            (session_id,),
        )
        self.db.execute(
            """
            INSERT INTO session_health_log
            (session_id, telephone, old_runtime_status, new_runtime_status, old_health_score, new_health_score, detail)
            VALUES (%s, %s, %s, 'dead', %s, 0, %s)
            """,
            (
                session_id,
                old["telephone"],
                old["runtime_status"],
                old["health_score"],
                detail,
            ),
        )