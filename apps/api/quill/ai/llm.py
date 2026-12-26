"""The only place that talks to a language model, so the provider can be swapped."""

import copy
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_groq import ChatGroq
from langchain_openai import ChatOpenAI

from quill.config import Settings

log = logging.getLogger(__name__)
CLOUDFLARE = "https://api.cloudflare.com/client/v4/accounts/{account}/ai/v1"
DAY_IS_USED_UP = "3036"  # Cloudflare's code for it
SOON = 120  # seconds
CHOOSE = {"temperature": 0, "max_tokens": 1000}
WRITE = {"temperature": 0.6, "max_tokens": 2000}


class AIUnavailable(Exception):
    """No key is set, or the model failed. Callers fall back to basic behaviour."""


class AIBusy(AIUnavailable):
    """Only a short wait: a model is free again within SOON seconds."""


class ShareUsed(AIUnavailable):
    """This person, or everyone together, has used up today's requests."""


@dataclass
class Model:
    name: str
    chooser: BaseChatModel  # steady, for choosing and filling in forms
    writer: BaseChatModel
    json_mode: bool = True
    rests_until: float = 0  # no point in asking before this, because its limit is reached

    @property
    def resting(self) -> float:
        return max(0, self.rests_until - time.time())


def _groq(name: str, settings: Settings) -> Model:
    shared = {
        "model": name,
        "api_key": settings.groq_api_key,
        "timeout": 30,
        "max_retries": 0,  # moving on is faster than waiting out a limit
        # Qwen can answer without thinking first. The others can only think less.
        "reasoning_effort": "none" if name.startswith("qwen/") else "low",
    }
    return Model(name, ChatGroq(**CHOOSE, **shared), ChatGroq(**WRITE, **shared))


class _CloudflareChat(ChatOpenAI):
    """Cloudflare refuses a message without text, which is what choosing a tool looks like."""

    def _get_request_payload(self, *args, **kwargs) -> dict:
        payload = super()._get_request_payload(*args, **kwargs)
        for message in payload["messages"]:
            if message.get("content") is None:
                message["content"] = ""
        return payload


def _cloudflare(name: str, settings: Settings) -> Model:
    def model(temperature: float, max_tokens: int) -> ChatOpenAI:
        return _CloudflareChat(
            model=name,
            base_url=CLOUDFLARE.format(account=settings.cloudflare_account_id),
            api_key=settings.cloudflare_api_token,
            timeout=30,
            max_retries=0,
            temperature=temperature,
            # Sent as it is: Cloudflare doesn't know the newer name that ChatOpenAI would use.
            # With more effort, it can use up its tokens on thinking and answer nothing.
            extra_body={"max_tokens": max_tokens, "reasoning_effort": "low"},
        )

    # Cloudflare doesn't list this model for JSON mode, and the prompt already asks for JSON.
    return Model(f"cloudflare {name}", model(**CHOOSE), model(**WRITE), json_mode=False)


def build_models(settings: Settings) -> list[Model]:
    """In the order they are tried. Each has a free limit of its own."""
    models = []
    if settings.groq_api_key.get_secret_value():
        names = [settings.groq_model, *settings.groq_backup_models.split(",")]
        names = dict.fromkeys(name.strip() for name in names if name.strip())
        models += [_groq(name, settings) for name in names]
    if settings.cloudflare_account_id and settings.cloudflare_api_token.get_secret_value():
        models.append(_cloudflare(settings.cloudflare_model, settings))
    return models


def _rest(error: Exception) -> float:
    """How many seconds to leave a model alone after this error. 0 unless a limit was reached."""
    if getattr(error, "status_code", None) != 429:
        return 0
    response = getattr(error, "response", None)
    if DAY_IS_USED_UP in getattr(response, "text", ""):
        now = datetime.now(UTC)
        midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        return (midnight - now).total_seconds()
    try:
        return float(response.headers["retry-after"])
    except (AttributeError, KeyError, ValueError):
        return 60


def _only_json(text: str) -> str:
    """Drops anything a model wrote around the form."""
    return text[text.find("{") : text.rfind("}") + 1]


class AI:
    """Asks the first model that has something left of its free limit."""

    def __init__(self, settings: Settings):
        self._allow: Callable[[], bool] = lambda: True
        self._models = build_models(settings)

    @property
    def enabled(self) -> bool:
        return bool(self._models)

    def limited(self, allow: Callable[[], bool]) -> "AI":
        """The same AI, asking `allow` before every request."""
        limited = copy.copy(self)
        limited._allow = allow
        return limited

    def keep_only(self, part: str) -> None:
        """Keeps the models with this in their name, to measure one alone."""
        self._models = [model for model in self._models if part in model.name]

    def _first_answer(self, ask: Callable):
        ready = [model for model in self._models if not model.resting]
        if ready and not self._allow():
            raise ShareUsed
        for model in ready:
            try:
                answer = ask(model)
            except Exception as error:
                log.warning("%s failed: %s", model.name, type(error).__name__)
                model.rests_until = time.time() + _rest(error)
                continue
            if answer:
                return answer
        if any(0 < model.resting <= SOON for model in self._models):
            raise AIBusy
        raise AIUnavailable

    def choose(self, messages: list[BaseMessage], tools: list[dict]) -> AIMessage:
        """Answer in text or pick a tool."""

        def ask(model: Model):
            reply = model.chooser.bind_tools(tools).invoke(messages)
            return reply if reply.tool_calls or reply.text.strip() else None

        return self._first_answer(ask)

    def write(self, prompt: str) -> str:
        return self._first_answer(lambda model: model.writer.invoke(prompt).text.strip())

    def extract[T](self, prompt: str, parse: Callable[[str], T]) -> T:
        """Fill in a form. An answer that doesn't parse counts as a failure of that model."""

        def ask(model: Model):
            chooser = model.chooser
            if model.json_mode:
                chooser = chooser.bind(response_format={"type": "json_object"})
            return parse(_only_json(chooser.invoke(prompt).text))

        return self._first_answer(ask)
