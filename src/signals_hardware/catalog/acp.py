"""ACP client for the local Grok harness.

The base case is ``grok agent stdio`` aimed at the local thinking model.
That session does not use the subscription model. An isolated ``GROK_HOME``
points the harness at ``SIGNALS_THINKING_BASE_URL`` (the lattice thinking
facade, default ``http://127.0.0.1:9890/v1``). The phone worker never
starts this process.

JSON-RPC 2.0 on the child's stdin and stdout, one message per line.
"""

from __future__ import annotations

import json
import os
import select
import shutil
import subprocess
import tempfile
from pathlib import Path

THINKING_MODEL = "signals-hardware-thinking"
DEFAULT_THINKING_BASE = "http://127.0.0.1:9890/v1"


class AcpError(RuntimeError):
    pass


def thinking_base_url() -> str:
    raw = os.environ.get("SIGNALS_THINKING_BASE_URL", DEFAULT_THINKING_BASE).strip()
    if not raw or any(char in raw for char in "\"'\n\r"):
        raise AcpError("SIGNALS_THINKING_BASE_URL is empty or not a single URL")
    return raw.rstrip("/")


def write_thinking_home(dest: Path, base_url: str | None = None) -> Path:
    base = base_url or thinking_base_url()
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "config.toml").write_text(
        "\n".join(
            (
                "[models]",
                f'default = "{THINKING_MODEL}"',
                "max_retries = 1",
                "",
                f"[model.{THINKING_MODEL}]",
                'model = "thinking"',
                f'base_url = "{base}"',
                'name = "Local thinking"',
                'api_key = "local"',
                'api_backend = "chat_completions"',
                "context_window = 32768",
                # 2048 ended the reply while the model was still naming systems,
                # so the JSON object never arrived.
                "max_completion_tokens = 16384",
                "",
                "[ui]",
                'permission_mode = "always-approve"',
                "",
                "[features]",
                "telemetry = false",
                "remote_fetch = false",
                "",
            )
        ),
        encoding="utf-8",
    )
    return dest


def harness_argv(agent: str = "thinking", grok_bin: str | None = None) -> list[str]:
    binary = grok_bin or os.environ.get("HARDWARE_GROK_BIN", "").strip() or shutil.which("grok") or ""
    if not binary:
        raise AcpError("grok harness is not on PATH")
    if agent == "thinking":
        return ["agent", "--always-approve", "--model", THINKING_MODEL, "stdio"]
    if agent == "grok":
        return ["agent", "--always-approve", "--model", "grok-build", "stdio"]
    raise AcpError(f"unknown ACP agent {agent}")


def _grok_bin(explicit: str | None = None) -> str:
    binary = explicit or os.environ.get("HARDWARE_GROK_BIN", "").strip() or shutil.which("grok") or ""
    if not binary:
        raise AcpError("grok harness is not on PATH")
    return binary


