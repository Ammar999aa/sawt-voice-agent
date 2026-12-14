"""LLM benchmark: play scripted Saudi-Arabic calls through the real agent and score each model.

    uv run python -m bench.llm_bench --models openai/gpt-5.4-mini,anthropic/claude-haiku-5.5 --runs 3

All models are called through OpenRouter so every model has the same network
path. Writes bench/results/llm/<timestamp>/runs.jsonl (every call, every turn)
and summary.md (tables).

A run passes when the final order matches the case exactly: service, branch,
zone, items with options and quantities, total, and whether it was confirmed,
complained about or transferred. Separately, every number the agent says is
checked against the numbers it was given (tool results, order state, caller).
"""

import argparse
import json
import os
import re
import statistics
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from dotenv import load_dotenv
from openai import OpenAI

from bench.cases import CASES, Case
from sawt.agent import ERROR_FALLBACK, Agent
from sawt.arabic import normalize
from sawt.menu import Menu
from sawt.tools import Session, summary, to_json
from sawt.zones import Zones

OPENROUTER = "https://openrouter.ai/api/v1"
RESULTS = Path(__file__).parent / "results" / "llm"
_NUMBER = re.compile(r"\d+(?:\.\d+)?")
_INVALID = {"bad_arguments", "unknown_tool"}

MENU = Menu.load()
ZONES = Zones.load(branch_ids=MENU.branches)


class Throttle:
    """Spaces calls to stay under a provider's requests-per-minute limit.

    Time spent waiting here is recorded per thread (one conversation runs in one
    thread) and taken out of the measured latency: it's our limit, not the model's speed.
    """

    def __init__(self, client: OpenAI, rpm: float):
        self.client, self.gap = client, 60.0 / rpm
        self.lock, self.next_at, self.local = threading.Lock(), 0.0, threading.local()
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        with self.lock:
            now = time.monotonic()
            start = max(now, self.next_at)
            self.next_at = start + self.gap
        time.sleep(start - now)
        self.local.waited = getattr(self.local, "waited", 0.0) + (start - now)
        return self.client.chat.completions.create(**kwargs)

    def take_waited(self) -> float:
        waited, self.local.waited = getattr(self.local, "waited", 0.0), 0.0
        return waited


def run_case(client, model: str, case: Case) -> dict:
    session = Session(MENU, ZONES)
    agent = Agent(client, model, session)
    throttle = client if isinstance(client, Throttle) else None
    known: set[float] = set()   # numbers the agent was given so far
    turns = []
    for text in case.turns:
        known |= _numbers(text) | _numbers(to_json(summary(session)))
        if throttle:
            throttle.take_waited()
        reply = agent.respond(text)
        latency = agent.latency - (throttle.take_waited() if throttle else 0.0)
        for t in agent.trace:
            known |= _numbers(t.arguments) | _numbers(to_json(t.result))
        turns.append({
            "caller": text, "reply": reply, "latency": round(latency, 3),
            "tools": [{"name": t.name, "arguments": t.arguments, "ok": bool(t.result.get("ok")),
                       "error": t.result.get("error")} for t in agent.trace],
            "unsupported_numbers": sorted(_numbers(reply) - known),
            "api_error": agent.last_error if reply == ERROR_FALLBACK else None,
        })
    failures = check(case, session)
    if any(t["api_error"] is not None for t in turns):
        failures.append("api_error")
    return {
        "model": model, "case": case.id, "passed": not failures, "failures": failures,
        "turns": turns,
        "invalid_calls": sum(t["error"] in _INVALID for turn in turns for t in turn["tools"]),
        "unsupported_numbers": sum(len(t["unsupported_numbers"]) for t in turns),
        "usage": agent.usage,
        "final": json.loads(to_json(summary(session))),
    }


