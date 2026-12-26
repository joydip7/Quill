import pytest

from quill.agent.understanding import parse_address, parse_decision


@pytest.mark.parametrize(
    "text",
    [
        "yes",
        "Yes.",
        "ok",
        "Yes, send it",
        "ok send it please",
        "go ahead",
        "Send it now",
        "sure, go ahead",
    ],
)
def test_clear_yes(text):
    assert parse_decision(text) == "yes"


@pytest.mark.parametrize(
    "text",
    [
        "no",
        "No, don't send it",
        "don’t send it",
        "do not send",
        "not okay, stop",
        "cancel",
        "not yet",
    ],
)
def test_clear_no(text):
    assert parse_decision(text) == "no"


@pytest.mark.parametrize(
    "text",
    [
        "send it to someone else",
        "yes but make it shorter",
        "ok wait",
        "is it ok to send?",
        "I am not sure",
        "add that I had to cancel my trip",
        "please don't send it before I fix the last line",
        "who is it going to",
        "",
    ],
)
def test_unclear_is_never_a_yes_or_a_no(text):
    assert parse_decision(text) is None


@pytest.mark.parametrize(
    ("said", "address"),
    [
        ("tom at gmail", "tom@gmail.com"),
        ("to tom at gmail", "tom@gmail.com"),
        ("send it to tony at gmail dot com", "tony@gmail.com"),
        ("rahul@gmail.com please", "rahul@gmail.com"),
        ("Send it to Rahul@Gmail.com.", "rahul@gmail.com"),
        ("stone at gmail", "stone@gmail.com"),
        ("someone at outlook", "someone@outlook.com"),
        ("dhruv four two one six h at gmail", "dhruv4216h@gmail.com"),
        ("john dot smith at the rate gmail dot com", "john.smith@gmail.com"),
        ("a underscore b at college dot ac dot in", "a_b@college.ac.in"),
        ("priya gmail", "priya@gmail.com"),
        ("the email is mail.man@site.example", "mail.man@site.example"),
    ],
)
def test_addresses(said, address):
    assert parse_address(said) == address


@pytest.mark.parametrize(
    "said",
    ["rahul verma@gmail.com", "a@b.com or c@d.com", "add it at the end", "hello", "at gmail", ""],
)
def test_asks_again_instead_of_guessing(said):
    assert parse_address(said) is None
