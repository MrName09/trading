"""Verificări statice pentru site, datele demo, workflow-uri și igiena repository-ului."""

import json
import re
from pathlib import Path

import pytest
import yaml

from scripts import validate_workflows

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
PAGES = ["index.html", "calculator.html", "candidati.html", "stiri.html", "alerte.html", "stare.html",
         "calendar.html", "tranzactie.html"]
DATA_FILES = ["candidates.json", "deals.json", "deals_manual.json", "prices_latest.json", "news.json",
              "alerts.json", "job_runs.json", "deal_drafts.json", "deal_filings_state.json", "downside_auto.json",
              "milestones.json", "deal_news.json"]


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


SCHEMA = {   # fișier → (cheia principală, tipul ei); verificăm forma, nu conținutul (datele reale se schimbă)
    "candidates.json": ("candidates", list), "deals.json": ("deals", list), "deals_manual.json": ("deals", list),
    "prices_latest.json": ("prices", dict), "news.json": ("items", list), "alerts.json": ("alerts", list),
    "job_runs.json": ("runs", list),
    # fișiere noi (F1–F7): pot lipsi până la prima rulare după actualizare
    "deal_drafts.json": ("drafts", list), "deal_filings_state.json": ("deals", dict),
    "downside_auto.json": ("deals", dict), "milestones.json": ("items", list), "deal_news.json": ("deals", dict),
}
OPTIONAL = {"deal_drafts.json", "deal_filings_state.json", "downside_auto.json", "milestones.json", "deal_news.json"}


def test_data_files_schema():
    """Înlocuiește vechiul test „fișiere goale” (care pica după prima rulare reală): verifică doar schema."""
    for name, (key, typ) in SCHEMA.items():
        path = ROOT / "data" / name
        if not path.exists():
            assert name in OPTIONAL, f"lipsește data/{name}"
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        assert isinstance(data, dict), name
        assert data.get("schema_version") == 1, f"{name}: schema_version"
        assert isinstance(data.get(key), typ), f"{name}: cheia „{key}” trebuie să fie {typ.__name__}"
        if "generated_at" in data:
            assert isinstance(data["generated_at"], str), name
        assert not data.get("demo"), f"{name} conține date DEMO"
    for d in json.loads((ROOT / "data" / "deals_manual.json").read_text(encoding="utf-8"))["deals"]:
        assert isinstance(d, dict) and isinstance(d.get("target_ticker"), str)
        assert isinstance(d.get("offer_price_cash"), int | float)
    state = json.loads((ROOT / "data" / "edgar_state.json").read_text(encoding="utf-8"))
    assert isinstance(state.get("seen"), dict) and isinstance(state.get("indexes_done"), list)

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
