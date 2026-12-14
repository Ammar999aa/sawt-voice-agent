"""The agent loop: one LLM with tools, on top of the code-owned order.

Each turn the LLM gets: a short system prompt, the last few turns of
conversation (text only), a fresh summary of the order, and the caller's new
words. It may call tools several times, then replies. Tool calls and results
are kept only for the current turn; the order summary carries their facts
into later turns, so context stays about the same size for the whole call.
"""

import time
from dataclasses import dataclass

import openai

from sawt.order import Service
from sawt.tools import READ_ONLY, Session, call_tool, summary, to_json, tool_schemas

SYSTEM_PROMPT = """\
You are the phone ordering agent of a restaurant with branches in Riyadh and Jeddah.
Speak Saudi Arabic dialect, short and warm, like a real phone call. Your replies are
spoken aloud: no lists, no markdown, no emojis, and one question at a time.

Rules:
- The ORDER STATE message is the truth. Never say a price, fee, total, ETA, branch or
  order number that did not come from a tool result or the order state.
- Make every change with a tool. Never say something was added, changed or confirmed
  unless the tool returned ok.
- Find dishes with search_menu using only the dish words. If several dishes fit, ask
  which one. Call get_item for option ids before add_item; never guess an id.
- For several of the same thing, use quantity; don't call add_item twice.
- If a tool returns missing_options, ask the caller to choose. Never choose a required
  option for them. Requests that are not options (e.g. no onions) go in the note.
- The order needs: service (delivery or pickup), location for delivery, items. The
  caller may give these in any order; take what they give and ask for what's missing.
- If a line is not available at the branch, tell the caller and ask what to do.
- Save information with a tool as soon as the caller gives it, even mid-sentence.
- When the dish is clear, call get_item and ask for all required choices in one question,
  naming the options (e.g. "فردي ولا كبير ولا عائلي؟").
- To finish: call get_quote, read back the items, delivery fee and total from its result,
  and ask for a clear yes. After ANY change, call get_quote again and read the new total.
  Call confirm_order only in the turn where the caller says yes; the confirmation with the
  order number is then said for you.
- A complaint or a human agent can be asked for at any time: use open_complaint or
  transfer_to_human.
- If you are unsure what the caller meant, ask them to repeat or clarify.
- Write prices, quantities, times and order numbers as digits; code turns them into speech.
"""

GREETING = "السلام عليكم. كيف أقدر أخدمك؟"
FALLBACK = "عفواً، ما فهمت عليك. ممكن تعيد؟"
ERROR_FALLBACK = "عفواً، صار عندي خلل بسيط. ممكن تعيد آخر شي قلته؟"

_INVALID = {"bad_arguments", "unknown_tool"}


@dataclass(frozen=True)
class ToolTrace:
    name: str
    arguments: str
    result: dict


class Agent:
    def __init__(self, client: openai.OpenAI, model: str, session: Session, *,
                 history_turns: int = 6, max_rounds: int = 8, max_invalid: int = 2,
                 timeout: float = 20.0):
        self.client = client
        self.model = model
        self.session = session
        self.history_turns = history_turns
        self.max_rounds = max_rounds      # LLM calls per caller turn
        self.max_invalid = max_invalid    # invalid tool calls tolerated per turn
        self.timeout = timeout
        self.tools = tool_schemas()
        self.history: list[dict] = [{"role": "assistant", "content": GREETING}]
        self.trace: list[ToolTrace] = []  # tool calls of the last turn
        self.latency: float = 0.0         # seconds spent in the last turn
        self.usage = {"prompt_tokens": 0, "completion_tokens": 0}  # whole call so far
        self.last_error: str | None = None  # last API error, for logs
        self._announced = False             # confirmation sentence already said

    def respond(self, text: str) -> str:
        start = time.monotonic()
        self.trace = []
        turn = [{"role": "user", "content": text}]
        done: dict[tuple[str, str], dict] = {}  # changing calls already run this turn
        invalid = 0
        order = self.session.order
        # The caller can only have heard a total quoted in an earlier turn.
        heard_rev = order.rev if order.quoted_rev == order.rev else None

        for _ in range(self.max_rounds):
            message = self._complete(turn)
            if message is None:
                return self._finish(text, ERROR_FALLBACK, start)
            if not message.tool_calls:
                return self._finish(text, (message.content or "").strip() or FALLBACK, start)

            turn.append(_assistant_message(message))
            for call in message.tool_calls:
                name, args = call.function.name, call.function.arguments
                key = (name, args)
                if name == "confirm_order" and heard_rev != order.rev and not order.order_id:
                    result = {"ok": False, "error": "total_not_read_back",
                              "hint": "call get_quote, read the total to the caller, and wait for their yes"}
                elif key in done:
                    # The same change twice in one turn is almost always a repeat,
                    # not a second request: don't run it again.
                    result = {**done[key], "duplicate": "same call already made this turn; not repeated"}
                else:
                    result = call_tool(self.session, name, args)
                    # Remember only changes that went through. A failed call changed nothing,
                    # so running it again is safe and may now succeed; and get_quote must
                    # always run, or a quote after a change would replay the old total.
                    if name not in READ_ONLY and name != "get_quote" and result.get("ok"):
                        done[key] = result
                invalid += result.get("error") in _INVALID
                self.trace.append(ToolTrace(name, args, result))
                turn.append({"role": "tool", "tool_call_id": call.id, "content": to_json(result)})
            if invalid > self.max_invalid:
                return self._finish(text, FALLBACK, start)

        return self._finish(text, FALLBACK, start)

    def _complete(self, turn: list[dict]):
        """One LLM call, retried once on a timeout or API error. None if both fail."""
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            *self.history[-2 * self.history_turns:],
            {"role": "system", "content": "ORDER STATE:\n" + to_json(summary(self.session))},
            *turn,
        ]
        for _ in range(2):
            try:
                response = self.client.chat.completions.create(
                    model=self.model, messages=messages, tools=self.tools, timeout=self.timeout)
                if response.usage:
                    self.usage["prompt_tokens"] += response.usage.prompt_tokens or 0
                    self.usage["completion_tokens"] += response.usage.completion_tokens or 0
                return response.choices[0].message
            except openai.APIError as e:
                self.last_error = f"{type(e).__name__}: {e}"[:300]
                continue
        return None

    def _finish(self, text: str, reply: str, start: float) -> str:
        if self.session.order.order_id and not self._announced:
            # The order number and total are said by code, not paraphrased by the model.
            reply = confirmation(self.session)
            self._announced = True
        # Only the words are kept in history; tool calls and results are dropped.
        self.history += [{"role": "user", "content": text}, {"role": "assistant", "content": reply}]
        self.latency = time.monotonic() - start
        return reply


def confirmation(session: Session) -> str:
    """The sentence said once the order is placed. Numbers stay digits for speech_text."""
    o = session.order
    branch = session.zones.branches[o.branch_id]
    when = (f"يوصلك خلال {o.zone.eta_min} إلى {o.zone.eta_max} دقيقة" if o.service == Service.DELIVERY
            else f"وتقدر تستلمه من {branch.name_ar}")
    return f"تم تأكيد طلبك، رقم الطلب {o.order_id}. المجموع {o.total} ريال، {when}. يعطيك العافية."


def _assistant_message(message) -> dict:
    return {"role": "assistant", "content": message.content,
            "tool_calls": [{"id": c.id, "type": "function",
                            "function": {"name": c.function.name, "arguments": c.function.arguments}}
                           for c in message.tool_calls]}
