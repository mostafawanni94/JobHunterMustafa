"""Supabase storage through its REST API (PostgREST). Tables: db/schema.sql."""
from __future__ import annotations

import os
from datetime import datetime, timezone

import requests

from .models import Job

TIMEOUT = 30


class StoreError(RuntimeError):
    pass


def _check(r: requests.Response) -> None:
    """Raise without echoing the URL (it holds the project address and query)."""
    if r.status_code >= 400:
        try:
            body = r.json()
            msg = f"{body.get('code', '')} {body.get('message', '')}".strip()
        except ValueError:
            msg = r.text[:200]
        hint = " -> run db/grants.sql in Supabase SQL Editor" if r.status_code in (401, 403) else ""
        raise StoreError(f"Supabase HTTP {r.status_code}: {msg}{hint}")


class Store:
    def __init__(self) -> None:
        self.base = os.environ["SUPABASE_URL"].rstrip("/") + "/rest/v1"
        key = os.environ["SUPABASE_SERVICE_KEY"]
        # New-format keys (sb_secret_...) are not JWTs: send them on `apikey` only.
        # Legacy service_role JWT keys also need the Bearer header. Secret keys bypass RLS.
        self.h = {"apikey": key, "Content-Type": "application/json"}
        if not key.startswith("sb_"):
            self.h["Authorization"] = f"Bearer {key}"

    def _post(self, table: str, rows, prefer: str, on_conflict: str | None = None):
        params = {"on_conflict": on_conflict} if on_conflict else None
        r = requests.post(f"{self.base}/{table}", json=rows, params=params,
                          headers={**self.h, "Prefer": prefer}, timeout=TIMEOUT)
        _check(r)
        return r.json() if r.text else []

    def existing_fingerprints(self, fps: list[str]) -> set[str]:
        found: set[str] = set()
        for i in range(0, len(fps), 150):
            chunk = ",".join(fps[i : i + 150])
            r = requests.get(f"{self.base}/jobs", params={"select": "fingerprint", "fingerprint": f"in.({chunk})"},
                             headers=self.h, timeout=TIMEOUT)
            _check(r)
            found |= {row["fingerprint"] for row in r.json()}
        return found

    def upsert_jobs(self, jobs: list[tuple[Job, dict]], all_seen: list[Job] | None = None) -> dict[str, int]:
        """jobs: (Job, extra columns). Returns {fingerprint: job_id}. Keeps first_seen_at and status."""
        now = datetime.now(timezone.utc).isoformat()
        rows = []
        for job, cols in jobs:
            rows.append({
                "fingerprint": job.fingerprint, "title": job.title, "company": job.company,
                "location": job.location, "salary_text": job.salary_text, "contract_type": job.contract_type,
                "description": job.description, "info_complete": not job.extra.get("snippet_only", False),
                "last_seen_at": now, **cols,
            })
        ids: dict[str, int] = {}
        for i in range(0, len(rows), 200):
            out = self._post("jobs", rows[i : i + 200], "resolution=merge-duplicates,return=representation",
                             on_conflict="fingerprint")
            ids |= {r["fingerprint"]: r["id"] for r in out}
        # Every place the job was seen (e.g. Adzuna + LinkedIn alert), not only the kept copy.
        seen = all_seen if all_seen is not None else [j for j, _ in jobs]
        pairs = {(j.fingerprint, j.source, j.url) for j in seen if j.fingerprint in ids and j.url}
        src_rows = [{"job_id": ids[fp], "source": src, "source_url": url} for fp, src, url in sorted(pairs)]
        for i in range(0, len(src_rows), 200):
            self._post("job_sources", src_rows[i : i + 200], "resolution=ignore-duplicates",
                       on_conflict="source,source_url")
        return ids

    def log_run(self, row: dict) -> None:
        self._post("runs", [row], "return=minimal")

    # ---- Phase 2: extraction + scores -------------------------------------------------
    def _get(self, table: str, params: dict) -> list[dict]:
        r = requests.get(f"{self.base}/{table}", params=params, headers=self.h, timeout=TIMEOUT)
        _check(r)
        return r.json()

    def jobs_to_extract(self, limit: int) -> list[dict]:
        """Newest jobs that pass (or may pass) the location rule and were not read by Claude yet."""
        return self._get("jobs", {
            "select": "id,title,company,location,salary_text,contract_type,description,info_complete",
            "extracted_at": "is.null", "location_ok": "not.is.false", "status": "eq.new",
            "order": "first_seen_at.desc", "limit": str(limit)})

    def save_extraction(self, job_id: int, ex: dict) -> None:
        cols = {
            "extraction": ex, "extracted_at": datetime.now(timezone.utc).isoformat(),
            "skills_req": ex.get("must_have_skills") or [],
            "dutch_required": ex.get("dutch_required"),
            "education_req": ex.get("education_required"),
            "experience_req": (f"{ex['min_years_experience']}+ years" if ex.get("min_years_experience")
                               else ex.get("seniority")),
            "contact_name": ex.get("contact_name"),
        }
        dl = ex.get("deadline")
        if dl and len(dl) == 10:
            cols["deadline"] = dl
        if ex.get("apply_email"):
            cols["apply_method"], cols["apply_target"] = "email", ex["apply_email"]
        r = requests.patch(f"{self.base}/jobs", params={"id": f"eq.{job_id}"}, json=cols,
                           headers={**self.h, "Prefer": "return=minimal"}, timeout=TIMEOUT)
        _check(r)

    def extracted_unscored(self, profile_hash: str) -> list[dict]:
        done = {r["job_id"] for r in self._get("scores", {"select": "job_id", "profile_hash": f"eq.{profile_hash}",
                                                          "limit": "10000"})}
        jobs = self._get("jobs", {"select": "id,title,extraction,location_ok,location_reason",
                                  "extraction": "not.is.null", "limit": "10000"})
        return [j for j in jobs if j["id"] not in done]

    def save_scores(self, rows: list[dict]) -> None:
        for i in range(0, len(rows), 200):
            self._post("scores", rows[i : i + 200], "resolution=merge-duplicates,return=minimal",
                       on_conflict="job_id,profile_hash")

    # ---- Phase 3: application drafts --------------------------------------------------
    def jobs_to_prepare(self, profile_hash: str, threshold: int, limit: int) -> list[dict]:
        rows = self._get("scores", {
            "select": "job_id,total,jobs(id,title,company,location,description,info_complete,status,"
                      "apply_method,apply_target)",
            "profile_hash": f"eq.{profile_hash}", "total": f"gte.{threshold}",
            "order": "total.desc", "limit": "200"})
        have = {r["job_id"] for r in self._get("applications", {"select": "job_id", "limit": "10000"})}
        out = []
        for r in rows:
            j = r.get("jobs") or {}
            if r["job_id"] in have or not j.get("info_complete") or j.get("status") != "new":
                continue
            out.append(j)
            if len(out) >= limit:
                break
        return out

    def save_application(self, row: dict) -> None:
        self._post("applications", [row], "return=minimal")
