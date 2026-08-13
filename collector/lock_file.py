"""
LockFile: prevents two agent instances running simultaneously.
Creates a PID lock file on startup, removes it on clean exit.
Raises RuntimeError if another instance is already running.
"""
import logging
import os
import sys
from pathlib import Path

log = logging.getLogger("ptos.lock")
LOCK_PATH = Path("ptos_agent.lock")


class LockFile:
    def __init__(self, path: Path = LOCK_PATH):
        self._path = path

    def acquire(self):
        if self._path.exists():
            try:
                existing_pid = int(self._path.read_text().strip())
            except ValueError:
                existing_pid = None

            # Check if that PID is actually still running
            if existing_pid and self._pid_running(existing_pid):
                raise RuntimeError(
                    f"PTOS Agent is already running (PID {existing_pid}). "
                    f"If this is wrong, delete '{self._path}' and retry."
                )
            else:
                log.warning("Stale lock file found (PID %s not running) — removing.", existing_pid)
                self._path.unlink(missing_ok=True)

        self._path.write_text(str(os.getpid()))
        log.info("Lock acquired (PID %d → %s)", os.getpid(), self._path)

    def release(self):
        try:
            self._path.unlink(missing_ok=True)
            log.info("Lock released.")
        except Exception as exc:
            log.warning("Could not remove lock file: %s", exc)

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *_):
        self.release()

    @staticmethod
    def _pid_running(pid: int) -> bool:
        try:
            import psutil
            return psutil.pid_exists(pid)
        except Exception:
            # Fallback: try sending signal 0
            try:
                os.kill(pid, 0)
                return True
            except OSError:
                return False
