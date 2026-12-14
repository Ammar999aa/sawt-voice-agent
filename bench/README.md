# LLM benchmark

Picks the model that runs the agent. Each model plays the same scripted Saudi-Arabic phone calls through the real
agent, tools and order code, and is scored on whether the call ends in the right order.

```
uv run python -m bench.llm_bench --models openai/gpt-5.4-mini,anthropic/claude-haiku-5.5 --runs 3
uv run python -m bench.llm_bench --models qwen/qwen4-35b-a3b --cases full_delivery,code_switching --runs 1
```

Needs `OPENROUTER_API_KEY` in `.env`. Each run writes `bench/results/llm/<timestamp>/` with `runs.jsonl` (every
conversation, turn, reply and tool call), `meta.json` (models, cases, duration) and `summary.md` (tables).

## The calls

17 cases in [`cases.py`](cases.py): 13 for the brief's situations, and 4 for messy speech, added later. The caller's lines are fixed, and each case lists the order it must end in. The expected
totals are checked against the menu by `tests/test_bench_cases.py`.

| Case | What it tests |
|---|---|
| `full_delivery` | Happy path: delivery, one item with options, read-back, confirm |
| `location_change_unavailable` | Location changes after an item is added: new branch doesn't have it; then delivery → pickup; then quantity changed after hearing the total |
| `delivery_to_pickup` | Delivery changed to pickup after giving the address |
| `remove_after_total` | Item removed after hearing the total |
| `everything_up_front` | Service, location, item, quantity and options all in the first sentence |
| `corrections` | Neighborhood corrected, then the dish swapped |
| `complaint` | Complaint at the start of the call |
| `human_mid_order` | Asks for a human in the middle of an order |
| `out_of_range_to_pickup` | Neighborhood outside delivery range → pickup at the nearest branch |
| `city_not_served` | Caller is in Dammam: no location set, no order |
| `code_switching` | `أبي large meal برجر دجاج بدون صوص`: "meal" is an option, "large" doesn't apply, "no sauce" is a note |
| `digits_and_spelling` | `٣` and `2` in one order; spelling variants شاورمه, الملقى |
| `short_answers_unavailable` | One-word answers; the dish asked for isn't at that branch |
| `stutters_and_fillers` | Fillers, repeated words and a cut-off word in every line: `أبي كب.. كبسة دجاج، يعني…` |
| `change_of_mind_mid_sentence` | The dish changes inside one sentence (`كبسة لحم، لا لا… كبسة دجاج`); neighborhood with ل attached (`لحطين`) |
| `saudi_words` | Saudi spellings and brands the menu doesn't use: `برقر`, `وبيبسي` |
| `quantity_corrected_mid_sentence` | A number corrected inside one sentence, said as words: `ثلاث مويه، لا لا ثنتين` |

## What is measured

| Metric | How |
|---|---|
| **Passed** | Final order matches exactly: service, branch, delivery zone, every line's item, quantity and options (and note where required), total, and whether it was confirmed, a complaint was opened, or the call was transferred. Anything extra in the basket fails. |
| **Unsupported numbers** | Every number in the agent's replies must have appeared in something it was given: a tool result, the order state, or the caller's words. A number that didn't is invented (a wrong price, a wrong order ID). |
| **Invalid tool calls** | Calls with malformed arguments or an unknown tool name. Calls the order code *refused* (e.g. a missing option) are not counted: refusing them is the design working. |
| **Turn latency** | Wall time of one agent turn, from the caller's words to the reply text, including every LLM call and tool call in that turn. Median and 90th percentile. |
| **Cost** | Tokens reported by the API × OpenRouter's listed price. |

## How the model is chosen

In order: (1) passed conversations, since a wrong order is the failure that matters; (2) unsupported numbers and
invalid tool calls; (3) latency, because this is a phone call; (4) cost. Reply wording and dialect are then
checked by reading the transcripts of the top models.

## Limits

- **The caller doesn't listen.** Lines are fixed, so an agent that asks something unexpected gets a reply that may
  not fit. A model can fail a case it handled reasonably. Failures are read one by one before drawing conclusions.
- **3 runs per case.** 39 conversations per model separates models that are clearly better or worse. It doesn't
  separate models a few points apart.
- **Text only.** Callers' lines are clean text, not speech-to-text output with its errors. That's tested separately.
- **Latency goes through OpenRouter**, which adds a network hop and may route to different providers between
  calls. Fine for comparing models with each other; direct API latency would be lower.
- **Rate limits.** New OpenRouter accounts are limited to 20 requests per minute on some models (seen on
  gpt-5.4-mini, gemini-3.8-flash and claude-sonnet-5.5). Those models were run with `--rpm 18`: calls are
  spaced out, and the waiting time is subtracted from the measured latency. A turn that still fails on an API
  error is recorded as `api_error`, and the failure is not counted against the model.
- **Numbers written as words** ("اثنين وخمسين") aren't checked. The prompt asks for digits, and code turns digits
  into speech.
- **Dialect quality is judged by reading**, not scored.
