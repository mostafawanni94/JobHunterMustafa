"""Try each candidate slug on every supported ATS once; print the boards that exist.

One request per (candidate, ATS), with a pause between requests. Output is a YAML
snippet to paste under `companies:` in config/companies.yaml.
"""
from __future__ import annotations

import time
from pathlib import Path

import requests
import yaml

from .sources import ats

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    cfg = yaml.safe_load(open(ROOT / "config" / "companies.yaml", encoding="utf-8"))
    found = []
    for c in cfg.get("candidates", []):
        for name, fn in ats.FETCHERS.items():
            try:
                jobs = fn(c["slug"], c["name"])
                if name in ("smartrecruiters", "workable") and not jobs:
                    continue  # these answer 200 with an empty list for unknown companies
                found.append({"name": c["name"], "ats": name, "slug": c["slug"], "verified": True,
                              "nl_jobs_at_check": len(jobs)})
                print(f"FOUND  {c['name']:<22} {name:<16} NL jobs now: {len(jobs)}")
            except (requests.RequestException, ValueError, KeyError, TypeError):
                pass
            time.sleep(0.7)
    print("\n# paste under companies:\n" + yaml.safe_dump(found, sort_keys=False, allow_unicode=True))


if __name__ == "__main__":
    main()
