"""
PTOS Fake Agent
===============
Reads the real workstation JSONL log format produced by the desktop monitoring
agent and transforms + sends it to the PTOS backend API.

Log format (what the agent produces):
  {
    "type": "desktop_session",
    "id": "<uuid>",              ← session UUID (NOT employee id)
    "status": "checkpoint"|"closed",
    "source": "desktop",
    "process_name": "Code.exe",
    "process_id": 18960,
    "executable_path": "C:\\...",
    "window_title": "agent.py - Visual Studio Code",
    "session_id": 0,
    "start_time": "2026-06-01T10:45:08.775Z",
    "end_time":   "2026-06-01T10:45:09.776Z",
    "duration_ms": 1001
  }

Key observations from analysing 2026-06-01.jsonl:
  - Each session emits multiple records: one per checkpoint + one "closed"
  - The "closed" record has the FINAL duration_ms — that is the one we use
  - Checkpoints are intermediate heartbeats — we SKIP them to avoid duplicates
  - duration_ms must be converted to duration_seconds (integer, capped at 86400)
  - Timestamps are ISO 8601 with Z suffix (UTC) — compatible with backend
  - Browser sessions are identified by process_name containing "edge"/"chrome"
  - Domain is extracted from window_title (e.g. "YouTube and 2 more pages...")
  - No URL field in the log — we synthesise a best-guess domain from window title
  - device_id is configured externally and maps to an Employee in the backend

Usage:
  pip install requests python-dotenv
  python agent.py --log 2026-06-01.jsonl --device-id LAPTOP-001 --api http://localhost:8000

  Realtime testing (shifts timestamps to now so scoring window matches):
  python agent.py --log 2026-06-01.jsonl --device-id LAPTOP-001 --realtime

  Or set environment variables (see .env.example).
"""

import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# ── Logging setup ─────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger("ptos-agent")

# ── Constants ─────────────────────────────────────────────────────────────────

# Processes the agent treats as browser processes
BROWSER_PROCESSES = {"msedge.exe", "chrome.exe", "firefox.exe", "brave.exe", "opera.exe"}

# System/noise processes we skip — they add no productivity signal
SKIP_PROCESSES = {
    "explorer.exe", "searchhost.exe", "openwith.exe",
    "runtimebroker.exe", "applicationframehost.exe",
    "systemsettings.exe", "textinputhost.exe",
}

# Domain extraction: keywords found in window titles → domain
# The log has no URL field so we reverse-engineer the domain from window title
TITLE_TO_DOMAIN = {
    "youtube":        "youtube.com",
    "chatgpt":        "chatgpt.com",
    "github":         "github.com",
    "stackoverflow":  "stackoverflow.com",
    "linkedin":       "linkedin.com",
    "gmail":          "mail.google.com",
    "google meet":    "meet.google.com",
    "meet -":         "meet.google.com",
    "meet.google":    "meet.google.com",
    "google docs":    "docs.google.com",
    "google sheets":  "sheets.google.com",
    "notion":         "notion.so",
    "figma":          "figma.com",
    "jira":           "jira.atlassian.com",
    "confluence":     "confluence.atlassian.com",
    "reddit":         "reddit.com",
    "twitter":        "twitter.com",
    "instagram":      "instagram.com",
    "facebook":       "facebook.com",
    "netflix":        "netflix.com",
    "twitch":         "twitch.tv",
    "whatsapp":       "web.whatsapp.com",
    "how to cook":    "unknown.com",
}

# Max duration_seconds allowed by backend validation
MAX_DURATION_SECONDS = 86400


# ── Domain extractor ──────────────────────────────────────────────────────────

