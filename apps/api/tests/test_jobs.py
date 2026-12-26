from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from conftest import Browser, Mail

from quill.agent.tools import Tools
from quill.ai.reader import read_with_rules
from quill.db.base import utcnow
from quill.db.models import DemoEmail, Job, User
from quill.mailbox.base import Email
from quill.mailbox.demo import add_demo_inbox
from quill.services.jobs import same_company, same_role
from quill.services.scam import MONEY, NO_INTERVIEW, OTHER_REPLY, PERSONAL_ADDRESS, scam_signs

INDIA = ZoneInfo("Asia/Kolkata")
HR = "Lumen Careers <jobs@lumen.example>"
DAY = timedelta(days=1)


def local(moment):
    return f"{moment.astimezone(INDIA):%Y-%m-%dT%H:%M}"


@pytest.fixture
def post(smart_mail, ai):
    """An email about a job arrives and is read."""

    def send(stage, company="Lumen Labs", role="Frontend Intern", ago=DAY, thread=None, **job):
        subject = f"{stage} {company} {role} {ago}"
        entry = {"company": company, "role": role, "stage": stage, **job}
        ai.forms[subject] = {"category": "job", "jobs": [entry]}
        email_id = smart_mail.arrive(HR, subject, thread=thread, ago=ago)
        smart_mail.sync()
        return email_id

    send.browser = smart_mail.browser
    send.mail = smart_mail
    return send


def cards(post):
    return post.browser.get("/jobs")


def stages(post):
    return {card["job"]["company"]: card["job"]["stage"] for card in cards(post)}


# Moving cards


def test_a_follow_up_email_moves_the_right_card(post):
    post("applied", ago=5 * DAY)
    post("applied", company="Quill", ago=4 * DAY)
    post("interview", ago=1 * DAY)
    assert stages(post) == {"Lumen Labs": "interview", "Quill": "applied"}
    lumen = next(card for card in cards(post) if card["job"]["company"] == "Lumen Labs")
    assert [event["kind"] for event in lumen["events"]] == ["moved", "added"]


def test_two_roles_at_one_company_stay_apart(post):
    post("applied", role="Frontend Intern", ago=5 * DAY)
    post("applied", role="Backend Intern", ago=4 * DAY)
    post("closed", role="Backend Internship", ago=1 * DAY)
    found = {card["job"]["role"]: card["job"]["stage"] for card in cards(post)}
    assert found == {"Frontend Intern": "applied", "Backend Intern": "closed"}


def test_a_reply_in_the_same_thread_needs_no_company_name(post):
    post("applied", thread="t1", ago=5 * DAY)
    post("applied", company="Quill", thread="t2", ago=4 * DAY)
    post("interview", company="Meera Nair", role="", thread="t1", ago=1 * DAY)
    assert stages(post) == {"Lumen Labs": "interview", "Quill": "applied"}


def test_mail_read_out_of_order_ends_up_right(post):
    post("interview", ago=1 * DAY)
    post("applied", ago=5 * DAY)
    post("closed", ago=3 * DAY)
    assert stages(post) == {"Lumen Labs": "interview"}


def test_a_rejection_closes_and_an_offer_reopens(post):
    post("interview", ago=5 * DAY)
    post("closed", ago=3 * DAY)
    assert stages(post) == {"Lumen Labs": "closed"}
    post("offer", ago=1 * DAY)
    assert stages(post) == {"Lumen Labs": "offer"}


def test_a_newer_email_never_moves_a_card_back(post):
    post("interview", ago=5 * DAY)
    post("applied", ago=1 * DAY)
    assert stages(post) == {"Lumen Labs": "interview"}


def test_a_moved_interview_gets_the_new_time(post):
    first, second = utcnow() + 2 * DAY, utcnow() + 4 * DAY
    post("interview", ago=2 * DAY, interview_at=local(first))
    post("interview", ago=1 * DAY, interview_at=local(second))
    post("interview", ago=3 * DAY, interview_at=local(first))
    at = datetime.fromisoformat(cards(post)[0]["job"]["interview_at"])
    assert local(at) == local(second)


def test_one_email_with_several_jobs_makes_several_cards(smart_mail, ai):
    jobs = [{"company": name, "stage": "found"} for name in ("Quill", "Fern", "Box")]
    ai.forms["Openings"] = {"category": "job", "jobs": jobs}
    smart_mail.arrive(HR, "Openings")
    smart_mail.sync()
    assert len(smart_mail.browser.get("/jobs")) == 3


def test_reading_an_email_again_changes_nothing(post):
    email_id = post("applied")
    card = cards(post)[0]
    post.browser.http.patch(f"/jobs/{card['job']['id']}", json={"stage": "offer"})
    post.browser.http.patch(f"/emails/{email_id}", json={"category": "job"})  # reads it again
    post.mail.sync()
    assert stages(post) == {"Lumen Labs": "offer"}
    assert len(cards(post)[0]["events"]) == 2


