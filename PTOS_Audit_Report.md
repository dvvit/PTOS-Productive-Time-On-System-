# PTOS Activity Tracking System — Comprehensive Architectural Audit Report

**Date:** June 19, 2026  
**Auditor:** Senior Full-Stack Engineer & Security Auditor  
**Codebase Version:** Deployment ZIP (`ptos_deployment.zip`)  
**Components Reviewed:** Windows OS Agent (Python), FastAPI Backend, React/TS/Vite Frontend

---

## 1. Executive Summary

The PTOS system demonstrates solid architectural thinking and a clean three-tier separation of concerns. The core session-tracking logic is well-engineered, and the CSV-to-aggregation pipeline shows careful consideration of the duplicate-count problem. However, the system has **five blockers** that prevent safe production deployment, the most critical being a **hardcoded Gemini API key committed to the `.env` file** and **mock admin authentication that bypasses all access control**. There are also several medium-priority bugs in the agent's aggregation and sync logic, and incomplete pharmaceutical department coverage in the frontend. Overall this is good internship-level work that is close to deployment-ready but must address the security and correctness issues below first.

**Overall Rating: ⚠️ Requires Minor-to-Moderate Fixes Before Deployment**

---

## 2. Component-by-Component Audit

---

### 2.1 Agent — `agent.py`, `collector/logger.py`, `collector/session_tracker.py`

#### ✅ What's Done Well

- **Clean shutdown sequence.** `agent.py` calls `session_tracker.flush()` first, then `activity_logger.close()`. This is the correct order: the final session is closed (which calls `logger.write()` → `_aggregate_event()`), then the logger's `close()` method triggers the blocking `_sync_data()` call. The chain works correctly.
- **Idle-aware duration.** `ActiveSession.pause_clock()` / `resume_clock()` correctly accumulates only non-idle wall time using `time.time()` (not `time.monotonic()`), which avoids inflated duration after sleep/resume. This is a thoughtful choice.
- **Lock file.** `LockFile` prevents duplicate agent instances — critical for correct aggregation.
- **CSV date rotation.** `_get_file()` compares today's UTC date before every write, so daily rollover works even for long-running agents that cross midnight.

#### 🔴 Bug #1 — CSV File Locking vs. Aggregation: Split-Lock Race Condition

In `logger.py → write()`:

```python
with self._lock:
    self._get_file()
    self._csv_writer.writerow(row)
    self._file.flush()

# Update local aggregation state (OUTSIDE the lock)
self._aggregate_event(event)
```

`_aggregate_event()` calls `_save_state()` which writes `aggregated_state.json`. Both `_lock` and `_state_lock` are held at different times, so a write to state can interleave with another `write()` call's file-open. More importantly, if the process is killed between the CSV write and the `_save_state()` call, the CSV will have a row the aggregated state does not yet reflect. On the next startup, `unsent_seconds` will be underreported for the last session before the crash.

**Fix:** Not necessarily merging the locks (that would reduce throughput), but acknowledging this gap as a known limitation is required. For true crash-safety, consider writing to the CSV and to a WAL (write-ahead log) in an atomic pair, or accept the ~1 session gap on unclean exit as documented behaviour.

#### 🔴 Bug #2 — `_aggregate_event` Uses Integer Division, Drops Sub-Second Durations

```python
duration_s = event.get("duration_ms", 0) // 1000
if duration_s <= 0:
    return
```

Any session shorter than 1 second is silently discarded from the aggregated state (and thus never uploaded). Sessions of 999 ms are frequent during rapid window switching. Use `round()` or accumulate in milliseconds and convert only at upload time.

#### 🟡 Bug #3 — `_sync_data` Partial-Failure Leaves State Inconsistent

In `_sync_data()`, the idle events are only uploaded if the activity bulk POST succeeded (`if success`). If there are 50 idle events and event #20 fails mid-loop, the code `break`s and does **not** reset `unsent_seconds` for the activities that already succeeded. On next sync, those activities are re-uploaded, creating duplicate rows in the backend database.

**Fix:** Use a two-phase approach: (1) collect what you intend to send, (2) send it, (3) only then clear those exact entries. Also process idle events independently of activity success/failure.

