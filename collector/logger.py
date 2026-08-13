"""
ActivityLogger: appends event rows to daily CSV log files.
Thread-safe. One file per calendar day: logs/YYYY-MM-DD.csv

Also maintains a local persistent state (logs/aggregated_state.json) to
accumulate activity durations and idle events, syncing them to the backend
on shutdown, startup rollover, and periodically.
"""

import csv
import json
import logging
import threading
import time
import requests
import socket
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger("ptos.logger")

LOGS_DIR = Path("logs")
BACKEND_URL = "http://localhost:8000/api/v1/activity"
AGENT_API_KEY = "dummy-agent-key"

CSV_HEADERS = [
    "timestamp",
    "event_type",
    "status",
    "process_name",
    "window_title",
    "duration_seconds",
    "details"
]


class ActivityLogger:
    def __init__(self, logs_dir: Path = LOGS_DIR):
        self._dir = logs_dir
        self._dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._current_date: str | None = None
        self._file = None
        self._csv_writer = None
        self._live_server = None  # set after LiveServer is created
        
        self._device_id = socket.gethostname()
        self._stop_event = threading.Event()
        
        # Load or initialize the local aggregation state
        self._load_state()
        
        # Periodical uploader thread (runs every 15 minutes as fallback)
        self._uploader_thread = threading.Thread(target=self._uploader_loop, daemon=True)
        self._uploader_thread.start()

    def attach_live_server(self, live_server) -> None:
        self._live_server = live_server

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def write(self, event: dict) -> None:
        """Append a single event as a CSV row to today's log file, aggregate, and broadcast."""
        row = self._event_to_csv_row(event)
        with self._lock:
            self._get_file()
            if self._csv_writer:
                self._csv_writer.writerow(row)
                self._file.flush()

        # Update local aggregation state
        self._aggregate_event(event)

        # Broadcast outside the lock so the server never blocks writes
        if self._live_server:
            if event.get("type") == "desktop_session":
                self._live_server.broadcast_active_session(event)
            self._live_server.broadcast_event(event)

    # ------------------------------------------------------------------
    # Internal CSV Helper
    # ------------------------------------------------------------------

    def _event_to_csv_row(self, event: dict) -> list:
        event_type = event.get("type", "")
        if event_type == "desktop_session":
            return [
                event.get("start_time", ""),
                "desktop_session",
                event.get("status", ""),
                event.get("process_name", ""),
                event.get("window_title", ""),
                round(event.get("duration_ms", 0) / 1000.0, 3),
                event.get("executable_path", "")
            ]
        elif event_type == "presence_event":
            return [
                event.get("timestamp", ""),
                "presence_event",
                event.get("state", ""),
                "",
                "",
                round(event.get("idle_duration_ms", 0) / 1000.0, 3),
                "User went idle" if event.get("state") == "idle" else "User active"
            ]
        elif event_type == "system_event":
            return [
                event.get("timestamp", ""),
                "system_event",
                event.get("event", ""),
                "",
                "",
                0.0,
                f"Process ID: {event.get('process_id', '')}" if event.get("process_id") is not None else ""
            ]
        else:
            return [
                event.get("timestamp", datetime.now(timezone.utc).isoformat()),
                event_type,
                "",
                "",
                "",
                0.0,
                json.dumps(event)
            ]

    def _get_file(self):
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        if today != self._current_date:
            if self._file:
                self._file.close()
            path = self._dir / f"{today}.csv"
            exists = path.exists()
            self._file = open(path, "a", encoding="utf-8", newline="")
            self._current_date = today
            self._csv_writer = csv.writer(self._file)
            if not exists:
                self._csv_writer.writerow(CSV_HEADERS)
                self._file.flush()
            log.info("Logging to %s", path)
        return self._file

    # ------------------------------------------------------------------
    # Persistent State Aggregation
    # ------------------------------------------------------------------

    def _load_state(self) -> None:
        state_path = self._dir / "aggregated_state.json"
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        
        self._state = {
            "date": today,
            "activities": {},      # key: "app_name::window_title" -> {"total_seconds": X, "unsent_seconds": X}
            "idle_events": []      # list of idle payloads to sync
        }
        
        if state_path.exists():
            try:
                with open(state_path, "r", encoding="utf-8") as f:
                    saved_state = json.load(f)
                    
                if saved_state.get("date") == today:
                    self._state = saved_state
                    log.info("Resumed same-day local aggregated state.")
                else:
                    log.info("New day detected on startup. Flushing previous day's unsent data...")
                    self._flush_old_state_unsent(saved_state)
                    self._save_state()
            except Exception as e:
                log.error("Failed to load local aggregated state: %s. Resetting.", e)
        else:
            self._save_state()

    def _save_state(self) -> None:
        state_path = self._dir / "aggregated_state.json"
        try:
            with open(state_path, "w", encoding="utf-8") as f:
                json.dump(self._state, f, indent=2)
        except Exception as e:
            log.error("Failed to save local aggregated state: %s", e)

    def _flush_old_state_unsent(self, old_state: dict) -> None:
        """Uploads unsent data from a previous day's state."""
        activities = []
        device_id = self._device_id
        past_date_str = old_state.get("date", datetime.now(timezone.utc).strftime("%Y-%m-%d"))
        
        for key, val in old_state.get("activities", {}).items():
            unsent_seconds = val.get("unsent_seconds", 0)
            if unsent_seconds > 0:
                parts = key.split("::", 1)
                app_name = parts[0]
                window_title = parts[1] if len(parts) > 1 else ""
                timestamp = f"{past_date_str}T23:59:59.000Z"
                
                activities.append({
                    "device_id": device_id,
                    "timestamp": timestamp,
                    "application_name": app_name,
                    "window_title": window_title,
                    "duration_seconds": unsent_seconds,
                    "is_active": True
                })
                
        headers = {"X-Agent-API-Key": AGENT_API_KEY}
        if activities:
            bulk_payload = {
                "device_id": device_id,
                "activities": activities,
                "browser_activities": []
            }
            try:
                requests.post(f"{BACKEND_URL}/bulk", json=bulk_payload, headers=headers, timeout=15)
                log.info("Flushed %d unsent activities from yesterday.", len(activities))
            except Exception as e:
                log.error("Failed to flush past day's activities: %s", e)
                
        for idle_val in old_state.get("idle_events", []):
            try:
                requests.post(f"{BACKEND_URL}/idle", json=idle_val, headers=headers, timeout=10)
            except Exception as e:
                log.error("Failed to flush past day's idle event: %s", e)

    def _aggregate_event(self, event: dict) -> None:
        event_type = event.get("type")
        
        if event_type == "desktop_session" and event.get("status") == "closed":
            app_name = event.get("process_name", "")
            window_title = event.get("window_title", "")
            duration_s = event.get("duration_ms", 0) // 1000
            
            if duration_s <= 0:
                return
                
            key = f"{app_name}::{window_title}"
            with self._state_lock:
                if key not in self._state["activities"]:
                    self._state["activities"][key] = {"total_seconds": 0, "unsent_seconds": 0}
                self._state["activities"][key]["total_seconds"] += duration_s
                self._state["activities"][key]["unsent_seconds"] += duration_s
                self._save_state()
                
        elif event_type == "presence_event" and event.get("state") == "idle":
            idle_payload = {
                "device_id": self._device_id,
                "start_time": event.get("timestamp"),
                "duration_seconds": event.get("idle_duration_ms", 0) // 1000,
                "reason": "Inactivity"
            }
            with self._state_lock:
                if len(self._state["idle_events"]) < 500:
                    self._state["idle_events"].append(idle_payload)
                    self._save_state()
                else:
                    log.warning("Local idle events buffer is full (max 500). Dropping new idle event to prevent state bloat.")
                
        elif event_type == "system_event":
            event_name = event.get("event")
            if event_name in ["workstation_locked", "sleep"]:
                idle_payload = {
                    "device_id": self._device_id,
                    "start_time": event.get("timestamp"),
                    "duration_seconds": 0,
                    "reason": event_name
                }
                with self._state_lock:
                    if len(self._state["idle_events"]) < 500:
                        self._state["idle_events"].append(idle_payload)
                        self._save_state()
                    else:
                        log.warning("Local idle events buffer is full (max 500). Dropping system event to prevent state bloat.")

    # ------------------------------------------------------------------
    # Backend Sync Logic
    # ------------------------------------------------------------------

    def _sync_data(self) -> None:
        """Sends all unsent aggregated data to the backend."""
        activities = []
        idle_to_send = []
        
        with self._state_lock:
            for key, val in self._state["activities"].items():
                unsent_seconds = val.get("unsent_seconds", 0)
                if unsent_seconds > 0:
                    parts = key.split("::", 1)
                    app_name = parts[0]
                    window_title = parts[1] if len(parts) > 1 else ""
                    timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
                    
                    activities.append((key, {
                        "device_id": self._device_id,
                        "timestamp": timestamp,
                        "application_name": app_name,
                        "window_title": window_title,
                        "duration_seconds": unsent_seconds,
                        "is_active": True
                    }))
            
            idle_to_send = list(self._state["idle_events"])
            
        if not activities and not idle_to_send:
            return
            
        headers = {"X-Agent-API-Key": AGENT_API_KEY}
        
        if activities:
            bulk_payload = {
                "device_id": self._device_id,
                "activities": [act[1] for act in activities],
                "browser_activities": []
            }
            try:
                requests.post(f"{BACKEND_URL}/bulk", json=bulk_payload, headers=headers, timeout=15)
                log.info("Sync: Successfully uploaded %d activities.", len(activities))
                with self._state_lock:
                    for key, act_val in activities:
                        if key in self._state["activities"]:
                            self._state["activities"][key]["unsent_seconds"] = max(
                                0, self._state["activities"][key]["unsent_seconds"] - act_val["duration_seconds"]
                            )
                    self._save_state()
            except Exception as e:
                log.error("Sync: Failed to upload activities: %s", e)
                
        sent_idle_count = 0
        for idle_val in idle_to_send:
            try:
                requests.post(f"{BACKEND_URL}/idle", json=idle_val, headers=headers, timeout=10)
                sent_idle_count += 1
            except Exception as e:
                log.error("Sync: Failed to upload idle event: %s", e)
                break
                
        if sent_idle_count > 0:
            with self._state_lock:
                self._state["idle_events"] = self._state["idle_events"][sent_idle_count:]
                self._save_state()
            log.info("Sync: Local state database successfully updated for %d idle events.", sent_idle_count)

    def _uploader_loop(self):
        """Background uploader thread running fallback syncs every 15 minutes."""
        self._stop_event.wait(30.0)  # settle down on boot
        while not self._stop_event.is_set():
            try:
                self._sync_data()
            except Exception as e:
                log.error("Uploader loop error: %s", e)
            self._stop_event.wait(900.0)

    def close(self):
        self._stop_event.set()
        log.info("Stopping uploader thread and executing final shutdown sync...")
        try:
            self._sync_data()
        except Exception as e:
            log.error("Shutdown sync failed: %s", e)
            
        if self._uploader_thread.is_alive():
            self._uploader_thread.join(timeout=2.0)
            
        with self._lock:
            if self._file:
                self._file.close()
                self._file = None
