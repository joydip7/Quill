import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from quill.agent.basic import call_tool
from quill.ai.llm import AI, AIBusy, AIUnavailable, Model
from quill.ai.writer import write_draft
from quill.config import Settings


class Scripted:
    """A model that gives one fixed answer or error, and counts the requests."""

    def __init__(self, reply):
        self.reply = reply
        self.asked = 0
        self.bound = {}

    def bind_tools(self, tools):
        return self

    def bind(self, **settings):
        self.bound = settings
        return self

    def invoke(self, _):
        self.asked += 1
        if isinstance(self.reply, Exception):
            raise self.reply
        return AIMessage(content=self.reply)


class LimitReached(Exception):
    status_code = 429

    def __init__(self, message="", **headers):
        super().__init__(message)
        self.response = SimpleNamespace(headers=headers, text=message)


def ai_with(*replies):
    ai = AI(Settings(_env_file=None, groq_api_key="", cloudflare_api_token=""))
    scripted = [Scripted(reply) for reply in replies]
    ai._models = [Model(f"model {n}", one, one) for n, one in enumerate(scripted)]
    return ai


@pytest.mark.parametrize("first", [RuntimeError("rate limit"), ""])
def test_the_backup_model_answers_when_the_main_one_cannot(first):
    ai = ai_with(first, "from the backup")
    assert ai.write("hello") == "from the backup"
    assert ai.choose([], []).text == "from the backup"


def test_unavailable_when_every_model_fails():
    with pytest.raises(AIUnavailable):
        ai_with(RuntimeError(), RuntimeError()).write("hello")


def names(**settings):
    defaults = {"groq_api_key": "", "cloudflare_account_id": "", "cloudflare_api_token": ""}
    ai = AI(Settings(_env_file=None, **defaults | settings))
    return [model.name for model in ai._models]


def test_models_follow_the_keys_that_are_set():
    groq, cloudflare = (
        {"groq_api_key": "key"},
        {"cloudflare_account_id": "abc", "cloudflare_api_token": "token"},
    )
    assert names() == []
    assert len(names(**groq)) == 3
    assert names(cloudflare_account_id="abc") == []
    assert names(**cloudflare) == ["cloudflare @cf/openai/gpt-oss-120b"]
    assert names(**groq, **cloudflare)[-1].startswith("cloudflare")


def test_a_model_that_reached_its_limit_is_left_alone():
    ai = ai_with(LimitReached(**{"retry-after": "864"}), "ok")
    ai.write("one")
    ai.limited(lambda: True).write("two")
    limited, backup = ai._models
    assert (limited.writer.asked, backup.writer.asked) == (1, 2)
    limited.rests_until = 0
    ai.write("three")
    assert limited.writer.asked == 2


def test_a_used_up_cloudflare_day_rests_until_midnight_utc():
    ai = ai_with(LimitReached("Error 3036: daily free allocation"))
    with pytest.raises(AIUnavailable):
        ai.write("hello")
    assert 0 < ai._models[0].resting <= 86400
    assert round(ai._models[0].rests_until) % 86400 == 0


@pytest.mark.parametrize(("wait", "busy"), [("20", True), ("864", False)])
def test_a_short_wait_is_not_a_failure(wait, busy):
    with pytest.raises(AIUnavailable) as caught:
        ai_with(LimitReached(**{"retry-after": wait})).write("hello")
    assert isinstance(caught.value, AIBusy) is busy


def test_nothing_is_counted_when_every_model_rests():
    ai = ai_with(LimitReached())
    counted = []
    limited = ai.limited(lambda: counted.append(1) or True)
    for _ in range(3):
        with pytest.raises(AIUnavailable):
            limited.write("hello")
    assert len(counted) == 1


def test_a_form_is_found_inside_other_text():
    ai = ai_with('Here you go:\n```json\n{"a": 1}\n```')
    ai._models[0].json_mode = False
    assert ai.extract("fill it in", json.loads) == {"a": 1}
    assert ai._models[0].chooser.bound == {}


@pytest.fixture
def cloudflare(monkeypatch):
    """A stand-in for Cloudflare on this computer. Returns what it was sent."""
    seen = {"reply": (200, {})}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            size = int(self.headers["content-length"])
            seen.update(json.loads(self.rfile.read(size)))
            seen.update(path=self.path, auth=self.headers["authorization"])
            status, body = seen["reply"]
            self.send_response(status)
            self.send_header("content-type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{server.server_port}/accounts/{{account}}/ai/v1"
    monkeypatch.setattr("quill.ai.llm.CLOUDFLARE", address)
    settings = {"cloudflare_account_id": "abc", "cloudflare_api_token": "token"}
    seen["ai"] = AI(Settings(_env_file=None, groq_api_key="", **settings))
    yield seen
    server.shutdown()
    server.server_close()


def test_what_cloudflare_is_sent(cloudflare):
    message = {"role": "assistant", "content": '{"a": 1}'}
    choice = {"index": 0, "finish_reason": "stop", "message": message}
    reply = {"id": "1", "object": "chat.completion", "created": 1, "model": "m"}
    cloudflare["reply"] = 200, reply | {"choices": [choice]}
    assert cloudflare["ai"].extract("fill it in", json.loads) == {"a": 1}
    assert cloudflare["path"] == "/accounts/abc/ai/v1/chat/completions"
    assert cloudflare["auth"] == "Bearer token"
    assert cloudflare["max_tokens"] == 1000
    assert cloudflare["reasoning_effort"] == "low"
    assert "max_completion_tokens" not in cloudflare

    # It refuses a message without text, which is what an earlier tool call looks like.
    cloudflare["ai"].choose([HumanMessage("hi"), call_tool("read_mail"), HumanMessage("next")], [])
    assert [message["content"] for message in cloudflare["messages"]] == ["hi", "", "next"]


def test_cloudflare_saying_the_day_is_used_up(cloudflare):
    error = {"code": 3036, "message": "You have used up your daily free allocation"}
    cloudflare["reply"] = 429, {"success": False, "errors": [error]}
    with pytest.raises(AIUnavailable):
        cloudflare["ai"].write("hello")
    assert cloudflare["ai"]._models[0].rests_until > 0
    assert round(cloudflare["ai"]._models[0].rests_until) % 86400 == 0  # midnight UTC


@pytest.mark.parametrize(
    ("request_text", "subject", "line"),
    [
        ("write an email about the call", "The call", "I am writing about the call."),
        ("write to tara@studiofold.example that I am free", "I am free", "\n\nI am free.\n"),
        ("draft a mail to tara@studiofold.example saying yes", "Yes", "\n\nYes.\n"),
    ],
)
def test_the_template_draft_keeps_only_the_topic(request_text, subject, line):
    draft_subject, body = write_draft(ai_with(), request_text, "Asha")
    assert draft_subject == subject
    assert line in body
