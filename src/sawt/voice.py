"""Speech in and out: STT, TTS, microphone recording and playback.

Providers for the demo are OpenAI's hosted models (chosen for the demo, not as the
open-weight recommendation; see EVALUATION.md). Both sit behind this small class,
so swapping in another provider means changing two methods.
"""

import io
import os
import queue
import time

import numpy as np
import sounddevice as sd
import soundfile as sf

from sawt.speech_text import to_speech

STT_MODEL = os.getenv("STT_MODEL", "gpt-4o-transcribe")
TTS_MODEL = os.getenv("TTS_MODEL", "gpt-4o-mini-tts")
TTS_VOICE = os.getenv("TTS_VOICE", "ash")
TTS_INSTRUCTIONS = ("Speak in a Saudi Arabic accent, like a friendly restaurant phone agent in Riyadh. "
                    "Natural pace; say numbers clearly.")
RECORD_RATE = 16_000  # Hz, mono: what STT expects from a phone-quality mic


class Voice:
    def __init__(self, client, hint: str = ""):
        self.client = client
        self.hint = hint      # names STT should expect (neighborhoods), passed as a prompt
        self.timings: dict[str, float] = {}

    def transcribe(self, wav: bytes) -> str:
        start = time.monotonic()
        result = self.client.audio.transcriptions.create(
            model=STT_MODEL, file=("caller.wav", wav), language="ar", prompt=self.hint)
        self.timings["stt"] = time.monotonic() - start
        return result.text.strip()

    def speak(self, reply: str) -> bytes:
        """WAV audio of the reply, with numbers already turned into spoken Arabic."""
        start = time.monotonic()
        audio = self.client.audio.speech.create(
            model=TTS_MODEL, voice=TTS_VOICE, input=to_speech(reply),
            instructions=TTS_INSTRUCTIONS, response_format="wav")
        self.timings["tts"] = time.monotonic() - start
        return audio.content if hasattr(audio, "content") else audio.read()


def stt_hint(zones) -> str:
    names = "، ".join(z.name_ar for z in zones.zones.values())
    return f"مكالمة طلب أكل من مطعم سعودي في الرياض وجدة. الأحياء: {names}."


def record_until_enter() -> bytes:
    """Record from the default microphone until Enter is pressed. Returns WAV bytes."""
    chunks: queue.Queue = queue.Queue()
    with sd.InputStream(samplerate=RECORD_RATE, channels=1, dtype="int16",
                        callback=lambda data, *_: chunks.put(data.copy())):
        input()
    frames = [chunks.get() for _ in range(chunks.qsize())]
    audio = np.concatenate(frames) if frames else np.zeros((0, 1), dtype="int16")
    buf = io.BytesIO()
    sf.write(buf, audio, RECORD_RATE, format="WAV", subtype="PCM_16")
    return buf.getvalue()


def play(wav: bytes) -> None:
    data, rate = sf.read(io.BytesIO(wav), dtype="float32")
    sd.play(data, rate)
    sd.wait()
