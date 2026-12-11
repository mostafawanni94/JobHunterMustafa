"""Public job-board JSON of company ATS systems (no key, published by the employers).

Only companies in config/companies.yaml with `verified: true` are fetched every run.
Response shapes are handled defensively: a board that changes shape is reported as an
error for that company, never invented around.
"""
from __future__ import annotations

import html
import re
import time
from datetime import datetime, timezone

import requests

from ..models import Job

TIMEOUT = 30
UA = {"User-Agent": "JobHunter personal job search (contact via repository owner)"}

NL_WORDS = ("netherlands", "nederland", "amsterdam", "rotterdam", "den haag", "the hague", "utrecht",
            "delft", "eindhoven", "leiden", "dordrecht", "haarlem", "groningen", "breda", ", nl", " nl")


def _strip_html(s: str) -> str:
    s = html.unescape(s or "")
    s = re.sub(r"<(br|/p|/li|/h\d)>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n\n", s)).strip()


def _is_nl(*parts: str | None) -> bool:
    text = " ".join(p for p in parts if p).lower()
    return any(w in text for w in NL_WORDS)


def _get(url: str, params: dict | None = None):
    r = requests.get(url, params=params, headers=UA, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def greenhouse(slug: str, name: str) -> list[Job]:
    data = _get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs", {"content": "true"})
    out = []
    for j in data.get("jobs", []):
        loc = (j.get("location") or {}).get("name", "")
        if not _is_nl(loc):
            continue
        out.append(Job(j["title"], name, loc, j["absolute_url"], "greenhouse",
                       _strip_html(j.get("content", "")), posted_at=(j.get("updated_at") or "")[:10] or None))
    return out


def lever(slug: str, name: str) -> list[Job]:
    data = _get(f"https://api.lever.co/v0/postings/{slug}", {"mode": "json"})
    out = []
    for j in data:
        cat = j.get("categories") or {}
        loc = cat.get("location", "") or ", ".join(cat.get("allLocations") or [])
        if not _is_nl(loc, j.get("country")):
            continue
        created = j.get("createdAt")
        out.append(Job(j["text"], name, loc, j["hostedUrl"], "lever",
                       j.get("descriptionPlain", "") + "\n" + "\n".join(
                           f"{l.get('text','')}: {_strip_html(l.get('content',''))}" for l in j.get("lists", [])),
                       contract_type=cat.get("commitment"), remote_hint=j.get("workplaceType"),
                       posted_at=datetime.fromtimestamp(created / 1000, timezone.utc).date().isoformat() if created else None))
    return out


def ashby(slug: str, name: str) -> list[Job]:
    data = _get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}", {"includeCompensation": "true"})
    out = []
    for j in data.get("jobs", []):
        locs = [j.get("location", "")] + [s.get("location", "") for s in j.get("secondaryLocations", []) or []]
        addr = ((j.get("address") or {}).get("postalAddress") or {}).get("addressCountry", "")
        if not _is_nl(*locs, addr):
            continue
        comp = (j.get("compensation") or {}).get("compensationTierSummary")
        out.append(Job(j["title"], name, ", ".join(l for l in locs if l), j.get("jobUrl", ""), "ashby",
                       j.get("descriptionPlain", ""), salary_text=comp, contract_type=j.get("employmentType"),
                       remote_hint=j.get("workplaceType") or ("remote" if j.get("isRemote") else None),
                       posted_at=(j.get("publishedAt") or "")[:10] or None))
    return out


def smartrecruiters(slug: str, name: str) -> list[Job]:
    out, offset = [], 0
    while True:
        data = _get(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings",
                    {"limit": 100, "offset": offset, "country": "nl"})
        for j in data.get("content", []):
            loc = j.get("location") or {}
            out.append(Job(j["name"], name, ", ".join(x for x in [loc.get("city"), loc.get("country")] if x),
                           f"https://jobs.smartrecruiters.com/{slug}/{j['id']}", "smartrecruiters",
                           "", contract_type=(j.get("typeOfEmployment") or {}).get("label"),
                           remote_hint="remote" if loc.get("remote") else None,
                           posted_at=(j.get("releasedDate") or "")[:10] or None,
                           extra={"snippet_only": True}))
        offset += 100
        if offset >= data.get("totalFound", 0):
            return out


def recruitee(slug: str, name: str) -> list[Job]:
    data = _get(f"https://{slug}.recruitee.com/api/offers/")
    out = []
    for j in data.get("offers", []):
        if (j.get("country_code") or "").upper() != "NL" and not _is_nl(j.get("location"), j.get("city")):
            continue
        hint = "remote" if j.get("remote") else ("hybrid" if j.get("hybrid") else None)
        out.append(Job(j["title"], j.get("company_name") or name, j.get("location") or j.get("city") or "",
                       j.get("careers_url", ""), "recruitee",
                       _strip_html((j.get("description") or "") + "\n" + (j.get("requirements") or "")),
                       contract_type=j.get("employment_type_code"), remote_hint=hint,
                       posted_at=(j.get("published_at") or "")[:10] or None))
    return out


def workable(slug: str, name: str) -> list[Job]:
    data = _get(f"https://apply.workable.com/api/v1/widget/accounts/{slug}")
    out = []
    for j in data.get("jobs", []):
        if not _is_nl(j.get("country"), j.get("city")):
            continue
        out.append(Job(j["title"], data.get("name") or name, ", ".join(x for x in [j.get("city"), j.get("country")] if x),
                       j.get("url") or j.get("application_url", ""), "workable", "",
                       contract_type=j.get("employment_type"),
                       remote_hint="remote" if j.get("telecommuting") else None,
                       posted_at=(j.get("published_on") or "")[:10] or None, extra={"snippet_only": True}))
    return out


FETCHERS = {"greenhouse": greenhouse, "lever": lever, "ashby": ashby,
            "smartrecruiters": smartrecruiters, "recruitee": recruitee, "workable": workable}


def fetch(companies: list[dict], pause_s: float = 1.0, only_verified: bool = True) -> tuple[list[Job], list[str], list[dict]]:
    """Returns (jobs, errors, status per company) so unverified boards can be checked once."""
    jobs, errors, status = [], [], []
    for c in companies:
        if only_verified and not c.get("verified"):
            continue
        fn = FETCHERS.get(c["ats"])
        if not fn:
            errors.append(f"{c['name']}: unknown ats {c['ats']}")
            continue
        try:
            got = fn(c["slug"], c["name"])
            jobs += got
            status.append({"name": c["name"], "ats": c["ats"], "ok": True, "nl_jobs": len(got)})
        except (requests.RequestException, ValueError, KeyError, TypeError) as e:
            code = getattr(getattr(e, "response", None), "status_code", "")
            errors.append(f"{c['name']} ({c['ats']}): {type(e).__name__} {code}")
            status.append({"name": c["name"], "ats": c["ats"], "ok": False, "error": f"{type(e).__name__} {code}"})
        time.sleep(pause_s)
    return jobs, errors, status
