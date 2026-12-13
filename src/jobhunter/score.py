"""Phase 2b: deterministic match score (0-100) from extracted job requirements + master profile.

No AI here: the same job and the same profile always give the same score, and every point
can be traced back to a rule below. The rubric is the one in the approved plan:

  must-have skills 35 | experience 15 | language 15 | location 10 |
  nice-to-have skills 10 | job type 10 | education 5

Skill evidence weights come from the profile: work 1.0, project 0.6, course 0.3.
Flags (e.g. Dutch B2+ required) are reported separately and never hide a job.
"""
from __future__ import annotations

import hashlib
import re
from datetime import date

from .extract import EXTRACTOR_VERSION
from .models import _norm

SCORER_VERSION = 2
WEIGHT = {"work": 1.0, "project": 0.6, "course": 0.3}
MAX = {"must_have": 35, "experience": 15, "language": 15, "location": 10,
       "nice_to_have": 10, "job_type": 10, "education": 5}
BANDS = [(80, "strong"), (65, "good"), (50, "possible"), (0, "weak")]
CEFR = ["A1", "A2", "B1", "B2", "C1", "C2", "fluent"]

# v2: titles tell us seniority and fit when the ad text is only a snippet.
_EXEC = re.compile(r"\b(director|head of|vp|vice president|chief|cto|principal)\b")
_LEAD = re.compile(r"\b(lead|architect|staff|manager)\b")
_RESEARCH = re.compile(r"\b(research(er)?|scientist|phd)\b")
# Titles that match Mustafa's core work: mobile, Flutter, Python/Django, full-stack, LIMS.
_CORE = re.compile(r"\b(flutter|mobile|android|ios|app developer|dart|python|django|full ?stack|backend|"
                   r"back end|lims)\b")
_IT_ROLES = re.compile(r"\b(applicatiebeheer\w*|application (support|administrator|specialist)|"
                       r"tester|qa|test engineer|support engineer|implementation)\b")

# Other names an ad may use for a skill in the profile. Keys are profile skill names.
ALIASES: dict[str, list[str]] = {
    "Flutter": ["flutter", "cross platform", "cross-platform mobile"],
    "Dart": ["dart"],
    "Android SDK": ["android", "android sdk", "android development", "jetpack"],
    "iOS development": ["ios", "ios development", "uikit", "swiftui"],
    "Swift": ["swift"],
    "Kotlin": ["kotlin"],
    "Java": ["java"],
    "Python": ["python"],
    "JavaScript": ["javascript", "js", "ecmascript"],
    # TypeScript work (ProTotaal Next.js) also covers a plain JavaScript requirement for scoring only.
    "TypeScript": ["typescript", "ts", "javascript"],
    "PostgreSQL": ["postgresql", "postgres"],
    "GitHub Copilot": ["copilot", "github copilot", "ai assisted development", "ai-assisted development",
                       "ai coding tools", "ai development tools", "ai tooling"],
    "Claude": ["claude"],
    "Cursor": ["cursor"],
    "Docker": ["docker", "containers", "containerization"],
    "JWT": ["jwt"],
    "Provider": ["provider"],
    "LIMS": ["lims", "laboratory information management", "nautilus"],
    "Laboratory analysis": ["laboratory analysis", "lab analysis", "laboratory", "analytical chemistry"],
    "SQL": ["sql", "postgresql", "postgres", "mysql", "sql server", "mssql", "relational database", "databases"],
    "PL-SQL": ["pl sql", "plsql", "oracle"],
    "Django": ["django", "django rest framework", "drf"],
    "Next.js": ["next js", "nextjs"],
    "React": ["react", "react js", "reactjs"],
    "FastAPI": ["fastapi"],
    "Firebase": ["firebase"],
    "RESTful APIs": ["rest", "rest api", "rest apis", "restful", "api integration", "apis", "web services"],
    "GraphQL": ["graphql"],
    "SQLite": ["sqlite"],
    "WebSockets": ["websocket", "websockets"],
    "Push Notifications": ["push notifications"],
    "Git": ["git", "version control"],
    "GitHub": ["github"],
    "GitLab": ["gitlab"],
    "Jira": ["jira"],
    "Postman": ["postman"],
    "Agile": ["agile", "scrum", "kanban"],
    "CI/CD": ["ci cd", "ci", "continuous integration", "continuous delivery", "fastlane", "codemagic"],
    "MVVM": ["mvvm"],
    "BLoC": ["bloc"],
    "Clean Code": ["clean code", "clean architecture", "solid"],
    "Code Quality Assurance": ["code review", "code quality"],
    "AI / NLP (text classification, sentiment analysis)": ["nlp", "natural language processing",
                                                           "text classification", "machine learning"],
    "ITIL": ["itil"],
    "Prince2": ["prince2"],
    "DevOps": ["devops"],
    "UI/UX": ["ui ux", "ux", "ui design"],
    "Software testing": ["testing", "software testing", "test automation", "unit testing", "qa"],
    "Data analysis": ["data analysis", "data analytics"],
}


