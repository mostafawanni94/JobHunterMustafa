from datetime import date

from jobhunter.score import build_skill_index, match_skill, score

PROFILE = {
    "total_experience_years": 7,
    "skills": {"x": [{"name": "Flutter", "evidence": "work"}, {"name": "Java", "evidence": "work"},
                     {"name": "FastAPI", "evidence": "course"}, {"name": "SQL", "evidence": "work"}]},
    "experience": [{"skills": ["Python", "Django"]}],
    "spoken_languages": [{"language": "Dutch", "level": "A2-B1"}],
}
IDX = build_skill_index(PROFILE)


def ex(**kw):
    base = {"job_family": "software", "seniority": "junior", "min_years_experience": None,
            "must_have_skills": ["Flutter", "Python"], "nice_to_have_skills": [], "dutch_required": "none",
            "english_required": True, "education_required": "hbo", "employment_type": "permanent",
            "work_mode": "hybrid", "office_days_per_week": 2, "deadline": None, "apply_email": None,
            "contact_name": None, "salary_text": None, "ad_language": "en", "summary": ""}
    return base | kw


def test_java_does_not_match_javascript():
    assert match_skill("JavaScript", IDX)[0] is None
    assert match_skill("Java 17", IDX)[0] == "Java"
    assert match_skill("PostgreSQL", IDX)[0] == "SQL"


def test_course_skill_counts_less():
    a = score(ex(must_have_skills=["Django"]), {"location_ok": True}, PROFILE, IDX)
    b = score(ex(must_have_skills=["FastAPI"]), {"location_ok": True}, PROFILE, IDX)
    assert a["components"]["must_have"]["points"] > b["components"]["must_have"]["points"]


def test_perfect_fit_is_strong():
    s = score(ex(), {"location_ok": True, "location_reason": "Delft"}, PROFILE, IDX)
    assert s["total"] >= 90 and s["band"] == "strong"


def test_dutch_fluent_is_flagged_not_hidden():
    s = score(ex(dutch_required="fluent"), {"location_ok": True}, PROFILE, IDX)
    assert "dutch_c1_or_fluent_required" in s["flags"]
    assert s["components"]["language"]["points"] == 0
    assert s["total"] > 0


def test_b1_requirement_ok():
    s = score(ex(dutch_required="B1"), {"location_ok": True}, PROFILE, IDX)
    assert s["components"]["language"]["points"] == 15


def test_deadline_flags():
    s = score(ex(deadline="2026-12-15"), {"location_ok": True}, PROFILE, IDX, today=date(2026, 12, 13))
    assert "deadline_soon" in s["flags"]


def test_more_years_than_profile():
    s = score(ex(min_years_experience=10), {"location_ok": True}, PROFILE, IDX)
    assert s["components"]["experience"]["points"] == 10.5


def test_extract_parses_structured_output():
    import json
    from types import SimpleNamespace as NS
    from jobhunter import extract as X

    payload = ex(must_have_skills=["Flutter"])
    resp = NS(stop_reason="end_turn", content=[NS(type="text", text=json.dumps(payload))],
              usage=NS(input_tokens=100, output_tokens=50))
    seen = {}

    class Msgs:
        def create(self, **kw):
            seen.update(kw)
            return resp

    data, usage = X.extract(NS(messages=Msgs()), {"title": "Dev", "description": "x", "info_complete": False})
    assert data["must_have_skills"] == ["Flutter"] and data["_snippet_only"] is True
    assert seen["model"] == "claude-haiku-5-5" and seen["output_config"]["format"]["type"] == "json_schema"
    assert "tool_choice" not in seen


def test_v2_snippet_ads_do_not_tie_high():
    generic = score(ex(must_have_skills=[], _snippet_only=True),
                    {"title": "AI Engineer", "location_ok": True, "location_reason": "location not specific (check)"},
                    PROFILE, IDX)
    core = score(ex(must_have_skills=[], _snippet_only=True),
                 {"title": "Flutter Developer", "location_ok": True, "location_reason": "location not specific (check)"},
                 PROFILE, IDX)
    assert generic["total"] < 65 <= core["total"] + 5
    assert core["total"] > generic["total"]


def test_v2_seniority_titles():
    base = {"location_ok": True, "location_reason": "Delft"}
    ok = score(ex(), {**base, "title": "Flutter Developer"}, PROFILE, IDX)
    lead = score(ex(seniority="lead"), {**base, "title": "Lead Software Architect"}, PROFILE, IDX)
    director = score(ex(), {**base, "title": "Director Software & Simulation"}, PROFILE, IDX)
    research = score(ex(), {**base, "title": "Senior Deep Learning Researcher"}, PROFILE, IDX)
    assert ok["total"] > lead["total"] > director["total"]
    assert "executive_role" in director["flags"] and "research_role" in research["flags"]
    assert research["total"] < ok["total"]


def test_v2_dutch_ad_without_level():
    s = score(ex(dutch_required="unknown", ad_language="nl"), {"location_ok": True}, PROFILE, IDX)
    assert s["components"]["language"]["points"] == 5 and "dutch_level_unknown" in s["flags"]
