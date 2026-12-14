"""Command-line entry point. Text mode for now: type what the caller says."""

import argparse
import os

from dotenv import load_dotenv
from openai import OpenAI

from sawt.agent import GREETING, Agent
from sawt.menu import Menu
from sawt.speech_text import to_speech
from sawt.tools import Session, summary, to_json
from sawt.zones import Zones

# Chosen by the LLM benchmark: bench/results/llm.md
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"
DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"


def main() -> None:
    parser = argparse.ArgumentParser(description="Arabic restaurant ordering agent")
    parser.add_argument("--show-state", action="store_true",
                        help="print tool calls and the order after every turn")
    args = parser.parse_args()

    load_dotenv()
    # Any OpenAI-compatible endpoint works (OpenAI, OpenRouter, a local server).
    client = OpenAI(api_key=os.getenv("LLM_API_KEY") or os.getenv("OPENROUTER_API_KEY"),
                    base_url=os.getenv("LLM_BASE_URL") or DEFAULT_BASE_URL,
                    max_retries=0)  # the agent does its own retry
    model = os.getenv("LLM_MODEL") or DEFAULT_MODEL  # an empty LLM_MODEL= means the default

    menu = Menu.load()
    zones = Zones.load(branch_ids=menu.branches)
    session = Session(menu, zones)
    agent = Agent(client, model, session)

    print(f"[model: {model}]  Ctrl+D to end the call\n")
    print(f"الوكيل: {GREETING}")
    while not session.transferred:
        try:
            text = input("\nأنت: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not text:
            continue
        reply = agent.respond(text)
        if args.show_state:
            for t in agent.trace:
                print(f"  → {t.name}({t.arguments})  {'ok' if t.result.get('ok') else t.result.get('error')}")
            print("  order:", to_json(summary(session)))
            print(f"  [{agent.latency:.1f}s]")
        print(f"الوكيل: {reply}")
        if args.show_state and to_speech(reply) != reply:
            print(f"  spoken: {to_speech(reply)}")
    if session.transferred:
        print("\n[transferred to a human agent]")


if __name__ == "__main__":
    main()
