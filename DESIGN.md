# Design

**One LLM agent with tools, on top of an order that code owns.** The LLM turns what the caller says into tool calls
and phrases the replies in Saudi Arabic. Python checks every call against the menu and delivery zones, changes the
order, and computes every price, fee, total and order number. The LLM can't skip a check or invent a number that
reaches the order.

## Architecture

```mermaid
flowchart LR
    caller((Caller audio)) --> STT[STT<br/>gpt-4o-transcribe]
    STT -- Arabic text --> agent
    subgraph agent [Agent loop · src/sawt/agent.py]
        LLM[LLM<br/>DeepSeek V4.1 Flash]
    end
    LLM -- "tool call (JSON)" --> tools[Tools · tools.py<br/>validate · run · report]
    tools -- "result + order summary" --> LLM
    tools --> menu[(Menu<br/>144 items)]
    tools --> zones[(Zones<br/>16 neighborhoods)]
    tools --> order[(Order state<br/>order.py)]
    LLM -- reply text --> speech[speech_text.py<br/>digits → spoken Arabic]
    speech --> TTS[TTS<br/>gpt-4o-mini-tts]
    TTS --> out((Arabic audio))
```

| Part | File | Job |
|---|---|---|
| Menu | `menu.py` | Loads the CSV (1,728 rows → 144 items), refuses inconsistent data, searches Arabic names |
| Arabic text | `arabic.py` | Folds spelling variants (أ/ا، ة/ه، ى/ي), diacritics and Arabic-Indic digits for matching |
| Zones | `zones.py` + `data/zones.json` | Neighborhood → branch, fee, ETA; ambiguous, unknown, city not served |
| Order | `order.py` | Basket, options, branch, fee, totals, quote version, confirmation |
| Tools | `tools.py` | 12 tools the LLM can call; argument checks; compact results |
| Agent | `agent.py` | Prompt, history, tool loop, retries, fallbacks, confirmation guard |
| Speech | `speech_text.py`, `voice.py` | Numbers to words; STT, TTS, microphone, playback |

The demo's STT, LLM and TTS were chosen for the working pipeline. The open-weight recommendations for each layer are in
[EVALUATION.md](EVALUATION.md). I picked the LLM with my own benchmark: [bench/results/llm.md](bench/results/llm.md).

## Journey

No stage is stored. The order always knows what it is still missing, and that list decides what the agent asks
next. The caller can give things in any order, and anything can change until the order is confirmed.

```mermaid
stateDiagram-v2
    direction LR
    [*] --> Collecting
    Collecting --> Collecting: service · location · items<br/>(any order, any change)
    Collecting --> Quoted: get_quote<br/>(nothing missing,<br/>all items available)
    Quoted --> Collecting: any change<br/>(quote is now stale)
    Quoted --> Confirmed: caller says yes<br/>in a later turn
    Confirmed --> [*]
    Collecting --> Human: complaint / human<br/>(any time)
    Quoted --> Human
    Human --> [*]
```

`Order.missing()` returns what's needed before a quote, in asking order: `service`, then `location` (delivery) or
`branch` (pickup), then `items`. That list is in the order summary the LLM sees every turn.

## Architecture questions

**Is this one agent, multiple agents, a state machine, a graph, or a hybrid?**
A hybrid: one LLM agent with tools, plus a small state model in code. A phone order is one conversation with one
goal, so more agents would only add hand-offs where facts can get lost. The "state machine" is the order's own
rules (what's missing, whether the quote is current, whether it's confirmed), not a stored stage.

**What controls movement between steps?**
The order. The LLM decides what to say and which tool to call. Code decides whether that's allowed:
- a quote needs a service, a location or branch, items, and no unavailable items
- confirming needs a quote made in an *earlier* turn with nothing changed since, so the caller has heard the total
- every tool can be called at any time, and preconditions are checked when it runs

**What data moves between steps, and what stays behind?**
The `Order` carries the facts: service, neighborhood, branch, lines with options and notes, and versions. Each turn the
LLM gets a compact summary of it (`tools.summary`). The menu and zone data never enter the prompt, and neither do old
tool results or conversation older than the last 6 turns.

**How do you prevent stale data after the caller changes an earlier answer?**
- **Derived values aren't stored.** Branch, fee, subtotal and total are recomputed from the order every time they
  are read. Switching to pickup can't leave a delivery fee behind, because there is no stored fee.
- **Items a new branch can't make are flagged, not dropped.** Moving the order to Olaya flags the Shakshuka. The
  agent sees the flag and tells the caller, and a quote is refused until the caller decides.
- **Totals have a version.** Every change increases `rev`. A quote records the `rev` it was read at, and
  confirmation needs it to be current.

**How do you prevent duplicate tool calls or duplicate orders?**
`confirm_order` is idempotent: a second call returns the same order number, and a confirmed order refuses every
change. Within one turn, a repeated identical call that changes the order is not run again. The agent tells the model
it was a duplicate.

## Tools that expect real callers

Real callers stutter, use filler words, change their mind and use Saudi words. The tools accept this where it's
safe:

