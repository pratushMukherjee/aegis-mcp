"""FastAPI AI Gateway exposing /chat, /health, /tools, /mcp endpoints.

The concrete FastAPI ``app`` lives in ``aegis.gateway.app``. It is not
re-exported here to avoid import cycles with ``aegis.agents`` (which the
gateway depends on). Import directly from ``aegis.gateway.app``.
"""
