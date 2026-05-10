import uuid

jobs: dict = {}


def create_job() -> str:
    job_id = str(uuid.uuid4())[:8]
    jobs[job_id] = {
        "story": False,
        "audio": False,
        "lua": False,
        "done": False,
        "download_url": None,
        "error": None,
    }
    return job_id


def update_job(job_id: str, **kwargs) -> None:
    if job_id in jobs:
        jobs[job_id].update(kwargs)


def get_job(job_id: str) -> dict:
    return jobs.get(job_id, {"error": "not found"})