def test_your_own_move_wins_over_older_mail(post):
    post("applied", ago=5 * DAY)
    job_id = cards(post)[0]["job"]["id"]
    post.browser.http.patch(f"/jobs/{job_id}", json={"stage": "closed"})
    post("interview", ago=1 * DAY)
    assert stages(post) == {"Lumen Labs": "closed"}


def test_mail_you_sort_as_promotion_adds_no_card(post, ai):
    email_id = post("found")
    job_id = cards(post)[0]["job"]["id"]
    post.browser.http.patch(f"/emails/{email_id}", json={"category": "promotion"})
    assert post.browser.http.delete(f"/jobs/{job_id}").status_code == 200
    post("found", company="Quill")
    assert cards(post) == []


def test_without_ai_the_rules_still_make_a_card(mail):
    body = "Thank you for applying for the Data Analyst role at BrightPath in Pune."
    mail.arrive("BrightPath Hiring <jobs@brightpath.example>", "Application", body)
    mail.sync()
    job = mail.browser.get("/jobs")[0]["job"]
    assert (job["company"], job["role"], job["stage"]) == ("BrightPath", "Data Analyst", "applied")


def test_when_the_ai_never_answers_the_rules_make_the_card(smart_mail):
    smart_mail.arrive(HR, "Interview", "The interview for the Designer role at Lumen is Monday.")
    for _ in range(4):
        smart_mail.sync()
    assert smart_mail.browser.get("/jobs") == []
    smart_mail.sync()
    assert smart_mail.browser.get("/jobs")[0]["job"]["stage"] == "interview"


def test_nobody_reaches_someone_elses_cards(post):
    post("applied")
    path = f"/jobs/{cards(post)[0]['job']['id']}"
    stranger = Browser(post.browser.app)
    stranger.http.post("/auth/demo", json={})
    assert stranger.get("/jobs") == []
    assert stranger.http.patch(path, json={"stage": "closed"}).status_code == 404
    assert stranger.http.delete(path).status_code == 404
    assert stages(post) == {"Lumen Labs": "applied"}
    for private in ("/jobs", "/reminders"):
        assert Browser(post.browser.app).http.get(private).status_code == 401


@pytest.mark.parametrize(
    ("one", "other", "same"),
    [
        ("BrightPath", "BrightPath Analytics Pvt Ltd", True),
        ("Lumen Labs", "LUMEN LABS, Inc.", True),
        ("Lumen", "Quill", False),
        ("The Company", "Team", False),
    ],
)
def test_company_names(one, other, same):
    assert same_company(one, other) is same


@pytest.mark.parametrize(
    ("one", "other", "same"),
    [
        ("Software Engineer", "Software Engineering Internship", True),
        ("Frontend Intern", "Backend Intern", False),
        ("Data Analyst", "Data Scientist", False),
        ("Intern", "Designer", True),
    ],
)
def test_role_names(one, other, same):
    assert same_role(one, other) is same


# By voice


def test_asking_about_applications(post):
    post("interview", interview_at=local(utcnow() + 10 * DAY))
    post("applied", company="Quill", role="Designer")
    with post.mail.db.begin() as s:
        user = s.get(User, post.mail.user_id)
    tools = Tools(post.mail.db, user, post.mail.context.mailboxes.for_user(user.id), None)
    overview, _ = tools.job_status({}, "all")
    assert overview.startswith("I'm tracking 2 jobs. Interviews: Frontend Intern at Lumen Labs, ")
    assert "Applied, no answer yet: Designer at Quill." in overview
    assert "moved Designer at Quill to offer" in tools.move_job({}, "quill", "offer")[0]
    assert "not tracking" in tools.move_job({}, "Nobody", "offer")[0]
    assert stages(post)["Quill"] == "offer"


# Scams


def job_mail(body, sender="Quill Hiring <jobs@quill.example>", **values):
    email = Email("1", sender, "Job offer", body, utcnow(), **values)
    return scam_signs(email, read_with_rules(email, INDIA))


@pytest.mark.parametrize(
    "body",
    [
        "You are selected. Pay a refundable registration fee of 2,500 rupees.",
        "Joining needs a security deposit.",
        "No hidden charges, just pay the joining fee today.",
        "Please share your bank account details and OTP for the job.",
    ],
)
def test_clear_tricks_are_flagged(body):
    assert job_mail(body)


@pytest.mark.parametrize(
    "body",
    [
        "We would like to interview you on Monday.",
        "We never ask candidates to pay a registration fee.",
        "There is no application fee for this internship.",
        "The job pays 40,000 rupees per month.",
        "Reply within 2 hours to confirm the interview.",  # one weak sign is not enough
    ],
)
def test_honest_job_mail_is_not_flagged(body):
    assert job_mail(body) == []


