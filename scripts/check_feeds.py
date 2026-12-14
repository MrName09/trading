"""Testează fiecare feed RSS din config/feeds.yaml și păstrează activ (enabled: true) doar ce răspunde.

Un feed e considerat valid dacă răspunde cu HTTP 200 și conține cel puțin un <item> sau <entry>.
Rulat automat săptămânal de workflow-ul „maintenance”; poate fi rulat și manual:
    python scripts/check_feeds.py            # actualizează config/feeds.yaml
    python scripts/check_feeds.py --dry-run  # doar afișează
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.common.config import CONFIG_DIR  # noqa: E402
from src.common.http import HttpClient, HttpError  # noqa: E402
from src.common.storage import iso  # noqa: E402
from src.ingest.news import APP_UA, parse_feed  # noqa: E402

HEADER = """# Feed-uri RSS gratuite. Scriptul scripts/check_feeds.py testează fiecare URL și
# setează automat "enabled" (true doar pentru feed-urile care răspund cu RSS/Atom valid).
# Jobul de știri citește NUMAI feed-urile cu enabled: true.
"""


def check(client: HttpClient, feed: dict) -> tuple[bool, str]:
    try:
        status, body, _ = client.get(feed["url"])
    except HttpError as exc:
        return False, f"eroare rețea: {exc}"[:200]
    if status != 200:
        return False, f"HTTP {status}"
    try:
        items = parse_feed(body.decode("utf-8", "replace"), feed["id"])
    except Exception as exc:  # noqa: BLE001 – orice conținut invalid înseamnă feed inutilizabil
        return False, f"conținut invalid: {exc}"[:200]
    return (True, f"ok ({len(items)} elemente)") if items else (False, "fără elemente")


def main(argv: list[str] | None = None, client: HttpClient | None = None, path: Path | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    path = path or CONFIG_DIR / "feeds.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {"feeds": []}
    own = client is None
    client = client or HttpClient(APP_UA, rate_per_second=1.0, max_attempts=2)
    try:
        for feed in data["feeds"]:
            ok, msg = check(client, feed)
            feed["enabled"] = ok
            feed["last_checked"] = iso()
            feed["last_status"] = msg
            print(f"{'OK  ' if ok else 'OFF '} {feed['id']:<22} {msg}")
    finally:
        if own:
            client.close()
    active = sum(1 for f in data["feeds"] if f["enabled"])
    if not args.dry_run:
        path.write_text(HEADER + yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(f"{active}/{len(data['feeds'])} feed-uri active")
    return 0


if __name__ == "__main__":
    sys.exit(main())
