"""
PTOS Employee Seeder
====================
Creates 5 managers + 50 realistic Indian employees via the PTOS API.
Never touches the database directly — uses only PTOS REST endpoints.

Usage:
  python seed_employees.py                  # seed employees
  python seed_employees.py --dry-run        # preview without creating
  python seed_employees.py --cleanup        # delete seeded employees
  python seed_employees.py --cleanup --dry-run  # preview cleanup

Environment variables (required):
  PTOS_API_URL    e.g. http://localhost:8000
  PTOS_EMAIL      e.g. admin@ptos.internal
  PTOS_PASSWORD   e.g. ChangeMe123!

Optional:
  PTOS_TIMEOUT    HTTP timeout in seconds (default: 15)
"""

import argparse
import json
import logging
import os
import sys
import time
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

# ── Configuration ─────────────────────────────────────────────────────────────
API_URL  = os.environ.get("PTOS_API_URL",  "http://localhost:8000")
EMAIL    = os.environ.get("PTOS_EMAIL",    "admin@ptos.internal")
PASSWORD = os.environ.get("PTOS_PASSWORD", "ChangeMe123!")
TIMEOUT  = int(os.environ.get("PTOS_TIMEOUT", "15"))

# ── Seed data ─────────────────────────────────────────────────────────────────
# Tag used to track seeded employees for cleanup
SEED_TAG = "[SEEDED]"

# ─────────────────────────────────────────────────────────────────────────────
# MANAGERS (5)
# Created first so their UUIDs can be used as manager_id for employees.
# Notes field is tagged for cleanup identification.
# ─────────────────────────────────────────────────────────────────────────────
MANAGERS = [
    {
        "employee_code": "MGR001",
        "full_name":     "Rajesh Kumar Sharma",
        "email":         "rajesh.sharma@ptos.internal",
        "job_title":     "Engineering Manager",
        "department":    "engineering",
        "device_id":     "LAPTOP-MGR001",
        "notes":         f"{SEED_TAG} Head of Engineering",
    },
    {
        "employee_code": "MGR002",
        "full_name":     "Priya Venkataraman",
        "email":         "priya.venkataraman@ptos.internal",
        "job_title":     "Design Manager",
        "department":    "design",
        "device_id":     "LAPTOP-MGR002",
        "notes":         f"{SEED_TAG} Head of Design",
    },
    {
        "employee_code": "MGR003",
        "full_name":     "Amit Desai",
        "email":         "amit.desai@ptos.internal",
        "job_title":     "Sales Manager",
        "department":    "sales",
        "device_id":     "LAPTOP-MGR003",
        "notes":         f"{SEED_TAG} Head of Sales",
    },
    {
        "employee_code": "MGR004",
        "full_name":     "Sunita Reddy",
        "email":         "sunita.reddy@ptos.internal",
        "job_title":     "HR Manager",
        "department":    "hr",
        "device_id":     "LAPTOP-MGR004",
        "notes":         f"{SEED_TAG} Head of Human Resources",
    },
    {
        "employee_code": "MGR005",
        "full_name":     "Vikram Malhotra",
        "email":         "vikram.malhotra@ptos.internal",
        "job_title":     "Operations Manager",
        "department":    "operations",
        "device_id":     "LAPTOP-MGR005",
        "notes":         f"{SEED_TAG} Head of Operations",
    },
]

