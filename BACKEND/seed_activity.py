"""
PTOS Complete End-to-End Activity Seeder
=========================================
Generates realistic activity for ALL employees in the PTOS database,
validates the complete pipeline, and prints a final report.

Safety:
  - Idempotent: checks for existing activity before generating new records.
  - Skips employees that already have activity (unless --force is passed).
  - Never inserts directly into PostgreSQL. Uses PTOS APIs only.

Pipeline covered:
  Agent → POST /activity/bulk → activity_logs + browser_activities
  Agent → POST /activity/idle → idle_times
  POST /scores/.../calculate-daily  → daily_score_summaries
  POST /scores/.../calculate-realtime → productivity_scores
  GET  /dashboard/overview → dashboard validation

Usage:
  python seed_activity.py                      # seed all employees without activity
  python seed_activity.py --dry-run            # preview without sending
  python seed_activity.py --force              # reseed even employees with activity
  python seed_activity.py --days 5             # number of historical days
  python seed_activity.py --validate-only      # skip seeding, only run validation
  python seed_activity.py --emp EMP001         # single employee

Environment variables (required):
  PTOS_API_URL    e.g. http://localhost:8000
  PTOS_EMAIL      e.g. admin@ptos.internal
  PTOS_PASSWORD   e.g. ChangeMe123!
  PTOS_AGENT_KEY  e.g. dev-agent-key-123
  PTOS_TIMEOUT    HTTP timeout seconds (default: 30)
"""

import argparse
import logging
import os
import random
import sys
import time
from datetime import date, datetime, timedelta, timezone
from typing import Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger("ptos-seeder")

# ── Config ────────────────────────────────────────────────────────────────────
API_URL   = os.environ.get("PTOS_API_URL",   "http://localhost:8000")
EMAIL     = os.environ.get("PTOS_EMAIL",     "admin@ptos.internal")
PASSWORD  = os.environ.get("PTOS_PASSWORD",  "ChangeMe123!")
AGENT_KEY = os.environ.get("PTOS_AGENT_KEY", "dev-agent-key-123")
TIMEOUT   = int(os.environ.get("PTOS_TIMEOUT", "30"))

# How many seconds to wait for Celery to process a score task
CELERY_WAIT_SECONDS = 6

# ── Activity pools ────────────────────────────────────────────────────────────
PRODUCTIVE_APPS = [
    ("Visual Studio Code", "app/services/{module}.py — {project} — VS Code",  "productive"),
    ("Visual Studio Code", "main.py — {project} — VS Code",                   "productive"),
    ("IntelliJ IDEA",      "{project} — IntelliJ IDEA",                       "productive"),
    ("PyCharm",            "{project} — PyCharm",                             "productive"),
    ("Terminal",           "bash — {project}",                                "productive"),
    ("Postman",            "Postman — {project} API",                         "productive"),
    ("Figma",              "{project} Design — Figma",                        "productive"),
    ("Slack",              "#{channel} — PTOS Slack",                         "productive"),
    ("Microsoft Teams",    "Meeting: {project} Standup — Teams",              "productive"),
    ("Zoom",               "Zoom — {project} Sprint Review",                  "productive"),
    ("Notion",             "{project} Docs — Notion",                         "productive"),
    ("Jira",               "PROJ-{ticket} — Jira",                           "productive"),
]
NEUTRAL_APPS = [
    ("Microsoft Edge",  "Gmail — Inbox",            "neutral"),
    ("Google Chrome",   "Google Calendar",          "neutral"),
    ("Microsoft Edge",  "Outlook — Mail",           "neutral"),
    ("Microsoft Edge",  "Confluence — {project}",   "neutral"),
    ("Microsoft Edge",  "Google Drive",             "neutral"),
]
UNPRODUCTIVE_APPS = [
    ("Microsoft Edge", "YouTube — Home",            "unproductive"),
    ("Microsoft Edge", "Instagram — Explore",       "unproductive"),
    ("Microsoft Edge", "Reddit — r/india",          "unproductive"),
    ("Microsoft Edge", "Flipkart — Electronics",    "unproductive"),
    ("Spotify",        "Spotify — Now Playing",     "unproductive"),
    ("WhatsApp",       "WhatsApp — Chats",          "unproductive"),
]
PRODUCTIVE_BROWSER = [
    ("github.com",           "GitHub — {project} PR #{ticket}",          "productive"),
    ("stackoverflow.com",    "fastapi async sqlalchemy — Stack Overflow", "productive"),
    ("docs.python.org",      "Python 3.11 Documentation",                "productive"),
    ("developer.mozilla.org","MDN Web Docs — JS Reference",              "productive"),
    ("aws.amazon.com",       "AWS Console — {project}",                  "productive"),
    ("figma.com",            "{project} — Design Figma",                 "productive"),
    ("notion.so",            "{project} Sprint Notes",                   "productive"),
    ("jira.atlassian.com",   "PROJ-{ticket}: {task} — Jira",            "productive"),
    ("chatgpt.com",          "ChatGPT — {project} debugging",            "productive"),
    ("linear.app",           "Linear — {project} Issues",                "productive"),
]
NEUTRAL_BROWSER = [
    ("mail.google.com",     "Inbox — Gmail",             "neutral"),
    ("calendar.google.com", "Google Calendar",           "neutral"),
    ("linkedin.com",        "LinkedIn — Feed",           "neutral"),
    ("meet.google.com",     "Meet — {project} Standup",  "neutral"),
    ("docs.google.com",     "{project} — Requirements",  "neutral"),
    ("medium.com",          "Engineering Blog — Medium", "neutral"),
]
UNPRODUCTIVE_BROWSER = [
    ("youtube.com",   "YouTube — Trending",          "unproductive"),
    ("instagram.com", "Instagram — Explore",         "unproductive"),
    ("reddit.com",    "Reddit — r/funny",            "unproductive"),
    ("amazon.in",     "Amazon.in — Deals",           "unproductive"),
    ("flipkart.com",  "Flipkart — Mobiles",          "unproductive"),
    ("netflix.com",   "Netflix — Continue Watching", "unproductive"),
    ("cricbuzz.com",  "Cricbuzz — Live Scores",      "unproductive"),
    ("zomato.com",    "Zomato — Order Food",         "unproductive"),
]

