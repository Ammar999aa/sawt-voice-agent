# Sawt: an Arabic voice agent for restaurant orders

A caller speaks Saudi Arabic. The agent takes a delivery or pickup order from a 144-item menu, handles changes of mind,
reads back the total, and confirms. It can also open a complaint or transfer to a person.

```
caller audio → STT → LLM agent ⇄ tools (menu · zones · order) → spoken numbers → TTS → audio
```

**The LLM understands and phrases; code decides.** Prices, fees, totals, availability, branch choice and order numbers
are computed in Python, never by the model.

| Document | What's in it |
|---|---|
| [DESIGN.md](DESIGN.md) | Architecture and journey diagrams, state and stale-data handling, answers to the architecture questions |
| [EVALUATION.md](EVALUATION.md) | Open-weight STT, LLM and TTS choices for Arabic, with evidence and test plans |
| [PRODUCT.md](PRODUCT.md) | Product proposal: a safe way for restaurant staff to change the agent |
| [bench/results/llm.md](bench/results/llm.md) | My LLM benchmark: 8 models on 13 scripted Saudi calls, and the pick |

## Run it

Needs Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/Ammar999aa/sawt-voice-agent && cd sawt-voice-agent
uv sync
cp .env.example .env     # then add OPENROUTER_API_KEY (the agent) and OPENAI_API_KEY (voice)
```

```bash
uv run sawt --show-state                          # text: type what the caller says
uv run sawt --mode voice --show-state             # voice: Enter to start talking, Enter to stop
uv run sawt --mode file --in call/*.wav --out out # files: one WAV per caller turn; replies saved as WAV
```

`--show-state` prints every tool call, the order after each turn, and the time each step took.

| Variable | Default | Used for |
|---|---|---|
| `OPENROUTER_API_KEY` | required | The agent's LLM |
| `OPENAI_API_KEY` | required for voice and file mode | STT and TTS |
| `LLM_MODEL` | `deepseek/deepseek-v4.1-flash` | Any model id on the endpoint |
| `LLM_BASE_URL`, `LLM_API_KEY` | OpenRouter | Any OpenAI-compatible endpoint, e.g. a local vLLM server |
| `STT_MODEL`, `TTS_MODEL`, `TTS_VOICE` | `gpt-4o-transcribe`, `gpt-4o-mini-tts`, `ash` | Voice models |

## Example call

```
الوكيل: السلام عليكم. كيف أقدر أخدمك؟
المتصل: السلام عليكم، أبي أطلب توصيل لحي النرجس
  → set_service(delivery) · set_location("حي النرجس")
الوكيل: تم، التوصيل من فرع النرجس، رسوم التوصيل 10 ريال، والوقت من 25 إلى 35 دقيقة. وش تحب تطلب؟
المتصل: أبي كبسة دجاج فردي، رز أصلي، حار خفيف
  → search_menu("كبسة دجاج") · get_item(rice_01) · add_item(rice_01, single, original, mild)
الوكيل: تم إضافة كبسة دجاج فردي، أرز أصلي، حار خفيف. تحب تضيف شي ثاني؟
المتصل: لا بس كذا
  → get_quote()
الوكيل: … بـ 42 ريال، ورسوم التوصيل 10 ريال، والمجموع 52 ريال. تأكد الطلب؟
المتصل: إيه تمام أكد
  → confirm_order()
الوكيل: تم تأكيد طلبك، رقم الطلب 559397. المجموع 52 ريال، يوصلك خلال 25 إلى 35 دقيقة. يعطيك العافية.
```

This was a real file-mode run: the caller's lines were audio, transcribed by STT. The TTS hears the numbers as words
("اثنين وخمسين ريال").

## Tests and benchmark

```bash
uv run pytest                                     # 211 tests, no network
uv run python -m bench.llm_bench --runs 3 --models deepseek/deepseek-v4.1-flash
```

The benchmark plays 17 scripted Saudi calls against a model (the brief's situations, plus stutters, fillers,
changes of mind mid-sentence and Saudi words) and checks the final order exactly. See
[bench/README.md](bench/README.md).

## Layout

```
data/      menu CSV (144 items, 4 branches) and delivery zones (16 neighborhoods, Riyadh and Jeddah)
src/sawt/  menu · arabic · zones · order · tools · agent · speech_text · voice · cli
tests/     unit tests for each module, the agent loop with a fake LLM, the benchmark cases
bench/     LLM benchmark, its cases and results
```

## Limits

Delivery zones are mock data: the CSV has no addresses. Order numbers, complaints and the human transfer are
simulated. A turn takes 6–8 seconds end to end today. [DESIGN.md](DESIGN.md#what-i-would-improve-before-real-customers)
lists what would change before real customers.
