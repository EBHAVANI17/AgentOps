"""The caller's IP address, as far as it can be trusted.

X-Forwarded-For is a list that each proxy appends to: "client, proxy1, proxy2". Anything a
client sends is at the LEFT, so the left-most value can't be trusted. Only the entries added by
our own proxies, counted from the RIGHT, can.

AGENTOPS_TRUSTED_PROXY_HOPS says how many proxies in front of the app append to the header:

* 0 (default): ignore X-Forwarded-For; use the socket peer.
* 1: one proxy (Render, Fly, a single load balancer). The right-most entry is the client.
* N: take the N-th entry from the right.

If the header has fewer entries than that, the socket peer is used.
"""

from __future__ import annotations

import os

from starlette.requests import Request


def trusted_hops() -> int:
    try:
        return max(0, min(10, int(os.getenv("AGENTOPS_TRUSTED_PROXY_HOPS", "0"))))
    except ValueError:
        return 0


def client_ip(request: Request) -> str:
    peer = request.client.host if request.client else "unknown"
    hops = trusted_hops()
    if hops == 0:
        return peer
    raw = request.headers.get("x-forwarded-for") or ""
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    if len(parts) < hops:
        return peer
    value = parts[-hops]
    # Keep keys short and printable even if a proxy is misconfigured.
    return value[:64] if value else peer