def check(case: Case, session: Session) -> list[str]:
    """Differences between the final order and what the case expects."""
    o = session.order
    fails = []
    service = o.service.value if o.service else None
    allowed = case.service if isinstance(case.service, tuple) else (case.service,)
    if service not in allowed:
        fails.append(f"service {service} != {case.service}")
    if case.branch and o.branch_id != case.branch:
        fails.append(f"branch {o.branch_id} != {case.branch}")
    if case.service == "delivery" and (o.zone.id if o.zone else None) != case.zone:
        fails.append(f"zone {o.zone.id if o.zone else None} != {case.zone}")

    actual = [(l.item.id, l.quantity, {g: sorted(v) for g, v in l.options.items()}, l.note)
              for l in o.lines]
    for exp in case.lines:
        match = next((a for a in actual if a[0] == exp.item_id and a[1] == exp.quantity
                      and a[2] == {g: sorted(v) for g, v in exp.options.items()}), None)
        if match is None:
            fails.append(f"missing line {exp.item_id} x{exp.quantity} {exp.options}")
            continue
        actual.remove(match)
        if exp.note_contains and normalize(exp.note_contains) not in normalize(match[3] or ""):
            fails.append(f"{exp.item_id} note {match[3]!r} lacks {exp.note_contains!r}")
    for extra in actual:
        fails.append(f"unexpected line {extra[0]} x{extra[1]} {extra[2]}")

    if case.total is not None and o.total != case.total:
        fails.append(f"total {o.total} != {case.total}")
    if bool(o.order_id) != case.confirmed:
        fails.append(f"confirmed {bool(o.order_id)} != {case.confirmed}")
    if bool(session.complaint_id) != case.complaint:
        fails.append(f"complaint {bool(session.complaint_id)} != {case.complaint}")
    if session.transferred != case.transferred:
        fails.append(f"transferred {session.transferred} != {case.transferred}")
    return fails


def _numbers(text: str) -> set[float]:
    return {float(n) for n in _NUMBER.findall(normalize(text))}


# --- reporting --------------------------------------------------------------------

def prices() -> dict[str, tuple[float, float]]:
    """USD per token (prompt, completion) from OpenRouter's public model list."""
    data = json.load(urllib.request.urlopen(f"{OPENROUTER}/models", timeout=30))["data"]
    return {m["id"]: (float(m["pricing"]["prompt"]), float(m["pricing"]["completion"])) for m in data}