# ─────────────────────────────────────────────────────────────────────────────
# EMPLOYEES (50)
# Distributed across all departments with realistic Indian names and titles.
# manager_id is resolved at runtime after managers are created.
# manager_key maps to one of "MGR001"–"MGR005" codes.
# ─────────────────────────────────────────────────────────────────────────────
EMPLOYEES = [
    # ── Engineering (14 employees) ────────────────────────────────────
    {
        "employee_code": "EMP001", "full_name": "Arjun Nair",
        "email": "arjun.nair@ptos.internal",
        "job_title": "Senior Software Engineer", "department": "engineering",
        "manager_key": "MGR001",
    },
    {
        "employee_code": "EMP002", "full_name": "Divya Krishnamurthy",
        "email": "divya.krishnamurthy@ptos.internal",
        "job_title": "Software Engineer", "department": "engineering",
        "manager_key": "MGR001",
    },
    {
        "employee_code": "EMP003", "full_name": "Rahul Gupta",
        "email": "rahul.gupta@ptos.internal",
        "job_title": "Backend Developer", "department": "engineering",
        "manager_key": "MGR001",
    },
    {
        "employee_code": "EMP004", "full_name": "Sneha Pillai",
        "email": "sneha.pillai@ptos.internal",
        "job_title": "Frontend Developer", "department": "engineering",
        "manager_key": "MGR001",
    },
    {
        "employee_code": "EMP005", "full_name": "Karthik Subramaniam",
        "email": "karthik.subramaniam@ptos.internal",
        "job_title": "DevOps Engineer", "department": "engineering",
        "manager_key": "MGR001",
    },
    {
        "employee_code": "EMP006", "full_name": "Pooja Agarwal",
        "email": "pooja.agarwal@ptos.internal",
        "job_title": "QA Engineer", "department": "engineering",
        "manager_key": "MGR001",
    },
    {
        "employee_code": "EMP007", "full_name": "Nikhil Joshi",
        "email": "nikhil.joshi@ptos.internal",
        "job_title": "Data Engineer", "department": "engineering",
        "manager_key": "MGR001",
    },
    {
        "employee_code": "EMP008", "full_name": "Meghna Iyer",
        "email": "meghna.iyer@ptos.internal",
        "job_title": "Machine Learning Engineer", "department": "engineering",
        "manager_key": "MGR001",
    },
    {
        "employee_code": "EMP009", "full_name": "Saurabh Tiwari",
        "email": "saurabh.tiwari@ptos.internal",
        "job_title": "Full Stack Developer", "department": "engineering",
        "manager_key": "MGR001",
    },
    {
        "employee_code": "EMP010", "full_name": "Ankita Bhatt",
        "email": "ankita.bhatt@ptos.internal",
        "job_title": "Software Engineer", "department": "engineering",
        "manager_key": "MGR001",
    },
    {
        "employee_code": "EMP011", "full_name": "Rohan Mehta",
        "email": "rohan.mehta@ptos.internal",
        "job_title": "Cloud Infrastructure Engineer", "department": "engineering",
        "manager_key": "MGR001",
    },
    {
        "employee_code": "EMP012", "full_name": "Lakshmi Narayanan",
        "email": "lakshmi.narayanan@ptos.internal",
        "job_title": "Security Engineer", "department": "engineering",
        "manager_key": "MGR001",
    },
    {
        "employee_code": "EMP013", "full_name": "Deepak Chauhan",
        "email": "deepak.chauhan@ptos.internal",
        "job_title": "Mobile Developer", "department": "engineering",
        "manager_key": "MGR001",
    },
    {
        "employee_code": "EMP014", "full_name": "Kavitha Ramachandran",
        "email": "kavitha.ramachandran@ptos.internal",
        "job_title": "Junior Software Engineer", "department": "engineering",
        "manager_key": "MGR001",
    },

    # ── Design (6 employees) ──────────────────────────────────────────
    {
        "employee_code": "EMP015", "full_name": "Aishwarya Menon",
        "email": "aishwarya.menon@ptos.internal",
        "job_title": "Senior UI/UX Designer", "department": "design",
        "manager_key": "MGR002",
    },
    {
        "employee_code": "EMP016", "full_name": "Siddharth Kulkarni",
        "email": "siddharth.kulkarni@ptos.internal",
        "job_title": "Product Designer", "department": "design",
        "manager_key": "MGR002",
    },
    {
        "employee_code": "EMP017", "full_name": "Ritu Saxena",
        "email": "ritu.saxena@ptos.internal",
        "job_title": "Graphic Designer", "department": "design",
        "manager_key": "MGR002",
    },
    {
        "employee_code": "EMP018", "full_name": "Gaurav Pandey",
        "email": "gaurav.pandey@ptos.internal",
        "job_title": "UX Researcher", "department": "design",
        "manager_key": "MGR002",
    },
    {
        "employee_code": "EMP019", "full_name": "Nandita Bose",
        "email": "nandita.bose@ptos.internal",
        "job_title": "Motion Designer", "department": "design",
        "manager_key": "MGR002",
    },
    {
        "employee_code": "EMP020", "full_name": "Yash Kapoor",
        "email": "yash.kapoor@ptos.internal",
        "job_title": "Visual Designer", "department": "design",
        "manager_key": "MGR002",
    },

    # ── Sales (7 employees) ───────────────────────────────────────────
    {
        "employee_code": "EMP021", "full_name": "Varun Sinha",
        "email": "varun.sinha@ptos.internal",
        "job_title": "Senior Sales Executive", "department": "sales",
        "manager_key": "MGR003",
    },
    {
        "employee_code": "EMP022", "full_name": "Shreya Chatterjee",
        "email": "shreya.chatterjee@ptos.internal",
        "job_title": "Account Manager", "department": "sales",
        "manager_key": "MGR003",
    },
    {
        "employee_code": "EMP023", "full_name": "Manish Verma",
        "email": "manish.verma@ptos.internal",
        "job_title": "Business Development Executive", "department": "sales",
        "manager_key": "MGR003",
    },
    {
        "employee_code": "EMP024", "full_name": "Isha Patel",
        "email": "isha.patel@ptos.internal",
        "job_title": "Sales Representative", "department": "sales",
        "manager_key": "MGR003",
    },
    {
        "employee_code": "EMP025", "full_name": "Abhishek Rao",
        "email": "abhishek.rao@ptos.internal",
        "job_title": "Regional Sales Executive", "department": "sales",
        "manager_key": "MGR003",
    },
    {
        "employee_code": "EMP026", "full_name": "Pallavi Jain",
        "email": "pallavi.jain@ptos.internal",
        "job_title": "Pre-Sales Consultant", "department": "sales",
        "manager_key": "MGR003",
    },
    {
        "employee_code": "EMP027", "full_name": "Harish Nambiar",
        "email": "harish.nambiar@ptos.internal",
        "job_title": "Sales Analyst", "department": "sales",
        "manager_key": "MGR003",
    },

    # ── HR (5 employees) ──────────────────────────────────────────────
    {
        "employee_code": "EMP028", "full_name": "Swati Dubey",
        "email": "swati.dubey@ptos.internal",
        "job_title": "HR Business Partner", "department": "hr",
        "manager_key": "MGR004",
    },
    {
        "employee_code": "EMP029", "full_name": "Tushar Mishra",
        "email": "tushar.mishra@ptos.internal",
        "job_title": "Talent Acquisition Specialist", "department": "hr",
        "manager_key": "MGR004",
    },
    {
        "employee_code": "EMP030", "full_name": "Rekha Nair",
        "email": "rekha.nair@ptos.internal",
        "job_title": "HR Generalist", "department": "hr",
        "manager_key": "MGR004",
    },
    {
        "employee_code": "EMP031", "full_name": "Arun Krishnan",
        "email": "arun.krishnan@ptos.internal",
        "job_title": "Payroll Specialist", "department": "hr",
        "manager_key": "MGR004",
    },
    {
        "employee_code": "EMP032", "full_name": "Geeta Sharma",
        "email": "geeta.sharma@ptos.internal",
        "job_title": "Learning and Development Specialist", "department": "hr",
        "manager_key": "MGR004",
    },

    # ── Finance (5 employees) ─────────────────────────────────────────
    {
        "employee_code": "EMP033", "full_name": "Rajiv Bansal",
        "email": "rajiv.bansal@ptos.internal",
        "job_title": "Senior Financial Analyst", "department": "finance",
        "manager_key": "MGR005",
    },
    {
        "employee_code": "EMP034", "full_name": "Ananya Ghosh",
        "email": "ananya.ghosh@ptos.internal",
        "job_title": "Accountant", "department": "finance",
        "manager_key": "MGR005",
    },
    {
        "employee_code": "EMP035", "full_name": "Suresh Pillai",
        "email": "suresh.pillai@ptos.internal",
        "job_title": "Finance Controller", "department": "finance",
        "manager_key": "MGR005",
    },
    {
        "employee_code": "EMP036", "full_name": "Neha Agarwal",
        "email": "neha.agarwal@ptos.internal",
        "job_title": "Tax Analyst", "department": "finance",
        "manager_key": "MGR005",
    },
    {
        "employee_code": "EMP037", "full_name": "Pavan Kumar",
        "email": "pavan.kumar@ptos.internal",
        "job_title": "Accounts Payable Specialist", "department": "finance",
        "manager_key": "MGR005",
    },

    # ── Operations (6 employees) ──────────────────────────────────────
    {
        "employee_code": "EMP038", "full_name": "Dinesh Yadav",
        "email": "dinesh.yadav@ptos.internal",
        "job_title": "Operations Analyst", "department": "operations",
        "manager_key": "MGR005",
    },
    {
        "employee_code": "EMP039", "full_name": "Bhavna Singh",
        "email": "bhavna.singh@ptos.internal",
        "job_title": "Process Improvement Specialist", "department": "operations",
        "manager_key": "MGR005",
    },
    {
        "employee_code": "EMP040", "full_name": "Manoj Tiwari",
        "email": "manoj.tiwari@ptos.internal",
        "job_title": "Supply Chain Analyst", "department": "operations",
        "manager_key": "MGR005",
    },
    {
        "employee_code": "EMP041", "full_name": "Archana Patil",
        "email": "archana.patil@ptos.internal",
        "job_title": "Operations Coordinator", "department": "operations",
        "manager_key": "MGR005",
    },
    {
        "employee_code": "EMP042", "full_name": "Santosh Hegde",
        "email": "santosh.hegde@ptos.internal",
        "job_title": "Logistics Specialist", "department": "operations",
        "manager_key": "MGR005",
    },
    {
        "employee_code": "EMP043", "full_name": "Usha Rajan",
        "email": "usha.rajan@ptos.internal",
        "job_title": "Vendor Management Specialist", "department": "operations",
        "manager_key": "MGR005",
    },

    # ── Marketing (4 employees) ───────────────────────────────────────
    {
        "employee_code": "EMP044", "full_name": "Preethi Sundaram",
        "email": "preethi.sundaram@ptos.internal",
        "job_title": "Digital Marketing Specialist", "department": "marketing",
        "manager_key": "MGR003",
    },
    {
        "employee_code": "EMP045", "full_name": "Akash Srivastava",
        "email": "akash.srivastava@ptos.internal",
        "job_title": "Content Strategist", "department": "marketing",
        "manager_key": "MGR003",
    },
    {
        "employee_code": "EMP046", "full_name": "Meenal Joshi",
        "email": "meenal.joshi@ptos.internal",
        "job_title": "SEO Analyst", "department": "marketing",
        "manager_key": "MGR003",
    },
    {
        "employee_code": "EMP047", "full_name": "Vivek Namboodiri",
        "email": "vivek.namboodiri@ptos.internal",
        "job_title": "Brand Manager", "department": "marketing",
        "manager_key": "MGR003",
    },

    # ── Management (3 employees) ──────────────────────────────────────
    {
        "employee_code": "EMP048", "full_name": "Ramesh Venkatesh",
        "email": "ramesh.venkatesh@ptos.internal",
        "job_title": "Product Manager", "department": "management",
        "manager_key": "MGR001",
    },
    {
        "employee_code": "EMP049", "full_name": "Nalini Krishnaswamy",
        "email": "nalini.krishnaswamy@ptos.internal",
        "job_title": "Project Manager", "department": "management",
        "manager_key": "MGR001",
    },
    {
        "employee_code": "EMP050", "full_name": "Girish Kamath",
        "email": "girish.kamath@ptos.internal",
        "job_title": "Program Manager", "department": "management",
        "manager_key": "MGR001",
    },
]