def profile_hash(profile_bytes: bytes) -> str:
    salt = f"|scorer{SCORER_VERSION}|extractor{EXTRACTOR_VERSION}".encode()
    return hashlib.sha256(profile_bytes + salt).hexdigest()[:16]


def build_skill_index(profile: dict) -> list[tuple[str, float, list[re.Pattern]]]:
    """[(skill name, evidence weight, patterns)], strongest evidence per skill name."""
    best: dict[str, float] = {}

    def add(name: str, evidence: str) -> None:
        w = WEIGHT.get(evidence, 0.0)
        if w > best.get(name, 0.0):
            best[name] = w

    for group in (profile.get("skills") or {}).values():
        for s in group or []:
            add(s["name"], s.get("evidence", "course"))
    for exp in profile.get("experience") or []:
        for s in exp.get("skills") or []:
            add(s, "work")
    for edu in profile.get("education") or []:
        for s in edu.get("subjects") or []:
            add(s, "course")

    index = []
    for name, w in best.items():
        aliases = {_norm(name)} | {_norm(a) for a in ALIASES.get(name, [])}
        pats = [re.compile(rf"(?<![a-z0-9]){re.escape(a)}(?![a-z0-9])") for a in aliases if a]
        index.append((name, w, pats))
    return index


def match_skill(req: str, index) -> tuple[str | None, float]:
    r = _norm(req)
    name, weight = None, 0.0
    for skill, w, pats in index:
        if w > weight and any(p.search(r) for p in pats):
            name, weight = skill, w
    return name, weight


def _skills_part(reqs: list[str], index, max_pts: float) -> tuple[float, list[str], list[str]]:
    hits, gaps, total = [], [], 0.0
    for req in reqs:
        skill, w = match_skill(req, index)
        total += w
        if skill:
            hits.append(f"{req} ← {skill}" + ("" if w == 1.0 else f" ({w:g})"))
        else:
            gaps.append(req)
    return max_pts * total / len(reqs), hits, gaps


def _dutch_rank(level: str) -> int:
    return CEFR.index(level) if level in CEFR else -1


def profile_dutch(profile: dict) -> str:
    for lang in profile.get("spoken_languages") or []:
        if lang.get("language") == "Dutch":
            # "A2-B1" -> use the upper bound
            return str(lang.get("level", "A1")).split("-")[-1].strip()
    return "A1"


