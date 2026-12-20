from app.database import Database


def test_import_job_lifecycle(tmp_path):
    database = Database(str(tmp_path / "jobs.db"))
    database.initialize()
    database.create_import_job("job-1", "url")
    database.update_import_job("job-1", status="running", progress={"bytes": 1024})
    database.update_import_job("job-1", status="completed", result={"name": "test"}, finished=True)
    job = database.get_import_job("job-1")
    assert job["status"] == "completed"
    assert job["progress"]["bytes"] == 1024
    assert job["result"]["name"] == "test"


def test_interrupted_jobs_are_recovered(tmp_path):
    database = Database(str(tmp_path / "jobs.db"))
    database.initialize()
    database.create_import_job("job-1", "url")
    database.update_import_job("job-1", status="running")
    database.recover_interrupted_import_jobs()
    job = database.get_import_job("job-1")
    assert job["status"] == "failed"
    assert "restarted" in job["error"]