def test_two_weak_signs_together_are_flagged():
    signs = job_mail("You got the job, no interview.", "Quill HR <quill.hr@gmail.com>")
    assert signs == [NO_INTERVIEW, PERSONAL_ADDRESS]
    other = "Quill <x@evil.example.net>"
    assert OTHER_REPLY in job_mail("You got the job, no interview.", reply_to=other)


def test_a_fee_outside_job_mail_is_not_a_job_scam():
    email = Email("1", "Gym <hi@gym.example>", "Welcome", "Pay the joining fee.", utcnow())
    assert scam_signs(email, read_with_rules(email, INDIA)) == []


def test_a_scam_never_becomes_a_card_until_you_trust_it(smart_mail, ai):
    offer = {"company": "Quill", "role": "Typist", "stage": "offer"}
    ai.forms["Selected"] = {"category": "job", "jobs": [offer], "asks_for_money": True}
    email_id = smart_mail.arrive("Quill <jobs@quill.example>", "Selected", "Congratulations")
    smart_mail.sync()
    browser = smart_mail.browser
    assert smart_mail.shown(email_id)["warnings"] == [MONEY]
    assert browser.get("/jobs") == []
    today = browser.get("/today")
    assert len(today["warnings"]) == 1 and today["urgent"] == today["reply"] == []
    assert "Be careful with Quill." in today["briefing"]

    browser.http.patch(f"/emails/{email_id}", json={"trusted": True})
    smart_mail.sync()
    assert smart_mail.shown(email_id)["warnings"] == []
    assert browser.get("/jobs")[0]["job"]["stage"] == "offer"


# Reminders


def test_reminders_come_in_time_and_can_be_dismissed(post):
    post("interview", interview_at=local(utcnow() + timedelta(hours=20)))
    post("found", company="Quill", deadline=local(utcnow() + timedelta(hours=40)))
    post("found", company="Fern", deadline=local(utcnow() + 5 * DAY))
    post("applied", company="Box", deadline=local(utcnow() + timedelta(hours=5)))
    reminders = post.browser.get("/reminders")
    assert [found["kind"] for found in reminders] == ["interview", "deadline"]
    assert "Lumen Labs" in reminders[0]["text"] and "Quill" in reminders[1]["text"]

    post.browser.http.post("/reminders/dismiss", json={"key": reminders[0]["key"]})
    assert [found["kind"] for found in post.browser.get("/reminders")] == ["deadline"]


def test_a_dismissed_interview_that_moves_reminds_again(post):
    post("interview", interview_at=local(utcnow() + timedelta(hours=20)))
    key = post.browser.get("/reminders")[0]["key"]
    post.browser.http.post("/reminders/dismiss", json={"key": key})
    with post.mail.db.begin() as s:
        s.get(Job, cards(post)[0]["job"]["id"]).interview_at = utcnow() + timedelta(hours=10)
    assert len(post.browser.get("/reminders")) == 1


def test_a_closed_job_does_not_remind(post):
    post("interview", interview_at=local(utcnow() + timedelta(hours=20)))
    job_id = cards(post)[0]["job"]["id"]
    post.browser.http.patch(f"/jobs/{job_id}", json={"stage": "closed"})
    assert post.browser.get("/reminders") == []


def test_a_forgotten_reply_is_remembered(smart_mail, ai):
    ai.forms = {"Lunch": {"needs_reply": True}, "Tea": {"needs_reply": True}}
    old = smart_mail.arrive("Riya <riya@site.example>", "Lunch", ago=2 * DAY)
    smart_mail.arrive("Tara <tara@site.example>", "Tea", ago=timedelta(hours=1))
    smart_mail.sync()
    browser = smart_mail.browser
    assert [found["text"] for found in browser.get("/reminders")] == [
        "Riya is still waiting for your reply about Lunch."
    ]
    browser.http.patch(f"/emails/{old}", json={"done": True})
    assert browser.get("/reminders") == []


def test_today_says_what_is_coming(post):
    post("interview", interview_at=local(utcnow() + 3 * DAY))
    post("found", company="Quill", deadline=local(utcnow() + 2 * DAY))
    today = post.browser.get("/today")
    assert [event["kind"] for event in today["upcoming"]] == ["deadline", "interview"]
    assert [job["company"] for job in today["new_jobs"]] == ["Quill"]
    assert "You have an interview with Lumen Labs" in today["briefing"]
    assert "Applications for Quill close" in today["briefing"]


def test_the_demo_shows_a_card_moving_by_itself(quill):
    mail = Mail(quill)
    with mail.db.begin() as s:
        add_demo_inbox(s, mail.user_id)
    mail.sync()

    def bright():
        jobs = [card["job"] for card in quill.get("/jobs")]
        return next(job["stage"] for job in jobs if job["company"] == "BrightPath")

    assert bright() == "applied"
    with mail.db.begin() as s:
        s.get(DemoEmail, (mail.user_id, "d11")).received_at = utcnow() - timedelta(seconds=1)
    mail.sync()
    assert bright() == "interview"
