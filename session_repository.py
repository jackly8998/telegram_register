"""
Session repository helpers for DB writes.
"""


def update_login_ip(db_manager, *, telephone: str, proxy_host: str) -> int:
    """Update telegram_sessions.login_ip by telephone."""
    if not db_manager or not telephone:
        return 0
    return db_manager.execute_update(
        "UPDATE telegram_sessions SET login_ip = %s WHERE telephone = %s",
        (proxy_host, telephone),
    )
