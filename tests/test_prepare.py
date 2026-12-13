import json
from types import SimpleNamespace as NS

from jobhunter import prepare

PROFILE = {"personal": {"name": "M", "date_of_birth": "1994-01-01"}, "total_experience_years": 9,
           "skills": {"x": [{"name": "Flutter", "evidence": "work"}]}}
DRAFT = {"language": "en", "cv_headline": "Flutter Developer", "cv_summary": "I have 9 years of experience.",
         "skills_first": ["Flutter"], "cover_letter": "Dear team ... Kind regards,\nMustafa Wanni",
         "email_subject": "Application", "email_body": "Please find attached.", "gaps": ["Kotlin Multiplatform"]}


class FakeClient:
    def __init__(self, replies):
        self.replies, self.calls = list(replies), []
        self.beta = NS(messages=NS(create=self._create))

    def _create(self, **kw):
        self.calls.append(kw)
        r = self.replies.pop(0)
        return NS(stop_reason="end_turn", content=[NS(type="text", text=json.dumps(r))])


def test_private_fields_not_sent():
    facts = prepare._facts(PROFILE)
    assert "1994" not in facts and "Flutter" in facts


def test_local_check_catches_invented_numbers_and_skills():
    bad = DRAFT | {"cv_summary": "I have 12 years of experience.", "skills_first": ["Flutter", "Kubernetes"]}
    issues = prepare.local_check(bad, PROFILE)
    assert {i["text"] for i in issues} == {"12", "Kubernetes"}
    assert prepare.local_check(DRAFT, PROFILE) == []


def test_draft_for_clean_and_flagged():
    c = FakeClient([DRAFT, {"unsupported": []}])
    out = prepare.draft_for(c, {"title": "Dev", "company": "X", "description": "ad"}, PROFILE)
    assert out["issues"] == [] and out["draft"]["gaps"] == ["Kotlin Multiplatform"]
    assert c.calls[0]["model"] == "claude-sonnet-5-5" and "tool_choice" not in c.calls[0]
    c2 = FakeClient([DRAFT, {"unsupported": [{"text": "led a team of 10", "reason": "not in profile"}]}])
    assert prepare.draft_for(c2, {"title": "Dev", "company": "X"}, PROFILE)["issues"]
