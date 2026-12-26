import logging

from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph

from quill.agent.basic import choose_basic
from quill.agent.clearing import Clearer
from quill.agent.commands import is_goodbye, plain, simple_command
from quill.agent.drafting import is_discard
from quill.agent.prompts import system_prompt
from quill.agent.state import AgentState
from quill.agent.tools import TOOLS, Tools
from quill.agent.understanding import parse_decision
from quill.ai.llm import AIUnavailable
from quill.mailbox.base import MailboxError

log = logging.getLogger(__name__)
HISTORY = 20  # messages the model sees


def recent(messages: list, limit: int = HISTORY) -> list:
    """The latest messages, starting at something the user said."""
    recent = messages[-limit:]
    while recent and recent[0].type != "human":
        recent = recent[1:]
    return recent


def build_graph(tools: Tools):
    def route(state: AgentState) -> str:
        """A yes or no to a waiting question never goes through the model."""
        if state.get("clearing"):
            return "clear"
        said = state["messages"][-1].text
        decision = parse_decision(said)
        if state.get("deleting") and decision and "send" not in said.lower():
            return "confirm_delete"
        draft = state.get("draft")
        ready = draft and (decision == "no" or (draft["to"] and draft["body"]))
        return "approval" if ready and decision else "choose"

    def confirm_delete(state: AgentState) -> dict:
        if parse_decision(state["messages"][-1].text) == "no":
            said, changes = "Okay, I kept it.", {}
        else:
            try:
                said, changes = tools.delete_approved(state)
            except MailboxError as error:
                said, changes = str(error), {}
        if state.get("draft"):
            said += " Your draft is still open."
        return {**changes, "deleting": None, "messages": [AIMessage(content=said)]}

    def approval(state: AgentState) -> dict:
        text, bye = state["messages"][-1].text, False
        if parse_decision(text) == "yes":
            said, changes = tools.try_send(state["draft"])
        elif is_discard(plain(text)):
            said, changes = tools.cancel_draft(state)
        else:
            bye, changes = is_goodbye(plain(text)), {}
            said = "Okay, not sent. " + (
                "Your draft is still here." if bye else "What should I change?"
            )
        message = AIMessage(content=said, additional_kwargs={"bye": bye})
        return {**changes, "deleting": None, "messages": [message]}

    def clear(state: AgentState) -> dict:
        try:
            result = Clearer(tools).hear(state, state["messages"][-1].text)
        except MailboxError as error:
            result = str(error), {}
        if result is None:  # about something else, so that is done instead
            return {"clearing": None, "email_id": None, "deleting": None}
        said, changes = result
        private = {"private": changes.pop("private", False)}
        message = AIMessage(content=said, additional_kwargs=private)
        return {"deleting": None, **changes, "messages": [message]}

    def choose(state: AgentState) -> dict:
        text = state["messages"][-1].text
        try:
            reply = simple_command(text, state) or tools.ai.choose(
                [SystemMessage(content=system_prompt(state)), *recent(state["messages"])], TOOLS
            )
            if not reply.text.strip() and not reply.tool_calls:
                raise AIUnavailable
        except AIUnavailable:
            reply = choose_basic(text, state)
        if reply.tool_calls:  # one action per message, so two tools never fight over the state
            reply = AIMessage(content="", tool_calls=reply.tool_calls[:1])
        return {"deleting": None, "messages": [reply]}

    def act(state: AgentState) -> dict:
        call = state["messages"][-1].tool_calls[0]
        said_by_user = next(m.text for m in reversed(state["messages"]) if m.type == "human")
        try:
            said, changes = tools.run(call["name"], call["args"], state, said_by_user)
        except MailboxError as error:
            said, changes = str(error), {}
        except Exception:
            log.exception("Tool %s failed", call["name"])
            said, changes = "Sorry, that didn't work. Please try again.", {}
        private = {"private": changes.pop("private", False)}
        message = ToolMessage(content=said, tool_call_id=call["id"], additional_kwargs=private)
        return {**changes, "messages": [message]}

    graph = StateGraph(AgentState)
    graph.add_node("approval", approval)
    graph.add_node("confirm_delete", confirm_delete)
    graph.add_node("clear", clear)
    graph.add_node("choose", choose)
    graph.add_node("act", act)
    graph.add_conditional_edges(START, route, ["clear", "approval", "confirm_delete", "choose"])
    graph.add_conditional_edges(
        "choose", lambda state: "act" if state["messages"][-1].tool_calls else END, ["act", END]
    )
    graph.add_conditional_edges(
        "clear",
        lambda state: "choose" if state["messages"][-1].type == "human" else END,
        ["choose", END],
    )
    graph.add_edge("approval", END)
    graph.add_edge("confirm_delete", END)
    graph.add_edge("act", END)
    return graph.compile()
