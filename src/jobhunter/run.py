"""Hourly pipeline: fetch -> de-duplicate -> location rule -> store -> (Phase 2) read ads + score.

Logs only counts and source errors. GitHub Actions logs of a public repository are
public, so this module must never print personal data or API keys.
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from .filters import location_verdict, work_mode
from .models import Job
from .sources import adzuna, ats, email_alerts

ROOT = Path(__file__).resolve().parents[2]


def load_yaml(name: str) -> dict:
    with open(ROOT / "config" / name, encoding="utf-8") as f:
        return yaml.safe_load(f)


def in_schedule(cfg: dict, now: datetime | None = None) -> bool:
    tz = ZoneInfo(cfg["timezone"])
    hour = (now or datetime.now(timezone.utc)).astimezone(tz).hour
    return cfg["schedule"]["from_hour"] <= hour <= cfg["schedule"]["to_hour"]


def dedupe(jobs: list[Job]) -> list[Job]:
    """One record per fingerprint; prefer a source with the full description."""
    best: dict[str, Job] = {}
    for j in jobs:
        if not j.title or not j.company:
            continue
        cur = best.get(j.fingerprint)
        if cur is None or (cur.extra.get("snippet_only") and not j.extra.get("snippet_only")):
            best[j.fingerprint] = j
    return list(best.values())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="run even outside the 07:00-23:00 window")
    ap.add_argument("--dry-run", action="store_true", help="fetch and count, do not write to Supabase")
    ap.add_argument("--no-analysis", action="store_true", help="skip Claude reading + scoring")
    ap.add_argument("--limit", type=int, default=150, help="max ads read by Claude this run")
    args = ap.parse_args()

    search = load_yaml("search.yaml")
    if not args.dry_run and not os.environ.get("SUPABASE_URL"):
        print("Not configured yet (SUPABASE_URL secret missing). See docs/SETUP.md. Skipping.")
        return 0
    if not args.force and not in_schedule(search):
        print("Outside schedule window, skipping.")
        return 0

    started = datetime.now(timezone.utc)
    keywords = search["role_families"]["software"] + search["role_families"]["other_tech"]
    errors: list[str] = []
    all_jobs: list[Job] = []

    if os.environ.get("ADZUNA_APP_ID"):
        got, err = adzuna.fetch(keywords)
        all_jobs += got
        errors += err
        print(f"adzuna: {len(got)} results")
    else:
        errors.append("adzuna: ADZUNA_APP_ID not set")

    companies = load_yaml("companies.yaml").get("companies") or []
    got, err, _ = ats.fetch(companies)
    all_jobs += got
    errors += err
    print(f"ats boards: {len(got)} NL results from {sum(1 for c in companies if c.get('verified'))} companies")

    got, err, counts = email_alerts.fetch()
    all_jobs += got
    errors += err
    if counts.get("configured"):
        print(f"gmail alerts: linkedin {counts['linkedin_emails']} emails / {counts['linkedin_jobs']} jobs, "
              f"indeed {counts['indeed_emails']} emails / {counts['indeed_jobs']} jobs")
    else:
        print("gmail alerts: not configured (GMAIL_ADDRESS / GMAIL_APP_PASSWORD secrets missing)")

    unique = dedupe(all_jobs)
    rows = []
    for j in unique:
        ok, reason = location_verdict(j, search)
        mode, days = work_mode(j)
        rows.append((j, {"location_ok": ok, "location_reason": reason, "work_mode": mode,
                         "office_days": days, "posted_at": j.posted_at}))
    passing = sum(1 for _, c in rows if c["location_ok"])
    print(f"unique: {len(unique)}  location rule passed: {passing}")

    if args.dry_run:
        for e in errors:
            print("ERROR", e)
        return 0

    from .store import Store
    store = Store()
    before = store.existing_fingerprints([j.fingerprint for j in unique])
    store.upsert_jobs(rows, all_seen=all_jobs)
    new = len(unique) - len(before)
    print(f"new jobs stored: {new}")
    if not args.no_analysis:
        from .analyze import run_analysis
        try:
            errors += run_analysis(store, args.limit)
        except Exception as e:  # never lose the stored jobs because scoring failed
            errors.append(f"analysis: {type(e).__name__}: {str(e)[:200]}")
    store.log_run({"started_at": started.isoformat(), "finished_at": datetime.now(timezone.utc).isoformat(),
                   "source": "hourly", "fetched": len(all_jobs), "new_jobs": new, "errors": errors})
    for e in errors:
        print("ERROR", e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
