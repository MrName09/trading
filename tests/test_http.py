import httpx
import pytest

from src.common.http import HttpClient, HttpError, RateLimiter


def make_client(router, sleeps, **kw):
    return HttpClient("Test test@example.com", rate_per_second=1000, transport=router.transport(),
                      sleep=sleeps.append, **kw)


def test_retry_on_503_then_success(router, no_sleep):
    state = {"n": 0}

    def handler(req):
        state["n"] += 1
        return httpx.Response(503) if state["n"] < 3 else httpx.Response(200, content=b"ok")

    router.add("example.com", handler)
    c = make_client(router, no_sleep)
    assert c.get_ok("https://example.com/x") == b"ok"
    assert state["n"] == 3
    backoffs = [s for s in no_sleep if s >= 0.5]
    assert len(backoffs) == 2 and backoffs[1] > backoffs[0]   # pauze crescătoare


def test_retry_after_header_is_respected(router, no_sleep):
    state = {"n": 0}

    def handler(req):
        state["n"] += 1
        return httpx.Response(429, headers={"Retry-After": "7"}) if state["n"] == 1 else httpx.Response(200)

    router.add("example.com", handler)
    make_client(router, no_sleep).get("https://example.com/")
    assert 7.0 in no_sleep


def test_404_is_not_retried(router, no_sleep):
    c = make_client(router, no_sleep)
    status, _, _ = c.get("https://example.com/missing")
    assert status == 404 and len(router.calls) == 1
    with pytest.raises(HttpError):
        c.get_ok("https://example.com/missing")


def test_network_error_gives_up(router, no_sleep):
    def boom(req):
        raise httpx.ConnectError("conexiune refuzată")

    router.add("example.com", boom)
    with pytest.raises(HttpError):
        make_client(router, no_sleep, max_attempts=3).get("https://example.com/")
    assert len(router.calls) == 3


def test_partial_read(router, no_sleep):
    router.add("example.com", httpx.Response(200, content=b"x" * 10_000))
    _, body, _ = make_client(router, no_sleep).get("https://example.com/", max_bytes=100)
    assert len(body) == 100


def test_user_agent_header_sent(router, no_sleep):
    seen = {}
    router.add("example.com", lambda r: (seen.setdefault("ua", r.headers["user-agent"]), httpx.Response(200))[1])
    make_client(router, no_sleep).get("https://example.com/")
    assert seen["ua"] == "Test test@example.com"


def test_rate_limiter_five_per_second():
    t = {"now": 0.0}
    waits = []

    def sleep(s):
        waits.append(s)
        t["now"] += s

    lim = RateLimiter(5, clock=lambda: t["now"], sleep=sleep)
    for _ in range(6):
        lim.wait()
    assert t["now"] == pytest.approx(1.0)       # 6 cereri ⇒ cel puțin 1 s la 5/s
    assert all(w == pytest.approx(0.2) for w in waits)
