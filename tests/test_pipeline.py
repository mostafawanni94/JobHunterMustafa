import yaml
from pathlib import Path

from jobhunter.filters import location_verdict, work_mode
from jobhunter.models import Job, fingerprint
from jobhunter.run import dedupe, in_schedule

CFG = yaml.safe_load(open(Path(__file__).resolve().parents[1] / "config" / "search.yaml"))


def test_fingerprint_ignores_noise():
    a = fingerprint("Bitcare B.V.", "Flutter developer (32 – 40 uur)", "Hybride werken in 2629 Delft")
    b = fingerprint("Bitcare", "Flutter Developer", "Delft, South Holland, Netherlands")
    assert a == b


def test_dedupe_prefers_full_description():
    s = Job("Software Engineer", "Portbase", "Rotterdam", "u1", "adzuna", "short", extra={"snippet_only": True})
    f = Job("Software Engineer", "Portbase", "Rotterdam, Netherlands", "u2", "recruitee", "full text")
    assert dedupe([s, f])[0].source == "recruitee"


def test_location_rules():
    near = Job("Dev", "X", "Delft", "u", "t")
    assert location_verdict(near, CFG)[0]
    far_onsite = Job("Dev", "X", "Amsterdam", "u", "t", "We work 4 days in the office")
    assert not location_verdict(far_onsite, CFG)[0]
    far_hybrid1 = Job("Dev", "X", "Amsterdam", "u", "t", "Hybrid: 1 day in the office")
    assert location_verdict(far_hybrid1, CFG)[0]
    remote = Job("Dev", "X", "Groningen", "u", "t", remote_hint="remote")
    assert location_verdict(remote, CFG)[0]
    assert not location_verdict(Job("Dev", "X", "Groningen", "u", "t"), CFG)[0]


def test_work_mode_dutch():
    assert work_mode(Job("Dev", "X", "Utrecht", "u", "t", "Hybride, 2 dagen op kantoor"))[0] == "hybrid"


def test_schedule_window():
    from datetime import datetime, timezone
    assert in_schedule(CFG, datetime(2026, 12, 11, 6, 30, tzinfo=timezone.utc))      # 07:30 Amsterdam
    assert not in_schedule(CFG, datetime(2026, 12, 11, 23, 30, tzinfo=timezone.utc))  # 00:30 Amsterdam
