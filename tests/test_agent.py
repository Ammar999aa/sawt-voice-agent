"""Agent loop with a scripted fake LLM: checks the loop's own rules, not the model."""

import json
from types import SimpleNamespace as NS

import httpx2
import openai
import pytest

from sawt.agent import ERROR_FALLBACK, FALLBACK, Agent
from sawt.menu import Menu
from sawt.tools import Session
from sawt.zones import Zones

MENU = Menu.load()
ZONES = Zones.load(branch_ids=MENU.branches)


def tool_call(name, i=0, **args):
    return NS(id=f"call_{name}_{i}", function=NS(name=name, arguments=json.dumps(args, ensure_ascii=False)))


def says(text):
    return NS(content=text, tool_calls=None)


def calls(*tool_calls):
    return NS(content=None, tool_calls=list(tool_calls))


class FakeLLM:
    """Returns scripted messages in order; records what it was sent."""

    def __init__(self, *script):
        self.script = list(script)
        self.sent = []
        self.chat = NS(completions=NS(create=self.create))

    def create(self, model, messages, tools, timeout):
        self.sent.append(messages)
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return NS(choices=[NS(message=step)], usage=NS(prompt_tokens=10, completion_tokens=2))


def agent(*script, **kwargs):
    llm = FakeLLM(*script)
    return Agent(llm, "fake", Session(MENU, ZONES), **kwargs), llm


def timeout_error():
    return openai.APITimeoutError(request=httpx2.Request("POST", "http://test"))


def test_tool_then_reply():
    a, llm = agent(calls(tool_call("set_service", service="delivery")), says("وين موقعك؟"))
    assert a.respond("أبي توصيل") == "وين موقعك؟"
    assert a.session.order.service.value == "delivery"
    assert [t.name for t in a.trace] == ["set_service"]
    # second LLM call saw the tool result
    assert llm.sent[1][-1]["role"] == "tool"


def test_duplicate_change_in_one_turn_runs_once():
    add = dict(item_id="rice_01", quantity=1,
               options={"portion": ["single"], "rice": ["original"], "spice_level": ["mild"]})
    a, _ = agent(calls(tool_call("add_item", 0, **add), tool_call("add_item", 1, **add)), says("تم"))
    a.respond("كبسة دجاج")
    assert len(a.session.order.lines) == 1
    assert "duplicate" in a.trace[1].result


def _pickup_ready(a):
    a.session.order.set_service("pickup")
    a.session.order.set_branch("ruh_narjis")


KABSA = dict(item_id="rice_01", quantity=1,
             options={"portion": ["single"], "rice": ["original"], "spice_level": ["mild"]})


def test_a_failed_call_is_run_again_after_the_order_changes():
    # Found by the benchmark: get_quote failed (no items yet), the model added the item and
    # asked again, and got the old failure replayed four times as a "duplicate".
    a, _ = agent(calls(tool_call("get_quote", 0), tool_call("add_item", 1, **KABSA),
                       tool_call("get_quote", 2)), says("المجموع 42"))
    _pickup_ready(a)
    a.respond("فردي، رز أصلي، حار خفيف")
    assert a.trace[0].result["error"] == "incomplete"
    assert a.trace[2].result["ok"] and "duplicate" not in a.trace[2].result
    assert a.trace[2].result["total"] == 42


def test_a_second_quote_after_a_change_is_not_the_old_total():
    a, _ = agent(calls(tool_call("add_item", 0, **KABSA), tool_call("get_quote", 1),
                       tool_call("update_item", 2, line_id=1, quantity=2), tool_call("get_quote", 3)),
                 says("المجموع 84"))
    _pickup_ready(a)
    a.respond("خلها ثنتين")
    assert a.trace[1].result["total"] == 42
    assert a.trace[3].result["total"] == 84


def test_timeout_is_retried_once():
    a, _ = agent(timeout_error(), says("هلا"))
    assert a.respond("السلام عليكم") == "هلا"


