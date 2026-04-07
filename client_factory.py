"""
Telegram client factory.
Centralizes client creation and proxy wiring to avoid duplicated logic.
"""

from pathlib import Path
from typing import Callable, Optional, Tuple, Any

from telethon import TelegramClient


def create_telegram_client(
    *,
    session_path: Path,
    session_id: str,
    api_id: str,
    api_hash: str,
    enable_proxy: bool,
    retry_attempts: int,
    connection_timeout: int,
    retry_delay: int,
    proxy_getter: Optional[Callable[[str], Any]] = None,
    proxy_lookup_id: Optional[str] = None,
    logger=None,
    on_proxy_status: Optional[Callable[[str], None]] = None,
) -> Tuple[TelegramClient, Any]:
    """Build a TelegramClient and return (client, resolved_proxy)."""
    proxy = None
    lookup_id = proxy_lookup_id or session_id
    if enable_proxy and proxy_getter:
        try:
            proxy = proxy_getter(lookup_id)
        except Exception:
            proxy = None

    if proxy:
        if isinstance(proxy, dict):
            proxy_info = f"{proxy.get('addr', 'unknown')}:{proxy.get('port', 'unknown')}"
            if logger:
                logger.info(f"Session {session_id} 使用MTProto代理: {proxy_info}")
            if on_proxy_status:
                on_proxy_status(f"🔗 Session {session_id} 使用MTProto代理: {proxy_info}")
        else:
            proxy_info = f"{proxy[1]}:{proxy[2]}"
            if logger:
                logger.info(f"Session {session_id} 使用代理: {proxy_info}")
            if on_proxy_status:
                on_proxy_status(f"🔗 Session {session_id} 使用代理: {proxy_info}")
    else:
        if enable_proxy:
            if logger:
                logger.warning(f"Session {session_id} 未分配到代理")
            if on_proxy_status:
                on_proxy_status(f"⚠️  Session {session_id} 未分配到代理")

    if proxy and isinstance(proxy, dict) and "connection" in proxy and "proxy" in proxy:
        client = TelegramClient(
            str(session_path),
            int(api_id),
            api_hash,
            connection=proxy["connection"],
            proxy=proxy["proxy"],
            connection_retries=retry_attempts,
            timeout=connection_timeout,
            request_retries=retry_attempts,
            retry_delay=retry_delay,
        )
    else:
        client = TelegramClient(
            str(session_path),
            int(api_id),
            api_hash,
            connection_retries=retry_attempts,
            timeout=connection_timeout,
            request_retries=retry_attempts,
            retry_delay=retry_delay,
            proxy=proxy,
        )

    if proxy and isinstance(proxy, dict) and "proxy_type" not in proxy and "connection" not in proxy:
        client.set_proxy(proxy)

    return client, proxy
