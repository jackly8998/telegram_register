"""
Proxy helper utilities.
"""

from typing import Any


def get_proxy_host(proxy: Any) -> str:
    """Extract host from proxy object in supported formats."""
    if not proxy:
        return "127.0.0.1"

    if isinstance(proxy, dict):
        if "proxy" in proxy and isinstance(proxy["proxy"], (tuple, list)) and len(proxy["proxy"]) >= 2:
            return proxy["proxy"][0]
        return proxy.get("host") or proxy.get("addr") or "127.0.0.1"

    if isinstance(proxy, (tuple, list)) and len(proxy) >= 3:
        return proxy[1]

    return "127.0.0.1"
