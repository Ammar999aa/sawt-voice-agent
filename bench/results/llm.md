# LLM benchmark results (2026-12-14)

**Decision: the demo agent runs on `deepseek/deepseek-v4.1-flash` (open-weight, MIT), with
`anthropic/claude-haiku-5.5` as the fallback.** They tie on accuracy (37/39 and 38/39 on the final code,
one conversation apart). DeepSeek is faster per turn and costs the same, and its weights are open, so a restaurant could
host it inside Saudi Arabia.

Method, cases and limits: [`bench/README.md`](../README.md). Raw data: every conversation, turn, reply and tool
call is in `llm/2026-12-14-before-fixes/runs.jsonl` and `llm/2026-12-14-after-fixes/runs.jsonl`.

## Round 1: eight models

13 scripted calls × 3 runs = 39 conversations per model, all through OpenRouter.

| Model | Open weights | Passed | Invented numbers | Median turn | p90 turn | Cost / conversation |
|---|---|---:|---:|---:|---:|---:|
| anthropic/claude-sonnet-5.5 | no | **39/39** | 0 | 4.7s | 12.8s | $0.107 |
| google/gemini-3.8-flash | no | 36/36 ¹ | 0 | 5.6s | 12.6s | $0.023 |
| deepseek/deepseek-v4.1-flash | yes (MIT) | 37/39 | 0 | **2.9s** | 6.4s | $0.006 |
| anthropic/claude-haiku-5.5 | no | 37/39 | 5 | 3.2s | 6.0s | $0.006 |
| qwen/qwen4-35b-a3b | yes (Apache-2.0) | 34/39 | 0 | 3.6s | 10.1s | $0.001 |
| openai/gpt-5.4-mini | no | 14/36 ¹ | 0 | 2.6s | 5.4s | $0.016 |
| openai/gpt-4.1-mini | no | 12/39 | 0 | 4.8s | 29.7s | $0.009 |
| meta-llama/llama-4-maverick | yes | 3/39 | 18 | 2.4s | 8.4s | $0.006 |

¹ 3 conversations lost to OpenRouter connection errors after repeated reruns; they are left out, not counted
as failures. No model made an invalid tool call (malformed arguments or unknown tool) in any run.

What the failures were (every failed conversation was read, not just counted):

- **Llama 4 Maverick** mostly writes its tool calls into the reply as text (`[set_service(service="delivery")]`)
  instead of making them, so nothing reaches the order, and a voice agent would read that text aloud. Its 18
  invented numbers are mostly from this text.
- **GPT-4.1-mini** keeps asking instead of acting: it searches the dish and asks for its options again, turn after
  turn, without adding it (99 searches and 17 adds across 39 calls), or stops before confirming.
- **GPT-5.4-mini** asks "want me to read you the total?" instead of reading it. Then it quotes and confirms in the
  same turn, which the code refuses, because the caller never heard the total.
- **Qwen4-35B-A3B** gets the order right more often than not, but stops short of confirming in 4 of 39, and once
  transferred a caller to a human after "خلاص شكراً".
- **Claude Haiku 5.5** garbled the order number twice when confirming ("06-21-15", then a correction mid-sentence),
  once passed an Arabic branch name (`"النرجس"`) where an id was expected, and once didn't take "عادي" as the regular
  size and kept asking.
- **DeepSeek V4.1 Flash** failed 2 of 3 "out of range → pickup at the nearest branch" calls: it asked which branch
  instead of using the nearest one the tool had named.

## What the benchmark changed in the code

Three failures pointed at the code, not the model, and each was fixed in code with a unit test:

| Failure | Fix |
|---|---|
| The model garbles the order number | The confirmation sentence (order number, total, ETA or pickup branch) is written by code after `confirm_order` succeeds |
| An Arabic branch name passed as an id | `choose_branch` accepts an id or the branch's Arabic name; an unknown one returns the list of branches |
| The nearest branch is given as a bare id | "Not deliverable" names the nearest branch in Arabic and says what to call next |

