# start_task_worker.py
from database_manager import DatabaseManager, get_connection
from task_handlers import HANDLERS
from task_worker import run_worker_forever


def main():
    conn = get_connection()
    db = DatabaseManager(conn)
    run_worker_forever(db=db, handlers=HANDLERS, idle_sleep=3)


if __name__ == "__main__":
    main()