def score(ex: dict, job: dict, profile: dict, index=None, today: date | None = None) -> dict:
    """ex: extraction from extract.py. job: row with location_ok/location_reason.
    Returns {total, band, components, flags, explanation}."""
    index = index or build_skill_index(profile)
    today = today or date.today()
    title = _norm(job.get("title") or "")
    comp: dict[str, dict] = {}
    flags: list[str] = []
    lines: list[str] = []

    # 1. Must-have skills (35)
    must = [s for s in ex.get("must_have_skills") or [] if s.strip()]
    if must:
        pts, hits, gaps = _skills_part(must, index, MAX["must_have"])
        comp["must_have"] = {"points": round(pts, 1), "max": MAX["must_have"], "matched": hits, "missing": gaps}
        partial = sum(1 for h in hits if h.endswith(")"))
        lines.append(f"المهارات الأساسية: {len(hits) - partial} من {len(must)} من خبرة عمل"
                     + (f"، و{partial} من مشروع أو دورة فقط" if partial else "")
                     + (f"؛ ناقص: {', '.join(gaps[:6])}" if gaps else ""))
    else:
        # v2: no requirements (usually a short Adzuna snippet). Judge by the title only, and cautiously.
        core = bool(_CORE.search(title))
        pts = MAX["must_have"] * (0.5 if core else 0.25)
        flags.append("requirements_unclear")
        comp["must_have"] = {"points": pts, "max": MAX["must_have"],
                             "note": "ad lists no clear requirements; judged by title only"}
        lines.append("الإعلان قصير ولا يذكر المهارات المطلوبة، فحكمت من العنوان فقط"
                     + (" (العنوان قريب من خبرتك)" if core else ""))

    # 2. Experience (15)
    years = float(profile.get("total_experience_years") or 0)
    need = ex.get("min_years_experience")
    seniority = ex.get("seniority", "unknown")
    if need and need > years:
        pts = MAX["experience"] * years / need
        lines.append(f"الخبرة: يطلبون {need} سنوات وعندك {years:g}")
    else:
        pts = MAX["experience"]
        lines.append("الخبرة: تكفي" + (f" (يطلبون {need}+ سنوات)" if need else ""))
    # v2: management/executive roles are not what Mustafa is looking for; senior is fine.
    if _EXEC.search(title):
        pts = min(pts, 0)
        flags.append("executive_role")
        lines.append("المستوى: منصب إداري عالي (Director/Head)، غالباً لا يناسبك")
    elif seniority == "lead" or _LEAD.search(title):
        pts = min(pts, 4)
        flags.append("lead_role")
        lines.append("المستوى: Lead/Architect/Manager، أعلى من المستوى المستهدف")
    elif seniority == "senior":
        flags.append("senior_role")
    if seniority in ("intern", "junior") or ex.get("employment_type") in ("internship", "traineeship"):
        flags.append("entry_level")
    comp["experience"] = {"points": round(pts, 1), "max": MAX["experience"], "required_years": need,
                          "seniority": seniority}

    # 3. Language (15)
    dutch = ex.get("dutch_required", "unknown")
    mine = _dutch_rank(profile_dutch(profile))
    if dutch in ("none",) or (_dutch_rank(dutch) != -1 and _dutch_rank(dutch) <= mine):
        pts, msg = MAX["language"], "اللغة: مناسبة"
    elif dutch == "unknown":
        if ex.get("ad_language") == "nl":
            pts, msg = 5, "اللغة: الإعلان بالهولندية ولا يذكر المستوى المطلوب (غالباً يريدون هولندية جيدة)"
            flags.append("dutch_level_unknown")
        else:
            pts, msg = MAX["language"], "اللغة: لا يطلبون الهولندية"
    elif dutch == "B2":
        pts, msg = 6, "اللغة: يطلبون هولندية B2 ومستواك A2-B1"
        flags.append("dutch_b2_required")
    else:
        pts, msg = 0, f"اللغة: يطلبون هولندية {dutch}"
        flags.append("dutch_c1_or_fluent_required")
    comp["language"] = {"points": pts, "max": MAX["language"], "dutch_required": dutch,
                        "english_required": ex.get("english_required")}
    lines.append(msg)

    # 4. Location (10) — verdict from filters.py (config/search.yaml rules)
    ok = job.get("location_ok")
    reason = job.get("location_reason") or ""
    if ok and "(check)" in reason:   # v2: e.g. only "Nederland" or office days unknown
        ok = None
    pts = MAX["location"] if ok else (MAX["location"] / 2 if ok is None else 0)
    if not ok:
        flags.append("location_check")
    comp["location"] = {"points": pts, "max": MAX["location"], "reason": job.get("location_reason")}
    lines.append(f"الموقع: {job.get('location_reason') or ('مناسب' if ok else 'غير واضح')}")

    # 5. Nice-to-have skills (10)
    nice = [s for s in ex.get("nice_to_have_skills") or [] if s.strip()]
    if nice:
        pts, hits, gaps = _skills_part(nice, index, MAX["nice_to_have"])
        comp["nice_to_have"] = {"points": round(pts, 1), "max": MAX["nice_to_have"], "matched": hits, "missing": gaps}
        lines.append(f"المهارات الإضافية: {len(hits)} من {len(nice)}")
    else:
        comp["nice_to_have"] = {"points": MAX["nice_to_have"] / 2, "max": MAX["nice_to_have"], "note": "none listed"}

    # 6. Job type (10)
    fam = ex.get("job_family", "non_tech")
    pts = {"software": 8, "other_tech": 6}.get(fam, 0)
    if fam != "non_tech" and (_CORE.search(title) or _IT_ROLES.search(title)):
        pts += 2                     # v2: title matches his core work or target IT roles
    if _RESEARCH.search(title):
        pts = min(pts, 4)
        flags.append("research_role")
    if fam == "non_tech":
        flags.append("non_tech_role")
    comp["job_type"] = {"points": pts, "max": MAX["job_type"], "family": fam}

    # 7. Education (5) — B.S.E. from a foreign university; Dutch equivalence (Nuffic/IDW) not yet confirmed
    edu = ex.get("education_required", "unknown")
    if edu in ("master", "phd"):
        pts = 1
        flags.append("masters_required")
    elif edu == "wo":
        pts = 4
        flags.append("wo_level_check")
    else:
        pts = MAX["education"]
    comp["education"] = {"points": pts, "max": MAX["education"], "required": edu}

    # Separate flags
    if ex.get("_snippet_only"):
        flags.append("snippet_only")
    dl = ex.get("deadline")
    if dl:
        try:
            days = (date.fromisoformat(dl) - today).days
            if days < 0:
                flags.append("deadline_passed")
            elif days <= 7:
                flags.append("deadline_soon")
        except ValueError:
            pass

    total = int(round(sum(c["points"] for c in comp.values())))
    total = max(0, min(100, total))
    band = next(b for limit, b in BANDS if total >= limit)
    return {"total": total, "band": band, "components": comp, "flags": sorted(set(flags)),
            "explanation": "\n".join(lines)}