| Caller says | What happens | Where |
|---|---|---|
| "امم يعني كب.. كبسة دجاج لو سمحت" | Search scores by how much of a dish's **name** was said; extra words can't lower it | `menu.search` |
| "برقر"، "بيبسي"، "جمبري"، "مويه" | A small alias table maps Saudi spellings and brands to the menu's words | `menu._ALIASES` |
| "كبسة لحم، لا لا… دجاج" | Search returns **both** dishes on purpose. Choosing the final one is the LLM's job, because only it hears the whole sentence | the LLM; benchmark case `change_of_mind_mid_sentence` |
| "كبير"، "Large"، "أصلي" | Options accepted by id, Arabic or English name, or a unique part of a name. Ambiguous values are rejected with the valid choices | `tools._option_ids` |
| "بحطين"، "لأبحر" | Neighborhoods are also tried without an attached ب/ل/و | `zones.resolve` |
| "استلام من أقرب فرع" a turn later | The nearest branch is kept in the order summary, because tool results leave the context after each turn | `tools.summary` |

The tools only translate what the caller said into ids. The order itself accepts exact ids only and checks every
rule, so nothing is guessed.

## Context and reliability

**How do you keep the 100+ item menu out of the main prompt?**
The LLM only sees what it asks for. `search_menu` returns the top 5 matches (id, Arabic name, price, available at
this branch), and `get_item` returns one item's option groups. The menu never enters the prompt.

**How do you manage conversation history and context size?**
Each LLM call gets the system prompt, the last 6 turns as plain text, a fresh order summary, and the current turn.
Tool calls and results are dropped once the turn ends, because the summary carries their facts. The prompt stays
about the same size for the whole call. The tests check the exact message layout.

**What happens when a model returns invalid output or times out?**
- Tool arguments are validated (pydantic, then the order's own checks). An invalid call changes nothing and
  returns an error the model can fix.
- After more than 2 invalid calls in a turn, or 8 LLM calls without a reply, the caller hears a short Arabic
  "sorry, could you repeat that?".
- A timeout (20s) or API error is retried once. If that fails too, the caller hears an apology and the order is
  untouched.

**Which decisions are deterministic, and which use the LLM?**

| Code | LLM |
|---|---|
| Prices, option costs, fee, subtotal, total | Understanding Saudi dialect and what the caller means |
| Whether an item, option or branch exists and is available | Which tool to call, with which arguments |
| Required options chosen, quantities valid | Which question to ask next, and how to phrase it |
| Neighborhood → branch, fee, ETA | Choosing between search results ("كبسة" → chicken or lamb?) |
| Whether the order can be confirmed; the order number | Hearing "yes" as a clear yes |
| The confirmation sentence and every spoken number | Everything else the caller hears |

**What would you improve before using this with real customers?** See the last section.

## The five situations from the brief

| Situation | What handles it | Tested in |
|---|---|---|
| Delivery → pickup after an address | `set_service(pickup)`: fee becomes 0, the branch is kept, the neighborhood is remembered | `test_tools.py`, benchmark `delivery_to_pickup` |
| Location changes after items | Branch, fee and ETA recomputed; unavailable lines flagged; quote stale | `test_order.py`, benchmark `location_change_unavailable` |
| Change or remove after hearing the total | `rev` increases, so the old quote can't be confirmed; the agent quotes again | `test_agent.py`, benchmark `remove_after_total` |
| Information early, interruptions, corrections | Any tool at any time; checks don't depend on step order | benchmark `everything_up_front`, `corrections` |
| Complaint or human at any point | `open_complaint`, `transfer_to_human`, callable from any state | benchmark `complaint`, `human_mid_order` |

## How it was tested

- **211 unit tests, no network**: menu loading and data checks, Arabic search, zones, order rules, tools,
  the agent loop with a scripted fake LLM, spoken numbers, voice adapters with a fake client.
- **LLM benchmark**: 13 scripted Saudi calls (the five situations above, plus code-switching, both digit kinds,
  spelling variants and short answers) × 3 runs × 8 models. A run passes only if the final order matches exactly.
  Results and the model choice are in [bench/results/llm.md](bench/results/llm.md). Three failures it found
  were fixed in code, not in the prompt, and re-measured. Four more cases cover messy speech (stutters, fillers,
  changes of mind mid-sentence, Saudi words). Re-running it found two more bugs: a duplicate-call guard that
  replayed stale results, and a fact lost when tool results leave the context. On the final code, DeepSeek
  passes 50/51.
- **End-to-end voice**: WAV files in, WAV replies out, ending in a confirmed order.

Measured per turn in an end-to-end file-mode run (one call, 4 turns, through OpenRouter and the OpenAI API):

| Step | Time |
|---|---|
| STT (gpt-4o-transcribe) | 1.7–2.2s |
| Agent turn (DeepSeek V4.1 Flash, including tool calls) | 1.6–3.5s |
| TTS (gpt-4o-mini-tts, full reply) | 1.9–3.3s |

That's 6–8 seconds from the caller finishing to the reply starting, which is too slow for a natural call. See below.

## What I would improve before real customers

1. **Latency.** Stream TTS (start speaking at the first sentence), stream STT, and run the LLM closer to the
   caller (self-hosted, or a provider in the region). Target: under 1.5s to first audio.
2. **Barge-in.** Let the caller interrupt the agent mid-sentence (needs streaming audio and voice activity detection).
3. **Real addresses.** Neighborhood names are a stand-in. Use a map pin or a saved address, and handle the same
   neighborhood name in two cities (الروضة exists in Riyadh and Jeddah).
4. **Real systems.** Order numbers and availability from the restaurant's POS, an SMS with the order number, and a
   real hand-off to a human queue.
5. **Guardrails from the business.** A quantity limit ("100 كبسة?"), opening hours, and payment.
6. **Monitoring.** Log every tool error, refusal, fallback and transfer, and replay the benchmark on every change.
   That's the product proposal in [PRODUCT.md](PRODUCT.md).
