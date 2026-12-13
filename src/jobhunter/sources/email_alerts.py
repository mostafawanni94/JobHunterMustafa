"""Job alerts that LinkedIn and Indeed e-mail to Mustafa, read from his Gmail over IMAP.

This is how LinkedIn and Indeed jobs enter the system without scraping their sites:
Mustafa creates job alerts there, the sites e-mail them, and this module reads those
e-mails. The mailbox is opened READ-ONLY (IMAP EXAMINE): nothing is marked, moved,
deleted or sent. Only messages from the alert senders below are read.

Setup: GMAIL_ADDRESS + GMAIL_APP_PASSWORD secrets (Google account > Security >
2-Step Verification > App passwords). Logs show counts only, never subjects or addresses.
"""
from __future__ import annotations

import email
import imaplib
import os
import re
from datetime import datetime, timedelta, timezone
from email.message import Message

from bs4 import BeautifulSoup

from ..models import Job

IMAP_HOST = "imap.gmail.com"
SENDERS = {
    "linkedin": ["jobalerts-noreply@linkedin.com", "jobs-listings@linkedin.com", "jobs-noreply@linkedin.com"],
    "indeed": ["alert@indeed.com", "donotreply@jobalert.indeed.com", "noreply@indeed.com", "jobalert.indeed.com"],
}
LINKEDIN_JOB = re.compile(r"linkedin\.com/(?:comm/)?jobs/view/(\d+)")
INDEED_JK = re.compile(r"[?&](?:jk|vjk)=([0-9a-f]{12,20})", re.I)
INDEED_LINK = re.compile(r"(indeed\.(?:com|nl)/(?:rc/clk|viewjob|pagead/clk|m/viewjob)|cts\.indeed\.com|"
                         r"click\.indeed\.com)", re.I)
_NOISE_LINES = re.compile(r"^(view job|bekijk vacature|apply|solliciteer|easy apply|eenvoudig solliciteren|new|nieuw|"
                          r"promoted|gepromoot|actively recruiting|\d+ (applicants|sollicitanten)|be an early applicant|"
                          r"just posted|zojuist geplaatst|\d+ (days?|dagen|hours?|uur) (ago|geleden)|"
                          r"see all jobs|alle vacatures|unsubscribe|.*connection.*|.*alumni.*)$", re.I)


def _html(msg: Message) -> str:
    for part in msg.walk():
        if part.get_content_type() == "text/html":
            payload = part.get_payload(decode=True) or b""
            return payload.decode(part.get_content_charset() or "utf-8", errors="replace")
    return ""


def _lines(node) -> list[str]:
    out = []
    for t in node.stripped_strings:
        t = re.sub(r"\s+", " ", t).strip(" ·•|")
        if t and not _NOISE_LINES.match(t) and t not in out:
            out.append(t)
    return out


def _card(anchor, key_of, key: str):
    """Smallest ancestor that holds this job's text and no other job's link."""
    node = anchor
    best = None
    for _ in range(8):
        node = node.parent
        if node is None:
            break
        keys = {key_of(a.get("href", "")) for a in node.find_all("a", href=True)} - {None}
        if keys - {key}:
            break
        if len(_lines(node)) >= 2:
            best = node
    return best


def _split_company_location(line: str) -> tuple[str, str]:
    for sep in (" · ", " - ", " – ", " | "):
        if sep in line:
            a, b = line.split(sep, 1)
            return a.strip(), b.strip()
    return line.strip(), ""


