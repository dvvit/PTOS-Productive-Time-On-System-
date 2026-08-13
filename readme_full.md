# Halewood OS Agent & PTOS (Productive Time on System) Management System

An enterprise-grade, edge-agent activity monitoring and productivity tracking system designed for a pharmaceutical organization. The system logs workstation activity on the employee's machine, aggregates and analyzes it via a central FastAPI backend using Gemini AI classification, and provides managers with a real-time productivity dashboard built in React.

---

## 1. Project Architecture

The system follows an **Edge Agent Architecture**:
* **Smart Client (Edge Agent)**: Runs locally on employee laptops/PCs. Tracks active window sessions, idle periods, and system locks/sleep events. Logs detailed activity to daily human-readable CSV files (`logs/YYYY-MM-DD.csv`) and aggregates time spent locally in a lightweight JSON database (`logs/aggregated_state.json`).
* **FastAPI Backend**: Receives aggregated time blocks from agents, maps devices to employees, and classifies activities as Productive, Unproductive, or Neutral using Gemini LLM reasoning. Calculates daily productivity scores (PTOS score) asynchronously.
* **React Web Frontend**: A premium, responsive management dashboard for managers and admins to view active statuses, live software logs, and modify employee profiles.

---

## 2. Setup & Installation

### A. Backend Setup
1. Navigate to the backend directory:
   ```bash
   cd BACKEND
   ```
2. Create and activate a Python virtual environment:
   ```bash
   python -m venv venv
   # On Windows:
   venv\Scripts\activate
   # On macOS/Linux:
   source venv/bin/activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Copy `.env` configuration (make sure the `GEMINI_API_KEY` is configured):
   * Key: `GEMINI_API_KEY=YOUR_GEMINI_API_KEY_HERE`
5. Run migrations or seed the database as required by your environment.
6. Start the FastAPI server:
   ```bash
   uvicorn app.main:app --reload --port 8000
   ```

### B. Frontend Setup
1. Navigate to the frontend directory:
   ```bash
   cd FRONTEND/frontend
   ```
2. Install npm dependencies:
   ```bash
   npm install
   ```
3. Run the Vite development server:
   ```bash
   npm run dev
   ```
4. The dashboard will be available at `http://localhost:5173/` (Vite proxies api calls to port `8000`).

### C. Windows Activity Agent Setup
1. Open a new terminal in the project root directory.
2. Ensure you have installed the agent requirements:
   ```bash
   pip install -r requirements.txt
   ```
3. Run the agent:
   ```bash
   python agent.py
   ```
4. The agent will run in the background, logging activity locally to `logs/YYYY-MM-DD.csv` and preparing logs in `logs/aggregated_state.json`. When you close/shut down the agent (or log off Windows), it performs a blocking sync of all unsent activity to the backend.

---

## 3. Key Technical Implementations

### AI Productivity Classification (Gemini API)
Every incoming activity is classified by the Gemini API (`gemini-1.5-flash`) on the backend. The prompt uses a specialized pharmaceutical context with support for departments like **Marketing, Sales, IT, Purchase, Procurement, Finance, R&D, and Quality Control**:
* **Productive**: Sales CRM logs, R&D research, procurements, coding, work email, Slack/Teams.
* **Unproductive**: Social media, video streaming (YouTube/Netflix), gaming, personal shopping.
* **Neutral**: File explorer, search engine homepages, system utilities.

### Client-Side Local Aggregation
To minimize Gemini API calls and reduce server load, the agent aggregates session durations locally before sync:
* **CSV Logging**: Writes sequential window switches instantly to `logs/YYYY-MM-DD.csv` so the raw timeline is fully intact.
* **Incremental Database**: Compiles durations inside `logs/aggregated_state.json` tracking `total_seconds` and `unsent_seconds` for same-day session continuity.
* **Smart Rollover**: On boot, if it's the same day, it continues updating the existing state. If it's a new day, it uploads previous unsent data and resets today's counters to zero.
