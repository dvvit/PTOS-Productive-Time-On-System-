from fastapi import APIRouter
from app.api.v1.endpoints import auth, employees, activity, scores, dashboard, alerts, teams

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(auth.router)
api_router.include_router(employees.router)
api_router.include_router(teams.router)        
api_router.include_router(activity.router)
api_router.include_router(scores.router)
api_router.include_router(dashboard.router)
api_router.include_router(alerts.router)