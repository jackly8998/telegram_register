# task_worker.py
from __future__ import annotations

import time
from datetime import datetime, timedelta

from account_pool import AccountPoolService
from task_repository import TaskRepository
from structured_logging import get_logger

logger = get_logger(__name__)


class RetryableTaskError(Exception):
    pass


class CooldownTaskError(Exception):
    def __init__(self, message: str, seconds: int = 3600):
        super().__init__(message)
        self.seconds = seconds


class FatalTaskError(Exception):
    pass


class TaskWorker:
    def __init__(self, db, handlers: dict[str, callable]):
        self.db = db
        self.handlers = handlers
        self.pool = AccountPoolService(db)
        self.tasks = TaskRepository(db)

    def process_once(self) -> bool:
        task = self.tasks.get_pending_task()
        if not task:
            return False

        task_id = task["id"]
        task_type = task["task_type"]
        payload = self.db.from_json(task["payload"]) if task.get("payload") else {}

        session = self.pool.allocate_session(task_id)
        if not session:
            logger.info("no idle session available", extra={"task_id": task_id})
            return False

        self.tasks.mark_running(task_id, account_id=session.id)

        try:
            handler = self.handlers.get(task_type)
            if not handler:
                raise FatalTaskError(f"unsupported task_type={task_type}")

            handler(session=session, payload=payload)

            self.tasks.mark_success(task_id)
            self.pool.release_session(session.id, success=True)
            logger.info("task success", extra={"task_id": task_id, "session_id": session.id})
            return True

        except CooldownTaskError as exc:
            self.tasks.reschedule(task_id, delay_seconds=exc.seconds, error_message=str(exc))
            self.pool.cooldown_session(
                session.id,
                until_dt=datetime.now() + timedelta(seconds=exc.seconds),
                detail=str(exc),
            )
            logger.warning("task cooldown", extra={"task_id": task_id, "session_id": session.id, "error": str(exc)})
            return False

        except RetryableTaskError as exc:
            self.tasks.reschedule(task_id, delay_seconds=300, error_message=str(exc))
            self.pool.release_session(session.id, success=False)
            logger.warning("task retry", extra={"task_id": task_id, "session_id": session.id, "error": str(exc)})
            return False

        except FatalTaskError as exc:
            self.tasks.mark_failed(task_id, str(exc))
            self.pool.mark_dead(session.id, detail=str(exc))
            logger.error("task fatal", extra={"task_id": task_id, "session_id": session.id, "error": str(exc)})
            return False

        except Exception as exc:
            self.tasks.mark_failed(task_id, str(exc))
            self.pool.release_session(session.id, success=False)
            logger.exception("task unknown error", extra={"task_id": task_id, "session_id": session.id})
            return False


def run_worker_forever(db, handlers: dict[str, callable], idle_sleep: int = 3):
    worker = TaskWorker(db, handlers)
    while True:
        processed = worker.process_once()
        if not processed:
            time.sleep(idle_sleep)