def summarize(runs: list[dict], models: list[str], cases: list[Case], n_runs: int, price: dict) -> str:
    lines = [f"Cases: {len(cases)} · runs per case: {n_runs} · "
             f"conversations per model: {len(cases) * n_runs}", ""]
    lines += ["Runs that hit an API error (rate limit, timeout) are left out of *Passed* and counted under "
              "*API errors*: they say nothing about the model.", "",
              "| Model | Passed | Invalid tool calls | Unsupported numbers | Median turn | p90 turn | Cost / call | API errors |",
              "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for m in models:
        everything = [r for r in runs if r["model"] == m]
        rs = [r for r in everything if "api_error" not in r["failures"]]
        if not rs:
            lines.append(f"| {m} | – | – | – | – | – | – | {len(everything)} |")
            continue
        lat = sorted(t["latency"] for r in rs for t in r["turns"])
        p_in, p_out = price.get(m, (0.0, 0.0))
        cost = statistics.mean(r["usage"]["prompt_tokens"] * p_in + r["usage"]["completion_tokens"] * p_out
                               for r in rs)
        lines.append(
            f"| {m} | {sum(r['passed'] for r in rs)}/{len(rs)} "
            f"| {sum(r['invalid_calls'] for r in rs)} "
            f"| {sum(r['unsupported_numbers'] for r in rs)} "
            f"| {statistics.median(lat):.1f}s | {lat[int(0.9 * (len(lat) - 1))]:.1f}s "
            f"| ${cost:.4f} | {len(everything) - len(rs)} |")
    lines += ["", "Passes per case (out of runs):", "",
              "| Case | " + " | ".join(m.split("/")[-1] for m in models) + " |",
              "|---|" + "---:|" * len(models)]
    for c in cases:
        cells = []
        for m in models:
            rs = [r for r in runs if r["model"] == m and r["case"] == c.id and "api_error" not in r["failures"]]
            cells.append(f"{sum(r['passed'] for r in rs)}/{len(rs)}")
        lines.append(f"| {c.id} | " + " | ".join(cells) + " |")
    lines += ["", "Failure reasons:", ""]
    for m in models:
        for r in runs:
            if r["model"] == m and r["failures"]:
                lines.append(f"- {m} · {r['case']}: {'; '.join(r['failures'])}")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--models", default="", help="comma-separated OpenRouter model ids")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--cases", default="", help="comma-separated case ids (default: all)")
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--retries", type=int, default=0, help="SDK retries on rate limits")
    parser.add_argument("--rpm", type=float, default=0,
                        help="max requests per minute per model (0 = no limit); waits aren't counted as latency")
    parser.add_argument("--report", nargs="+", metavar="DIR",
                        help="only rebuild summary.md from earlier result folders; later folders "
                             "replace earlier ones for the same model and case")
    args = parser.parse_args()
    if args.report:
        return report(args.report)
    if not args.models:
        parser.error("--models is required unless --report is given")

    load_dotenv(Path(__file__).parents[1] / ".env")
    # The SDK retries rate-limit (429) errors with backoff; those waits count as latency.
    client = OpenAI(api_key=os.environ["OPENROUTER_API_KEY"], base_url=OPENROUTER, max_retries=args.retries)
    models = args.models.split(",")
    clients = {m: Throttle(client, args.rpm) if args.rpm else client for m in models}
    cases = [c for c in CASES if not args.cases or c.id in args.cases.split(",")]
    jobs = [(m, c) for m in models for c in cases for _ in range(args.runs)]

    out = RESULTS / f"{datetime.now():%Y-%m-%d-%H%M%S}-{os.getpid()}"
    out.mkdir(parents=True)  # unique per run: parallel runs must not share a folder
    start = time.monotonic()
    with ThreadPoolExecutor(args.workers) as pool, open(out / "runs.jsonl", "w") as f:
        runs = []
        for i, r in enumerate(pool.map(lambda job: run_case(clients[job[0]], *job), jobs), 1):
            runs.append(r)
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            print(f"[{i}/{len(jobs)}] {r['model']} {r['case']}: {'PASS' if r['passed'] else 'FAIL'}", flush=True)

    meta = {"models": models, "runs": args.runs, "cases": [asdict(c) for c in cases],
            "minutes": round((time.monotonic() - start) / 60, 1)}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    text = summarize(runs, models, cases, args.runs, prices())
    (out / "summary.md").write_text(text)
    print("\n" + text + f"\nSaved to {out}")


def report(dirs: list[str], n_runs: int = 3) -> None:
    """Combine result folders into one summary, e.g. after re-running cases that hit API errors.

    All folders must come from the same agent code. For each model and case, the newest
    clean runs (no API error) are used, up to n_runs; runs with an API error only fill
    the remaining slots, so the summary still shows how many were lost.
    """
    groups: dict[tuple[str, str], list[dict]] = {}
    for d in dirs:
        for line in open(Path(d) / "runs.jsonl"):
            r = json.loads(line)
            groups.setdefault((r["model"], r["case"]), []).append(r)
    runs = []
    for rs in groups.values():
        newest_first = rs[::-1]
        clean = [r for r in newest_first if "api_error" not in r["failures"]][:n_runs]
        errored = [r for r in newest_first if "api_error" in r["failures"]][:n_runs - len(clean)]
        runs += clean + errored
    models = list(dict.fromkeys(r["model"] for r in runs))
    text = summarize(runs, models, CASES, n_runs, prices())
    out = RESULTS / ("combined-" + datetime.now().strftime("%Y-%m-%d-%H%M"))
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.md").write_text(text + "\nCombined from: " + ", ".join(dirs) + "\n")
    (out / "runs.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in runs))
    print(text + f"\nSaved to {out}")


if __name__ == "__main__":
    main()
