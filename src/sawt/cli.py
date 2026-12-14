"""Command-line entry point.

    uv run sawt                                  # type what the caller says
    uv run sawt --mode voice                     # talk: Enter to start and stop recording
    uv run sawt --mode file --in a.wav b.wav     # each WAV is one caller turn; replies saved as WAV

Add --show-state to print tool calls, the order and timings after every turn.
"""

import argparse
import os
from pathlib import Path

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
    parser.add_argument("--mode", choices=["text", "voice", "file"], default="text")
    parser.add_argument("--in", dest="inputs", nargs="+", type=Path, default=[],
                        help="file mode: caller WAV files, one per turn, in order")
    parser.add_argument("--out", type=Path, default=Path("out"), help="file mode: where replies are saved")
    parser.add_argument("--show-state", action="store_true",
                        help="print tool calls, the order and timings after every turn")
    args = parser.parse_args()
    if args.mode == "file" and not args.inputs:
        parser.error("--mode file needs --in with at least one WAV file")

    load_dotenv()
    llm_key = os.getenv("LLM_API_KEY") or os.getenv("OPENROUTER_API_KEY")
    if not llm_key:
        parser.error("no LLM key: set OPENROUTER_API_KEY in .env (see README)")
    if args.mode != "text" and not os.getenv("OPENAI_API_KEY"):
        parser.error(f"--mode {args.mode} needs OPENAI_API_KEY in .env for speech (see README)")
    # The agent's LLM: any OpenAI-compatible endpoint (OpenRouter by default).
    llm = OpenAI(api_key=llm_key,
                 base_url=os.getenv("LLM_BASE_URL") or DEFAULT_BASE_URL,
                 max_retries=0)  # the agent does its own retry
    model = os.getenv("LLM_MODEL") or DEFAULT_MODEL  # an empty LLM_MODEL= means the default

    menu = Menu.load()
    zones = Zones.load(branch_ids=menu.branches)
    session = Session(menu, zones)
    agent = Agent(llm, model, session)

    voice = None
    if args.mode != "text":
        from sawt.voice import Voice, stt_hint  # audio libraries only when needed
        voice = Voice(OpenAI(api_key=os.getenv("OPENAI_API_KEY")), hint=stt_hint(zones))

    print(f"[model: {model}, mode: {args.mode}]  Ctrl+D to end the call\n")
    say(GREETING, voice, args, turn=0)

    for n, text in enumerate(_caller_turns(args, voice), 1):
        if not text:
            continue
        if args.mode != "text":  # what STT heard; in text mode it's already on screen
            print(f"\nالمتصل: {text}")
        reply = agent.respond(text)
        if args.show_state:
            for t in agent.trace:
                print(f"  → {t.name}({t.arguments})  {'ok' if t.result.get('ok') else t.result.get('error')}")
            print("  order:", to_json(summary(session)))
        say(reply, voice, args, turn=n, agent=agent)
        if session.transferred:
            print("\n[transferred to a human agent]")
            break


def _caller_turns(args, voice):
    """What the caller says, one turn at a time: from the keyboard, the mic or files."""
    if args.mode == "file":
        for path in args.inputs:
            text = voice.transcribe(path.read_bytes())
            _print_timing(args, voice, "stt")
            yield text
        return
    while True:
        try:
            if args.mode == "text":
                yield input("\nأنت: ").strip()
            else:
                from sawt.voice import record_until_enter
                input("\n[Enter: start talking]")
                print("[recording… Enter: stop]")
                text = voice.transcribe(record_until_enter())
                _print_timing(args, voice, "stt")
                yield text
        except (EOFError, KeyboardInterrupt):
            return


def say(reply: str, voice, args, turn: int, agent: Agent | None = None) -> None:
    print(f"الوكيل: {reply}")
    if args.show_state and to_speech(reply) != reply:
        print(f"  spoken: {to_speech(reply)}")
    if agent and args.show_state:
        print(f"  [agent {agent.latency:.1f}s]")
    if voice is None:
        return
    audio = voice.speak(reply)
    _print_timing(args, voice, "tts")
    if args.mode == "file":
        args.out.mkdir(parents=True, exist_ok=True)
        path = args.out / f"{turn:02d}_agent.wav"
        path.write_bytes(audio)
        print(f"  [saved {path}]")
    else:
        from sawt.voice import play
        play(audio)


def _print_timing(args, voice, key: str) -> None:
    if args.show_state:
        print(f"  [{key} {voice.timings[key]:.1f}s]")


if __name__ == "__main__":
    main()