class AcpSession:
    """One stdio session. ``complete`` returns the agent's message text."""

    def __init__(self, argv: list[str], env: dict[str, str], cwd: str) -> None:
        self._argv = argv
        self._env = env
        self._cwd = cwd
        self._proc: subprocess.Popen[str] | None = None
        self._next_id = 0
        self._chunks: list[str] = []

    def complete(
        self,
        prompt: str,
        *,
        init_timeout: float = 120,
        prompt_timeout: float = 1800,
        filesystem: bool = False,
        rules: str | None = None,
    ) -> str:
        self._proc = subprocess.Popen(
            self._argv,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=self._env,
            cwd=self._cwd,
            text=True,
            bufsize=1,
        )
        try:
            self._request(
                "initialize",
                {
                    "protocolVersion": 1,
                    "clientCapabilities": {
                        "fs": {"readTextFile": filesystem, "writeTextFile": filesystem}
                    },
                    "clientInfo": {"name": "signals-hardware", "version": "0.1.0"},
                },
                init_timeout,
            )
            self._notify("initialized", {})
            created = self._request(
                "session/new",
                {
                    "cwd": self._cwd,
                    "mcpServers": [],
                    "_meta": {
                        "yoloMode": True,
                        "rules": rules
                        or (
                            "Do not use tools. The pages are in the prompt. "
                            "Reply with one JSON object and no other text."
                        ),
                    },
                },
                init_timeout,
            )
            session_id = str((created or {}).get("sessionId") or "")
            if not session_id:
                raise AcpError("ACP session/new returned no sessionId")
            self._chunks = []
            self._request(
                "session/prompt",
                {"sessionId": session_id, "prompt": [{"type": "text", "text": prompt}]},
                prompt_timeout,
            )
            return "".join(self._chunks).strip()
        finally:
            self.close()

    def close(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is None:
            return
        if proc.stdin:
            proc.stdin.close()
        proc.terminate()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()

    def _request(self, method: str, params: dict, timeout: float) -> dict:
        self._next_id += 1
        message_id = self._next_id
        self._write({"jsonrpc": "2.0", "id": message_id, "method": method, "params": params})
        result = self._read_until(message_id, timeout)
        if not isinstance(result, dict):
            return {}
        return result

    def _notify(self, method: str, params: dict) -> None:
        self._write({"jsonrpc": "2.0", "method": method, "params": params})

    def _write(self, payload: dict) -> None:
        proc = self._proc
        if proc is None or proc.stdin is None:
            raise AcpError("ACP harness is not running")
        proc.stdin.write(json.dumps(payload) + "\n")
        proc.stdin.flush()

    def _read_until(self, message_id: int, timeout: float) -> dict:
        proc = self._proc
        if proc is None or proc.stdout is None:
            raise AcpError("ACP harness is not running")
        import time

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            remaining = deadline - time.monotonic()
            ready, _, _ = select.select([proc.stdout], [], [], remaining)
            if not ready:
                break
            line = proc.stdout.readline()
            if line == "":
                break
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                continue
            if message.get("id") == message_id:
                if "error" in message:
                    raise AcpError(str(message["error"]))
                return message.get("result") or {}
            if message.get("method") == "session/update":
                self._take_chunk(message.get("params") or {})
        raise AcpError(f"ACP {message_id} timed out")

    def _take_chunk(self, params: dict) -> None:
        update = params.get("update") if isinstance(params.get("update"), dict) else params
        if update.get("sessionUpdate") != "agent_message_chunk":
            return
        content = update.get("content") or {}
        text = content.get("text") if isinstance(content, dict) else ""
        if text:
            self._chunks.append(str(text))


def complete_with_harness(
    prompt: str,
    *,
    prompt_timeout: float = 1800,
    cwd: str | None = None,
    filesystem: bool = False,
    rules: str | None = None,
) -> str:
    """Run one prompt on the base-case harness and return its message."""
    agent = os.environ.get("HARDWARE_ACP_AGENT", "thinking").strip().lower() or "thinking"
    binary = _grok_bin()
    argv = [binary, *harness_argv(agent, binary)]
    env = dict(os.environ)
    for key in list(env):
        if key.startswith("XAI_"):
            env.pop(key, None)
    home: str | None = None
    if agent == "thinking":
        home = tempfile.mkdtemp(prefix="signals-hardware-acp-")
        write_thinking_home(Path(home))
        env["GROK_HOME"] = home
    elif agent == "grok":
        if not (Path.home() / ".grok" / "auth.json").is_file():
            raise AcpError("subscription grok harness has no auth.json")
    else:
        raise AcpError(f"unknown ACP agent {agent}")
    try:
        return AcpSession(argv, env, cwd or os.getcwd()).complete(
            prompt,
            prompt_timeout=prompt_timeout,
            filesystem=filesystem,
            rules=rules,
        )
    finally:
        if home is not None:
            shutil.rmtree(home, ignore_errors=True)