def test_two_timeouts_give_fallback_and_keep_state():
    a, _ = agent(timeout_error(), timeout_error())
    assert a.respond("السلام عليكم") == ERROR_FALLBACK
    assert a.session.order.rev == 0
    assert a.last_error.startswith("APITimeoutError")


def test_too_many_invalid_calls_give_fallback():
    bad = tool_call("add_item", quantity=1)  # item_id missing
    a, _ = agent(calls(bad), calls(bad), calls(bad))
    assert a.respond("أبي") == FALLBACK


def test_endless_tool_calls_stop():
    a, _ = agent(*[calls(tool_call("search_menu", query="كبسة"))] * 3, max_rounds=3)
    assert a.respond("كبسة") == FALLBACK


def test_history_keeps_only_words_and_is_trimmed():
    a, llm = agent(*[says(f"رد {i}") for i in range(5)], history_turns=2)
    for i in range(5):
        a.respond(f"كلام {i}")
    last = llm.sent[-1]
    roles = [m["role"] for m in last]
    assert "tool" not in roles
    # system prompt + 2 turns (4 messages) + state + new user message
    assert len(last) == 1 + 4 + 1 + 1
    assert last[-2]["content"].startswith("ORDER STATE")


def test_state_summary_is_fresh_each_turn():
    a, llm = agent(calls(tool_call("set_service", service="pickup")), says("تمام"), says("أبشر"))
    a.respond("استلام")
    a.respond("طيب")
    state = json.loads(llm.sent[-1][-2]["content"].removeprefix("ORDER STATE:\n"))
    assert state["service"] == "pickup"


KABSA = dict(item_id="rice_01", quantity=1,
             options={"portion": ["single"], "rice": ["original"], "spice_level": ["mild"]})


def ready_session(a):
    o = a.session.order
    o.set_service("pickup")
    o.set_branch("ruh_malqa")
    o.add_item(**KABSA)


def test_confirm_in_the_same_turn_as_the_quote_is_refused():
    a, _ = agent(calls(tool_call("get_quote"), tool_call("confirm_order")), says("..."))
    ready_session(a)
    a.respond("خلاص")
    assert a.trace[1].result["error"] == "total_not_read_back"
    assert a.session.order.order_id is None


def test_confirm_after_the_total_was_read_back_in_an_earlier_turn():
    a, _ = agent(calls(tool_call("get_quote")), says("المجموع ٤٢، أأكد؟"),
                 calls(tool_call("confirm_order")), says("تم"))
    ready_session(a)
    a.respond("كم المجموع؟")
    a.respond("إيه أكد")
    assert a.session.order.order_id


def test_change_in_the_confirm_turn_needs_a_new_read_back():
    a, _ = agent(calls(tool_call("get_quote")), says("٤٢"),
                 calls(tool_call("update_item", line_id=1, quantity=2), tool_call("get_quote"),
                       tool_call("confirm_order")), says("..."))
    ready_session(a)
    a.respond("كم؟")
    a.respond("خلها ثنتين وأكد")
    assert a.trace[-1].result["error"] == "total_not_read_back"


def test_confirmation_sentence_is_written_by_code():
    # The model garbles the order number; the caller hears the real one.
    a, _ = agent(calls(tool_call("get_quote")), says("٤٢، أأكد؟"),
                 calls(tool_call("confirm_order")), says("تم، رقم الطلب 06-21-15"),
                 says("العفو"))
    ready_session(a)
    a.respond("كم؟")
    reply = a.respond("إيه أكد")
    order_id = a.session.order.order_id
    assert reply == f"تم تأكيد طلبك، رقم الطلب {order_id}. المجموع 42 ريال، وتقدر تستلمه من فرع الملقا. يعطيك العافية."
    assert a.respond("شكراً") == "العفو"   # said once, then the model talks again