def extract_domain_from_title(window_title: str) -> Optional[str]:
    """
    Extract the most likely domain from a browser window title.

    Window titles from Edge look like:
      "YouTube and 2 more pages - Personal - Microsoft Edge"
      "ChatGPT and 2 more pages - Personal - Microsoft Edge"
      "Meet - zwr-iena-dny and 1 more page - Personal - Microsoft Edge"

    Strategy:
    1. Lowercase the title
    2. Match against TITLE_TO_DOMAIN keyword map
    3. Return first match, or None if unknown
    """
    if not window_title:
        return None
    title_lower = window_title.lower()
    for keyword, domain in TITLE_TO_DOMAIN.items():
        if keyword in title_lower:
            return domain
    return None


def clean_process_name(process_name: str) -> str:
    """
    Convert Windows .exe name to a human-readable app name.
    e.g. "Code.exe" → "Visual Studio Code"
         "msedge.exe" → "Microsoft Edge"
    """
    mapping = {
        "code.exe":               "Visual Studio Code",
        "msedge.exe":             "Microsoft Edge",
        "chrome.exe":             "Google Chrome",
        "firefox.exe":            "Firefox",
        "antigravity ide.exe":    "Antigravity IDE",
        "whatsapp.root.exe":      "WhatsApp",
        "slack.exe":              "Slack",
        "teams.exe":              "Microsoft Teams",
        "zoom.exe":               "Zoom",
        "pycharm64.exe":          "PyCharm",
        "idea64.exe":             "IntelliJ IDEA",
        "postman.exe":            "Postman",
        "figma.exe":              "Figma",
        "discord.exe":            "Discord",
        "spotify.exe":            "Spotify",
        "vlc.exe":                "VLC Media Player",
    }
    key = process_name.lower()
    return mapping.get(key, process_name.replace(".exe", "").replace(".root", ""))


# ── Timestamp shifter ─────────────────────────────────────────────────────────

def shift_timestamps_to_now(records: list[dict]) -> list[dict]:
    """
    Shift all record timestamps so they appear to have happened
    in the last hour, ending at the current UTC time.

    WHY THIS EXISTS:
    The realtime scoring window is: now - 4 hours → now
    Historical log files (e.g. 2026-06-01) fall outside this window → score = 0.

    This function shifts the ENTIRE log forward in time so the last event
    lands at now - 2 minutes, and all earlier events are shifted by the
    same delta. The relative spacing between events is preserved exactly.

    USE FOR TESTING ONLY.
    Production agents send live timestamps — they never need this.

    Algorithm:
    1. Find min (log_start) and max (log_end) timestamps in the log
    2. Calculate shift_delta = (now - 2 min) - log_end
    3. Add shift_delta to every start_time and end_time
    """
    if not records:
        return records

    def parse_ts(ts: str) -> datetime:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))

    def format_ts(dt: datetime) -> str:
        return dt.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"

    # Collect all timestamps to find the range
    timestamps = [parse_ts(r["start_time"]) for r in records if r.get("start_time")]
    if not timestamps:
        log.warning("No timestamps found in records — skipping shift")
        return records

    log_start    = min(timestamps)
    log_end      = max(timestamps)
    log_duration = log_end - log_start

    # Shift so the last event lands at now - 2 minutes
    # The 2-minute buffer gives Celery time to process before querying
    now        = datetime.now(timezone.utc)
    new_end    = now - timedelta(minutes=2)
    shift_delta = new_end - log_end

    shifted = []
    for record in records:
        r = record.copy()
        if r.get("start_time"):
            r["start_time"] = format_ts(parse_ts(r["start_time"]) + shift_delta)
        if r.get("end_time"):
            r["end_time"] = format_ts(parse_ts(r["end_time"]) + shift_delta)
        shifted.append(r)

    log.info(
        f"[--realtime] Timestamps shifted by {shift_delta} | "
        f"log duration: {log_duration} | "
        f"new window: {format_ts(log_start + shift_delta)} → {format_ts(new_end)}"
    )
    return shifted


# ── Log parser ────────────────────────────────────────────────────────────────

