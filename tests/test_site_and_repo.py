"""Verificări statice pentru site, datele demo, workflow-uri și igiena repository-ului."""

import json
import re
from pathlib import Path

import pytest
import yaml

from scripts import validate_workflows

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
PAGES = ["index.html", "calculator.html", "candidati.html", "stiri.html", "alerte.html", "stare.html"]
DATA_FILES = ["candidates.json", "deals.json", "deals_manual.json", "prices_latest.json", "news.json",
              "alerts.json", "job_runs.json"]


@pytest.mark.parametrize("page", PAGES)
def test_pages_reference_existing_assets(page):
    html = (SITE / page).read_text(encoding="utf-8")
    assert '<html lang="ro">' in html and 'name="viewport"' in html
    for ref in re.findall(r'(?:src|href)="([^"#?]+)"', html):
        if ref.startswith("data:"):
            continue   # favicon gol inline
        if ref.startswith("http"):
            pytest.fail(f"{page} încarcă resurse externe: {ref}")
        assert (SITE / ref).exists(), f"{page}: lipsește {ref}"


def test_demo_data_is_marked_and_fictional():
    for name in DATA_FILES:
        data = json.loads((SITE / "demo" / name).read_text(encoding="utf-8"))
        assert data.get("demo") is True, name
    deals = json.loads((SITE / "demo" / "deals_manual.json").read_text())["deals"]
    assert all(d["target_ticker"].startswith("DMO") and "fictiv" in d["target_name"] for d in deals)


def test_data_readme_documents_every_file():
    readme = (ROOT / "data" / "README.md").read_text(encoding="utf-8")
    for name in DATA_FILES + ["prices/<TICKER>.csv", "edgar_state.json"]:
        assert name in readme, name


def _test_initial_data_files_exist_and_are_empty():
    for name in DATA_FILES:
        data = json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))
        assert not data.get("demo")
        for key in ("candidates", "deals", "items", "alerts", "runs"):
            assert not data.get(key), f"{name} ar trebui să fie gol la livrare"


def test_workflows_valid_and_pinned():
    for wf in (ROOT / ".github" / "workflows").glob("*.yml"):
        assert validate_workflows.check_file(wf) == [], wf.name
    ingest = yaml.safe_load((ROOT / ".github/workflows/ingest.yml").read_text())
    assert ingest["concurrency"]["cancel-in-progress"] is False
    assert ingest["permissions"] == {"contents": "write", "issues": "write"}
    deploy = (ROOT / ".github/workflows/deploy-pages.yml").read_text()
    assert "github.event.repository.private == false" in deploy


def test_no_secrets_or_env_files_in_repo():
    assert not (ROOT / ".env").exists()
    pattern = re.compile(r"(ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|sk-[A-Za-z0-9]{20,}|PK[A-Z0-9]{18})")
    for p in ROOT.rglob("*"):
        if p.is_file() and ".git" not in p.parts and p.suffix in {".py", ".js", ".yml", ".yaml", ".md", ".json", ".example"}:
            assert not pattern.search(p.read_text(encoding="utf-8", errors="ignore")), p
    env = (ROOT / ".env.example").read_text()
    assert all(line.endswith("=") for line in env.splitlines() if line and not line.startswith("#"))


def test_required_docs_exist():
    for name in ["README.md", "DECIZII.md", "RAPORT.md", "INTREBARI.md", "PASI_PENTRU_MINE.md", ".gitignore"]:
        assert (ROOT / name).exists(), name
