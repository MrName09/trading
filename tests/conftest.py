"""Fixturi comune: folder de date temporar și un transport HTTP simulat (fără internet)."""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures"
sys.path.insert(0, str(ROOT))


@pytest.fixture
def ddir(tmp_path, monkeypatch):
    """Folder de date izolat, inițializat ca în producție."""
    d = tmp_path / "data"
    monkeypatch.setenv("MA_DATA_DIR", str(d))
    from scripts import init_data
    init_data.main()
    return d


class Router:
    """Transport httpx simulat: potrivește URL-ul după prefix/subșir și numără cererile."""

    def __init__(self):
        self.routes: list[tuple[Callable[[httpx.Request], bool], Callable[[httpx.Request], httpx.Response]]] = []
        self.calls: list[str] = []

    def add(self, match: str | Callable[[httpx.Request], bool], response) -> Router:
        pred = (lambda r, m=match: m in str(r.url)) if isinstance(match, str) else match
        resp = response if callable(response) else (lambda r, x=response: x)
        self.routes.append((pred, resp))
        return self

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(str(request.url))
        for pred, resp in self.routes:
            if pred(request):
                out = resp(request)
                return out if isinstance(out, httpx.Response) else httpx.Response(200, content=out)
        return httpx.Response(404, content=b"not found")

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)


def text(name: str) -> bytes:
    return (FIX / name).read_bytes()


def jresp(payload, status: int = 200) -> httpx.Response:
    return httpx.Response(status, content=json.dumps(payload).encode(), headers={"content-type": "application/json"})


@pytest.fixture
def router():
    return Router()


@pytest.fixture
def no_sleep():
    sleeps: list[float] = []
    return sleeps