#### 🟡 Bug #4 — `_load_state` Calls `_flush_old_state_unsent` Without `_state_lock`

```python
if saved_state.get("date") == today:
    self._state = saved_state
else:
    self._flush_old_state_unsent(saved_state)  # No lock held
    self._save_state()                          # No lock held
```

This runs in `__init__` before the uploader thread starts, so there is **no actual race at init time**. However, `_uploader_thread.start()` is called at the bottom of `__init__`. If `_load_state` is slow (network call in `_flush_old_state_unsent`), the uploader thread could theoretically start before the init completes if `__init__` is restructured in future. Annotate this ordering assumption clearly in the code.

#### 🟡 Bug #5 — `_uploader_loop` Uses a Separate `_stop_event`, but `close()` Uses `_state_lock` Too Late

`ActivityLogger` creates its own `self._stop_event = threading.Event()` but the `agent.py` shutdown uses a **different** module-level `stop_event`. When `stop_event` (agent's) is set, `session_tracker.flush()` and `activity_logger.close()` are called. `close()` sets `self._stop_event` to stop the uploader loop, then immediately calls `_sync_data()`. This is correct. However, the uploader thread's `_stop_event.wait(30.0)` initial boot delay means it may still be in its sleep and `join(timeout=2.0)` may return before the thread actually exits. This is a minor join race — increase the join timeout or check `.is_alive()` after join.

#### 🟡 Missing Feature — No Backpressure on `idle_events` List

`self._state["idle_events"]` is an unbounded list. If the backend is unreachable for days, this list grows without limit in `aggregated_state.json`. Add a max cap (e.g., 500 events) with a warning log.

#### ✅ `session_tracker.py` — Generally Clean

- `_maybe_checkpoint` correctly uses `time.monotonic()` (not wall time) for checkpoint interval, avoiding skipped checkpoints after sleep.
- `_same_session` using `(process_id, window_title)` is the correct key — handles multiple windows of the same process.
- UAC prompt detection and deduplication by `_last_uac_pid` is a nice touch.

---

### 2.2 Backend — `gemini_service.py`, `activity.py`

#### ✅ What's Done Well

- **Graceful Gemini fallback.** If `GEMINI_API_KEY` is absent or any HTTP error occurs, the system falls back to keyword heuristics. This ensures the pipeline never blocks on an external API.
- **LLM response hardening.** Stripping non-alphanumeric characters from the Gemini response is good defensive parsing. `maxOutputTokens: 5` constrains the model appropriately.
- **Timeout enforcement.** `httpx.AsyncClient(timeout=8.0)` prevents Gemini latency from stalling the ingestion pipeline.
- **Config validation at startup.** Pydantic-settings will refuse to start if required fields (`DATABASE_URL`, etc.) are missing, which is production-safe.

#### 🔴 Security Issue #1 — GEMINI API KEY COMMITTED TO `.env`

```
GEMINI_API_KEY=YOUR_GEMINI_API_KEY_HERE
```

A live API key is committed in `BACKEND/.env`. This key should be **rotated immediately** in Google Cloud Console. The `.env` file must be added to `.gitignore` and replaced with a `.env.example` template (one already exists as `seed_employees.env.example` — apply the same pattern to the main `.env`).

#### 🔴 Security Issue #2 — Mock Authentication Bypasses All RBAC

```python
# MOCK AUTH FOR DEMO: Automatically return an Admin user
return User(
    id=uuid.uuid4(),
    email="admin@example.com",
    role=UserRole.ADMIN,
    ...
)
```

Every single request to every endpoint — including employee creation, deletion, and score viewing — is served as an unauthenticated admin. The `require_admin` and `require_admin_or_manager` guards are effectively no-ops. **This must not be deployed to production in this state.** Real JWT validation using `decode_token()` (already implemented in `security.py`) must be wired in before go-live.

#### 🟡 Gemini Prompt — Minor Pharmaceutical Context Gap

The Gemini prompt lists: *Marketing, Sales, IT, Purchase, Procurement, Finance, R&D, Quality Control.* It omits departments present in the frontend form: **HR, Operations, Management, Design, Engineering**. A pharmaceutical HR employee accessing BambooHR or Workday would be classified as "neutral" or potentially "unproductive" instead of "productive". Align the prompt's department list with the actual department enum.

#### 🟡 Cache Eviction Strategy Is Nuclear

```python
if len(self._cache) >= self._cache_max_size:
    self._cache.clear()
```

Clearing the entire 2,000-entry cache at once causes a thundering herd: all subsequent requests re-hit the Gemini API simultaneously. Use an LRU eviction strategy instead (Python's `functools.lru_cache` or `collections.OrderedDict`).

#### 🟡 Agent API Key Validation Is Effectively Absent

```python
# For now accept any non-empty key — replace with DB lookup in production
if not x_agent_api_key:
    raise HTTPException(status_code=401, detail="Agent API key required")
```

Any non-empty string is accepted. This means any actor who discovers the endpoint can submit arbitrary activity data for any `device_id`. Implement DB-backed key validation before production.

#### ✅ Activity Endpoint Design

The `BulkActivityIngest` endpoint correctly returns `202 Accepted` (async processing). Using a separate `X-Agent-API-Key` header (not JWT) for device auth is architecturally correct — agents cannot interactively log in.

---

### 2.3 Frontend — `employeeService.ts`, `EmployeeTable.tsx`, `AddEmployeeModal.tsx`, `EditEmployeeModal.tsx`

#### ✅ What's Done Well

- **Mock data fully removed.** `data/employees.ts` exports an empty array with a clear comment. No component imports from it (confirmed by reading all component files). All state is server-driven. ✅
- **Real-time polling.** `EmployeeTable` polls every 5 seconds via `setInterval`, clearing it on unmount. This is correct for a monitoring dashboard.
- **Field mapping is correct.** `AddEmployeeModal` sends `{ employee_code, full_name, email, job_title, department, device_id, notes }` — matching the backend `EmployeeCreate` schema. `EditEmployeeModal` sends `{ full_name, job_title, department, status, device_id, notes }` — matching `EmployeeUpdate`.
- **Department case normalization.** `getBackendDept()` in `EditEmployeeModal` downcases and maps aliases ("development" → "engineering") before sending to the backend. A good defensive touch.

#### 🔴 Auth Token Never Sent from Frontend

`employeeService.ts` makes all requests without an `Authorization: Bearer <token>` header:

```typescript
const response = await fetch('/api/v1/employees?page_size=100');
// No Authorization header
```

This works today **only because** the backend mock auth returns an admin for every unauthenticated request. Once real auth is wired into the backend, every frontend API call will get a `401`. The service layer needs to read a stored JWT (from `localStorage` or a React context) and attach it to all requests.

#### 🟡 Department Options Mismatch Between Frontend and Backend (and Gemini Prompt)

The `AddEmployeeModal` department select offers:
`engineering, design, marketing, sales, hr, finance, operations, management, other`

But the Gemini prompt only contextualizes: `Marketing, Sales, IT, Procurement, Finance, R&D, Quality Control`

This means employees in `engineering`, `design`, `hr`, `operations`, and `management` departments will be misclassified by the Gemini prompt. All three layers (frontend options, backend DB enum, Gemini prompt) must use the same canonical department list.

#### 🟡 Client-Side Filtering Fetches All Records

`getFilteredEmployees()` fetches all 100 employees and filters in the browser. The `getEmployees()` call in `EmployeeTable` also fetches 100 and filters client-side. With a large employee count this will be slow and exposes all employee data to the client regardless of filter. Move filtering to the server (the `list_employees` endpoint already accepts `department` and `status` query params — use them).

#### 🟡 `getEmployeeById` Returns a Partial Object with Placeholder Data

```typescript
weeklyPTOS: [{day: "Today", score: Math.round(emp.ptos_score || 0)}],
softwareUsage: [{name: emp.current_app || "None", hours: 1}],
activity: { activeTime: "Recent", idleTime: "None", applicationsUsed: ..., tasksCompleted: 0 }
```

The "View" detail modal receives hardcoded placeholder strings (`"Recent"`, `"None"`, `hours: 1`). This is misleading for a production monitoring tool — these fields should either fetch real score/activity history or be clearly labeled as "Not available."

#### 🟡 No Auth State or Login Flow in Frontend

There is no login page, no token management, no route guards. While the mock backend makes this invisible today, the frontend architecture has no concept of authentication, meaning implementing real auth will require adding an entire authentication layer from scratch.

#### ✅ `EmployeeTable` — Correct Refresh Pattern

`triggerRefresh()` increments a counter included in the `useEffect` dependency array, which is the idiomatic React way to force a re-fetch. The loading state also correctly distinguishes "initial load" (shows spinner) from "poll refresh" (shows stale data while refreshing), avoiding UI flicker.

---

## 3. Identified Issues / Edge Cases Summary

| # | Severity | Component | Issue |
|---|----------|-----------|-------|
| 1 | 🔴 CRITICAL | Backend `.env` | Live Gemini API key committed to source control — rotate immediately |
| 2 | 🔴 CRITICAL | Backend Auth | Mock admin auth bypasses all RBAC — every endpoint is public |
| 3 | 🔴 HIGH | Frontend | No auth token sent in API requests — will break when real auth is enabled |
| 4 | 🔴 HIGH | Agent Logger | Split-lock between CSV write and state aggregation — data can desync on crash |
| 5 | 🟡 MEDIUM | Agent Logger | Integer division drops sessions < 1 second from aggregated state |
| 6 | 🟡 MEDIUM | Agent Logger | Partial upload failure in `_sync_data` can create duplicate DB records |
| 7 | 🟡 MEDIUM | Agent Logger | Unbounded `idle_events` list grows indefinitely when backend unreachable |
| 8 | 🟡 MEDIUM | Backend Auth | Agent API key validation accepts any non-empty string |
| 9 | 🟡 MEDIUM | Gemini Service | Cache clear-all on overflow causes thundering herd against Gemini API |
| 10 | 🟡 MEDIUM | Gemini Prompt | Department list in prompt doesn't match frontend/backend department enums |
| 11 | 🟡 MEDIUM | Frontend | Client-side filtering fetches all 100 records unnecessarily |
| 12 | 🟡 MEDIUM | Frontend | `getEmployeeById` returns hardcoded placeholder data in detail view |
| 13 | 🟡 LOW | Agent Logger | Uploader thread `join(timeout=2.0)` may return before thread actually exits |
| 14 | 🟡 LOW | Frontend | No login page, route guards, or token lifecycle management |

---

## 4. Final Verdict

### ⚠️ REQUIRES MODERATE FIXES — Not Deployment-Ready in Current State

The architecture is sound. The session-tracking core is well-designed. The CSV/aggregation dual-write approach is thoughtful. The Gemini integration is resilient. The frontend CRUD wiring is correct and clean. This is genuinely good work.

However, two security blockers make production deployment dangerous today:

1. **The committed API key is a live credential.** It must be rotated and the file must never be committed again.
2. **Mock authentication means the backend is completely unauthenticated.** Any user who finds the API URL has full admin access.

### Recommended Fix Sequence (Priority Order)

**This week — before any deployment:**
1. Rotate the exposed Gemini API key immediately via Google Cloud Console.
2. Add `.env` to `.gitignore` and purge it from git history (`git filter-branch` or BFG).
3. Wire real JWT validation into `get_current_user()` using the already-implemented `decode_token()`.
4. Add `Authorization: Bearer <token>` header to all `employeeService.ts` fetch calls, reading the token from a React auth context or `localStorage`.

**Next sprint — before first real user:**
5. Fix `duration_s` integer division bug in `_aggregate_event` (use `round()`).
6. Fix `_sync_data` partial-failure handling with a proper two-phase commit.
7. Align the Gemini prompt's department list with the frontend select options and backend enum.
8. Replace `self._cache.clear()` with LRU eviction.
9. Add a cap on `idle_events` list size.

**Backlog — before scaling:**
10. Move employee list filtering to server-side query params.
11. Replace `getEmployeeById` placeholder data with real score/activity history API calls.
12. Implement per-device API key registration and DB-backed validation for the agent auth.
13. Add a login page and route guards to the frontend.

---

*This audit was conducted via static analysis of the full source tree. No dynamic testing was performed. All findings are based on code logic and known patterns.*
