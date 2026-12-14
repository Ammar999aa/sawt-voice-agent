# Product proposal: changing the agent safely

The request from operations:

> If a caller orders a family meal, offer one relevant add-on before checkout. Do not repeat the offer after they decline.

This proposal is a small internal tool that treats agent changes like code releases. Each change gets a
version and test calls written before the change, is compared against production on the same calls, goes out to a
few calls first, and can be rolled back.

It's the loop I already used to build this agent. The LLM benchmark
([bench/results/llm.md](bench/results/llm.md)) found failures. I fixed them in code and re-ran the same 39
conversations. Haiku's invented numbers went from 5 to 0, but two cases dropped from 3/3 to 2/3, and with 3 runs
I couldn't tell a real regression from an off run without reading transcripts. The tool is meant to make that
loop usable by an operations team.

## 1. Workflow

```mermaid
flowchart LR
    A[Request] --> B[Write test calls<br/>+ expected results]
    B --> C[Make the change<br/>new version]
    C --> D{Run all calls<br/>× 5, new vs prod}
    D -- regression --> C
    D -- gates pass --> E[Review report<br/>+ listen to samples]
    E -- approve --> F[Small share<br/>of live calls]
    F -- metrics OK --> G[All calls]
    F -- problem --> R[Roll back]
    G -- problem --> R
```

1. **Write the test calls first.** For this request:
   - family Kabsa ordered: one offer, the caller accepts, the add-on is in the order
   - the caller declines: no second offer, even after adding more items
   - single portion: no offer
   - family meal added after the total was read: one offer, then a new read-back
   - the caller says "بس كذا" while the offer is open: go to checkout, no second push
2. **Make the change.** This produces a new agent version.
3. **Run** the new and existing calls against both versions, 5 times each.
4. **Review.** Someone reads the report (section 3), opens the regressed calls, and listens to a few in Arabic.
5. **Release to a small share of calls,** compare live metrics with the rest, then release to all.
6. **Roll back** by pointing back to the previous version. Every call logs the version it ran on.

### How this change fits the agent

The agent's rule is "the LLM extracts, code decides". The upsell follows it:

- **Code decides when.** The order gets `addon_offer: None | "offered" | "accepted" | "declined"`. The order summary
  includes `"offer_addon": {"item": "salads_soups_05", "name_ar": "سلطة فتوش"}` only when the basket has a family
  portion and nothing was offered yet. "Don't repeat after a decline" becomes a state rule with a unit test.
- **Code decides what.** A table maps categories to add-ons (family rice → salad, family grills → hummus), checked
  for availability at the order's branch.
- **The LLM decides how to say it.** One prompt line: "If the summary has offer_addon, offer it once, in one short
  sentence, before reading the total." A tool call records the answer: `set_addon_offer(accepted|declined)`.

Most of the behavior is then tested as a rule, not as wording.

## 2. Versions and test calls

**A version** pins everything that changes behavior:

| Part          | Example                                               |
| ------------- | ----------------------------------------------------- |
| System prompt | text and hash                                         |
| Tools         | schemas and git commit                                |
| Model         | `deepseek/deepseek-v4.1-flash`, temperature, provider |
| Voice         | STT/TTS model, voice, spoken-number rules             |
| Data          | menu, zones, add-on table                             |

**A test call** is a list of caller lines plus an expected final order. It checks the result, not the wording.
The format is the one in [bench/cases.py](bench/cases.py), which has 17 cases today:

```python
Case("family_meal_addon_declined",
     turns=["أبي توصيل للنرجس", "كبسة لحم عائلي، رز أصلي، بدون حار", "لا شكراً", "وأضف مشروب غازي", "بس كذا", "أكد"],
     lines=[Line("rice_02", 1, {...}), Line("beverages_02", 1)],   # no salad
     total=..., confirmed=True,
     expect={"addon_offers": 1})
```

New cases come from each change and from each bug found in production (added before the fix).

Checks on every call, whatever the change: no confirm without a read-back, no numbers that didn't come from a
tool, no invalid tool calls.

## 3. Report: what improved, what regressed

Wireframe. The production column uses my real benchmark numbers for DeepSeek (17 cases × 3 runs); the v14
column is made up to show a failing change.

```
┌─ v14 "Family meal add-on"  vs  production v13 ──────────────────────────────────────┐
│                                                                                     │
│  GATES                          v13 (prod)    v14 (new)                             │
│  [ok]   Existing calls          50/51         50/51                                 │
│  [FAIL] New calls               -             19/25   (5 cases × 5 runs)            │
│  [ok]   Confirm w/o read-back   0             0                                     │
│  [ok]   Invented numbers        0             0                                     │
│  [ok]   Median turn             2.0s          2.2s    (limit +0.5s)                 │
│                                                                                     │
│  CHANGED CALLS                                       runs                           │
│  ✗ family_addon_after_total   offered twice          2/5   [transcript] [audio]      │
│  ✗ family_addon_bas_kitha     pushed after "بس كذا"  3/5   [transcript] [audio]      │
│  ✓ 3 other new calls          5/5                                                   │
│                                                                                     │
│  DIFF  prompt +1 line · order.py · tools.py · data/addons.json (new)      [view]    │
│                                                                                     │
│  [ Fix and re-run ]      [ Release to small share ]  (disabled: a gate failed)      │
└─────────────────────────────────────────────────────────────────────────────────────┘
```

- **Several runs per call.** The model doesn't answer the same way every time, so the report shows 3/5, 5/5 and so on.
  This is what I lacked with 3 runs.
- **Regressions are listed first,** linked to the transcript and audio.
- **Gates are set before the run** (existing calls don't drop, the every-call checks stay at 0, latency limit). A
  failed gate blocks the release unless someone writes down why.

**After release,** compare the new version against the old on live calls: orders confirmed per call, transfers
to a human and hang-ups, tool errors and fallbacks, turn latency, and for this change: offers per family order
(must be at most 1) and how often callers accept.

## 4. What to build first

1. **The comparison run and report.** Everything else depends on it. Most of it exists: `bench/llm_bench.py`
   already runs the cases, checks the final order and counts invented numbers. Missing: runs against two
   versions side by side, and the report.
2. **A version file** that pins prompt, model, tools commit and data, logged with every call.
3. Later: routing a share of live calls by version, a live metrics view, and turning real calls into test cases.

**How I'd know it works:** fewer problems found in production after a release, and every one that is found
becomes a test call. Count the regressions the report catches before release: if it catches none over many
releases, either changes are safe or the test calls are too weak, and the calls should be reviewed.