# ── HTTP client ───────────────────────────────────────────────────────────────

def build_session() -> requests.Session:
    """Build a requests.Session with retry logic."""
    session = requests.Session()
    retry = Retry(
        total=3,
        backoff_factor=1.0,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["POST", "GET", "DELETE", "PATCH"],
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    return session


# ── Authentication ────────────────────────────────────────────────────────────

def login(session: requests.Session) -> str:
    """Authenticate and return the JWT access token."""
    url = f"{API_URL}/api/v1/auth/login"
    log.info(f"Authenticating as {EMAIL} at {API_URL}...")

    try:
        resp = session.post(
            url,
            json={"email": EMAIL, "password": PASSWORD},
            timeout=TIMEOUT,
        )
    except requests.exceptions.ConnectionError:
        log.error(f"Cannot connect to PTOS API at {API_URL}. Is the backend running?")
        sys.exit(1)

    if resp.status_code != 200:
        log.error(f"Login failed [{resp.status_code}]: {resp.text}")
        sys.exit(1)

    token = resp.json().get("access_token")
    if not token:
        log.error("Login response did not contain access_token")
        sys.exit(1)

    log.info("Authentication successful ✓")
    return token


def auth_headers(token: str) -> dict:
    """Return Authorization headers for a given token."""
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type":  "application/json",
    }


