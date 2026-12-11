"""Adzuna official API (https://developer.adzuna.com). Free key, personal job-search use.

Terms require crediting Adzuna as the source of vacancy data; the system stores
`source=adzuna` on every job and shows "via Adzuna" wherever the job is displayed.
"""
from __future__ import annotations

import os
import time

import requests

from ..models import Job

API = "https://api.adzuna.com/v1/api/jobs/nl/search/{page}"
TIMEOUT = 30


def _groups(keywords: list[str], size: int) -> list[list[str]]:
    return [keywords[i : i + size] for i in range(0, len(keywords), size)]


def fetch(role_keywords: list[str], max_days_old: int = 2, pages: int = 1,
          group_size: int = 6, pause_s: float = 2.5) -> tuple[list[Job], list[str]]:
    """Search all of the Netherlands; location rules are applied later by the filter.

    Keywords are sent in small OR-groups (`what_or`) to keep the call count low:
    about len(keywords)/group_size calls per run.
    """
    app_id, app_key = os.environ["ADZUNA_APP_ID"], os.environ["ADZUNA_APP_KEY"]
    jobs, errors = [], []
    for group in _groups(role_keywords, group_size):
        for page in range(1, pages + 1):
            params = {
                "app_id": app_id,
                "app_key": app_key,
                "results_per_page": 50,
                "what_or": " ".join(f'"{k}"' if " " in k else k for k in group),
                "max_days_old": max_days_old,
                "sort_by": "date",
                "content-type": "application/json",
            }
            try:
                r = requests.get(API.format(page=page), params=params, timeout=TIMEOUT)
                r.raise_for_status()
                results = r.json().get("results", [])
            except requests.RequestException as e:
                # Never log the request URL: it contains the key.
                errors.append(f"adzuna group={group[0]}..: {type(e).__name__} {getattr(e.response, 'status_code', '')}")
                break
            for it in results:
                jobs.append(Job(
                    title=it.get("title", "").strip(),
                    company=(it.get("company") or {}).get("display_name", "").strip(),
                    location=(it.get("location") or {}).get("display_name", ""),
                    url=it.get("redirect_url", ""),
                    source="adzuna",
                    description=it.get("description", ""),   # Adzuna gives a snippet, not the full text
                    salary_text=_salary(it),
                    contract_type=" ".join(x for x in [it.get("contract_type"), it.get("contract_time")] if x) or None,
                    posted_at=(it.get("created") or "")[:10] or None,
                    extra={"adzuna_id": it.get("id"), "snippet_only": True},
                ))
            if len(results) < 50:
                break
            time.sleep(pause_s)
        time.sleep(pause_s)
    return jobs, errors


def _salary(it: dict) -> str | None:
    lo, hi = it.get("salary_min"), it.get("salary_max")
    if not lo and not hi:
        return None
    est = " (Adzuna estimate)" if str(it.get("salary_is_predicted")) == "1" else ""
    return f"€{int(lo or hi):,} - €{int(hi or lo):,} per year{est}"
