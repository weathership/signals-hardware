"""Share codes. The stored form is a salt and a hash. The code is not kept."""

from __future__ import annotations

import hashlib
import hmac
import os


def issue_code(code: str) -> tuple[bytes, bytes]:
    salt = os.urandom(16)
    digest = hashlib.scrypt(code.encode(), salt=salt, n=2**14, r=8, p=1)
    return salt, digest


def code_matches(code: str, salt: bytes, digest: bytes) -> bool:
    check = hashlib.scrypt(code.encode(), salt=salt, n=2**14, r=8, p=1)
    return hmac.compare_digest(check, digest)
