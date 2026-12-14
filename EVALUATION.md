# Evaluation: open-weight Arabic STT, LLM and TTS

Which open-source or open-weight model I'd use for each layer of a Saudi-dialect phone-ordering agent, the evidence
for it, what it needs to run, and how I'd test it before using it with callers.

| Layer | Pick | Alternative |
|---|---|---|
| STT | **`CohereLabs/cohere-transcribe-2.0`** (Apache-2.0, 2B) | `mistralai/Voxtral-Mini-4B-Realtime-Arabic` (Apache-2.0, 4.4B, streams) |
| LLM | **`deepseek-ai/DeepSeek-V4.1-Flash`** (MIT, 552B MoE) | `Qwen/Qwen4-35B-A3B` (Apache-2.0, fits one GPU) |
| TTS | **`SWivid/Habibi-TTS`**, Unified checkpoint, dialect `SAU` (**non-commercial license**) | `nvidia/magpie_tts_multilingual_357m` v2607 (commercial use OK, MSA only) |

**How much of this I measured.** The LLM pick rests on my own benchmark: 8 models × 13 scripted Saudi calls × 3
runs, then 17 calls × 3 runs on the final code, including stutters, fillers and changes of mind mid-sentence
([bench/results/llm.md](bench/results/llm.md)). The STT and TTS picks rest on published results, each checked
on its source page on 2026-12-14. I have not run these two models myself. Each section ends with the test that
would confirm or overturn the pick.

The demo runs on hosted models (OpenAI STT and TTS, DeepSeek through OpenRouter), because they could be set up in an
evening. Every model sits behind a small adapter, so swapping in the open-weight picks is a configuration change
plus a model server. The brief allows the demo models to differ from the recommended ones.

Labels: **[source]** = the page states it. **[measured]** = I measured it. **[inferred]** = my reasoning, not measured.

---

## STT: `CohereLabs/cohere-transcribe-2.0`

**Why.** It has the lowest Arabic error rate of any open model whose license allows commercial use, including on
the Saudi test set.

