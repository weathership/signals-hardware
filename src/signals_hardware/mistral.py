"""Ephemeral copy edit. Sizing and the handoff packet never call this.

A missing key skips the call. A timeout or an HTTP error is returned as text
on the profile and does not change the selected offers or the power total.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

_URL = "https://api.mistral.ai/v1/chat/completions"
_TIMEOUT_S = 8


def paraphrase(summary: str) -> str:
    key = (os.environ.get("MISTRAL_API_KEY") or "").strip()
    if not key or not summary.strip():
        return ""
    try:
        return _post(summary, key)
    except (OSError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        return f"Mistral did not rewrite the summary: {exc}"


def _post(summary: str, key: str) -> str:
    payload = {
        "model": "mistral-small-latest",
        "messages": [
            {
                "role": "user",
                "content": "Rewrite this hardware summary in two sentences. Do not add numbers. " + summary,
            }
        ],
        "max_tokens": 120,
    }
    request = urllib.request.Request(
        _URL,
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=_TIMEOUT_S) as response:
        body = json.loads(response.read().decode())
    return str(body["choices"][0]["message"]["content"]).strip()
