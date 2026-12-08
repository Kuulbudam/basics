from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.core import ratelimit

from app.core.context import Ctx
from app.core.db import get_db
from app.core.deps import require_admin, require_staff, require_user
from app.services import courses as courses_service

router = APIRouter(prefix="/courses", tags=["Courses"])


class CourseBody(BaseModel):
    code: str = Field(min_length=1, max_length=20)
    title: str = Field(min_length=1, max_length=200)
    instructor_id: str | None = Field(default=None, max_length=64)
    instructor_name: str | None = Field(default=None, max_length=120)
    lessons_total: int = Field(default=0, ge=0, le=1000)
    schedule: list[list[str]] = Field(default_factory=list, max_length=30)
    class_id: str | None = Field(default=None, max_length=64)


class JoinBody(BaseModel):
    code: str = Field(min_length=1, max_length=30)


class EnrolBody(BaseModel):
    student_id: str = Field(max_length=64)


@router.get("")
def list_courses(ctx: Ctx = Depends(require_user)):
    return courses_service.list_courses(get_db(), ctx)


@router.post("")
def create_course(body: CourseBody, ctx: Ctx = Depends(require_admin)):
    return courses_service.save_course(get_db(), ctx, **body.model_dump())


@router.put("/{course_id}")
def update_course(course_id: str, body: CourseBody, ctx: Ctx = Depends(require_admin)):
    return courses_service.save_course(get_db(), ctx, course_id=course_id, **body.model_dump())


@router.delete("/{course_id}")
def delete_course(course_id: str, ctx: Ctx = Depends(require_admin)):
    courses_service.delete_course(get_db(), ctx, course_id)
    return {"ok": True}


@router.post("/join")
def join_course(body: JoinBody, ctx: Ctx = Depends(require_user)):
    db = get_db()
    ratelimit.hit(db, f"join:user:{ctx.user_id}", 15, 3600, "Too many course codes tried. Check the code with your instructor.")
    return courses_service.join_course(db, ctx, body.code)


@router.post("/{course_id}/enrol")
def enrol(course_id: str, body: EnrolBody, ctx: Ctx = Depends(require_staff)):
    courses_service.enrol(get_db(), ctx, course_id, body.student_id)
    return {"ok": True}
