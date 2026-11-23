"""Business rules. Each module holds the logic behind one area of the API."""


def register_jobs() -> None:
    """Tell the job queue which function runs each kind of background job."""
    from app.services import jobs, notes, pipeline

    jobs.register("note_basics", notes.run_note_job, notes.fail_note_job)
    jobs.register("submission", pipeline.run_submission_job, pipeline.fail_submission_job)