PROJECTS = ["ptos-backend","api-gateway","data-pipeline","mobile-app","dashboard-v2","auth-service"]
CHANNELS = ["engineering","general","backend-team","design-reviews","sprint-planning"]
MODULES  = ["auth_service","score_service","activity_service","team_service"]
TICKETS  = [str(random.randint(100, 999)) for _ in range(60)]
TASKS    = ["Fix bug","Implement feature","Review PR","Write tests","Update docs","Deploy"]
COMPANY  = "PTOS"

def fill(template: str, name: str = "user") -> str:
    try:
        return template.format(
            project=random.choice(PROJECTS),
            module=random.choice(MODULES),
            channel=random.choice(CHANNELS),
            ticket=random.choice(TICKETS),
            task=random.choice(TASKS),
            company=COMPANY,
            name=name.lower().replace(" ", "."),
        )
    except KeyError:
        return template

# ── Group profiles ────────────────────────────────────────────────────────────
GROUP_PROFILES = {
    "A": {
        "label": "Highly Productive", "expected_score": "80-95",
        "workday_hours": (8.0, 9.5),
        "time_split": {
            "productive_app": (0.55, 0.65), "productive_browser": (0.15, 0.20),
            "neutral_app": (0.05, 0.10),    "neutral_browser": (0.05, 0.08),
            "unproductive_app": (0.00, 0.02),"unproductive_browser": (0.00, 0.02),
            "idle": (0.03, 0.08),
        },
    },
    "B": {
        "label": "Productive", "expected_score": "60-80",
        "workday_hours": (7.5, 9.0),
        "time_split": {
            "productive_app": (0.40, 0.50), "productive_browser": (0.12, 0.18),
            "neutral_app": (0.10, 0.15),    "neutral_browser": (0.08, 0.12),
            "unproductive_app": (0.02, 0.06),"unproductive_browser": (0.03, 0.08),
            "idle": (0.05, 0.12),
        },
    },
    "C": {
        "label": "Average", "expected_score": "40-60",
        "workday_hours": (7.0, 8.5),
        "time_split": {
            "productive_app": (0.25, 0.35), "productive_browser": (0.08, 0.12),
            "neutral_app": (0.15, 0.20),    "neutral_browser": (0.12, 0.18),
            "unproductive_app": (0.08, 0.12),"unproductive_browser": (0.10, 0.15),
            "idle": (0.10, 0.18),
        },
    },
    "D": {
        "label": "Poor Productivity", "expected_score": "10-40",
        "workday_hours": (5.0, 7.5),
        "time_split": {
            "productive_app": (0.10, 0.20), "productive_browser": (0.03, 0.07),
            "neutral_app": (0.10, 0.15),    "neutral_browser": (0.08, 0.12),
            "unproductive_app": (0.15, 0.22),"unproductive_browser": (0.20, 0.30),
            "idle": (0.15, 0.25),
        },
    },
}

# ── Helpers ───────────────────────────────────────────────────────────────────