def parse_linkedin(html: str) -> list[Job]:
    soup = BeautifulSoup(html, "html.parser")
    key_of = lambda h: (m.group(1) if (m := LINKEDIN_JOB.search(h)) else None)  # noqa: E731
    seen, jobs = set(), []
    for a in soup.find_all("a", href=True):
        jid = key_of(a["href"])
        if not jid or jid in seen:
            continue
        card = _card(a, key_of, jid)
        if card is None:
            continue
        lines = _lines(card)
        seen.add(jid)
        title = lines[0]
        company, location = _split_company_location(lines[1]) if len(lines) > 1 else ("", "")
        if not location and len(lines) > 2:
            location = lines[2]
        jobs.append(Job(title=title, company=company, location=location,
                        url=f"https://www.linkedin.com/jobs/view/{jid}/", source="email_alert:linkedin",
                        description="\n".join(lines), extra={"snippet_only": True}))
    return jobs


def parse_indeed(html: str) -> list[Job]:
    soup = BeautifulSoup(html, "html.parser")

    def key_of(h: str):
        if not INDEED_LINK.search(h):
            return None
        m = INDEED_JK.search(h)
        return m.group(1) if m else h

    seen, jobs = set(), []
    for a in soup.find_all("a", href=True):
        key = key_of(a["href"])
        if not key or key in seen:
            continue
        card = _card(a, key_of, key)
        if card is None:
            continue
        lines = _lines(card)
        seen.add(key)
        title = lines[0]
        company = lines[1] if len(lines) > 1 else ""
        company, location = _split_company_location(company)
        if not location and len(lines) > 2:
            location = lines[2]
        url = f"https://nl.indeed.com/viewjob?jk={key}" if re.fullmatch(r"[0-9a-f]{12,20}", key, re.I) else a["href"]
        salary = next((l for l in lines if "€" in l), None)
        jobs.append(Job(title=title, company=company, location=location, url=url, source="email_alert:indeed",
                        description="\n".join(lines), salary_text=salary, extra={"snippet_only": True}))
    return jobs


def _sender_site(from_header: str) -> str | None:
    f = (from_header or "").lower()
    for site, addrs in SENDERS.items():
        if any(a in f for a in addrs):
            return site
    return None


def fetch(days: int = 2) -> tuple[list[Job], list[str], dict]:
    """Returns (jobs, errors, counts). Read-only; skips quietly when not configured."""
    user, pw = os.environ.get("GMAIL_ADDRESS"), os.environ.get("GMAIL_APP_PASSWORD")
    if not user or not pw:
        return [], [], {"configured": False}
    jobs: list[Job] = []
    errors: list[str] = []
    counts = {"configured": True, "linkedin_emails": 0, "indeed_emails": 0, "linkedin_jobs": 0, "indeed_jobs": 0}
    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%d-%b-%Y")
    try:
        imap = imaplib.IMAP4_SSL(IMAP_HOST)
        imap.login(user, pw.replace(" ", ""))
    except imaplib.IMAP4.error:
        return [], ["gmail: login failed (check GMAIL_ADDRESS / GMAIL_APP_PASSWORD)"], counts
    try:
        imap.select("INBOX", readonly=True)       # EXAMINE: never changes the mailbox
        ids: set[bytes] = set()
        for site, addrs in SENDERS.items():
            for addr in addrs:
                typ, data = imap.search(None, "SINCE", since, "FROM", f'"{addr}"')
                if typ == "OK" and data and data[0]:
                    ids.update(data[0].split())
        for mid in sorted(ids):
            typ, data = imap.fetch(mid, "(BODY.PEEK[])")   # PEEK: does not mark as read
            if typ != "OK" or not data or not isinstance(data[0], tuple):
                continue
            msg = email.message_from_bytes(data[0][1])
            site = _sender_site(msg.get("From", ""))
            if not site:
                continue
            html = _html(msg)
            got = parse_linkedin(html) if site == "linkedin" else parse_indeed(html)
            counts[f"{site}_emails"] += 1
            counts[f"{site}_jobs"] += len(got)
            jobs += got
    except Exception as e:  # never break the hourly run because of mail
        errors.append(f"gmail: {type(e).__name__}")
    finally:
        try:
            imap.logout()
        except Exception:
            pass
    return jobs, errors, counts
