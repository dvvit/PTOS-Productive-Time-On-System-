"""
PTOS Windows Activity Agent — entry point.
Dashboard: http://<your-ip>:7474/
"""

import sys
import signal
import logging
import threading

from collector.session_tracker   import SessionTracker
from collector.presence_monitor  import PresenceMonitor
from collector.system_events     import SystemEventMonitor
from collector.logger            import ActivityLogger
from collector.live_server       import LiveServer
from collector.screenshot_capture import ScreenshotCapture
from collector.watchdog          import Watchdog
from collector.lock_file         import LockFile

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger("ptos.agent")

stop_event = threading.Event()


def main():
    lock = LockFile()
    try:
        lock.acquire()
    except RuntimeError as e:
        log.error(str(e))
        sys.exit(1)

    try:
        _run()
    finally:
        lock.release()


def _run():
    log.info("PTOS Agent starting...")

    activity_logger     = ActivityLogger()
    live_server         = LiveServer(stop_event)
    screenshot_capture  = ScreenshotCapture(live_server=live_server)
    session_tracker     = SessionTracker(activity_logger, stop_event)
    presence_monitor    = PresenceMonitor(activity_logger, stop_event, session_tracker=session_tracker)
    system_monitor      = SystemEventMonitor(activity_logger, session_tracker, stop_event)

    activity_logger.attach_live_server(live_server)
    live_server.attach_screenshot_capture(screenshot_capture)

    watchdog = Watchdog(stop_event)
    watchdog.register("SessionTracker",     session_tracker.run)
    watchdog.register("PresenceMonitor",    presence_monitor.run)
    watchdog.register("SystemEventMonitor", system_monitor.run)

    # LiveServer is not watched — if it crashes the dashboard goes down but
    # data collection continues unaffected
    live_server_thread = threading.Thread(target=live_server.run, name="LiveServer", daemon=True)
    watchdog_thread    = threading.Thread(target=watchdog.run,    name="Watchdog",   daemon=True)

    live_server_thread.start()
    watchdog.start_all()
    watchdog_thread.start()

    log.info("All collectors running. Press Ctrl+C to stop.")

    def handle_signal(sig, frame):
        log.info("Shutdown signal received.")
        stop_event.set()

    signal.signal(signal.SIGINT,  handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    stop_event.wait()

    log.info("Flushing active session before exit...")
    session_tracker.flush()
    activity_logger.close()
    log.info("PTOS Agent stopped.")


if __name__ == "__main__":
    main()
