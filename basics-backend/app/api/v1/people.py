from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.core.context import Ctx
from app.core.db import get_db
from app.core.deps import require_admin, require_staff
from app.services import people as people_service

router = APIRouter(prefix="/people", tags=["People"])


class PersonBody(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=254)
    role: str = Field(default="student", max_length=20)
    level: str = Field(default="", max_length=10)
    department: str = Field(default="", max_length=120)
    matric: str = Field(default="", max_length=40)


class StatusBody(BaseModel):
    status: str = Field(max_length=20)


class ImportBody(BaseModel):
    csv: str | None = Field(default=None, max_length=800_000)
    rows: list[dict] = Field(default_factory=list, max_length=2000)


@router.get("")
def list_people(role: str | None = None, limit: int = 500, offset: int = 0, ctx: Ctx = Depends(require_staff)):
    limit = max(1, min(limit, 5000))
    offset = max(0, offset)
    return people_service.list_people(get_db(), ctx, role=role, limit=limit, offset=offset)


@router.post("")
def create_person(body: PersonBody, ctx: Ctx = Depends(require_admin)):
    return people_service.create_person(get_db(), ctx, **body.model_dump())


@router.post("/import")
def import_people(body: ImportBody, ctx: Ctx = Depends(require_admin)):
    rows = body.rows or people_service.parse_students_csv(body.csv or "")
    return people_service.import_students(get_db(), ctx, rows)


@router.post("/{user_id}/status")
def set_status(user_id: str, body: StatusBody, ctx: Ctx = Depends(require_admin)):
    return people_service.set_status(get_db(), ctx, user_id, body.status)
