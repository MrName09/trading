import json
from datetime import UTC, date, datetime, timedelta

import httpx

from src.common import alerts as A
from src.common import notify
from src.common.config import load_settings
from src.common.deals import load_deals
from src.common.jobs import save_run
from src.common.storage import envelope, iso, write_json

NOW = datetime(2026, 12, 10, 18, 0, tzinfo=UTC)


def _setup(ddir, price=101.0):
    close = (NOW.date() + timedelta(days=60)).isoformat()
    write_json(ddir / "deals_manual.json", {"deals": [
        {"id": "ABC-1", "target_ticker": "ABC", "offer_price_cash": 100, "expected_close_date": close,
         "status": "active", "acquirer_name": "Buyer"},
        {"target_ticker": "BAD", "offer_price_cash": -1, "status": "active"},
    ]})
    write_json(ddir / "prices_latest.json", {"prices": {"ABC": {"price": price, "source": "stooq",
                                                                "fetched_at": iso(NOW), "cross_check": None}}})
    write_json(ddir / "candidates.json", envelope("candidates", [
        {"accession": "0001-26-000001", "form": "8-K", "filed_date": "2026-12-10", "company_name": "TGT",
         "ticker": "TGT", "score": 9, "matched_keywords": ["merger agreement"], "url_index": "https://www.sec.gov/x",
         "status": "new"}]))
    write_json(ddir / "news.json", envelope("items", [
        {"id": "n1", "title": "TGT merger", "url": "https://n/1", "ma": True, "tickers": ["TGT"]}]))


def test_load_deals_validation(ddir):
    _setup(ddir)
    deals, errors = load_deals(ddir)
    assert [d["target_ticker"] for d in deals] == ["ABC"] and len(errors) == 1


def test_build_alerts_types(ddir):
    _setup(ddir, price=101.0)       # peste oferta de 100 ⇒ spread negativ
    for _ in range(3):
        save_run({"job": "news", "status": "error", "message": "feed-uri căzute", "started_at": iso(NOW)})
    state: dict = {}
    alerts = A.build_alerts(ddir, load_settings(), state, NOW)
    types = {a["type"] for a in alerts}
    assert {"candidate", "spread_negative", "news", "job_errors", "deal_invalid"} <= types
    cand = next(a for a in alerts if a["type"] == "candidate")
    assert "issue_digest" in cand["notify"]
    assert state["spreads"]["ABC-1"] < 0


def test_spread_move_alert_and_dedupe(ddir):
    _setup(ddir, price=95.0)
    state: dict = {}
    first = A.build_alerts(ddir, load_settings(), state, NOW)
    merged, added = A.merge_alerts([], first, 30, 500, NOW)
    again, added2 = A.merge_alerts(merged, A.build_alerts(ddir, load_settings(), state, NOW), 30, 500, NOW)
    assert added and not [a for a in added2 if a["type"] in ("candidate", "news")]   # deduplicate
    write_json(ddir / "prices_latest.json", {"prices": {"ABC": {"price": 90.0, "source": "x", "fetched_at": iso(NOW)}}})
    moved = A.build_alerts(ddir, load_settings(), state, NOW + timedelta(minutes=30))
    assert any(a["type"] == "spread_move" for a in moved)


def test_closing_soon_and_overdue(ddir):
    write_json(ddir / "deals_manual.json", {"deals": [
        {"id": "S", "target_ticker": "SOON", "offer_price_cash": 10, "status": "active",
         "expected_close_date": (NOW.date() + timedelta(days=5)).isoformat()},
        {"id": "O", "target_ticker": "OLD", "offer_price_cash": 10, "status": "active",
         "expected_close_date": (NOW.date() - timedelta(days=2)).isoformat()}]})
    write_json(ddir / "prices_latest.json", {"prices": {t: {"price": 9.9, "source": "x", "fetched_at": iso(NOW)}
                                                        for t in ("SOON", "OLD")}})
    types = {a["type"] for a in A.build_alerts(ddir, load_settings(), {}, NOW)}
    assert {"closing_soon", "overdue"} <= types


class FakeGitHub:
    def __init__(self):
        self.issues: list[dict] = []
        self.comments: list[tuple[int, str]] = []
        self.ntfy: list[httpx.Request] = []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        path = req.url.path
        if req.url.host == "ntfy.sh":
            self.ntfy.append(req)
            return httpx.Response(200)
        if path.endswith("/labels/merger-arb"):
            return httpx.Response(200, json={"name": "merger-arb"})
        if path.endswith("/issues") and req.method == "GET":
            return httpx.Response(200, json=[i for i in self.issues if i["state"] == "open"])
        if path.endswith("/issues") and req.method == "POST":
            body = json.loads(req.content)
            issue = {"number": len(self.issues) + 1, "state": "open", **body}
            self.issues.append(issue)
            return httpx.Response(201, json=issue)
        if "/comments" in path:
            self.comments.append((int(path.split("/")[-2]), json.loads(req.content)["body"]))
            return httpx.Response(201, json={})
        return httpx.Response(404)


def test_dispatch_creates_then_comments(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "ghs_test")
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setenv("GITHUB_REPOSITORY_OWNER", "owner")
    monkeypatch.setenv("NTFY_TOPIC", "subiect-test")
    gh = FakeGitHub()
    tr = httpx.MockTransport(gh)
    mk = lambda k: A._alert(k, "candidate", "info", f"Candidat {k}", "m", NOW, notify=["issue_digest", "ntfy"])  # noqa: E731
    r1 = notify.dispatch([mk("a")], transport=tr)
    r2 = notify.dispatch([mk("b")], transport=tr)
    assert r1["issues"][0]["action"] == "created" and r2["issues"][0]["action"] == "comment"
    assert len(gh.issues) == 1 and len(gh.comments) == 1
    assert "alert-key: candidates-digest:" in gh.issues[0]["body"] and "cc @owner" in gh.issues[0]["body"]
    assert len(gh.ntfy) == 2 and gh.ntfy[0].url.path == "/subiect-test"
    err = A._alert("job_errors:news:1", "job_errors", "error", "Jobul news a eșuat", "x", NOW,
                   notify=["issue_errors"], extra={"job": "news"})
    notify.dispatch([err], transport=tr)
    notify.dispatch([dict(err, key="job_errors:news:2")], transport=tr)   # alt șir de erori ⇒ comentariu
    assert len(gh.issues) == 2 and len(gh.comments) == 2


def test_dispatch_without_token_only_warns(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("NTFY_TOPIC", raising=False)
    a = A._alert("k", "candidate", "info", "t", "m", NOW, notify=["issue_digest"])
    res = notify.dispatch([a])
    assert res["issues"] == [] and res["warnings"]


def test_run_job_writes_file(ddir):
    _setup(ddir)
    A.run_job(notify=False)
    A.run_job(notify=False)
    data = json.loads((ddir / "alerts.json").read_text())
    keys = [a["key"] for a in data["alerts"]]
    assert len(keys) == len(set(keys)) and data["state"]["spreads"]
    assert date.fromisoformat(data["generated_at"][:10])
