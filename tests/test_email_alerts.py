from jobhunter.sources.email_alerts import parse_indeed, parse_linkedin

LINKEDIN = """
<table><tr><td>
 <table><tr><td><a href="https://www.linkedin.com/comm/jobs/view/4012345678/?trackingId=x"><img alt="Acme"></a></td>
   <td><a href="https://www.linkedin.com/comm/jobs/view/4012345678/?trackingId=y">Flutter Developer</a>
       <p>Acme B.V. · Rotterdam, South Holland, Netherlands (Hybrid)</p><p>Actively recruiting</p></td></tr></table>
 <table><tr><td><a href="https://www.linkedin.com/comm/jobs/view/4099999999/?t=1">Python Developer</a>
       <p>Beta · Delft (On-site)</p><p>Easy Apply</p></td></tr></table>
 <a href="https://www.linkedin.com/comm/jobs/search?x">See all jobs</a>
</td></tr></table>"""

INDEED = """
<table>
 <tr><td><a href="https://cts.indeed.com/v3/abc?jk=0123456789abcdef&from=ja"><b>Junior Software Tester</b></a>
   <div>Gamma BV - Den Haag</div><div>€3.000 - €3.800 per maand</div><div>Je test onze apps.</div></td></tr>
 <tr><td><a href="https://nl.indeed.com/rc/clk?jk=fedcba9876543210">Applicatiebeheerder</a>
   <div>Delta</div><div>Schiedam</div></td></tr>
</table>"""


def test_linkedin_alert():
    jobs = parse_linkedin(LINKEDIN)
    assert [j.title for j in jobs] == ["Flutter Developer", "Python Developer"]
    assert jobs[0].company == "Acme B.V." and "Rotterdam" in jobs[0].location
    assert jobs[0].url == "https://www.linkedin.com/jobs/view/4012345678/"
    assert jobs[0].source == "email_alert:linkedin" and jobs[0].extra["snippet_only"]


def test_indeed_alert():
    jobs = parse_indeed(INDEED)
    assert [j.title for j in jobs] == ["Junior Software Tester", "Applicatiebeheerder"]
    assert jobs[0].company == "Gamma BV" and jobs[0].location == "Den Haag"
    assert jobs[0].salary_text.startswith("€3.000")
    assert jobs[1].location == "Schiedam"
    assert jobs[0].url == "https://nl.indeed.com/viewjob?jk=0123456789abcdef"
