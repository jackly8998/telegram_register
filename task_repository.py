# task_repository.py
from __future__ import annotations

from typing import Any, Optional


class TaskRepository:
    def __init__(self, db):
        self.db = db

    def create_task(self, task_type: str, payload: dict | None = None, priority: int = 100) -> int:
        sql = """
        INSERT INTO task_queue (task_type, payload, priority)
        VALUES (%s, %s, %s)
        """
        return self.db.insert(sql, (task_type, self.db.to_json(payload or {}), priority))

    def get_pending_task(self) -> Optional[dict[str, Any]]:
        sql = """
        SELECT *
        FROM task_queue
        WHERE status = 'pending'
          AND scheduled_at <= NOW()
        ORDER BY priority ASC, id ASC
        LIMIT 1
        """
        return self.db.fetch_one(sql)

    def mark_running(self, task_id: int, account_id: int | None = None):
        sql = """
        UPDATE task_queue
        SET status = 'running',
            account_id = %s,
            started_at = NOW()
        WHERE id = %s
        """
        self.db.execute(sql, (account_id, task_id))

    def mark_success(self, task_id: int):
        sql = """
        UPDATE task_queue
        SET status = 'success',
            finished_at = NOW(),
            error_message = NULL
        WHERE id = %s
        """
        self.db.execute(sql, (task_id,))

    def mark_failed(self, task_id: int, error_message: str):
        sql = """
        UPDATE task_queue
        SET status = 'failed',
            retry_count = retry_count + 1,
            finished_at = NOW(),
            error_message = %s
        WHERE id = %s
        """
        self.db.execute(sql, (error_message[:5000], task_id))

    def reschedule(self, task_id: int, delay_seconds: int, error_message: str = ""):
        sql = """
        UPDATE task_queue
        SET status = 'pending',
            retry_count = retry_count + 1,
            scheduled_at = DATE_ADD(NOW(), INTERVAL %s SECOND),
            error_message = %s,
            started_at = NULL,
            finished_at = NULL
        WHERE id = %s
        """
        self.db.execute(sql, (delay_seconds, error_message[:5000], task_id))