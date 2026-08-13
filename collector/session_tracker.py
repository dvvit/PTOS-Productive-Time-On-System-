"""
SessionTracker: polls the foreground window every second.

Key behaviour:
- duration_ms only counts ACTIVE (non-idle) time
- When user goes idle the clock pauses; resumes on activity
- Checkpoints written every 10s with status="checkpoint"
- Final write has status="closed"
- UAC prompts logged as system_event, not broken sessions
- Wall-clock used (not monotonic) so sleep/resume doesn't corrupt durations
"""

import threading
import time
import uuid
import logging
from datetime import datetime, timezone

log = logging.getLogger("ptos.session")

POLL_INTERVAL       = 1.0
CHECKPOINT_INTERVAL = 10.0  # seconds


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")

def _wall_ms() -> int:
    return int(time.time() * 1000)


def _get_foreground_info() -> dict | None:
    try:
        import win32gui, win32process, win32security
        import psutil

        hwnd = win32gui.GetForegroundWindow()
        if not hwnd:
            return None

        window_title = win32gui.GetWindowText(hwnd)
        _, pid = win32process.GetWindowThreadProcessId(hwnd)

        try:
            proc = psutil.Process(pid)
            proc_name = proc.name()
            exe_path  = proc.exe()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            return {"_uac": True, "process_id": pid, "window_title": window_title}

        try:
            session_id = win32security.ProcessIdToSessionId(pid)
        except Exception:
            session_id = 0

        return {
            "process_name":    proc_name,
            "process_id":      pid,
            "executable_path": exe_path,
            "window_title":    window_title,
            "session_id":      session_id,
        }
    except Exception as exc:
        log.debug("Could not get foreground info: %s", exc)
        return None


def _same_session(a: dict, b: dict) -> bool:
    return a["process_id"] == b["process_id"] and a["window_title"] == b["window_title"]


class ActiveSession:
    """
    Tracks active (non-idle) duration only.

    The clock runs when _idle=False.
    Calling pause_clock() / resume_clock() stops/starts accumulation.
    """

    def __init__(self, info: dict):
        self.id         = str(uuid.uuid4())
        self.info       = info
        self.start_time = _utc_now()          # wall time session began
        self._active_ms = 0                   # accumulated active ms
        self._segment_start = _wall_ms()      # start of current active segment
        self._paused = False

    # ── Clock control ──────────────────────────────────────────────────────

    def pause_clock(self):
        """Call when user goes idle — stop accumulating duration."""
        if not self._paused:
            self._active_ms += _wall_ms() - self._segment_start
            self._paused = True

    def resume_clock(self):
        """Call when user becomes active — restart accumulation."""
        if self._paused:
            self._segment_start = _wall_ms()
            self._paused = False

    def active_duration_ms(self) -> int:
        if self._paused:
            return self._active_ms
        return self._active_ms + (_wall_ms() - self._segment_start)

    # ── Serialisation ──────────────────────────────────────────────────────

    def to_event(self, status: str = "checkpoint") -> dict:
        return {
            "type":            "desktop_session",
            "id":              self.id,
            "status":          status,
            "source":          "desktop",
            "process_name":    self.info.get("process_name", ""),
            "process_id":      self.info["process_id"],
            "executable_path": self.info.get("executable_path", ""),
            "window_title":    self.info.get("window_title", ""),
            "session_id":      self.info.get("session_id", 0),
            "start_time":      self.start_time,
            "end_time":        _utc_now(),
            "duration_ms":     self.active_duration_ms(),   # active time only
        }


class SessionTracker:
    def __init__(self, logger, stop_event: threading.Event):
        self._logger  = logger
        self._stop    = stop_event
        self._lock    = threading.Lock()
        self._active: ActiveSession | None = None
        self._last_checkpoint_ms  = 0
        self._last_uac_pid: int | None = None
        self._is_idle = False          # mirrors PresenceMonitor state

    # ── Called by PresenceMonitor to sync idle state ───────────────────────

    def set_idle(self, idle: bool):
        with self._lock:
            self._is_idle = idle
            if self._active:
                if idle:
                    self._active.pause_clock()
                    log.debug("Session clock paused (idle)")
                else:
                    self._active.resume_clock()
                    log.debug("Session clock resumed (active)")

    # ── Main loop ──────────────────────────────────────────────────────────

    def run(self):
        log.info("SessionTracker started.")
        while not self._stop.is_set():
            try:
                self._tick()
            except Exception as exc:
                log.warning("SessionTracker tick error: %s", exc)
            time.sleep(POLL_INTERVAL)
        log.info("SessionTracker stopped.")

    def _tick(self):
        info = _get_foreground_info()

        with self._lock:
            if info is None:
                self._maybe_checkpoint()
                return

            if info.get("_uac"):
                pid = info["process_id"]
                if pid != self._last_uac_pid:
                    self._last_uac_pid = pid
                    self._logger.write({
                        "type":       "system_event",
                        "event":      "uac_prompt",
                        "process_id": pid,
                        "timestamp":  _utc_now(),
                    })
                self._maybe_checkpoint()
                return

            self._last_uac_pid = None

            if self._active is None:
                self._active = ActiveSession(info)
                if self._is_idle:
                    self._active.pause_clock()
                return

            if not _same_session(self._active.info, info):
                self._end_session()
                self._active = ActiveSession(info)
                if self._is_idle:
                    self._active.pause_clock()
            else:
                self._maybe_checkpoint()

    def _end_session(self):
        if self._active is None:
            return
        event = self._active.to_event(status="closed")
        self._logger.write(event)
        log.debug("Session closed: %s  active_duration=%dms",
                  self._active.id, event["duration_ms"])
        self._active = None
        self._last_checkpoint_ms = 0

    def _maybe_checkpoint(self):
        if self._active is None:
            return
        now_ms = int(time.monotonic() * 1000)
        if now_ms - self._last_checkpoint_ms >= int(CHECKPOINT_INTERVAL * 1000):
            event = self._active.to_event(status="checkpoint")
            self._logger.write(event)
            self._last_checkpoint_ms = now_ms

    # ── External control ───────────────────────────────────────────────────

    def flush(self):
        with self._lock:
            self._end_session()

    def pause(self):
        with self._lock:
            self._end_session()

    def resume(self):
        with self._lock:
            if self._active:
                self._end_session()