# ── Employee API calls ────────────────────────────────────────────────────────

def create_employee(
    session: requests.Session,
    token: str,
    payload: dict,
    dry_run: bool = False,
) -> Optional[dict]:
    """
    POST /api/v1/employees
    Returns the created employee dict on success, None on duplicate/failure.
    """
    code = payload["employee_code"]

    if dry_run:
        log.info(f"[DRY-RUN] Would create: {code} — {payload['full_name']} ({payload['department']})")
        return {"id": f"dry-run-uuid-{code}", "employee_code": code, "full_name": payload["full_name"]}

    resp = session.post(
        f"{API_URL}/api/v1/employees",
        json=payload,
        headers=auth_headers(token),
        timeout=TIMEOUT,
    )

    if resp.status_code == 201:
        data = resp.json()
        log.info(
            f"✓ Created [{code}] {payload['full_name']} "
            f"({payload['department']}) → UUID: {data['id']}"
        )
        return data

    elif resp.status_code == 409:
        log.warning(f"⚠ Skipped [{code}] {payload['full_name']} — already exists (409 Conflict)")
        return None

    else:
        log.error(
            f"✗ Failed [{code}] {payload['full_name']} "
            f"[{resp.status_code}]: {resp.text[:200]}"
        )
        return None


def list_employees(
    session: requests.Session,
    token: str,
    page_size: int = 100,
) -> list[dict]:
    """
    GET /api/v1/employees — fetch all employees (paginated).
    Returns full list across all pages.
    """
    all_employees = []
    page = 1

    while True:
        resp = session.get(
            f"{API_URL}/api/v1/employees",
            params={"page": page, "page_size": page_size},
            headers=auth_headers(token),
            timeout=TIMEOUT,
        )
        if resp.status_code != 200:
            log.error(f"Failed to list employees [{resp.status_code}]: {resp.text[:200]}")
            break

        data     = resp.json()
        items    = data.get("items", [])
        total_pages = data.get("total_pages", 1)
        all_employees.extend(items)

        if page >= total_pages:
            break
        page += 1

    return all_employees


