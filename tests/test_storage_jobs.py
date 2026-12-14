import json

from src.common import jobs
from src.common.storage import append_csv_unique, read_json, write_json


def test_write_json_atomic_and_unicode(tmp_path):
    p = tmp_path / "a" / "x.json"
    write_json(p, {"text": "știri ăîâșț"})
    assert read_json(p)["text"] == "știri ăîâșț"
    assert not list(p.parent.glob(".*.tmp"))


def test_append_csv_unique(tmp_path):
    p = tmp_path / "p.csv"
    rows = [{"a": 1, "b": "x"}, {"a": 1, "b": "x"}, {"a": 2, "b": "y"}]
    assert append_csv_unique(p, ["a", "b"], rows, ["a"]) == 2
    assert append_csv_unique(p, ["a", "b"], rows, ["a"]) == 0
    assert p.read_text().count("\n") == 3


def test_job_runs_capped_at_500(ddir):
    for i in range(510):
        jobs.save_run({"job": "x", "status": "ok", "i": i})
    runs = json.loads((ddir / "job_runs.json").read_text())["runs"]
    assert len(runs) == 500 and runs[0]["i"] == 10


def test_jobrun_swallows_exception_and_records(ddir):
    with jobs.JobRun("prices") as job:
        job.warn("atenție")
        raise RuntimeError("rețea căzută")
    run = jobs.load_runs()[-1]
    assert run["status"] == "error" and "rețea căzută" in run["message"] and run["warnings"] == ["atenție"]


def test_consecutive_failures():
    runs = [{"job": "a", "status": "ok"}, {"job": "a", "status": "error"}, {"job": "b", "status": "ok"},
            {"job": "a", "status": "error"}]
    assert jobs.consecutive_failures("a", runs) == 2
    assert jobs.consecutive_failures("b", runs) == 0
