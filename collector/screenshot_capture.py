"""
ScreenshotCapture: on-demand only.
Takes a screenshot when triggered via the dashboard button.
Saves as JPEG locally and broadcasts to connected browsers.
"""

import base64
import io
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger("ptos.screenshot")

SCREENSHOT_DIR = Path("screenshots")
JPEG_QUALITY = 75


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _capture_screen_jpeg(quality: int = JPEG_QUALITY) -> bytes | None:
    try:
        from PIL import ImageGrab
        img = ImageGrab.grab(all_screens=False)
        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=quality, optimize=True)
        return buf.getvalue()
    except Exception as exc:
        log.warning("Screenshot failed: %s", exc)
        return None


class ScreenshotCapture:
    def __init__(self, live_server=None):
        self._live_server = live_server
        self._latest_b64: str | None = None
        self._latest_timestamp: str | None = None
        self._lock = threading.Lock()
        SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

    def attach_live_server(self, live_server) -> None:
        self._live_server = live_server

    def get_latest(self) -> tuple[str | None, str | None]:
        with self._lock:
            return self._latest_b64, self._latest_timestamp

    def capture_now(self) -> bool:
        """Take a screenshot immediately. Called from any thread. Returns True on success."""
        jpeg_bytes = _capture_screen_jpeg()
        if not jpeg_bytes:
            return False

        timestamp = _utc_now()
        b64 = base64.b64encode(jpeg_bytes).decode("ascii")

        self._save(jpeg_bytes, timestamp)

        with self._lock:
            self._latest_b64 = b64
            self._latest_timestamp = timestamp

        if self._live_server:
            self._live_server.broadcast_screenshot(b64, timestamp)

        log.info("Screenshot captured on demand  size=%dkB", len(jpeg_bytes) // 1024)
        return True

    def _save(self, jpeg_bytes: bytes, timestamp: str) -> None:
        try:
            dt = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
            day_dir = SCREENSHOT_DIR / dt.strftime("%Y-%m-%d")
            day_dir.mkdir(parents=True, exist_ok=True)
            (day_dir / (dt.strftime("%H-%M-%S") + ".jpg")).write_bytes(jpeg_bytes)
        except Exception as exc:
            log.warning("Could not save screenshot: %s", exc)