def parse_jsonl(log_path: str) -> list[dict]:
    """
    Read the JSONL log file and return a list of parsed records.

    The agent log emits checkpoint + closed records for the same session id.
    We only keep "closed" records — they contain the FINAL duration_ms.
    Checkpoint records are intermediate heartbeats and would cause duplicates.

    Returns deduplicated list sorted by start_time ascending.
    """
    records = []
    skipped_checkpoints = 0
    skipped_noise = 0
    parse_errors = 0

    with open(log_path, "r", encoding="utf-8") as f:
        for line_num, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as e:
                log.warning(f"Line {line_num}: JSON parse error — {e}")
                parse_errors += 1
                continue

            # Only process desktop_session events
            if record.get("type") != "desktop_session":
                continue

            # Skip checkpoints — use only the final "closed" record per session
            if record.get("status") == "checkpoint":
                skipped_checkpoints += 1
                continue

            # Skip system noise processes
            proc = record.get("process_name", "").lower()
            if proc in SKIP_PROCESSES:
                skipped_noise += 1
                continue

            # Skip records with empty window titles AND non-browser processes
            if not record.get("window_title") and proc not in BROWSER_PROCESSES:
                skipped_noise += 1
                continue

            records.append(record)

    log.info(
        f"Parsed {len(records)} usable records | "
        f"skipped {skipped_checkpoints} checkpoints | "
        f"skipped {skipped_noise} noise | "
        f"{parse_errors} parse errors"
    )

    records.sort(key=lambda r: r.get("start_time", ""))
    return records


# ── Record transformer ────────────────────────────────────────────────────────

def transform_records(records: list[dict], device_id: str) -> dict:
    """
    Transform raw JSONL records into the BulkActivityIngest payload
    expected by POST /api/v1/activity/bulk.

    Backend schema:
    {
      "device_id": str,
      "activities": [ActivityLogIngest, ...],
      "browser_activities": [BrowserActivityIngest, ...]
    }

    Transformation rules:
    ┌─────────────────────────┬──────────────────────────────────────────┐
    │ Log field               │ Backend field                            │
    ├─────────────────────────┼──────────────────────────────────────────┤
    │ start_time              │ timestamp (ISO 8601 with Z → kept as-is) │
    │ process_name            │ application_name (cleaned)               │
    │ window_title            │ window_title                             │
    │ duration_ms / 1000      │ duration_seconds (int, capped at 86400)  │
    │ (always true)           │ is_active = True                         │
    │ id + process_id + path  │ metadata (extra context)                 │
    │ domain from title       │ domain (browser_activities only)         │
    │ n/a (no URL in log)     │ url = None                               │
    │ process_name → browser  │ browser_name                             │
    └─────────────────────────┴──────────────────────────────────────────┘
    """
    activities = []
    browser_activities = []

    for record in records:
        proc_name    = record.get("process_name", "")
        window_title = record.get("window_title", "")
        start_time   = record.get("start_time", "")
        duration_ms  = record.get("duration_ms", 0)

        duration_seconds = min(int(duration_ms / 1000), MAX_DURATION_SECONDS)
        timestamp = start_time if start_time.endswith("Z") else start_time + "Z"

        metadata = {
            "session_id":      record.get("id"),
            "process_id":      record.get("process_id"),
            "executable_path": record.get("executable_path"),
            "source":          record.get("source"),
        }

        if proc_name.lower() in BROWSER_PROCESSES:
            domain       = extract_domain_from_title(window_title)
            browser_name = clean_process_name(proc_name)
            browser_activities.append({
                "device_id":        device_id,
                "timestamp":        timestamp,
                "url":              None,
                "domain":           domain,
                "page_title":       window_title,
                "duration_seconds": duration_seconds,
                "browser_name":     browser_name,
                "is_active_tab":    True,
            })
        else:
            app_name = clean_process_name(proc_name)
            activities.append({
                "device_id":        device_id,
                "timestamp":        timestamp,
                "application_name": app_name,
                "window_title":     window_title,
                "duration_seconds": duration_seconds,
                "is_active":        True,
                "metadata":         metadata,
            })

    log.info(
        f"Transformed → {len(activities)} app activities + "
        f"{len(browser_activities)} browser activities"
    )

    return {
        "device_id":          device_id,
        "activities":         activities,
        "browser_activities": browser_activities,
    }


