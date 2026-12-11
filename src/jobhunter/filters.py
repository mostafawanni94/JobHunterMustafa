"""Location / work-mode rules from config/search.yaml.

Phase 1 keeps every NL job in the database and only marks which ones pass the
location rule; nothing is deleted. Language and seniority are judged in Phase 2.
"""
from __future__ import annotations

import re

from .models import Job, _norm

REMOTE = re.compile(r"\b(remote|thuiswerk|work from home|wfh|volledig op afstand)\b")
HYBRID = re.compile(r"\b(hybrid|hybride)\b")
OFFICE_DAYS = re.compile(r"(\d)\s*(?:days?|dagen)\s*(?:per week\s*)?(?:in|op)?\s*(?:the\s*)?(?:office|kantoor)")


def work_mode(job: Job) -> tuple[str, int | None]:
    text = _norm(" ".join(x for x in [job.remote_hint, job.location, job.title, job.description[:4000]] if x))
    days = OFFICE_DAYS.search(text)
    office_days = int(days.group(1)) if days else None
    hint = (job.remote_hint or "").lower()
    if "remote" in hint or (REMOTE.search(text) and not HYBRID.search(text)):
        return "remote", office_days
    if "hybrid" in hint or HYBRID.search(text) or office_days is not None:
        return "hybrid", office_days
    return "unknown", office_days


def location_verdict(job: Job, cfg: dict) -> tuple[bool, str]:
    """(passes, reason). 'unknown' cases pass so a human or Phase 2 can judge them."""
    loc_cfg = cfg["locations"]
    city_text = _norm(job.location)
    mode, office_days = work_mode(job)
    near = [c for c in loc_cfg["commute_cities"] if _norm(c) in city_text]
    far = [c for c in loc_cfg["far_cities"] if _norm(c) in city_text]
    if near:
        return True, f"commute zone ({near[0]})"
    if mode == "remote" and loc_cfg.get("remote_netherlands", True):
        return True, "remote (NL)"
    max_days = loc_cfg["far_cities_allowed_if_max_office_days"]
    if far:
        if mode == "hybrid" and office_days is not None and office_days <= max_days:
            return True, f"{far[0]}: hybrid, {office_days} office day(s)"
        if mode == "hybrid" and office_days is None:
            return True, f"{far[0]}: hybrid, office days unknown (check)"
        return False, f"{far[0]}: {mode}" + (f", {office_days} office days" if office_days else "")
    if not city_text or city_text in ("netherlands", "nederland", "the netherlands"):
        return True, "location not specific (check)"
    return False, f"outside zone ({job.location})"