## Round 2: the top two on the fixed code

| Model | Passed | Invented numbers | Median turn | p90 turn | Cost / conversation |
|---|---:|---:|---:|---:|---:|
| deepseek/deepseek-v4.1-flash | 37/39 | 0 | 2.3s | 4.6s | $0.005 |
| anthropic/claude-haiku-5.5 | 38/39 | **0** (was 5) | 2.7s | 5.7s | $0.006 |

- Haiku's invented numbers went to zero: the order number is no longer its to say.
- DeepSeek's out-of-range case went from 1/3 to 2/3.
- Both were faster than in round 1 by about half a second. That is more likely OpenRouter load at a different hour than the
  fixes, so it isn't claimed as an effect.

The three remaining failures:

- **DeepSeek, delivery → pickup:** it read back the right total (58 SAR), but from the order summary rather than from
  `get_quote`, so the code refused the confirmation. The caller did hear the correct total. The rule
  checks that the total was *quoted*, which is stricter than what matters, that it was *said*. That's open (see below).
- **DeepSeek, out of range:** asked "which branch?" after offering the nearest one. A real failure, but a minor one.
- **Haiku, corrections:** after "لا لا قصدي النرجس" it asked whether the caller meant pickup from or delivery to
  Narjis. The scripted caller doesn't answer, so the order kept Al-Arid's 15 SAR fee. It read the wrong area back
  aloud, so a real caller would catch it.

## Why DeepSeek and not Haiku or Sonnet

- **Accuracy:** a tie with Haiku. One conversation in 39 is within the noise of 3 runs per case.
- **Speed:** DeepSeek's turns are about 0.4s faster at the median and 1s at p90. Sonnet is the only model with no
  failures, but its median turn is 4.7s with a 12.8s p90, at 20× the cost. On a phone call, that wait is a failure too.
- **Open weights:** MIT-licensed, so it can be self-hosted. That matters for a Saudi business that wants customer data to
  stay in the country. Haiku and Sonnet are API-only.
- **Dialect:** both read as natural Saudi ("أبشر", "يا طويل العمر", "تحب تضيف شي ثاني؟"), judged by reading
  the transcripts, not scored.

The cost of this choice: DeepSeek V4.1 Flash is a 552B-parameter MoE with 8B/16B active per token. Self-hosting it
needs a multi-GPU server, not a single card. In the demo it runs through OpenRouter.

## Model facts

| | DeepSeek-V4.1-Flash | Qwen4-35B-A3B |
|---|---|---|
| License (model card metadata) | MIT ² | Apache-2.0 |
| Parameters | 552B backbone; 8B active in prefill, 16B in decode | 35B total, 3B active |
| Arabic in the model card | not mentioned | not mentioned |
| Source | [huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash) | [huggingface.co/Qwen/Qwen4-35B-A3B](https://huggingface.co/Qwen/Qwen4-35B-A3B) |

² The card's metadata and text say MIT; the LICENSE file it links returned 404 when checked (2026-12-14).

Neither card claims Arabic support, so the evidence for Arabic here is this benchmark only.

## Open questions

- **"Quoted" vs "said".** Confirmation needs `get_quote` in an earlier turn. A model that reads the correct total from
  the order summary gets refused. Options: (a) leave it, since it fails safe and costs one extra turn; (b) remove
  totals from the summary so `get_quote` is the only source; (c) count the total as heard when the agent's
  previous reply contained it. (c) ties the rule to what the caller actually heard.
- **Scripted callers.** Lines don't react to the agent, so a reasonable clarifying question can fail a case
  (Haiku's corrections run). A small set of calls replayed with a real person would check this.
- **Text, not speech.** These calls are clean text. Speech-to-text errors are tested separately.

## Reproduce

```
uv run python -m bench.llm_bench --runs 3 --models deepseek/deepseek-v4.1-flash,anthropic/claude-haiku-5.5
```

Total OpenRouter spend for both rounds, including reruns: $8.34.