def delete_employee(
    session: requests.Session,
    token: str,
    employee_id: str,
    employee_code: str,
    dry_run: bool = False,
) -> bool:
    """
    DELETE /api/v1/employees/{id}
    Returns True on success.
    """
    if dry_run:
        log.info(f"[DRY-RUN] Would delete: {employee_code} (UUID: {employee_id})")
        return True

    resp = session.delete(
        f"{API_URL}/api/v1/employees/{employee_id}",
        headers=auth_headers(token),
        timeout=TIMEOUT,
    )

    if resp.status_code in (200, 204):
        log.info(f"✓ Deleted [{employee_code}] UUID: {employee_id}")
        return True
    else:
        log.error(
            f"✗ Failed to delete [{employee_code}] UUID: {employee_id} "
            f"[{resp.status_code}]: {resp.text[:200]}"
        )
        return False


# ── Seed logic ────────────────────────────────────────────────────────────────

def seed(session: requests.Session, token: str, dry_run: bool) -> None:
    """
    Main seed function.

    Order of operations:
    1. Create 5 managers (no manager_id dependency)
    2. Build a code→UUID map from the created managers
    3. Create 50 employees, resolving manager_id from the map
    """
    log.info("=" * 60)
    log.info(f"PTOS Employee Seeder {'(DRY-RUN MODE)' if dry_run else ''}")
    log.info(f"  API URL : {API_URL}")
    log.info(f"  Email   : {EMAIL}")
    log.info("=" * 60)

    # ── Step 1: Create managers ───────────────────────────────────────
    log.info(f"\n{'─'*40}")
    log.info(f"STEP 1: Creating {len(MANAGERS)} managers...")
    log.info(f"{'─'*40}")

    # code → UUID map used to resolve manager_id for employees
    manager_uuid_map: dict[str, str] = {}
    managers_created = 0
    managers_skipped = 0

    for mgr in MANAGERS:
        result = create_employee(session, token, mgr, dry_run=dry_run)
        if result:
            manager_uuid_map[mgr["employee_code"]] = result["id"]
            managers_created += 1
        else:
            # Manager already exists — look up their UUID from the API
            log.info(f"  Fetching existing UUID for {mgr['employee_code']}...")
            if not dry_run:
                existing = list_employees(session, token)
                for emp in existing:
                    if emp["employee_code"] == mgr["employee_code"]:
                        manager_uuid_map[mgr["employee_code"]] = emp["id"]
                        log.info(f"  Found existing manager {mgr['employee_code']} → {emp['id']}")
                        break
            else:
                manager_uuid_map[mgr["employee_code"]] = f"dry-run-uuid-{mgr['employee_code']}"
            managers_skipped += 1

        # Small delay to avoid hammering the API
        if not dry_run:
            time.sleep(0.1)

    log.info(
        f"\nManagers: {managers_created} created, {managers_skipped} already existed"
    )
    log.info(f"Manager UUID map: {json.dumps(manager_uuid_map, indent=2)}")

    # ── Step 2: Create employees ──────────────────────────────────────
    log.info(f"\n{'─'*40}")
    log.info(f"STEP 2: Creating {len(EMPLOYEES)} employees...")
    log.info(f"{'─'*40}")

    employees_created = 0
    employees_skipped = 0
    employees_failed  = 0
    created_uuids     = []

    for i, emp in enumerate(EMPLOYEES, 1):
        # Resolve manager_id from the map
        mgr_key    = emp.pop("manager_key", None)
        manager_id = manager_uuid_map.get(mgr_key) if mgr_key else None

        # Build device_id from employee_code: EMP001 → LAPTOP001
        number    = emp["employee_code"].replace("EMP", "")
        device_id = f"LAPTOP{number}"
        if emp["employee_code"] == "EMP001":
            device_id = "LAPTOP-RCI42CL7"

        payload = {
            "employee_code": emp["employee_code"],
            "full_name":     emp["full_name"],
            "email":         emp["email"],
            "job_title":     emp.get("job_title"),
            "department":    emp["department"],
            "device_id":     device_id,
            "manager_id":    manager_id,
            "notes":         SEED_TAG,
        }

        log.info(f"[{i:02d}/{len(EMPLOYEES)}] {emp['employee_code']} — {emp['full_name']}")
        result = create_employee(session, token, payload, dry_run=dry_run)

        if result:
            employees_created += 1
            created_uuids.append({
                "employee_code": emp["employee_code"],
                "full_name":     emp["full_name"],
                "uuid":          result["id"],
                "device_id":     device_id,
            })
        elif result is None and not dry_run:
            # None means 409 (duplicate) or error
            employees_skipped += 1

        if not dry_run:
            time.sleep(0.1)

    # ── Summary ───────────────────────────────────────────────────────
    log.info(f"\n{'=' * 60}")
    log.info("SEED COMPLETE")
    log.info(f"  Managers  : {managers_created} created, {managers_skipped} skipped")
    log.info(f"  Employees : {employees_created} created, {employees_skipped} skipped")
    log.info(f"{'=' * 60}")

    if created_uuids:
        log.info("\nCreated Employee UUIDs:")
        log.info(f"{'─' * 60}")
        for entry in created_uuids:
            log.info(
                f"  {entry['employee_code']} | {entry['full_name']:<35} | "
                f"Device: {entry['device_id']} | UUID: {entry['uuid']}"
            )

    if dry_run:
        log.info("\n[DRY-RUN] Nothing was created. Remove --dry-run to execute.")