| Measure | Value | Source |
|---|---|---|
| Arabic WER, average of 6 test sets | **19.96%** (CER 7.35%) | [Open Universal Arabic ASR Leaderboard](https://huggingface.co/spaces/elmresearchcenter/open_universal_arabic_asr_leaderboard) (Elm, Saudi Arabia), `app.py` as of 2026-12-09 |
| Saudi dialect: SADA (Saudi TV, 10 dialects) | **26.89%** WER | same |
| Whisper large-v3 for comparison | 36.86% average, 55.96% on SADA | same |
| Code-switching: SwitchLingua Arabic–English | **21.02%** WER (Whisper large-v3: 72.11%) | Cohere's own run, [tech report](https://github.com/Cohere-Labs/cohere-transcribe-2.0-tech-report/blob/main/cohere_transcribe_2_0_report.pdf) Table 16. Not on the model card |
| Clean read Arabic: FLEURS ar | 3.23% WER | [model card](https://huggingface.co/CohereLabs/cohere-transcribe-2.0) (Cohere's run) |
| Streaming | **None built in.** "vLLM supports VAD-segmented streaming over WebSockets" | model card |
| Latency | "0.14 s for 60 s of audio on one B200" (with `fast-gpu-asr`) | model card |
| Hardware | 2B params, 4.3 GB of weights (bf16). Should fit a 16–24 GB GPU (L4, A10) with room for batching **[inferred]** | model card, file listing |
| License | Apache-2.0 | model card |

**Expected latency on a real phone line [inferred]:** the demo is push-to-talk (Enter to stop), but a caller can't
press a key, so production needs end-of-speech detection: about 300–500 ms of silence. Then decoding a 2–5 s
utterance takes well under 100 ms on an L4-class GPU (scaling down from the B200 figure). That's about 0.5 s from
the caller stopping to text. Today's hosted STT takes 1.7–2.2s **[measured]**.

**Weaknesses:**
- No custom vocabulary ("custom vocabulary lists are not supported", per the card), so menu and neighborhood names
  rely on the agent's fuzzy search, which already tolerates spelling variants.
- Very short clips: the card warns automatic language detection hurts on clips under 4 s. I'd set `language="ar"`,
  as the demo already does for the hosted STT.

**Alternative: `mistralai/Voxtral-Mini-4B-Realtime-Arabic`** (Apache-2.0, about 4.4B params, ≥16 GB GPU per the
base model's card).
- It streams natively: text arrives while the caller is still talking. The card reports results at a
  configured 480 ms delay, and says "training focused on Arabic code-switching".
- It isn't on the leaderboard. Independent runs put it at about 26.5–26.9% average WER and 34–36% on SADA
  (Cohere's tech report Table 15; [AI71's Sirocco card](https://huggingface.co/AI71ai/Sirocco-ASR-v1)). AI71's run also
  found many empty outputs on clips under 2 s.

**Tradeoff:** Cohere is about 7 WER points better on Saudi speech. Voxtral saves the end-of-speech wait. For short
order turns, accuracy matters more, because a misheard item becomes a wrong tool call. And one clarifying turn costs
more time than the wait does.

**Considered and rejected:**
- `AI71ai/Sirocco-ASR-v1` is the most accurate (19.34% average) but CC BY-NC 4.0, non-commercial.
- `audarai/Audar-ASR-V1-Turbo` has a license that caps commercial use by company size.
- Whisper large-v3/turbo, MMS and SeamlessM4T are 15–50 WER points worse on SADA.
- `IFM/Jais-ASR` (Apache-2.0, 22.82% average, explicit code-switching flag) is the next one to try if Cohere
  does worse than expected on my own recordings.

### STT test plan

| | |
|---|---|
| **Data** | (1) SADA test split (Saudi TV; [Kaggle sdaiancai/sada2022](https://www.kaggle.com/datasets/sdaiancai/sada2022)) and the leaderboard sets, to reproduce published numbers on my setup. (2) **My own set: 300–500 caller turns** recorded by Saudi speakers (Najdi, Hijazi, Eastern) reading and improvising orders, at 8 kHz (phone) and 16 kHz, quiet and noisy (car, street, kitchen) |
| **What the set covers** | Every menu category, quantities, both digit kinds spoken, neighborhoods, Arabic–English mixing ("أبي large meal بدون صوص"), one-word answers ("إيه"، "لا"، "بس كذا"), corrections, phone numbers |
| **Metrics** | WER and CER after normalization (the same `arabic.normalize` the agent uses); **entity accuracy**: menu item, quantity, neighborhood, phone number correct; empty-output rate; latency from end of speech to text, p50 and p95 |
| **Pass** | WER ≤ 15% on my set; entity accuracy ≥ 95% (item, quantity, neighborhood); 0 empty outputs on one-word answers; p95 latency ≤ 700 ms on the target GPU |
| **And end-to-end** | Feed the transcripts into the LLM benchmark. What matters is whether the order comes out right, not the WER |

---

## LLM: `deepseek-ai/DeepSeek-V4.1-Flash`

**Why.** Of the open-weight models, it passed the most calls on my benchmark. Only Llama 4 Maverick had faster
turns, and it passed 3 of 39.

| Measure | Value | Source |
|---|---|---|
| Task success: exact final order, 13 scripted Saudi calls × 3 | **37/39** (Qwen4-35B-A3B: 34/39; Llama 4 Maverick: 3/39) | [my benchmark](bench/results/llm.md) |
| Tool-call accuracy | 0 invalid tool calls in 39 calls; 0 invented numbers | my benchmark |
| Turn latency through OpenRouter (including tool calls), after the round 1 fixes | **2.3 s** median, 4.6 s p90 | my benchmark |
| Messy speech, final code: 17 calls × 3 (stutters, fillers, changes of mind mid-sentence, Saudi words) | **50/51**, 0 invented numbers, 2.0 s median turn, 4.0 s p90 | [my benchmark](bench/results/llm.md#round-3-messy-speech-on-deepseek) |
| Time to first answer token, non-reasoning, median across providers | 0.74 s | [Artificial Analysis](https://artificialanalysis.ai/models/deepseek-v4-1-flash-non-reasoning) |
| Output speed, non-reasoning | 238 tokens/s | same |
| Context | up to 1M tokens. This agent needs far less: a median of 33K prompt tokens for a whole call **[measured]** | [model card](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash) |
| Size | 552B backbone MoE; 8B active in prefill, 16B in decode | model card |
| Hardware | **minimum 614 GB of GPU memory**: one 8×H200 node, or one GB200 NVL4 tray (4 GPUs). vLLM tool parser `deepseek_v41` | [vLLM recipe](https://recipes.vllm.ai/deepseek-ai/DeepSeek-V4.1-Flash) |
| License | MIT | model card |

**Arabic evidence beyond my benchmark:** none. No Arabic leaderboard lists it yet (OALL v2, QIMMA), and the card makes no
Arabic claim. My benchmark is the only evidence: Saudi dialect in, Saudi dialect out ("أبشر"، "تحب تضيف شي ثاني؟"),
plus correct tool calls. Read the transcripts to judge the dialect; it isn't scored.

Reasoning ("thinking") must be off for voice. In max-reasoning mode, the time to the first answer token is about 36 s
(Artificial Analysis).

**Alternative: `Qwen/Qwen4-35B-A3B`** (Apache-2.0)
- Size: 35B main parameters, about 3.8B active per token ([Hugging Face blog](https://huggingface.co/blog/qwen4)).
- My benchmark: 34/39 calls, 3.6 s median turn **[measured]**. It got orders right but more often stopped short of
  confirming.
- It runs on **one GPU**: FP8 on one H100 80 GB. BF16 on one H200 gives about 330 tokens/s and about 90 ms to the
  first token for a single request, with speculative decoding ([blog](https://huggingface.co/blog/qwen4)).

**Tradeoff:** DeepSeek is more reliable on my calls (3 more passes in 39). Qwen4 needs about an eighth of the
hardware and has published single-GPU latency. For a restaurant chain, Qwen4 on one GPU per region could be the
better business choice *if* it reaches 37/39 after prompt tuning. That's what the test plan decides.

**Watch list: `inception42/Jais-3-MoVA-36B-A4B`** (Apache-2.0, 36B / 4B active, Arabic-first, released Oct 2026).
Its [card](https://huggingface.co/inception42/Jais-3-MoVA-36B-A4B) (vendor-run numbers) reports:
- Alyah (dialect): 83.0
- Arabic IFBench (instruction following): 92.0
- MCPMark (tool use): 69.3
- Dialectal Arabic MMLU: 87.3
- vLLM tool parser `k2_horizon`

It's the same size class as Qwen4. It isn't on OpenRouter, so it couldn't go in my benchmark. It's the
next model I'd test.

### LLM test plan

| | |
|---|---|
| **Data** | (1) My scripted calls, extended to about 40: Najdi, Hijazi and Gulf phrasings, numbers as words, out-of-menu requests, "make it free" prompt injection. (2) The same calls with **STT transcripts** instead of clean text. (3) Arabic tool-calling sets ([Arabic BFCL variant, arXiv 2601.05101](https://arxiv.org/abs/2601.05101)); a Saudi dialect set (Absher, arXiv 2507.10216) |
| **Metrics** | Exact final order; invalid tool calls; invented numbers (numbers in a reply that no tool returned); turns per order; time to first token and tokens/s on the target GPU at 1, 8 and 32 concurrent calls; dialect naturalness 1–5 from Saudi raters on 50 replies |
| **Pass** | ≥ 37/39 exact orders (≥ 95%); 0 invented numbers; 0 confirmations without a read-back (the code enforces this, so it's a check on the guard); p95 time to first token ≤ 800 ms at 8 concurrent calls; naturalness ≥ 4/5 |
| **Candidates** | DeepSeek-V4.1-Flash, Qwen4-35B-A3B, Jais-3-MoVA-36B-A4B, same harness, same prompt, self-hosted with vLLM |

---

## TTS: `SWivid/Habibi-TTS` (Unified checkpoint, dialect `SAU`)

**Why.** It's the only open-weight TTS with a published human evaluation of **Saudi** speech, and in that
evaluation it matched ElevenLabs v3. It also reads Arabic without diacritics, which is how the LLM writes.

| Measure | Habibi Unified | Habibi Saudi-only | ElevenLabs v3 | Source |
|---|---|---|---|---|
| Saudi naturalness (MOS, 1–5) | **3.51** | 3.56 | 3.45 | [arXiv 2601.13802](https://arxiv.org/html/2601.13802v2), Table 4 |
| Saudi dialect accuracy (MOS) | 3.58 | **3.77** | 3.70 | same |
| Speaker similarity (MOS) | **3.70** | 3.69 | 3.16 | same |
| Intelligibility: ASR WER on its Saudi output | 16.87% | 16.89% | 18.94% | same, Table 5 (Omnilingual-ASR-7B) |

| | |
|---|---|
| **License** | **CC-BY-NC-SA-4.0 for the Unified, SAU and UAE checkpoints** ("restricted by SADA and Mixat", the training datasets). Code is MIT. [Model card](https://huggingface.co/SWivid/Habibi-TTS) |
| **Streaming / latency** | Not published. It's built on F5-TTS (non-autoregressive), so it would stream sentence by sentence **[inferred]**. Time to first audio must be measured |
| **Hardware** | Not published. F5-TTS-sized, about 335M params, so one consumer GPU should do **[inferred]** |
| **Voice** | Zero-shot: a 5–8 s Saudi reference clip sets the voice |

**The license is the problem.** A restaurant is a commercial user. Deploying Habibi needs a commercial agreement with
the authors, and possibly the dataset owners. If that isn't possible, use the alternative.

**Alternative: `nvidia/magpie_tts_multilingual_357m`, revision v2607** (NVIDIA Open Model License, "ready for
commercial use", 364M params)
- Arabic CER 1.62% on an internal test set ([model card](https://huggingface.co/nvidia/magpie_tts_multilingual_357m)).
- Streams with **47 ms to first audio** on an H100, single stream, when served as NVIDIA's NIM
  ([NVIDIA blog](https://huggingface.co/blog/nvidia/magpie-tts-multilingual-voice-agents)).
- But its demo says only Modern Standard Arabic is recommended, and its voices are native English speakers
  ("expect accented speech"). Callers would hear MSA with an accent, not Saudi.

**Tradeoff:** Habibi sounds like the caller's own dialect but can't legally serve paying customers without a deal,
and its latency is unknown. Magpie is production-grade, fast and licensable, but it doesn't sound Saudi. My
judgment, not measured: a Saudi caller will mind a foreign-sounding voice more than a slightly slower one. So I'd
ask for the Habibi license first and test Magpie at the same time.

**Considered and rejected:** XTTS-v2 (non-commercial license, maintainer shut down), MMS-TTS (non-commercial,
MSA), Fish S2 Pro (commercial use needs a separate license), CosyVoice 3, Qwen3-TTS and Kokoro (no Arabic).

There are also community Saudi models with commercial licenses: NAMAA-Saudi-TTS (MIT), Fasee7-Najdi (Apache-2.0)
and Nabra-Saudi-82M (Apache-2.0). None publishes Saudi quality numbers. They're worth putting in the test below.

### TTS test plan

| | |
|---|---|
| **Sentences** | 50 replies taken from benchmark transcripts, after the agent's number-to-words step (`speech_text.py`): prices ("اثنين وخمسين ريال"), quantities, 6-digit order numbers read digit by digit, menu names (كبسة، مندي، شكشوكة، مضغوط), neighborhoods (العارض، أبحر), English words (large, pepsi), questions vs statements |
| **Metrics** | **Accuracy:** run the chosen STT on the audio and check every price, quantity, order number and item name is heard correctly. **Quality:** 10+ Saudi raters score naturalness and "sounds Saudi" (1–5) blind, against the hosted TTS. **Speed:** time to first audio and real-time factor on the target GPU |
| **Pass** | 100% of prices and order numbers heard correctly; ≥ 98% of item and neighborhood names; naturalness ≥ 3.5 and dialect ≥ 3.5; time to first audio ≤ 500 ms for the first sentence |
| **Candidates** | Habibi Unified and SAU, Magpie v2607, the three commercially licensed Saudi models above, and the hosted TTS as the reference |

---

## The whole pipeline

Today's demo, measured per turn **[measured]**:
- STT 1.7–2.2 s
- agent 1.6–3.5 s
- TTS 1.9–3.3 s

That's 6–8 s to the reply, far too slow for a phone call. With the picks self-hosted in one region **[inferred]**:
- STT about 0.5 s after the caller stops
- LLM time to first token under 0.8 s, then a sentence in about 0.3 s
- TTS first audio about 0.3–0.5 s, if sent sentence by sentence

That's roughly **1.5–2 s to first audio**. It needs a GPU node per region, and should be measured before anyone
promises it.
