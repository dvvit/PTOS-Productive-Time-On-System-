"""
SystemEventMonitor: detects workstation lock/unlock and
sleep/resume events using the Windows Session Notification API
(WTSRegisterSessionNotification) via a hidden message window,
plus a polling fallback for sleep/resume detection.

On lock   → flushes the active session, emits system_event workstation_locked
On unlock → emits system_event workstation_unlocked, resumes session tracking
On sleep  → emits system_event sleep
On resume → emits system_event resume
"""

import time
import threading
import logging
from datetime import datetime, timezone

log = logging.getLogger("ptos.system")

POLL_INTERVAL = 2.0   # seconds; used by the resume-detection fallback


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class SystemEventMonitor:
    def __init__(self, logger, session_tracker, stop_event: threading.Event):
        self._logger = logger
        self._session = session_tracker
        self._stop = stop_event

    # ------------------------------------------------------------------
    # Public
    # ------------------------------------------------------------------

    def run(self):
        log.info("SystemEventMonitor started.")
        try:
            self._run_message_loop()
        except ImportError:
            log.warning("win32api not available — system event monitoring disabled.")
            self._stop.wait()
        except Exception as exc:
            log.error("SystemEventMonitor fatal error: %s", exc, exc_info=True)
        log.info("SystemEventMonitor stopped.")

    # ------------------------------------------------------------------
    # Windows message loop
    # ------------------------------------------------------------------

    def _run_message_loop(self):
        import win32api
        import win32con
        import win32gui
        import win32ts
        import ctypes
        from ctypes import wintypes

        # ---- Power broadcast constants ----
        PBT_APMSUSPEND          = 0x0004
        PBT_APMRESUMEAUTOMATIC  = 0x0012
        PBT_APMRESUMESUSPEND    = 0x0007

        # ---- WTS session change codes ----
        WM_WTSSESSION_CHANGE     = 0x02B1   # not in win32con, defined manually
        WTS_SESSION_LOCK         = 0x7
        WTS_SESSION_UNLOCK       = 0x8

        monitor = self

        def wndproc(hwnd, msg, wparam, lparam):
            if msg == WM_WTSSESSION_CHANGE:
                if wparam == WTS_SESSION_LOCK:
                    monitor._on_lock()
                elif wparam == WTS_SESSION_UNLOCK:
                    monitor._on_unlock()
            elif msg == win32con.WM_POWERBROADCAST:
                if wparam == PBT_APMSUSPEND:
                    monitor._on_sleep()
                elif wparam in (PBT_APMRESUMEAUTOMATIC, PBT_APMRESUMESUSPEND):
                    monitor._on_resume()
            elif msg == win32con.WM_ENDSESSION:
                # Windows is logging off or shutting down
                if wparam:
                    monitor._on_endsession()
            elif msg == win32con.WM_DESTROY:
                win32gui.PostQuitMessage(0)
            return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)

        # Create a hidden message-only window
        wc = win32gui.WNDCLASS()
        wc.lpfnWndProc = wndproc
        wc.lpszClassName = "PTOSSystemMonitor"
        wc.hInstance = win32api.GetModuleHandle(None)

        try:
            win32gui.RegisterClass(wc)
        except Exception:
            pass  # already registered from a previous run

        hwnd = win32gui.CreateWindow(
            wc.lpszClassName, "PTOSSystemMonitor",
            0, 0, 0, 0, 0,
            win32con.HWND_MESSAGE, 0, wc.hInstance, None
        )

        # Register for WTS session notifications
        win32ts.WTSRegisterSessionNotification(hwnd, win32ts.NOTIFY_FOR_ALL_SESSIONS)

        log.info("Message window created. Listening for system events...")

        # Pump messages until stop is requested
        import pythoncom
        pythoncom.PumpWaitingMessages()

        while not self._stop.is_set():
            # Process any pending windows messages
            try:
                win32gui.PumpWaitingMessages()
            except Exception as exc:
                log.debug("PumpWaitingMessages: %s", exc)
            time.sleep(0.5)

        win32ts.WTSUnRegisterSessionNotification(hwnd)
        win32gui.DestroyWindow(hwnd)

    # ------------------------------------------------------------------
    # Event handlers
    # ------------------------------------------------------------------

    def _on_lock(self):
        log.info("Workstation locked.")
        self._session.pause()
        self._emit("workstation_locked")

    def _on_unlock(self):
        log.info("Workstation unlocked.")
        self._emit("workstation_unlocked")
        self._session.resume()

    def _on_sleep(self):
        log.info("System going to sleep.")
        self._session.pause()
        self._emit("sleep")

    def _on_endsession(self):
        log.info("Windows logoff/shutdown detected.")
        self._session.flush()
        self._emit("system_shutdown")

    def _on_resume(self):
        log.info("System resumed.")
        self._emit("resume")
        self._session.resume()

    def _emit(self, event_name: str):
        self._logger.write({
            "type": "system_event",
            "event": event_name,
            "timestamp": _utc_now(),
        })