# ── Cleanup logic ─────────────────────────────────────────────────────────────

def cleanup(session: requests.Session, token: str, dry_run: bool) -> None:
    """
    Delete all employees whose notes field contains the SEED_TAG.
    This safely removes only seeded employees, never hand-created ones.
    """
    log.info("=" * 60)
    log.info(f"PTOS Seeder CLEANUP {'(DRY-RUN MODE)' if dry_run else ''}")
    log.info(f"  Will delete employees with notes containing: '{SEED_TAG}'")
    log.info("=" * 60)

    log.info("Fetching all employees...")
    all_employees = list_employees(session, token)
    log.info(f"Total employees in system: {len(all_employees)}")

    # Filter to only seeded employees
    seeded = [
        emp for emp in all_employees
        if emp.get("notes") and SEED_TAG in emp["notes"]
    ]

    # Also include managers (they use SEED_TAG in notes too)
    mgr_codes = {m["employee_code"] for m in MANAGERS}
    managers_to_delete = [
        emp for emp in all_employees
        if emp["employee_code"] in mgr_codes
        and emp not in seeded
    ]
    targets = seeded + managers_to_delete

    if not targets:
        log.info("No seeded employees found. Nothing to delete.")
        return

    log.info(f"\nFound {len(targets)} seeded employees to delete:")
    for emp in targets:
        log.info(
            f"  {emp['employee_code']} | {emp['full_name']:<35} | UUID: {emp['id']}"
        )

    if not dry_run:
        confirm = input(f"\nDelete {len(targets)} employees? Type YES to confirm: ")
        if confirm.strip().upper() != "YES":
            log.info("Cleanup cancelled.")
            return

    log.info(f"\n{'─' * 40}")
    deleted = 0
    failed  = 0

    # Delete employees first (they have manager_id FKs), then managers
    employees_first = [e for e in targets if e["employee_code"] not in mgr_codes]
    managers_last   = [e for e in targets if e["employee_code"] in mgr_codes]

    for emp in employees_first + managers_last:
        success = delete_employee(
            session, token,
            emp["id"], emp["employee_code"],
            dry_run=dry_run,
        )
        if success:
            deleted += 1
        else:
            failed += 1

        if not dry_run:
            time.sleep(0.1)

    log.info(f"\n{'=' * 60}")
    log.info(f"CLEANUP COMPLETE: {deleted} deleted, {failed} failed")
    log.info(f"{'=' * 60}")

    if dry_run:
        log.info("\n[DRY-RUN] Nothing was deleted. Remove --dry-run to execute.")


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="PTOS Employee Seeder — creates realistic test employees via API",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Seed employees (production run)
  python seed_employees.py

  # Preview what would be created without making any API calls
  python seed_employees.py --dry-run

  # Delete all previously seeded employees
  python seed_employees.py --cleanup

  # Preview cleanup without deleting
  python seed_employees.py --cleanup --dry-run

Environment variables:
  PTOS_API_URL    API base URL   (default: http://localhost:8000)
  PTOS_EMAIL      Admin email    (default: admin@ptos.internal)
  PTOS_PASSWORD   Admin password (default: ChangeMe123!)
  PTOS_TIMEOUT    HTTP timeout   (default: 15)
        """,
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=False,
        help="Preview all actions without creating or deleting anything",
    )
    parser.add_argument(
        "--cleanup",
        action="store_true",
        default=False,
        help="Delete all previously seeded employees (identified by notes tag)",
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

    # Validate environment
    missing = []
    if not os.environ.get("PTOS_API_URL"):
        log.warning("PTOS_API_URL not set — using default: http://localhost:8000")
    if not os.environ.get("PTOS_EMAIL"):
        log.warning("PTOS_EMAIL not set — using default: admin@ptos.internal")
    if not os.environ.get("PTOS_PASSWORD"):
        log.warning("PTOS_PASSWORD not set — using default: ChangeMe123!")

    session = build_session()
    token   = login(session)

    if args.cleanup:
        cleanup(session, token, dry_run=args.dry_run)
    else:
        seed(session, token, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