def fmt_ts(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")

def get_working_days(n: int) -> list[date]:
    days, d = [], date.today() - timedelta(days=1)
    while len(days) < n:
        if d.weekday() < 5:
            days.append(d)
        d -= timedelta(days=1)
    return days

def assign_groups(employees: list[dict]) -> dict[str, str]:
    """Assign A/B/C/D groups by alphabetical sort of employee_code."""
    sorted_emps = sorted(employees, key=lambda e: e["employee_code"])
    n = len(sorted_emps)
    a_end = max(1, int(n * 0.20))
    b_end = max(a_end + 1, int(n * 0.50))
    c_end = max(b_end + 1, int(n * 0.80))
    gmap  = {}
    for i, emp in enumerate(sorted_emps):
        if i < a_end:        gmap[emp["employee_code"]] = "A"
        elif i < b_end:      gmap[emp["employee_code"]] = "B"
        elif i < c_end:      gmap[emp["employee_code"]] = "C"
        else:                gmap[emp["employee_code"]] = "D"
    return gmap

# ── Schema validators ─────────────────────────────────────────────────────────

def _valid_ts(ts: str) -> bool:
    return bool(ts) and (ts.endswith("Z") or "+" in ts)

def validate_app(r: dict) -> tuple[bool, str]:
    if not r.get("device_id"):               return False, "no device_id"
    if not _valid_ts(r.get("timestamp","")):  return False, "bad timestamp"
    dur = r.get("duration_seconds")
    if not isinstance(dur, int) or not (0 <= dur <= 86400): return False, f"bad duration {dur}"
    return True, ""

def validate_browser(r: dict) -> tuple[bool, str]:
    if not r.get("device_id"):               return False, "no device_id"
    if not _valid_ts(r.get("timestamp","")):  return False, "bad timestamp"
    dur = r.get("duration_seconds")
    if not isinstance(dur, int) or not (0 <= dur <= 86400): return False, f"bad duration {dur}"
    return True, ""

def validate_idle(r: dict) -> tuple[bool, str]:
    if not r.get("device_id"):                  return False, "no device_id"
    if not _valid_ts(r.get("start_time","")):    return False, "bad start_time"
    dur = r.get("duration_seconds")
    if not isinstance(dur, int) or not (0 <= dur <= 86400): return False, f"bad duration {dur}"
    return True, ""

# ── Activity generator ────────────────────────────────────────────────────────

def _make_sessions(
    pool:          list[tuple],
    device_id:     str,
    emp_name:      str,
    is_browser:    bool,
    bucket_seconds:int,
    current_time:  datetime,
    workday_end:   datetime,
    group:         str,
) -> tuple[list, list, datetime]:
    """
    Break a bucket of seconds into individual sessions.
    Returns (app_records, browser_records, updated_current_time).
    """
    app_recs     = []
    browser_recs = []
    spent        = 0

    while spent < bucket_seconds and current_time < workday_end:
        rem          = bucket_seconds - spent
        session_max  = min(rem, 25 * 60)
        session_min  = min(2 * 60, session_max)
        if session_min > session_max:
            break
        dur          = random.randint(session_min, session_max)
        if current_time + timedelta(seconds=dur) > workday_end:
            break

        app_name, title_tmpl, _ = random.choice(pool)
        title = fill(title_tmpl, emp_name)
        ts    = fmt_ts(current_time)

        if is_browser:
            domain = app_name if "." in app_name else None
            browser_recs.append({
                "device_id":        device_id,
                "timestamp":        ts,
                "url":              None,
                "domain":           domain,
                "page_title":       title,
                "duration_seconds": int(dur),
                "browser_name":     "Microsoft Edge",
                "is_active_tab":    True,
            })
        else:
            app_recs.append({
                "device_id":        device_id,
                "timestamp":        ts,
                "application_name": app_name,
                "window_title":     title,
                "duration_seconds": int(dur),
                "is_active":        True,
                "metadata":         {"group": group, "seeded": True},
            })

        current_time += timedelta(seconds=dur + random.randint(0, 90))
        spent        += dur

    return app_recs, browser_recs, current_time


def generate_historical_day(
    emp_name:    str,
    device_id:   str,
    group:       str,
    target_date: date,
) -> dict:
    """
    Generate a full historical workday (09:00–18:00 UTC on target_date).
    Returns validated activities, browser_activities, idle_records.
    """
    profile = GROUP_PROFILES[group]
    total_s = int(random.uniform(*profile["workday_hours"]) * 3600)
    split   = profile["time_split"]

    allocated = {}
    remaining = total_s
    keys      = list(split.keys())
    for k in keys[:-1]:
        lo, hi       = split[k]
        s            = int(random.uniform(lo, hi) * total_s)
        allocated[k] = s
        remaining   -= s
    allocated[keys[-1]] = max(0, remaining)

    day_start = datetime(target_date.year, target_date.month, target_date.day,
                         9, 0, 0, tzinfo=timezone.utc)
    day_end   = day_start + timedelta(hours=9)
    cur       = day_start

    all_app, all_browser = [], []

    buckets = [
        ("productive_app",       PRODUCTIVE_APPS,       False),
        ("productive_browser",   PRODUCTIVE_BROWSER,    True),
        ("neutral_app",          NEUTRAL_APPS,          False),
        ("neutral_browser",      NEUTRAL_BROWSER,       True),
        ("unproductive_app",     UNPRODUCTIVE_APPS,     False),
        ("unproductive_browser", UNPRODUCTIVE_BROWSER,  True),
    ]
    random.shuffle(buckets)

    for cat, pool, is_browser in buckets:
        secs = allocated.get(cat, 0)
        if secs <= 0:
            continue
        a, b, cur = _make_sessions(pool, device_id, emp_name, is_browser, secs, cur, day_end, group)
        all_app.extend(a)
        all_browser.extend(b)

    # Build idle records from idle bucket
    idle_total   = allocated.get("idle", 0)
    idle_records = []
    if idle_total >= 60:
        num_periods = random.randint(1, 4)
        chunks      = []
        rem_idle    = idle_total
        for _ in range(num_periods - 1):
            chunk = random.randint(60, max(60, rem_idle // 2))
            chunks.append(chunk)
            rem_idle -= chunk
            if rem_idle < 60:
                break
        if rem_idle >= 60:
            chunks.append(rem_idle)

        day_span = int((day_end - day_start).total_seconds())
        for chunk in chunks:
            max_offset = max(0, day_span - chunk)
            if max_offset <= 0:
                continue
            offset     = random.randint(0, max_offset)
            idle_start = day_start + timedelta(seconds=offset)
            idle_end   = idle_start + timedelta(seconds=chunk)
            idle_records.append({
                "device_id":        device_id,
                "start_time":       fmt_ts(idle_start),
                "end_time":         fmt_ts(idle_end),
                "duration_seconds": int(chunk),
                "reason":           "no_input",
            })

    # Validate before returning
    valid_app     = [r for r in all_app     if validate_app(r)[0]]
    valid_browser = [r for r in all_browser if validate_browser(r)[0]]
    valid_idle    = [r for r in idle_records if validate_idle(r)[0]]

    return {
        "activities":         valid_app,
        "browser_activities": valid_browser,
        "idle_records":       valid_idle,
        "idle_seconds":       idle_total,
        "total_seconds":      total_s,
    }


def generate_realtime_activity(
    emp_name:  str,
    device_id: str,
    group:     str,
) -> dict:
    """
    Generate activity for the realtime scoring window: now-3.5h → now-2min.

    This ensures the backend's 4-hour rolling window finds data and produces
    a non-zero realtime score. Includes productive, neutral, and unproductive
    records so the score reflects the group's productivity tier.

    The window is anchored to TODAY's UTC time, not a historical date.
    """
    now        = datetime.now(timezone.utc)
    win_start  = now - timedelta(hours=3, minutes=30)
    win_end    = now - timedelta(minutes=2)
    profile    = GROUP_PROFILES[group]

    # Use a smaller time budget (3.5 hours max)
    total_s    = int(min(
        random.uniform(*profile["workday_hours"]) * 3600,
        (win_end - win_start).total_seconds() * 0.90,
    ))

    split     = profile["time_split"]
    allocated = {}
    remaining = total_s
    keys      = list(split.keys())
    for k in keys[:-1]:
        lo, hi       = split[k]
        s            = int(random.uniform(lo, hi) * total_s)
        allocated[k] = s
        remaining   -= s
    allocated[keys[-1]] = max(0, remaining)

    cur         = win_start
    all_app     = []
    all_browser = []

    buckets = [
        ("productive_app",       PRODUCTIVE_APPS,       False),
        ("productive_browser",   PRODUCTIVE_BROWSER,    True),
        ("neutral_app",          NEUTRAL_APPS,          False),
        ("neutral_browser",      NEUTRAL_BROWSER,       True),
        ("unproductive_app",     UNPRODUCTIVE_APPS,     False),
        ("unproductive_browser", UNPRODUCTIVE_BROWSER,  True),
    ]
    random.shuffle(buckets)

    for cat, pool, is_browser in buckets:
        secs = allocated.get(cat, 0)
        if secs <= 0:
            continue
        a, b, cur = _make_sessions(pool, device_id, emp_name, is_browser, secs, cur, win_end, group)
        all_app.extend(a)
        all_browser.extend(b)

    # One idle record inside the window
    idle_records = []
    idle_secs    = allocated.get("idle", 0)
    if idle_secs >= 60:
        win_span   = int((win_end - win_start).total_seconds())
        offset     = random.randint(0, max(0, win_span - idle_secs))
        idle_start = win_start + timedelta(seconds=offset)
        idle_end   = idle_start + timedelta(seconds=idle_secs)
        if idle_end <= win_end:
            idle_records.append({
                "device_id":        device_id,
                "start_time":       fmt_ts(idle_start),
                "end_time":         fmt_ts(idle_end),
                "duration_seconds": int(idle_secs),
                "reason":           "no_input",
            })

    valid_app     = [r for r in all_app     if validate_app(r)[0]]
    valid_browser = [r for r in all_browser if validate_browser(r)[0]]
    valid_idle    = [r for r in idle_records if validate_idle(r)[0]]

    return {
        "activities":         valid_app,
        "browser_activities": valid_browser,
        "idle_records":       valid_idle,
    }


# ── HTTP helpers ──────────────────────────────────────────────────────────────

def build_session() -> requests.Session:
    s     = requests.Session()
    retry = Retry(
        total=3, backoff_factor=1.5,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["POST", "GET"],
    )
    s.mount("http://",  HTTPAdapter(max_retries=retry))
    s.mount("https://", HTTPAdapter(max_retries=retry))
    return s

def login(session: requests.Session) -> str:
    log.info(f"Authenticating as {EMAIL} at {API_URL}...")
    try:
        r = session.post(f"{API_URL}/api/v1/auth/login",
                         json={"email": EMAIL, "password": PASSWORD}, timeout=TIMEOUT)
    except requests.exceptions.ConnectionError:
        log.error(f"Cannot connect to {API_URL}. Is the backend running?")
        sys.exit(1)
    if r.status_code != 200:
        log.error(f"Login failed [{r.status_code}]: {r.text}")
        sys.exit(1)
    token = r.json().get("access_token")
    if not token:
        log.error("No access_token in login response")
        sys.exit(1)
    log.info("Authenticated ✓")
    return token

def ah(token: str) -> dict:
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

def agh() -> dict:
    return {"X-Agent-API-Key": AGENT_KEY, "Content-Type": "application/json"}

# ── API wrappers ──────────────────────────────────────────────────────────────

def fetch_all_employees(session: requests.Session, token: str) -> list[dict]:
    out, page = [], 1
    while True:
        r = session.get(f"{API_URL}/api/v1/employees",
                        params={"page": page, "page_size": 100},
                        headers=ah(token), timeout=TIMEOUT)
        if r.status_code != 200:
            break
        data  = r.json()
        items = data.get("items", [])
        if not items:
            break
        out.extend(items)
        if page >= data.get("total_pages", 1):
            break
        page += 1
    return out


def check_employee_has_activity(
    session:     requests.Session,
    token:       str,
    employee_id: str,
) -> bool:
    """
    Returns True if this employee already has activity records.
    Uses GET /scores/employees/{id}/daily — if any daily summaries exist,
    activity has already been sent and scored for this employee.
    Falls back to checking realtime score existence.
    """
    # Check daily scores first (most reliable indicator)
    r = session.get(
        f"{API_URL}/api/v1/scores/employees/{employee_id}/daily",
        headers=ah(token), timeout=TIMEOUT,
    )
    if r.status_code == 200:
        records = r.json()
        if isinstance(records, list) and len(records) > 0:
            return True

    # Also check realtime score
    r2 = session.get(
        f"{API_URL}/api/v1/scores/employees/{employee_id}/realtime",
        headers=ah(token), timeout=TIMEOUT,
    )
    if r2.status_code == 200:
        return True

    return False


def send_bulk(session: requests.Session, payload: dict, dry_run: bool) -> bool:
    if dry_run:
        log.debug(f"    [DRY] bulk: {len(payload['activities'])} app + "
                  f"{len(payload['browser_activities'])} browser")
        return True
    r = session.post(f"{API_URL}/api/v1/activity/bulk",
                     json=payload, headers=agh(), timeout=TIMEOUT)
    if r.status_code == 202:
        return True
    log.warning(f"    bulk send [{r.status_code}]: {r.text[:120]}")
    return False


def send_idle(session: requests.Session, rec: dict, dry_run: bool) -> bool:
    if dry_run:
        log.debug(f"    [DRY] idle: {rec.get('duration_seconds')}s")
        return True
    r = session.post(f"{API_URL}/api/v1/activity/idle",
                     json=rec, headers=agh(), timeout=TIMEOUT)
    return r.status_code in (200, 202)


def trigger_daily(
    session: requests.Session, token: str,
    employee_id: str, target_date: str, dry_run: bool,
) -> bool:
    if dry_run:
        return True
    r = session.post(
        f"{API_URL}/api/v1/scores/employees/{employee_id}/calculate-daily",
        params={"target_date": target_date},
        headers=ah(token), timeout=TIMEOUT,
    )
    return r.status_code in (200, 202)


def trigger_realtime(
    session: requests.Session, token: str,
    employee_id: str, dry_run: bool,
) -> bool:
    if dry_run:
        return True
    r = session.post(
        f"{API_URL}/api/v1/scores/employees/{employee_id}/calculate-realtime",
        headers=ah(token), timeout=TIMEOUT,
    )
    return r.status_code in (200, 202)


# ── Validation helpers ────────────────────────────────────────────────────────

def get_daily_scores(
    session: requests.Session, token: str, employee_id: str,
) -> list[dict]:
    r = session.get(
        f"{API_URL}/api/v1/scores/employees/{employee_id}/daily",
        headers=ah(token), timeout=TIMEOUT,
    )
    if r.status_code == 200:
        return r.json() or []
    return []


def get_realtime_score(
    session: requests.Session, token: str, employee_id: str,
) -> Optional[dict]:
    r = session.get(
        f"{API_URL}/api/v1/scores/employees/{employee_id}/realtime",
        headers=ah(token), timeout=TIMEOUT,
    )
    if r.status_code == 200:
        return r.json()
    return None


def get_alerts(
    session: requests.Session, token: str, employee_id: str,
) -> list[dict]:
    r = session.get(
        f"{API_URL}/api/v1/alerts",
        params={"resolved": False},
        headers=ah(token), timeout=TIMEOUT,
    )
    if r.status_code == 200:
        items = r.json()
        if isinstance(items, list):
            return [a for a in items if a.get("employee_id") == employee_id]
    return []


def check_dashboard(session: requests.Session, token: str) -> bool:
    r = session.get(f"{API_URL}/api/v1/dashboard/overview",
                    headers=ah(token), timeout=TIMEOUT)
    return r.status_code == 200


# ── Progress bar ──────────────────────────────────────────────────────────────

def pbar(cur: int, total: int, label: str = "", width: int = 36) -> str:
    pct    = cur / total if total > 0 else 0
    filled = int(width * pct)
    bar    = "█" * filled + "░" * (width - filled)
    return f"\r  [{bar}] {cur}/{total}  {label:<30}"


# ── Core pipeline ─────────────────────────────────────────────────────────────

def process_employee(
    session:     requests.Session,
    token:       str,
    emp:         dict,
    group:       str,
    working_days: list[date],
    dry_run:     bool,
    force:       bool,
) -> dict:
    """
    Full pipeline for one employee:
      1. Check if activity exists (skip unless --force)
      2. Generate + send historical activity for each working day
      3. Generate + send realtime window activity (today)
      4. Trigger daily scores for all days
      5. Trigger realtime score
      6. Wait for Celery, then validate results
    Returns a result dict for the final report.
    """
    emp_id    = emp["id"]
    emp_code  = emp["employee_code"]
    emp_name  = emp.get("full_name", emp_code)
    device_id = emp.get("device_id") or ""
    profile   = GROUP_PROFILES[group]

    result = {
        "employee_code":    emp_code,
        "employee_name":    emp_name,
        "device_id":        device_id,
        "group":            group,
        "expected_score":   profile["expected_score"],
        "skipped":          False,
        "skip_reason":      "",
        "app_records":      0,
        "browser_records":  0,
        "idle_records":     0,
        "days_sent":        0,
        "realtime_sent":    False,
        "daily_scores":     0,
        "realtime_score":   None,
        "alerts":           0,
        "pass":             False,
        "fail_reasons":     [],
    }

    # ── Guard: no device_id ───────────────────────────────────────────
    if not device_id:
        result["skipped"]    = True
        result["skip_reason"] = "no device_id"
        log.warning(f"  {emp_code}: skipped — no device_id set")
        return result

    # ── Guard: already has activity ───────────────────────────────────
    if not force and not dry_run:
        has_activity = check_employee_has_activity(session, token, emp_id)
        if has_activity:
            result["skipped"]     = True
            result["skip_reason"] = "already has activity"
            log.info(f"  {emp_code}: skipped — already has activity records")
            return result

    # ── Step 1: Historical days ───────────────────────────────────────
    for work_day in working_days:
        day_data = generate_historical_day(emp_name, device_id, group, work_day)
        acts     = day_data["activities"]
        browser  = day_data["browser_activities"]
        idles    = day_data["idle_records"]

        if acts or browser:
            ok = send_bulk(session, {
                "device_id":          device_id,
                "activities":         acts,
                "browser_activities": browser,
            }, dry_run)
            if ok:
                result["app_records"]     += len(acts)
                result["browser_records"] += len(browser)
                result["days_sent"]       += 1

        for idle_rec in idles:
            ok = send_idle(session, idle_rec, dry_run)
            if ok:
                result["idle_records"] += 1

        if not dry_run:
            time.sleep(0.05)

    # ── Step 2: Realtime window activity ─────────────────────────────
    # Always uses today's timestamps so the 4h scoring window captures it
    rt_data = generate_realtime_activity(emp_name, device_id, group)
    rt_acts    = rt_data["activities"]
    rt_browser = rt_data["browser_activities"]
    rt_idles   = rt_data["idle_records"]

    if rt_acts or rt_browser:
        ok = send_bulk(session, {
            "device_id":          device_id,
            "activities":         rt_acts,
            "browser_activities": rt_browser,
        }, dry_run)
        if ok:
            result["app_records"]     += len(rt_acts)
            result["browser_records"] += len(rt_browser)
            result["realtime_sent"]   = True

    for idle_rec in rt_idles:
        ok = send_idle(session, idle_rec, dry_run)
        if ok:
            result["idle_records"] += 1

    if dry_run:
        result["pass"] = True
        return result

    # ── Step 3: Trigger daily scores for all historical days ──────────
    for work_day in working_days:
        trigger_daily(session, token, emp_id, str(work_day), dry_run)
        time.sleep(0.08)

    # Also trigger daily score for today (realtime data)
    trigger_daily(session, token, emp_id, str(date.today()), dry_run)

    # ── Step 4: Trigger realtime score ────────────────────────────────
    trigger_realtime(session, token, emp_id, dry_run)

    # ── Step 5: Wait for Celery to process ───────────────────────────
    time.sleep(CELERY_WAIT_SECONDS)

    # ── Step 6: Validate results ──────────────────────────────────────
    daily_recs   = get_daily_scores(session, token, emp_id)
    rt_score_rec = get_realtime_score(session, token, emp_id)
    alerts       = get_alerts(session, token, emp_id)

    result["daily_scores"]   = len(daily_recs)
    result["realtime_score"] = rt_score_rec.get("score") if rt_score_rec else None
    result["alerts"]         = len(alerts)

    # Determine PASS/FAIL
    fail_reasons = []
    if result["app_records"] == 0:
        fail_reasons.append("no app records sent")
    if result["browser_records"] == 0:
        fail_reasons.append("no browser records sent")
    if result["idle_records"] == 0:
        fail_reasons.append("no idle records sent")
    if result["daily_scores"] == 0:
        fail_reasons.append("no daily score summaries")
    if result["realtime_score"] is None:
        fail_reasons.append("no realtime score")
    elif result["realtime_score"] == 0.0:
        fail_reasons.append("realtime score is 0 (check Celery + timestamp window)")

    result["fail_reasons"] = fail_reasons
    result["pass"]         = len(fail_reasons) == 0

    return result


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="PTOS Complete End-to-End Activity Seeder",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python seed_activity.py                    # seed employees without activity
  python seed_activity.py --dry-run          # preview only
  python seed_activity.py --force            # reseed even if activity exists
  python seed_activity.py --days 5           # 5 historical working days
  python seed_activity.py --emp EMP001       # single employee
  python seed_activity.py --validate-only    # skip seeding, only validate
  python seed_activity.py --force --days 7   # full reseed, 7 days

Environment variables:
  PTOS_API_URL    API base URL       (default: http://localhost:8000)
  PTOS_EMAIL      Admin email        (default: admin@ptos.internal)
  PTOS_PASSWORD   Admin password     (default: ChangeMe123!)
  PTOS_AGENT_KEY  Agent API key      (default: dev-agent-key-123)
  PTOS_TIMEOUT    HTTP timeout secs  (default: 30)
        """,
    )
    parser.add_argument("--days",          type=int,  default=5,
        help="Number of historical working days to generate (default: 5)")
    parser.add_argument("--emp",           type=str,  default=None,
        help="Process only this employee code")
    parser.add_argument("--force",         action="store_true", default=False,
        help="Reseed employees that already have activity records")
    parser.add_argument("--validate-only", action="store_true", default=False,
        help="Skip seeding — only run validation checks on existing data")
    parser.add_argument("--dry-run",       action="store_true", default=False,
        help="Preview all actions without sending any data")
    parser.add_argument("--verbose",       action="store_true", default=False,
        help="Enable debug logging")
    args = parser.parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    session = build_session()
    token   = login(session)

    # Fetch employees
    log.info("Fetching employees from API...")
    all_employees = fetch_all_employees(session, token)
    if not all_employees:
        log.error("No employees found. Run seed_employees.py first.")
        sys.exit(1)
    log.info(f"Found {len(all_employees)} employees")

    # Filter to single employee if requested
    if args.emp:
        all_employees = [e for e in all_employees if e["employee_code"] == args.emp]
        if not all_employees:
            log.error(f"Employee '{args.emp}' not found in database")
            sys.exit(1)

    # Assign productivity groups
    group_map = assign_groups(all_employees)
    gc        = {"A":0,"B":0,"C":0,"D":0}
    for g in group_map.values():
        gc[g] += 1
    log.info(f"Groups: A={gc['A']} B={gc['B']} C={gc['C']} D={gc['D']}")

    # Working days
    working_days = get_working_days(args.days)
    log.info(f"Historical days: {[str(d) for d in working_days]}")
    log.info(f"Realtime window: last 3.5h ending at now-2min (UTC)")
    log.info(f"Force reseed   : {args.force}")
    log.info(f"Dry run        : {args.dry_run}")

    if args.validate_only:
        log.info("\n── VALIDATE-ONLY MODE ──────────────────────────────────────")
        results = []
        for i, emp in enumerate(all_employees, 1):
            emp_id   = emp["id"]
            emp_code = emp["employee_code"]
            print(pbar(i, len(all_employees), emp_code), end="", flush=True)
            daily     = get_daily_scores(session, token, emp_id)
            rt        = get_realtime_score(session, token, emp_id)
            alerts    = get_alerts(session, token, emp_id)
            group     = group_map.get(emp_code, "C")
            results.append({
                "employee_code":  emp_code,
                "employee_name":  emp.get("full_name", ""),
                "device_id":      emp.get("device_id",""),
                "group":          group,
                "expected_score": GROUP_PROFILES[group]["expected_score"],
                "skipped":        False,
                "skip_reason":    "",
                "app_records":    1,
                "browser_records":1,
                "idle_records":   1,
                "days_sent":      0,
                "realtime_sent":  False,
                "daily_scores":   len(daily),
                "realtime_score": rt.get("score") if rt else None,
                "alerts":         len(alerts),
                "pass":           len(daily) > 0 and rt is not None,
                "fail_reasons":   (
                    (["no daily scores"] if not daily else []) +
                    (["no realtime score"] if rt is None else [])
                ),
            })
        print()
        print_report(results, args.dry_run)
        return

    # ── Main seeding loop ─────────────────────────────────────────────
    log.info(f"\n{'='*65}")
    log.info(f"Starting seed: {len(all_employees)} employees × "
             f"{args.days} historical days + 1 realtime window")
    log.info(f"{'='*65}\n")

    results    = []
    total      = len(all_employees)

    for i, emp in enumerate(all_employees, 1):
        emp_code = emp["employee_code"]
        group    = group_map.get(emp_code, "C")
        profile  = GROUP_PROFILES[group]

        print(pbar(i, total, f"{emp_code} [{group}]"), end="", flush=True)

        result = process_employee(
            session      = session,
            token        = token,
            emp          = emp,
            group        = group,
            working_days = working_days,
            dry_run      = args.dry_run,
            force        = args.force,
        )
        results.append(result)

        status = "SKIP" if result["skipped"] else ("PASS" if result["pass"] else "FAIL")
        log.debug(
            f"  {emp_code}: {status} | "
            f"app={result['app_records']} browser={result['browser_records']} "
            f"idle={result['idle_records']} daily={result['daily_scores']} "
            f"rt={result['realtime_score']}"
        )

    print()
    print_report(results, args.dry_run)

    # Validate dashboard endpoint
    log.info("\nValidating dashboard endpoint...")
    ok = check_dashboard(session, token)
    log.info(f"  GET /dashboard/overview → {'✓ 200 OK' if ok else '✗ FAILED'}")


def print_report(results: list[dict], dry_run: bool) -> None:
    """Print the complete final report table."""
    W = 130
    log.info(f"\n{'='*W}")
    log.info(f"FINAL REPORT {'(DRY-RUN)' if dry_run else ''}")
    log.info(f"{'='*W}")

    # Header
    log.info(
        f"  {'CODE':<10} {'NAME':<28} {'GRP':<4} {'EXPECTED':<10} "
        f"{'APP':<6} {'BROW':<6} {'IDLE':<6} "
        f"{'DAILY':<7} {'RT SCORE':<10} {'ALERTS':<7} {'STATUS':<8}"
    )
    log.info(f"  {'─'*128}")

    seeded   = 0
    skipped  = 0
    passed   = 0
    failed   = 0
    tot_daily  = 0
    tot_rt   = 0
    tot_alerts = 0

    for r in results:
        if r["skipped"]:
            status = f"SKIP({r['skip_reason'][:12]})"
            skipped += 1
        elif r.get("pass"):
            status = "✓ PASS"
            passed += 1
            seeded += 1
        else:
            status = "✗ FAIL"
            failed += 1
            seeded += 1

        rt_val = f"{r['realtime_score']:.1f}" if r["realtime_score"] is not None else "—"
        log.info(
            f"  {r['employee_code']:<10} {r['employee_name'][:27]:<28} "
            f"{r['group']:<4} {r['expected_score']:<10} "
            f"{r['app_records']:<6} {r['browser_records']:<6} {r['idle_records']:<6} "
            f"{r['daily_scores']:<7} {rt_val:<10} {r['alerts']:<7} {status:<8}"
        )
        if r.get("fail_reasons"):
            log.info(f"             ↳ {', '.join(r['fail_reasons'])}")

        tot_daily  += r["daily_scores"]
        tot_rt     += 1 if r["realtime_score"] is not None else 0
        tot_alerts += r["alerts"]

    log.info(f"  {'─'*128}")
    log.info(f"\n  TOTALS")
    log.info(f"  {'─'*40}")
    log.info(f"  Total Employees        : {len(results)}")
    log.info(f"  Employees Seeded       : {seeded}")
    log.info(f"  Employees Skipped      : {skipped}")
    log.info(f"  Validation PASS        : {passed}")
    log.info(f"  Validation FAIL        : {failed}")
    log.info(f"  Daily Scores Created   : {tot_daily}")
    log.info(f"  Realtime Scores Created: {tot_rt}")
    log.info(f"  Alerts Generated       : {tot_alerts}")
    log.info(f"{'='*W}")

    if not dry_run and failed == 0 and skipped < len(results):
        log.info("\n✓ All seeded employees passed end-to-end validation.")
        log.info("  Dashboard, scores, and alerts are fully populated.")
    elif failed > 0:
        log.warning(f"\n⚠ {failed} employees failed validation. Review FAIL rows above.")

    log.info(f"\n  Useful next commands:")
    log.info(f"    GET /api/v1/dashboard/overview")
    log.info(f"    GET /api/v1/alerts")
    log.info(f"    GET /api/v1/scores/employees/{{id}}/daily")
    log.info(f"    GET /api/v1/scores/employees/{{id}}/realtime")


if __name__ == "__main__":
    main()
