"""
Watchdog: monitors all registered threads and auto-restarts them if they die.
"""
import logging
import threading
import time

log = logging.getLogger("ptos.watchdog")
CHECK_INTERVAL = 5.0


class Watchdog:
    def __init__(self, stop_event: threading.Event):
        self._stop = stop_event
        self._registry: list[dict] = []  # {name, target, thread}

    def register(self, name: str, target) -> threading.Thread:
        t = self._make_thread(name, target)
        self._registry.append({"name": name, "target": target, "thread": t})
        return t

    def run(self):
        log.info("Watchdog started.")
        while not self._stop.is_set():
            for entry in self._registry:
                t = entry["thread"]
                if not t.is_alive():
                    log.warning("Thread '%s' died — restarting.", entry["name"])
                    new_t = self._make_thread(entry["name"], entry["target"])
                    entry["thread"] = new_t
                    new_t.start()
            time.sleep(CHECK_INTERVAL)
        log.info("Watchdog stopped.")

    def start_all(self):
        for entry in self._registry:
            entry["thread"].start()

    def _make_thread(self, name: str, target) -> threading.Thread:
        return threading.Thread(target=target, name=name, daemon=True)
