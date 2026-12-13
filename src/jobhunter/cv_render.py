"""Render a CV PDF from the master profile.

The master profile (private/master_profile.yaml, gitignored) is never modified here.
Phase 0: renders the base CV. Phase 3 will pass job-specific overrides
(headline, summary, bullet order) that are checked against the profile first.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader
from weasyprint import HTML

ROOT = Path(__file__).resolve().parents[2]
# Personal data never lives in git: default is the gitignored private/ folder,
# overridable with JOBHUNTER_PROFILE (GitHub Actions writes it from the PROFILE_YAML secret).
PROFILE = Path(os.environ.get("JOBHUNTER_PROFILE", ROOT / "private" / "master_profile.yaml"))
TEMPLATES = ROOT / "cv" / "templates"

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

SKILL_GROUP_LABELS = [
    ("languages_programming", "Languages"),
    ("frameworks", "Frameworks"),
    ("architecture", "Architecture"),
    ("data_and_apis", "Data & APIs"),
    ("tools", "Tools"),
    ("ai_tools", "AI-assisted development"),
    ("practices", "Practices"),
    ("laboratory", "Laboratory"),
]


def ym(value) -> str:
    """'2024-07' -> 'Jul 2024'; 'present' -> 'Present'."""
    if value is None:
        return ""
    s = str(value)
    if s.lower() == "present":
        return "Present"
    year, month = s.split("-")[:2]
    return f"{MONTHS[int(month) - 1]} {year}"


def load_profile(path: Path = PROFILE) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def skill_groups(profile: dict) -> list[tuple[str, list[str]]]:
    """Work/project-evidenced skills per group, then course-only skills in their own row."""
    groups = []
    course_only = []
    for key, label in SKILL_GROUP_LABELS + [("other", "Other")]:
        items = profile["skills"].get(key, [])
        strong = [s["name"] for s in items if s["evidence"] in ("work", "project")]
        course_only += [s["name"] for s in items if s["evidence"] == "course"]
        if strong:
            groups.append((label, strong))
    if course_only:
        groups.append(("Training (Motopp)", course_only))
    return groups


def render(profile: dict, out_pdf: Path, overrides: dict | None = None) -> Path:
    overrides = overrides or {}
    env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=True)
    env.filters["ym"] = ym
    html = env.get_template("cv.html.j2").render(
        p=profile,
        headline=overrides.get("headline", profile["headline"]),
        summary=" ".join(overrides.get("summary", profile["summary"]).split()),
        experience=overrides.get("experience", profile["experience"]),
        skill_groups=overrides.get("skill_groups", skill_groups(profile)),
        show_work_authorization=overrides.get("show_work_authorization", False),
    )
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    HTML(string=html, base_url=str(TEMPLATES)).write_pdf(out_pdf)
    return out_pdf


def main() -> None:
    ap = argparse.ArgumentParser(description="Render the base CV from the master profile.")
    ap.add_argument("--out", default=str(ROOT / "private" / "cv_base.pdf"))
    args = ap.parse_args()
    print(render(load_profile(), Path(args.out)))


if __name__ == "__main__":
    main()


def render_tailored(profile: dict, tailoring: dict, out_pdf: Path) -> Path:
    """Tailored CV from a Phase 3 draft: new headline/summary, chosen skills listed first.
    Experience and education stay exactly as in the master profile."""
    first = [s for s in tailoring.get("skills_first", [])]
    groups = skill_groups(profile)
    if first:
        known = {n for _, items in groups for n in items}
        first = [s for s in first if s in known]          # never print a skill the profile lacks
        groups = [("Key skills", first)] + [(l, [s for s in i if s not in first]) for l, i in groups]
        groups = [(l, i) for l, i in groups if i]
    return render(profile, out_pdf, {"headline": tailoring.get("headline", profile["headline"]),
                                     "summary": tailoring.get("summary", profile["summary"]),
                                     "skill_groups": groups, "show_work_authorization": True})
