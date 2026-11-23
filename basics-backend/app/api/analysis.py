from fastapi import APIRouter

from app.schemas.submission import TestSubmission
from app.services.analysis import analyze_test


router = APIRouter(prefix="/analysis", tags=["Analysis"])


@router.post("/test")
def analyze_test_endpoint(submission: TestSubmission):
    return analyze_test(submission)