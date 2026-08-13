"""
PresenceMonitor: idle/active detection via GetLastInputInfo.

On transition:
- Notifies SessionTracker to pause/resume the active session clock
- Writes presence_event to the log
"""

import time
import threading
import logging
from datetime import datetime, timezone
from typing import Literal

log = logging.getLogger("ptos.presence")

POLL_INTERVAL     = 5.0
IDLE_THRESHOLD_MS = 5 * 60 * 1000   # 5 minutes


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")

def _now_wall_ms() -> int:
    return int(time.time() * 1000)


def _get_idle_duration_ms() -> int:
    try:
        import ctypes

        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

        lii = LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
        ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii))
        tick_count = ctypes.windll.kernel32.GetTickCount()
        return max(0, tick_count - lii.dwTime)
    except Exception as exc:
        log.debug("GetLastInputInfo error: %s", exc)
        return 0


PresenceState = Literal["active", "idle"]


class PresenceMonitor:
    def __init__(self, logger, stop_event: threading.Event,
                 session_tracker=None,
                 idle_threshold_ms: int = IDLE_THRESHOLD_MS):
        self._logger    = logger
        self._stop      = stop_event
        self._session   = session_tracker      # notified on every transition
        self._threshold = idle_threshold_ms
        self._state: PresenceState = "active"
        self._idle_started_wall_ms: int | None = None

    def run(self):
        log.info("PresenceMonitor started (idle threshold=%ds).", self._threshold // 1000)
        while not self._stop.is_set():
            try:
                self._tick()
            except Exception as exc:
                log.warning("PresenceMonitor tick error: %s", exc)
            time.sleep(POLL_INTERVAL)
        log.info("PresenceMonitor stopped.")

    def _tick(self):
        idle_ms = _get_idle_duration_ms()
        is_idle = idle_ms >= self._threshold

        if is_idle and self._state == "active":
            # active → idle
            self._idle_started_wall_ms = _now_wall_ms() - idle_ms
            self._state = "idle"
            if self._session:
                self._session.set_idle(True)
            self._emit("idle", idle_ms)

        elif not is_idle and self._state == "idle":
            # idle → active
            total_idle = (_now_wall_ms() - self._idle_started_wall_ms) if self._idle_started_wall_ms else 0
            self._idle_started_wall_ms = None
            self._state = "active"
            if self._session:
                self._session.set_idle(False)
            self._emit("active", total_idle)

    def _emit(self, state: PresenceState, idle_ms: int):
        self._logger.write({
            "type":             "presence_event",
            "state":            state,
            "idle_duration_ms": idle_ms,
            "timestamp":        _utc_now(),
        })
        log.info("Presence → %s (idle=%ds)", state, idle_ms // 1000)
