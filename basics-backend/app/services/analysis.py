from app.schemas.submission import TestSubmission
from app.services.diagnostic import diagnose_question


def analyze_test(submission: TestSubmission):

    question_results = []

    for question in submission.questions:

        diagnosis = diagnose_question(
            question_number=question.question_number,
            question_text=question.question_text,
            student_attempt=question.student_attempt,
            subject=submission.subject,
        )

        question_results.append(
            {
                "question_number": question.question_number,
                "question": question.question_text,
                "diagnosis": diagnosis,
            }
        )

    return {
        "status": "analyzed",
        "subject": submission.subject,
        "total_questions": len(submission.questions),
        "questions": question_results,
    }