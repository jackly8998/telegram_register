# task_handlers.py
from __future__ import annotations

from task_worker import RetryableTaskError, CooldownTaskError, FatalTaskError


def handle_session_health(session, payload):
    # 这里接你现有 session_manager / client_factory 的轻量探活
    # 例如：连接、get_me、读取自身状态
    # 只做状态检查，不做批量动作
    return True


def handle_session_login_check(session, payload):
    # 这里接 auth_service / session_manager 的登录态检查
    # 如果 session 文件丢失、授权过期，可抛 FatalTaskError
    return True


HANDLERS = {
    "session_health": handle_session_health,
    "session_login_check": handle_session_login_check,
}