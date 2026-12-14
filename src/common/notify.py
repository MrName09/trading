"""Notificări: GitHub Issues (prin GITHUB_TOKEN, cu deduplicare) și ntfy.sh (opțional, NTFY_TOPIC).

GitHub trimite apoi automat e-mail proprietarului repository-ului pentru fiecare Issue nou
(dacă notificările de e-mail sunt active în contul lui).
"""

from __future__ import annotations

import logging
import os
from datetime import UTC, datetime
from typing import Any

import httpx

from .config import get_secret

log = logging.getLogger(__name__)

LABEL = "merger-arb"
MARKER = "<!-- alert-key: {key} -->"
API = "https://api.github.com"


class GitHubIssues:
    def __init__(self, token: str, repo: str, transport: httpx.BaseTransport | None = None):
        self.repo = repo
        self.client = httpx.Client(base_url=API, timeout=20, transport=transport, headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "merger-arb-site",
        })

    def close(self) -> None:
        self.client.close()

    def ensure_label(self) -> None:
        r = self.client.get(f"/repos/{self.repo}/labels/{LABEL}")
        if r.status_code == 404:
            self.client.post(f"/repos/{self.repo}/labels",
                             json={"name": LABEL, "color": "1f6feb", "description": "Alerte automate"})

    def find_open(self, key: str) -> int | None:
        marker = MARKER.format(key=key)
        r = self.client.get(f"/repos/{self.repo}/issues",
                            params={"state": "open", "labels": LABEL, "per_page": 100})
        r.raise_for_status()
        for issue in r.json():
            if marker in (issue.get("body") or ""):
                return int(issue["number"])
        return None

    def create(self, key: str, title: str, body: str) -> int:
        r = self.client.post(f"/repos/{self.repo}/issues",
                             json={"title": title[:250], "body": f"{body}\n\n{MARKER.format(key=key)}",
                                   "labels": [LABEL]})
        r.raise_for_status()
        return int(r.json()["number"])

    def comment(self, number: int, body: str) -> None:
        r = self.client.post(f"/repos/{self.repo}/issues/{number}/comments", json={"body": body})
        r.raise_for_status()

    def upsert(self, key: str, title: str, body: str) -> tuple[int, str]:
        """Creează Issue-ul sau, dacă există deja unul deschis cu aceeași cheie, adaugă un comentariu."""
        existing = self.find_open(key)
        if existing:
            self.comment(existing, body)
            return existing, "comment"
        return self.create(key, title, body), "created"


def _candidate_line(a: dict[str, Any]) -> str:
    link = f" – [filing]({a['link']})" if a.get("link") else ""
    return f"- **{a['title']}** – {a['message']}{link}"


def send_ntfy(topic: str, alerts: list[dict[str, Any]], transport: httpx.BaseTransport | None = None) -> int:
    sent = 0
    with httpx.Client(timeout=15, transport=transport) as client:
        for a in alerts[:10]:   # limită de siguranță pe rulare
            headers = {"Title": a["title"][:200].encode("ascii", "replace").decode(),
                       "Priority": "high" if a["severity"] == "error" else "default",
                       "Tags": a["type"]}
            if a.get("link"):
                headers["Click"] = a["link"]
            r = client.post(f"https://ntfy.sh/{topic}", content=(a.get("message") or a["title"]).encode(),
                            headers=headers)
            if r.status_code < 300:
                sent += 1
    return sent


def dispatch(alerts: list[dict[str, Any]], transport: httpx.BaseTransport | None = None) -> dict[str, Any]:
    result: dict[str, Any] = {"issues": [], "ntfy": 0, "warnings": []}
    token, repo = get_secret("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY", "").strip()
    digest = [a for a in alerts if "issue_digest" in a.get("notify", [])]
    errors = [a for a in alerts if "issue_errors" in a.get("notify", [])]
    deal_alerts = [a for a in alerts if "issue_deal" in a.get("notify", [])]
    owner = os.environ.get("GITHUB_REPOSITORY_OWNER", "").strip()
    cc = f"\n\ncc @{owner}" if owner else ""   # mențiunea garantează notificarea pe e-mail
    if (digest or errors or deal_alerts) and token and repo:
        gh = GitHubIssues(token, repo, transport=transport)
        try:
            gh.ensure_label()
            if digest:
                day = datetime.now(UTC).date().isoformat()
                body = "Candidați noi găsiți automat (filtru euristic, de verificat manual):\n\n" + \
                       "\n".join(_candidate_line(a) for a in digest) + \
                       "\n\nDetalii în site, pagina „Candidați noi”. Nu este sfat de investiții." + cc
                num, action = gh.upsert(f"candidates-digest:{day}", f"Candidați noi la achiziție – {day}", body)
                result["issues"].append({"number": num, "action": action, "kind": "candidates"})
                for a in digest:
                    a["notified"]["issue"] = num
            if deal_alerts:
                day = datetime.now(UTC).date().isoformat()
                body = "Evenimente importante la tranzacțiile urmărite (de verificat manual):\n\n" + \
                       "\n".join(_candidate_line(a) for a in deal_alerts) + \
                       "\n\ndeals_manual.json nu este modificat automat. Nu este sfat de investiții." + cc
                num, action = gh.upsert(f"deal-alerts:{day}", f"Tranzacții urmărite – de verificat – {day}", body)
                result["issues"].append({"number": num, "action": action, "kind": "deals"})
                for a in deal_alerts:
                    a["notified"]["issue"] = num
            for a in errors:
                body = f"**{a['title']}**\n\nUltimul mesaj: `{a['message']}`\n\nVezi tab-ul Actions și " \
                       "pagina „Starea sistemului”. Închide Issue-ul după rezolvare." + cc
                num, action = gh.upsert(f"job-errors:{a.get('job')}", a["title"], body)
                result["issues"].append({"number": num, "action": action, "kind": "errors"})
                a["notified"]["issue"] = num
        except httpx.HTTPError as exc:
            result["warnings"].append(f"GitHub Issues indisponibil: {exc}")
        finally:
            gh.close()
    elif digest or errors or deal_alerts:
        result["warnings"].append("GITHUB_TOKEN/GITHUB_REPOSITORY lipsesc – Issue-urile nu au fost create "
                                  "(normal la rulare locală)")
    topic = get_secret("NTFY_TOPIC")
    to_push = [a for a in alerts if "ntfy" in a.get("notify", [])]
    if topic and to_push:
        try:
            result["ntfy"] = send_ntfy(topic, to_push, transport=transport)
            for a in to_push[:10]:
                a["notified"]["ntfy"] = True
        except httpx.HTTPError as exc:
            result["warnings"].append(f"ntfy indisponibil: {exc}")
    return result