# ── HTTP client ───────────────────────────────────────────────────────────────

def build_http_session(max_retries: int = 3, backoff: float = 1.0) -> requests.Session:
    """
    Build a requests.Session with automatic retry logic.
    Retries on 429, 500, 502, 503, 504 and connection errors.
    backoff_factor=1.0 → waits 1s, 2s, 4s between retries.
    """
    session = requests.Session()
    retry = Retry(
        total=max_retries,
        backoff_factor=backoff,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["POST", "GET"],
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    return session


# ── Authentication ────────────────────────────────────────────────────────────

def login(session: requests.Session, api_url: str, email: str, password: str) -> str:
    """
    Login to the PTOS API and return the JWT access token.
    POST /api/v1/auth/login
    """
    url = f"{api_url}/api/v1/auth/login"
    log.info(f"Authenticating as {email}...")

    try:
        resp = session.post(
            url,
            json={"email": email, "password": password},
            timeout=10,
        )
    except requests.exceptions.ConnectionError:
        log.error(f"Cannot connect to API at {api_url} — is the backend running?")
        sys.exit(1)

    if resp.status_code != 200:
        log.error(f"Login failed [{resp.status_code}]: {resp.text}")
        sys.exit(1)

    token = resp.json().get("access_token")
    if not token:
        log.error("Login response missing access_token")
        sys.exit(1)

    log.info("Authentication successful ✓")
    return token


# ── Activity sender ───────────────────────────────────────────────────────────

def send_bulk_activity(
    session: requests.Session,
    api_url: str,
    agent_api_key: str,
    payload: dict,
    batch_size: int = 50,
) -> bool:
    """
    Send activity data to POST /api/v1/activity/bulk in batches.
    Uses X-Agent-API-Key header (not JWT).
    Returns True if all batches succeeded.
    """
    url     = f"{api_url}/api/v1/activity/bulk"
    headers = {
        "Content-Type":   "application/json",
        "X-Agent-API-Key": agent_api_key,
    }

    all_activities = payload["activities"]
    all_browser    = payload["browser_activities"]
    device_id      = payload["device_id"]
    success        = True

    total       = max(len(all_activities), len(all_browser), 1)
    num_batches = (total + batch_size - 1) // batch_size

    log.info(
        f"Sending {len(all_activities)} app + {len(all_browser)} browser records "
        f"in {num_batches} batch(es) of ≤{batch_size}..."
    )

    for i in range(num_batches):
        start = i * batch_size
        end   = start + batch_size

        batch_payload = {
            "device_id":          device_id,
            "activities":         all_activities[start:end],
            "browser_activities": all_browser[start:end],
        }

        if not batch_payload["activities"] and not batch_payload["browser_activities"]:
            continue

        try:
            resp = session.post(url, json=batch_payload, headers=headers, timeout=30)
        except requests.exceptions.RequestException as e:
            log.error(f"Batch {i+1}/{num_batches} — request failed: {e}")
            success = False
            continue

        if resp.status_code == 202:
            result = resp.json()
            log.info(
                f"Batch {i+1}/{num_batches} accepted ✓ | "
                f"activities={result.get('activity_count', '?')} "
                f"browser={result.get('browser_count', '?')}"
            )
        elif resp.status_code == 404:
            log.error(
                f"Batch {i+1}/{num_batches} — device_id '{device_id}' not found in DB. "
                f"Register the employee with this device_id first."
            )
            success = False
        elif resp.status_code == 401:
            log.error(f"Batch {i+1}/{num_batches} — API key rejected (401)")
            success = False
        else:
            log.error(
                f"Batch {i+1}/{num_batches} — unexpected status {resp.status_code}: "
                f"{resp.text[:200]}"
            )
            success = False

    return success


# ── Live mode ─────────────────────────────────────────────────────────────────

def run_live_simulation(
    session: requests.Session,
    api_url: str,
    agent_api_key: str,
    device_id: str,
    interval_seconds: int,
    log_path: str,
    use_realtime: bool = False,
) -> None:
    """
    Continuous mode: re-reads the log file and sends data every interval_seconds.
    If use_realtime=True, timestamps are shifted to now on every cycle.
    """
    log.info(f"Live simulation mode — sending every {interval_seconds}s. Ctrl+C to stop.")
    cycle = 0

    while True:
        cycle += 1
        log.info(f"── Cycle {cycle} ──────────────────────────────")

        try:
            records = parse_jsonl(log_path)
            if use_realtime:
                records = shift_timestamps_to_now(records)
            payload = transform_records(records, device_id)
            send_bulk_activity(session, api_url, agent_api_key, payload)
        except Exception as e:
            log.error(f"Cycle {cycle} failed: {e}")

        log.info(f"Sleeping {interval_seconds}s until next cycle...")
        time.sleep(interval_seconds)


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="PTOS Fake Agent — sends JSONL activity logs to the PTOS backend",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # One-shot: send with original timestamps (use --calculate-daily for scores)
  python agent.py --log 2026-06-01.jsonl --device-id LAPTOP-001

  # One-shot: shift timestamps to now (realtime score appears in seconds)
  python agent.py --log 2026-06-01.jsonl --device-id LAPTOP-001 --realtime

  # Live mode with realtime timestamps
  python agent.py --log 2026-06-01.jsonl --device-id LAPTOP-001 --live --realtime --interval 60

  # Dry run: parse and show payload without sending
  python agent.py --log 2026-06-01.jsonl --device-id LAPTOP-001 --dry-run

Environment variables:
  PTOS_API_URL     API base URL        (default: http://localhost:8000)
  PTOS_DEVICE_ID   Device ID           (default: LAPTOP-DEV-001)
  PTOS_AGENT_KEY   X-Agent-API-Key     (default: dev-agent-key-123)
  PTOS_EMAIL       Admin email         (default: admin@ptos.internal)
  PTOS_PASSWORD    Admin password      (default: ChangeMe123!)
  PTOS_LOG_FILE    Log file path       (default: 2026-06-01.jsonl)
  PTOS_INTERVAL    Live mode interval  (default: 60)
        """,
    )

    parser.add_argument(
        "--log",
        type=str,
        default=os.environ.get("PTOS_LOG_FILE", "2026-06-01.jsonl"),
        help="Path to the JSONL activity log file",
    )
    parser.add_argument(
        "--device-id",
        type=str,
        default=os.environ.get("PTOS_DEVICE_ID", "LAPTOP-DEV-001"),
        help="Device ID — must match employees.device_id in the database",
    )
    parser.add_argument(
        "--api",
        type=str,
        default=os.environ.get("PTOS_API_URL", "http://localhost:8000"),
        help="PTOS API base URL",
    )
    parser.add_argument(
        "--agent-key",
        type=str,
        default=os.environ.get("PTOS_AGENT_KEY", "dev-agent-key-123"),
        help="X-Agent-API-Key header value",
    )
    parser.add_argument(
        "--email",
        type=str,
        default=os.environ.get("PTOS_EMAIL", "admin@ptos.internal"),
        help="Admin email (used only for --verify-login flag)",
    )
    parser.add_argument(
        "--password",
        type=str,
        default=os.environ.get("PTOS_PASSWORD", "ChangeMe123!"),
        help="Admin password (used only for --verify-login flag)",
    )
    parser.add_argument(
        "--realtime",
        action="store_true",
        default=False,
        help=(
            "Shift all log timestamps to the current time window so the realtime "
            "scoring engine picks them up immediately. "
            "USE FOR TESTING ONLY — production agents send live timestamps."
        ),
    )
    parser.add_argument(
        "--live",
        action="store_true",
        default=False,
        help="Run in continuous live simulation mode (resends log every --interval seconds)",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=int(os.environ.get("PTOS_INTERVAL", "60")),
        help="Seconds between sends in live mode (default: 60)",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=50,
        help="Number of records per HTTP request (default: 50)",
    )
    parser.add_argument(
        "--verify-login",
        action="store_true",
        default=False,
        help="Test JWT login before sending activity",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=False,
        help="Parse and transform the log but do NOT send to API",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        default=False,
        help="Enable debug logging",
    )

    args = parser.parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    # ── Validate log file ─────────────────────────────────────────────
    log_path = Path(args.log)
    if not log_path.exists():
        log.error(f"Log file not found: {log_path}")
        sys.exit(1)

    log.info("=" * 60)
    log.info("PTOS Fake Agent Starting")
    log.info(f"  Log file  : {log_path}")
    log.info(f"  Device ID : {args.device_id}")
    log.info(f"  API URL   : {args.api}")
    log.info(f"  Mode      : {'LIVE' if args.live else 'ONE-SHOT'}")
    log.info(f"  Realtime  : {args.realtime}  ← timestamps shifted to now")
    log.info(f"  Dry run   : {args.dry_run}")
    log.info("=" * 60)

    # ── Parse ─────────────────────────────────────────────────────────
    records = parse_jsonl(str(log_path))
    if not records:
        log.error("No usable records found in log file. Check the file format.")
        sys.exit(1)

    # ── Shift timestamps if --realtime flag is set ────────────────────
    # This is the fix for historical log files scoring as 0.
    # The realtime scoring window is: now-4h → now
    # Without this shift, 2026-06-01 timestamps are outside the window.
    if args.realtime:
        records = shift_timestamps_to_now(records)

    # ── Transform ─────────────────────────────────────────────────────
    payload = transform_records(records, args.device_id)

    # ── Dry run preview ───────────────────────────────────────────────
    if args.dry_run:
        log.info("DRY RUN — payload preview (first 2 of each type):")
        for act in payload["activities"][:2]:
            log.info(f"  APP:     {json.dumps(act, indent=2)}")
        for b in payload["browser_activities"][:2]:
            log.info(f"  BROWSER: {json.dumps(b, indent=2)}")
        log.info("Dry run complete — nothing sent to API.")
        return

    # ── Build HTTP session ────────────────────────────────────────────
    http = build_http_session(max_retries=3, backoff=1.0)

    # ── Optional JWT login verification ──────────────────────────────
    if args.verify_login:
        token = login(http, args.api, args.email, args.password)
        log.info(f"JWT token (first 40 chars): {token[:40]}...")

    # ── Send ──────────────────────────────────────────────────────────
    if args.live:
        run_live_simulation(
            session=http,
            api_url=args.api,
            agent_api_key=args.agent_key,
            device_id=args.device_id,
            interval_seconds=args.interval,
            log_path=str(log_path),
            use_realtime=args.realtime,
        )
    else:
        success = send_bulk_activity(
            session=http,
            api_url=args.api,
            agent_api_key=args.agent_key,
            payload=payload,
            batch_size=args.batch_size,
        )
        if success:
            log.info("All activity sent successfully.")
            if args.realtime:
                log.info("  Realtime score will appear in ~5s after Celery processes.")
                log.info("  → GET /api/v1/scores/employees/{id}/realtime")
            else:
                log.info("  Timestamps are historical — trigger daily score manually:")
                log.info("  → POST /api/v1/scores/employees/{id}/calculate-daily?target_date=2026-06-01")
            log.info("  → GET /api/v1/dashboard/overview")
            log.info("  → GET /api/v1/alerts")
        else:
            log.error("✗ Some batches failed. Check the logs above.")
            sys.exit(1)


if __name__ == "__main__":
    main()