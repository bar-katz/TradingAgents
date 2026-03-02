"""Route LLM prompts through Claude Code CLI via tmux session."""
from __future__ import annotations

import logging
import os
import subprocess
import time
import uuid

logger = logging.getLogger(__name__)


class ClaudeCodeBridge:
    """Send prompts to Claude Code via ``claude -p`` in a tmux session.

    Manages a dedicated tmux session, writes prompts to temp files,
    sends commands, and polls for output.  Attach to the session with
    ``tmux attach -t tradingagents-claude`` to watch progress.
    """

    TMUX_SESSION = "tradingagents-claude"
    OUTPUT_DIR = "/tmp/tradingagents-claude"

    def __init__(
        self,
        claude_path: str = "claude",
        timeout: int = 180,
        working_dir: str | None = None,
    ):
        self._claude_path = claude_path
        self._timeout = timeout
        self._working_dir = working_dir or os.getcwd()

    def create_message(self, system: str, user_message: str) -> str:
        """Send prompt to Claude Code via tmux, return response text."""
        request_id = uuid.uuid4().hex[:12]
        os.makedirs(self.OUTPUT_DIR, exist_ok=True)

        sys_file = os.path.join(self.OUTPUT_DIR, f"sys-{request_id}.txt")
        user_file = os.path.join(self.OUTPUT_DIR, f"user-{request_id}.txt")
        out_file = os.path.join(self.OUTPUT_DIR, f"out-{request_id}.txt")
        done_file = os.path.join(self.OUTPUT_DIR, f"done-{request_id}")

        try:
            with open(sys_file, "w") as f:
                f.write(system)
            with open(user_file, "w") as f:
                f.write(user_message)

            self._ensure_session()

            cmd = (
                f"unset CLAUDECODE; "
                f"{self._claude_path} -p "
                f"--system-prompt-file {sys_file} "
                f"--output-format text "
                f"< {user_file} "
                f"> {out_file} 2>&1; "
                f"touch {done_file}"
            )

            logger.info("claude_bridge_sending request_id=%s", request_id)
            self._tmux_send(cmd)

            elapsed = 0.0
            poll_interval = 2.0
            while elapsed < self._timeout:
                time.sleep(poll_interval)
                elapsed += poll_interval
                if os.path.exists(done_file):
                    break
            else:
                raise TimeoutError(
                    f"Claude Code did not respond within {self._timeout}s "
                    f"(request_id={request_id})"
                )

            with open(out_file) as f:
                text = f.read().strip()

            if not text:
                raise RuntimeError(
                    f"Claude Code returned empty response (request_id={request_id})"
                )

            logger.info(
                "claude_bridge_received request_id=%s len=%d",
                request_id,
                len(text),
            )
            return text

        finally:
            for path in (sys_file, user_file, out_file, done_file):
                try:
                    os.remove(path)
                except FileNotFoundError:
                    pass

    def _ensure_session(self) -> None:
        """Create tmux session if it doesn't exist."""
        result = subprocess.run(
            ["tmux", "has-session", "-t", self.TMUX_SESSION],
            capture_output=True,
        )
        if result.returncode != 0:
            subprocess.run(
                [
                    "tmux", "new-session", "-d",
                    "-s", self.TMUX_SESSION,
                    "-c", self._working_dir,
                ],
                check=True,
            )
            logger.info("claude_bridge_session_created session=%s", self.TMUX_SESSION)

    def _tmux_send(self, command: str) -> None:
        """Send a command to the tmux session."""
        subprocess.run(
            ["tmux", "send-keys", "-t", self.TMUX_SESSION, command, "Enter"],
            check=True,
        )
