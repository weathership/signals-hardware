"""Edge gate for the zcfg worker. Warp Access first, then the share code.

The worker in workers/zcfg repeats these two checks. A request with no
Cf-Access-Jwt-Assertion is refused before the code is considered.
"""

from __future__ import annotations

from signals_hardware.share import code_matches


def allow(header: str | None, code: str, salt: bytes | None, digest: bytes | None) -> bool:
    if not (header or "").strip():
        return False
    if salt is None or digest is None or not code:
        return False
    return code_matches(code, salt, digest)
