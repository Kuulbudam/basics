from fastapi import APIRouter

from app.api.v1 import (
    assessments, auth, basics, courses, learner, notes, notifications, people, submissions, system,
)

api_router = APIRouter(prefix="/api")

for module in (auth, system, people, courses, learner, notes, assessments, submissions, basics, notifications):
    api_router.include_router(module.router)
