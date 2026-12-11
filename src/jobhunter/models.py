"""Common job record and de-duplication fingerprint."""
from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field

# Words that do not change which job it is.
# Applied AFTER _norm (lower-case, punctuation turned into spaces).
_NOISE = re.compile(
    r"\b(m v x|m v|v m|m w d|h f|f m d|\d+ \d+ uur|\d+ uur|fulltime|parttime|full time|part time)\b"
)
_COMPANY_SUFFIX = re.compile(r"\b(b v|n v|bv|nv|inc|ltd|gmbh|holding|group|nederland|netherlands)\b")


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    text = text.lower()
    text = re.sub(r"[()\[\]|/,.\-–—:;!?'\"&+]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def norm_title(title: str) -> str:
    return re.sub(r"\s+", " ", _NOISE.sub(" ", _norm(title))).strip()


def norm_company(company: str) -> str:
    return re.sub(r"\s+", " ", _COMPANY_SUFFIX.sub(" ", _norm(company))).strip()


def norm_city(location: str) -> str:
    # "Rotterdam, South Holland, Netherlands" -> "rotterdam"; "Hybride werken in 3015 Rotterdam" -> "rotterdam"
    loc = _norm(location)
    loc = re.sub(r"\b\d{4}\s?[a-z]{0,2}\b", " ", loc)
    loc = re.sub(r"\b(hybride werken in|hybrid|remote|in)\b", " ", loc)
    parts = [p for p in loc.split(" ") if p]
    return parts[0] if parts else ""


def fingerprint(company: str, title: str, location: str) -> str:
    key = f"{norm_company(company)}|{norm_title(title)}|{norm_city(location)}"
    return hashlib.sha256(key.encode()).hexdigest()[:32]


@dataclass
class Job:
    title: str
    company: str
    location: str
    url: str
    source: str                      # adzuna | greenhouse | lever | ashby | smartrecruiters | recruitee | workable
    description: str = ""
    salary_text: str | None = None
    contract_type: str | None = None
    posted_at: str | None = None     # ISO date when the source gives it
    remote_hint: str | None = None   # raw remote/hybrid text from the source
    extra: dict = field(default_factory=dict)

    @property
    def fingerprint(self) -> str:
        return fingerprint(self.company, self.title, self.location)
