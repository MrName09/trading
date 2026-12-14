"""Validează workflow-urile GitHub Actions.

1. Parsare YAML (pyyaml) și structură minimă (on, jobs, permissions).
2. Toate acțiunile externe fixate pe un SHA de commit (40 de caractere hexa).
3. Cron-uri cu 5 câmpuri.
4. actionlint, dacă este instalat (altfel se raportează că a fost sărit).
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WF_DIR = ROOT / ".github" / "workflows"
SHA_RE = re.compile(r"^[\w.\-]+/[\w.\-]+(/[\w.\-/]+)?@[0-9a-f]{40}$")


def check_file(path: Path) -> list[str]:
    errors: list[str] = []
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        return [f"YAML invalid: {exc}".replace("\n", " ")]
    on = data.get("on", data.get(True))   # pyyaml interpretează cheia „on” ca True
    if not on:
        errors.append("lipsește 'on'")
    if "permissions" not in data:
        errors.append("lipsește 'permissions' la nivel de workflow")
    if not data.get("jobs"):
        errors.append("lipsește 'jobs'")
    for sched in (on or {}).get("schedule", []) if isinstance(on, dict) else []:
        if len(str(sched.get("cron", "")).split()) != 5:
            errors.append(f"cron invalid: {sched}")
    for job_name, job in (data.get("jobs") or {}).items():
        if "timeout-minutes" not in job:
            errors.append(f"jobul {job_name} nu are timeout-minutes")
        for step in job.get("steps", []):
            uses = step.get("uses")
            if uses and not uses.startswith("./") and not SHA_RE.match(uses):
                errors.append(f"acțiune nefixată pe SHA: {uses}")
    return errors


def main() -> int:
    files = sorted(WF_DIR.glob("*.yml"))
    failed = False
    for f in files:
        errs = check_file(f)
        status = "OK" if not errs else "EROARE"
        print(f"[{status}] {f.relative_to(ROOT)}")
        for e in errs:
            print(f"    - {e}")
        failed |= bool(errs)
    if shutil.which("actionlint"):
        proc = subprocess.run(["actionlint", *map(str, files)], capture_output=True, text=True)
        print("actionlint:", "OK" if proc.returncode == 0 else "EROARE")
        if proc.returncode:
            print(proc.stdout, proc.stderr)
            failed = True
    else:
        print("actionlint nu este instalat – verificare sărită (doar pyyaml)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
