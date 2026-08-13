# PTOS Management System - Backend API Requirements

## Project Overview

The PTOS (Productivity Tracking and Optimization System) is an executive dashboard that monitors employee productivity, application usage, PTOS scores, activity logs, and generates management reports.

The frontend is developed in React + TypeScript and requires backend APIs to replace the current demo data.

---

# 1. Dashboard Module

## Get Dashboard Summary

Endpoint:
GET /api/dashboard/summary


Response:

{
  "totalEmployees": 250,
  "activeSystems": 198,
  "offlineSystems": 52,
  "averagePTOS": 89
}


Purpose:
Displays executive-level organization productivity overview.

---

# 2. Employee Module

## Get All Employees

Endpoint:
GET /api/employees


Query Parameters:

search=Rahul
department=Development
status=Active


Response:

[
 {
   "id": "EMP001",
   "name": "Rahul Sharma",
   "department": "Development",
   "status": "Active",
   "software": "VS Code",
   "ptosScore": 95,
   "lastActivity": "2 minutes ago"
 }
]


Purpose:
Displays employee table with search and filtering.

---

## Get Employee Details

Endpoint:

GET /api/employees/{id}


Response:

{
 "id": "EMP001",
 "name": "Rahul Sharma",
 "department": "Development",
 "status": "Active",

 "weeklyPTOS": [
   {
     "day": "Mon",
     "score": 95
   }
 ],

 "softwareUsage": [
   {
     "name": "VS Code",
     "hours": 5
   }
 ],

 "activity": {
    "activeTime": "7h 30m",
    "idleTime": "20m",
    "applicationsUsed": 5,
    "tasksCompleted": 12
 }
}


Purpose:
Shows detailed employee analytics.

---

# 3. Analytics Module

## Department Performance

Endpoint:

GET /api/analytics/departments


Response:

[
 {
   "department": "Development",
   "averagePTOS": 91
 }
]


Purpose:
Compare department productivity.

---

## Productivity Distribution

Endpoint:

GET /api/analytics/performance


Response:

{
 "highPerformers": 50,
 "averagePerformers": 150,
 "lowPerformers": 25
}


Purpose:
Shows employee performance categories.

---

# 4. Report Module

## Generate Individual Employee Report


Endpoint:

POST /api/reports/employee


Request:

{
 "employeeId": "EMP001",
 "period": "LAST_30_DAYS",
 "format": "PDF",
 "include": [
   "PTOS",
   "SOFTWARE_USAGE",
   "ACTIVITY_SUMMARY"
 ]
}


Response:

{
 "success": true,
 "downloadUrl": "/reports/EMP001_JUNE_REPORT.pdf"
}


Purpose:
Generate employee reports for selected time periods.

---

## Export Employee Data


Endpoint:

POST /api/reports/export


Request:

{
 "department": "Development",
 "status": "Active",
 "period": "LAST_30_DAYS",
 "format": "EXCEL"
}


Response:

{
 "success": true,
 "downloadUrl": "/exports/development_report.xlsx"
}


Purpose:
Bulk employee data export.

---

# 5. Database Requirements


## Employee Table

Fields:

- employee_id
- name
- department
- designation
- manager
- joining_date
- status

---

## Activity Logs Table

Fields:

- log_id
- employee_id
- date
- active_time
- idle_time
- tasks_completed


---

## Software Usage Table

Fields:

- usage_id
- employee_id
- software_name
- usage_hours
- date


---

## PTOS Scores Table

Fields:

- score_id
- employee_id
- date
- ptos_score


---

# 6. Future Integrations

The backend should be designed to support:

- Real-time activity tracking agent
- Automatic PTOS score calculation
- Scheduled report generation
- Email report delivery
- Role-based access control
- AI-based productivity insights


---

# Frontend Status

Completed modules:

✓ Dashboard

✓ Employee Management

✓ Employee Analytics

✓ PTOS Trend Visualization

✓ Software Usage Analysis

✓ Individual Report Generation UI

✓ Bulk Data Export UI

✓ Analytics Dashboard

✓ Reports Center


Current frontend uses service files:

- employeeService.ts
- dashboardService.ts
- analyticsService.ts
- reportService.ts


These services should be connected to the backend APIs without changing the UI components.